"""Check executable references for authored loop sampling and server phase expiry."""

from functools import cache
import json
import math
import subprocess

from deadline_loot_inputs import ROOT, expect, inputs
from release_program import Method, Object
from release_scalar import float32
from run_fixture import AUDIT, MC, pin
from run_jinwu_stun_expiry import ClockVM, ClockWorld, DATA, ITEM, JINWU, NATIVE, STATE, TIMED


HAMMER = "com/dynasty/blueprint/elite/HammerGuardian"
HAMMER_COMBAT = Method(HAMMER, "combat", "()V")
NATIVE_CLOCK = MC + "client/animation/KeyframeAnimations"
DEFINITION = MC + "client/animation/AnimationDefinition"
ELAPSED = Method(NATIVE_CLOCK, "m_232316_", f"(L{DEFINITION};J)F")
FLOAT = "fixture/NativeLoopFloat"
FORGE = {DATA: NATIVE[DATA], ITEM: NATIVE[ITEM],
         NATIVE_CLOCK: "0205bbc3655c5539514b8de127c32a57d6dab7e2926eac879ddd574ef0318e04"}
GATE_BASELINE = "7821b789ef17562ffe48dffd4a705d97acf39ccc"
BODY = ROOT / "docs/art/bestiary-v43"
NATIVE_READS = {
    "frog": BODY / "zhugha-frog-land-swim-state-whole-research-20261112",
    "warden": BODY / "scorpion-warden-emerge-resonance-consumer-whole-research-20261112",
}


class ReferenceVM(ClockVM):
    @cache
    def program(self, method):
        body = super().program(method)
        if method != ELAPSED:
            return body
        floating = {0x89: "convert / (J)F", 0x6E: "divide / (FF)F", 0x72: "remainder / (FF)F"}
        return {
            pc: (0xB8, operands, FLOAT + " / " + floating[op]) if op in floating
            else (0xB0 if op == 0xAE else op, operands, ref)
            for pc, (op, operands, ref) in body.items()
        }


class References(ClockWorld):
    def __init__(self, classes):
        super().__init__(classes, 1)
        self.vm = ReferenceVM(classes, self)
        self.server.type_name = HAMMER

    @staticmethod
    def evaluate(method):
        return method.owner == HAMMER and method.name in ("combat", "sync", "enemy") or ClockWorld.evaluate(method)

    def static(self, owner, name, descriptor):
        return super().static(JINWU if owner == HAMMER else owner, name, descriptor)

    def invoke(self, method, receiver, args):
        if method.owner == HAMMER:
            method = Method(JINWU, method.name, method.descriptor)
        if method.owner == DEFINITION:
            return receiver.fields[method.name]
        if method.owner == FLOAT:
            if method.name == "convert":
                return float32(args[0])
            if method.name == "divide":
                return float32(args[0] / args[1])
            if method.name == "remainder":
                return float32(math.fmod(*args))
        return super().invoke(method, receiver, args)

    def step(self, now):
        self.now = now
        self.vm.run(HAMMER_COMBAT, self.server, [])
        return {"tick": now, "logical": self.vm.invoke(STATE, self.attack, [now]).fields["key"],
                "published": self.synced(self.server), "target_searches": self.target_searches,
                "cooldowns": dict(self.attack.fields["cooldowns"])}


def reference_sources():
    result = {}
    for role, root in NATIVE_READS.items():
        mr = root / "source-manifest.json"
        manifest = json.loads(mr.read_text())
        files = {r.get("snapshot", r.get("file")): r for r in manifest["sources"]}
        claim = {"manifest": pin(mr)}
        names = ["KeyframeAnimations"] + (["Emerging", "Warden"] if role == "warden" else [])
        for name in names:
            path = f"sources/{name}.java"
            item = pin(root / path)
            expect(item["sha256"] == files[path]["sha256"], f"Fixed vanilla source drift: {path}")
            claim[name] = item
        result[role] = claim
    expect(result["frog"]["KeyframeAnimations"]["sha256"] == result["warden"]["KeyframeAnimations"]["sha256"],
           "Duplicate source readback is no longer exact")
    return result


def baseline_json(path):
    relative = path.relative_to(ROOT).as_posix()
    return json.loads(subprocess.check_output(["git", "show", f"{GATE_BASELINE}:{relative}"], cwd=ROOT))


def gates():
    snapshot = baseline_json(AUDIT / "active-workstreams.json")["latest_research_snapshot"]
    immunity = baseline_json(AUDIT / "immune-feedback-research/progress.json")
    cod6 = baseline_json(ROOT / "docs/cod6/functional-reference-review-20261023.json")
    related = {c["id"]: {k: c[k] for k in ("topic", "observation", "dedup_reason", "dynasty_application")}
               for c in cod6["valid_cases"] if c["id"] in {"F034", "F035", "F045"}}
    return {
        "baseline": GATE_BASELINE,
        "migration_accepted_for_migration": snapshot["migration_accepted"],
        "immunity_feedback": {k: immunity[k] for k in ("reviewed_effective_semantic_dedup", "target",
                              "remaining", "formal_design_gate_satisfied")},
        "cod6_historical_static_scope": cod6["scope"],
        "cod6_historical_static_accepted": cod6["summary"]["verified_functional_cases"],
        "related_cod6_cases": related,
        "related_cod6_dedup": "F034/F035 corroborate server tick versus client markers and end-of-cast cleanup. "
                             "F045 is an ownership/spawn deadline family. Those precedents provide no climbed-wall "
                             "animation clock contract or Jinwu's no-active-skill publication path.",
        "vanilla_keyframe_dedup": "The Frog and Warden snapshots use the same KeyframeAnimations bytes. "
                                "Count the already-read vanilla loop sampler once as support, with zero new formal credit.",
        "warden_pose_dedup": "Emerging.stop publishes STANDING only while still EMERGING. Warden's synced DATA_POSE "
                            "callback selects a start timestamp. This is one already-read behavior/visual handoff, "
                            "with no additional credit for the client getter or renderer.",
        "hammer_dedup": "Dynasty sibling control using the same TimedAttack. This is direct program reuse evidence "
                        "for a future Jinwu fix and does not create an independent upstream reference family.",
        "body_repair_gate_verified": False,
        "formal_reference_credit": 0,
    }


def main():
    classes, binding = inputs({HAMMER, TIMED}, FORGE)
    fixed_sources = reference_sources()
    rows = {}
    for no_ai in (False, True):
        scene = References(classes)
        scene.no_ai = no_ai
        scene.attack.fields.update(stunnedUntil=191, cooldowns={361: 215, 362: 240})
        states = [scene.step(t) for t in (190, 191, 192)]
        expect([(r["logical"], r["published"]) for r in states] ==
               [("STUN", "STUN"), ("IDLE", "IDLE"), ("IDLE", "IDLE")]
               and all(r["cooldowns"] == {361: 215, 362: 240} for r in states),
               "Released sibling did not publish the authoritative expiry without changing cooldowns")
        expect([r["target_searches"] for r in states] == ([0, 0, 0] if no_ai else [0, 1, 1]),
               "Expected no target search before expiry or when AI is disabled")
        rows["no_ai" if no_ai else "normal_no_target"] = states
    times = [0, 575, 600, 625, 650, 1850]
    samples = {}
    for loop in (True, False):
        definition = Object(DEFINITION, {"f_232256_": loop, "f_232255_": float32(.6)})
        samples["loop" if loop else "play_once"] = [round(scene.vm.run(ELAPSED, None, [definition, t]) * 20, 4) for t in times]
    expect(samples["loop"] == [0, 11.5, 0, .5, 1., 1.] and
           samples["play_once"] == [0, 11.5, 12., 12.5, 13., 37.], "Unexpected native loop-only normalization")
    print(json.dumps({
        "scope": "Independent controls for a later Jinwu synchronization or Shanxiao clock repair",
        "binding": binding, "fixed_vanilla_source_reads": fixed_sources, "review": gates(),
        "hammer_released_body_phase": rows, "vanilla_elapsed_ms": times, "vanilla_sample_ticks": samples,
        "application_boundary": ["Shanxiao can normalize the elapsed wall time only for the selected climb loop "
                                 "after transition entry. Preserve zero-tick queue polling, contact/epoch changes and "
                                 "separate hurt and active-skill clocks.",
                                 "Jinwu can compare the authoritative phase with the tracked phase on the idle/no-skill "
                                 "path before the no-target and no-AI returns. Preserve timed attack, damage and cooldown.",
                                 "Forge loop function consumes synthetic animation duration and elapsed time. HammerGuardian "
                                 "runs with current=null, controlled time, and no target. No native rendering or attack."],
        "native_game_status": "NOT_RUN", "production_writes": 0,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
