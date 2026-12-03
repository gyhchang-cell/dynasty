"""Attribute every custom release animation clock and verify the closest negative controls."""

import json
import re
import sys
from hashlib import sha256
from zipfile import ZipFile

from archive import ASSETS, HERE, REBUILD, RELEASE, ROOT, ref

CODE = ROOT / "src/main/java/com/dynasty"
TOOLS = ROOT / "tools/cod4/program-release-regression"
sys.path.insert(0, str(TOOLS))
sys.path.insert(1, str(HERE.parent / "shanxiao-climb-controller"))
from replay_release_clock import CTRL, GECKO_JAR, KIND, LOOP, PARSER, SUB, Inputs
from release_program import CompiledClass, Method, Object, read_decoder


SPECIAL_NAMES = {"BossFormsRenderer": "$CoreVisual", "ScenicModels": "$Actor", "ScenicGhostArmyRenderer": "$Actor"}
BOSS_FORMS = {"HeadlessGeneral", "Mechanist", "Jinwu", "FoxMatron", "HammerGuardian"}
BOSS_SUFFIX = {"BlindMarshal": "_foot", "TaoyanCauldron": "_phase2", "WoodKite": "_metal"}
RULES = {
    "TemplateMob": "Only Kind.BEAST with current synchronized wall face/epoch and skill 0 uses wall elapsed time. The authored climb loop overlaps here. Bronze snake climb uses the local clock. Hanging spider/centipede use renderer orientation and never select climb.",
    "RootSnare": "The sole clip, grow, is explicitly held at its end. Age may exceed length without reentering a loop reset.",
    "BossFormsRenderer": "The shared replaced visual only uses elapsed attack progress while the rebel's current animation is attack. The idle/walk loops take local time.",
    "ScenicModels": "Five scenic actors reduce absolute packet age modulo their loaded clip length.",
    "ScenicGhostArmyRenderer": "The display actor wraps packet age modulo 80, equal to the ghost soldier loop length.",
}


def method_offsets(compiled, owner):
    rows = compiled.method_body(Method(owner, "adjustTick", "(D)D"))
    return {"instruction_count": len(rows), "references": {str(row["offset"]): row["constant"] for row in rows if "constant" in row},
            "has_double_remainder": any(row["op"] == "op_73" for row in rows)}


def read_anim(path, jar):
    payload = path.read_bytes()
    assert jar.read(str(path.relative_to(ASSETS.parents[1]))) == payload, path
    clips = {k.split(".")[-1]: {"length_ticks": round(20*v["animation_length"], 6), "json_loop": v.get("loop")}
             for k, v in json.loads(payload)["animations"].items()}
    return {"source": ref(path), "clips": clips}


def locate_assets(path, text, jar):
    name = path.stem
    matched = re.search(r'String\s+ID\s*=\s*"([^"]+)"', text)
    anim = ASSETS / "animations"
    if matched:
        ident = matched[1]
        folder = "boss_forms" if name in BOSS_FORMS else "blueprint/boss" if name in BOSS_SUFFIX else "blueprint/elite"
        ids = [ident, ident + BOSS_SUFFIX[name]] if name in BOSS_SUFFIX else [ident]
    else:
        folder, ids = {
            "TemplateMob": ("blueprint", ["shanjing_shanxiao", "qingtong_shuangtoushekui", "bazu_digongzhu", "baimu_mowu"]),
            "RootSnare": ("blueprint", ["root_snare"]),
            "BossFormsRenderer": ("boss_forms", ["undead_first_emperor", "eunuch_mastermind", "rebel_general"]),
            "ScenicModels": ("scenic", ["azure_dragon", "ghost_ship", "stone_god", "mountain_xuanwu", "sun_crow"]),
            "ScenicGhostArmyRenderer": ("scenic", ["ghost_army_soldier"]),
        }[name]
    return {ident: read_anim(anim / folder / f"{ident}.animation.json", jar) for ident in ids}


def body_route(name, text, assets):
    if name in RULES:
        if name == "ScenicGhostArmyRenderer":
            assert assets["ghost_army_soldier"]["clips"]["idle"]["length_ticks"] == 80 and "%80" in text
        return {"rule": RULES[name]}
    selection = next(line for line in text.splitlines() if "public String visualAnimation()" in line)
    defined = {int(n) for n in re.findall(r"new SkillDefinition\((\d+),", text)}
    by_id = {int(n): label for indices, label in re.findall(r'case\s+([\d, ]+)->"([\w_]+)"', selection)
             for n in indices.split(",")}
    assert defined == by_id.keys(), name
    assert all(set(by_id.values()) <= v["clips"].keys() for v in assets.values()), name
    if name == "GhostCarriageBird":
        assert 'skillId()==0&&!isDeadOrDying()?RawAnimation.begin().thenLoop' in text
        assert 'skillId()!=0||isDeadOrDying()' in text
        loops = {"fly", "hurt", "stunned"}
        rule = "Alive skill-0 state uses a local loop, including stunned and the seven-tick hurt. Active actions and death use the absolute epoch and hold. A stale synchronized stun can keep choosing the stunned animation, whose local loop still progresses."
    else:
        line = next(line for line in text.splitlines() if "thenLoop(" in line)
        loop_condition = line.split(".setAnimation(", 1)[1].split("?RawAnimation", 1)[0]
        loops = set(re.findall(r'\b(?:name|clip)\.equals\("(\w+)"\)', loop_condition))
        assert loops and loops.isdisjoint(by_id.values()), (name, loops, by_id)
        assert 'skillId()!=0||' in text
        rule = "Known skill IDs select held action clips; living zero-skill idle/locomotion uses local time. Death precedes the selector and is held."
        if name == "WoodKite":
            assert 'attack.stun(level().getGameTime(),ticks)' in text and 'if(phase()==AttackState.STUN)return "stun"' in selection
            assert all(v["clips"]["stun"]["length_ticks"] == 40 for v in assets.values())
            rule += " The ordinary stop path cancels skill before syncing STUN; both forms use local stun time. Intro/overheat preempt the stun selector and are held."
        if name == "BlindMarshal":
            rule += " The cue-dependent slash override also selects a held clip."
    assert all(loops <= v["clips"].keys() for v in assets.values()), name
    return {"rule": rule, "release_loop_selection": sorted(loops), "known_skill_clips": by_id}


def wall_negative_control(classes, clips):
    vm = Inputs(classes)
    results = {}
    for ident, kind, clip in (
        ("qingtong_shuangtoushekui", "BRONZE_SNAKE", "climb"),
        ("bazu_digongzhu", "MINING_SPIDER", "walk"),
        ("baimu_mowu", "CENTIPEDE", "walk"),
    ):
        # Their assigned kinds all bypass the BEAST epoch gate. Distinct identity objects
        # preserve the actual comparisons in the compiled method.
        vm.kinds.setdefault(kind, Object(KIND))
        period = clips[ident]["clips"][clip]["length_ticks"]
        times = [100 + period + n / 2 for n in range(-2, 5)]
        result = vm.sample(period, True, 100, times, kind=kind)
        assert sum(r["loop_reset"] for r in result) == 1
        assert result[-1]["sampled_keyframe_tick"] == 2
        results[ident] = {"kind": kind, "clip": clip, "time_input": "Forced local-loop intervals with speed 1. No geometry claim for the values.",
                          "synthetic_wall_metadata_still_bypasses_alternate_clock": result}
    return results


def main():
    d = read_decoder(PARSER)
    registration = CODE / "blueprint/BlueprintEntities.java"
    regs = re.findall(r'mob\("([\w_]+)",\s*TemplateMob.Kind.BEAST\b', registration.read_text())
    assert regs == ["shanjing_shanxiao"]
    with ZipFile(RELEASE) as mod, ZipFile(REBUILD) as rebuilt, ZipFile(GECKO_JAR) as gecko:
        plans = {}
        for f in sorted(CODE.rglob("*.java")):
            s = f.read_text()
            if "protected double adjustTick(" not in s:
                continue
            name = f.stem
            owner_prefix = str(f.relative_to(ROOT / "src/main/java").with_suffix("")) + SPECIAL_NAMES.get(name, "")
            controller_members = []
            for info in mod.namelist():
                if re.fullmatch(re.escape(owner_prefix) + r"\$\d+\.class", info):
                    candidate = mod.read(info)
                    compiled = CompiledClass.read(d, candidate)
                    if any(m["name"] == "adjustTick" for m in compiled.scope["methods"]):
                        controller_members.append((info, candidate, compiled))
            (member, binary, compiled), = controller_members
            art = locate_assets(f, s, mod)
            plans[name] = {"source": ref(f), "release_member": member, "release_class_sha256": sha256(binary).hexdigest(),
                            "rebuild_match": rebuilt.read(member) == binary, **method_offsets(compiled, member.removesuffix(".class")),
                            "active_animation_resources": art, **body_route(name, s, art)}
        classes = {n: CompiledClass.read(d, gecko.read(n + ".class") if n != SUB else mod.read(n + ".class")) for n in (CTRL, LOOP, SUB)}
        controls = wall_negative_control(classes, plans["TemplateMob"]["active_animation_resources"])
    print(json.dumps({"scope": "Custom adjustTick overrides in Dynasty Java sources with installed carrier classes and model resource bytes. The known normal action states are checked; corrupted or inconsistent synchronized fields are outside this audit.",
                      "release_carriers": [ref(p) for p in (RELEASE, REBUILD, GECKO_JAR)],
                      "registration": ref(registration), "beast_wall_epoch_registry_ids": regs, "controllers": plans,
                      "native_negative_control_scope": "Archived copper snake samples lack a continuous native wall epoch; its result here is a class and clip exclusion.",
                      "wall_negative_controls": controls}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
