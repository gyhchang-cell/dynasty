"""Bind basic-mob pose archives to the two local carriers and their authored bodies."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import check_output
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RESOURCES = ROOT / "src/main/resources"
ARCHIVE = ROOT / "docs/blueprint-cod1/ingame"
VOXEL = ROOT / "docs/art/cod2-voxel-v1"
RELEASE = ROOT / "modpack/mods/dynasty-1.4.0.jar"
REBUILD = ROOT / "build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar"
PRE_POLISH = "ab52a75caf055e084fe14b6351ce9a2897731741"
OWNER = "com/dynasty/blueprint"
JAVA = ROOT / "src/main/java" / OWNER
ARMY_SKILLS = JAVA / "ArmySkills.java"
ACTORS = {
    "yinyang_zhijiao_youhun": {"PALANQUIN_BUMP": "attack", "PALANQUIN_HOLD": "hold"},
    "muxue_feilu": {"SKULL_DIVE": "attack", "SKULL_BLOOD": "blood"},
    "chimu_zhuha": {"TOAD_TONGUE": "attack", "TOAD_LEAP": "leap", "TOAD_BURST": "burst"},
    "kumu_shujing": {"TREE_WAKE": "wake", "TREE_SWEEP": "attack", "TREE_ROOTS": "roots"},
    "mingsha_shixie": {"SCORPION_EMERGE": "emerge", "SCORPION_CLAW": "attack", "SCORPION_SONG": "song"},
    "bishui_xuanjiao_youzi": {"SERPENT_BITE": "attack", "SERPENT_COIL": "coil"},
    "xueju_mangguyu": {"FISH_TAIL": "attack", "FISH_RESONANCE": "resonance"},
    "baimu_mowu": {"CENTIPEDE_BITE": "attack", "CENTIPEDE_GAZE": "gaze"},
    "tongbi_feitian_yecha": {"YECHA_SWIPE": "attack", "YECHA_GRAB": "grab"},
}
ART_RUNS = (
    "spirits-procession1", "shield-details3", "beasts-priest2", "beast-details3",
    "armies-tree1", "army-details2", "mechanical-details3", "mechanicals5", "floaters3", "solo3",
)
DUAL = ("local-20261010-palanquin-network-lan", "local-20261010-marsh-network3-retry2",
        "local-20261010-cave-network-lan")
ART_LATER = {
    "creature-mc-v36/chimu_zhuha/native-samples.json": ("chimu_zhuha",),
    "creature-mc-v37/native-evidence/creature-v37-beasts/samples.json":
        ("baimu_mowu", "bishui_xuanjiao_youzi", "chimu_zhuha"),
    "creature-mc-v37/native-evidence/creature-v37-floaters/samples.json": ("xueju_mangguyu",),
    "creature-mc-v37/native-evidence/creature-v37-mechanicals/samples.json": ("mingsha_shixie",),
    "creature-mc-v38/kumu_shujing/native/samples.json": ("kumu_shujing",),
    "creature-mc-v38/muxue_feilu/native/samples.json": ("muxue_feilu",),
    "creature-mc-v39/tongbi_feitian_yecha/native/samples.json": ("tongbi_feitian_yecha",),
}


def digest(data):
    return sha256(data).hexdigest()


def reference(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": digest(path.read_bytes())}


def read(path):
    return json.loads(path.read_bytes())


def members(actor):
    return {
        "geo": f"assets/dynasty/geo/blueprint/{actor}.geo.json",
        "animation": f"assets/dynasty/animations/blueprint/{actor}.animation.json",
        "texture": f"assets/dynasty/textures/entity/blueprint/{actor}.png",
    }


def from_git(member):
    return check_output(["git", "show", f"{PRE_POLISH}:src/main/resources/{member}"], cwd=ROOT)


def lookup(path):
    data = read(path)
    trees = data if isinstance(data, list) else data["trees"]
    result = {}
    for tree in trees:
        for item in tree.get("files", tree.get("entries", [])):
            if item["path"] in result:
                assert result[item["path"]] == item["sha256"], (path, item["path"])
            result[item["path"]] = item["sha256"]
    return result


def retained_member(manifest, member):
    data = read(manifest)
    trees = data if isinstance(data, list) else data["trees"]
    for tree in trees:
        rows = tree.get("files", tree.get("entries", []))
        path = Path(tree.get("runtime", tree.get("snapshot", ""))) / member
        if path.is_relative_to(ROOT) and path.is_file():
            expected = next((row["sha256"] for row in rows if row["path"] == member), None)
            if expected:
                assert digest(path.read_bytes()) == expected, path
                return path
    return None


def bones(payload):
    rows = json.loads(payload)["minecraft:geometry"][0]["bones"]
    return {b["name"]: b for b in rows}


def unchanged_binding(past, current):
    def fields(bone):
        return {k: v for k, v in bone.items() if k != "cubes"}
    return {n: fields(b) for n, b in bones(past).items()} == {n: fields(b) for n, b in bones(current).items()}


def asset_binding(manifest, actor, carrier, baseline, older):
    out = {}
    for role, path in members(actor).items():
        actual = manifest.get(path)
        if actual is None and role == "texture":
            expected = digest(baseline[role])
            path, = (name for name, value in manifest.items()
                     if name.startswith("assets/dynasty/textures/entity/") and value == expected)
            actual = expected
        assert actual is not None, path
        out[role] = {
            "member": path, "sha256": actual, "same_as_release": digest(carrier[role]) == actual,
            "same_as_pre_polish": digest(older[role]) == actual,
            "same_as_original": digest(baseline[role]) == actual,
        }
    if out["geo"]["same_as_pre_polish"]:
        out["skeleton_identical_to_release"] = unchanged_binding(older["geo"], carrier["geo"])
    elif out["geo"]["same_as_original"]:
        out["skeleton_identical_to_release"] = unchanged_binding(baseline["geo"], carrier["geo"])
    else:
        out["skeleton_identical_to_release"] = out["geo"]["same_as_release"]
    return out


def skills():
    text = ARMY_SKILLS.read_text()
    return {actor: {
        int(re.search(r"\b" + constant + r"\s*=\s*(\d+)", text)[1]): skill_details(text, constant, clip)
        for constant, clip in selectors.items()
    } for actor, selectors in ACTORS.items()}


def skill_details(text, constant, clip):
    key, windup, active, recovery, impacts = re.search(
        r'skill\(' + constant + r',"([^"]+)",(\d+),(\d+),(\d+),[^\n]+?,(?:true|false),([0-9,]+)\)',
        text,
    ).groups()
    return {"key": key, "selector": clip, "windup": int(windup), "active": int(active),
            "recovery": int(recovery), "impact_ticks": [int(value) for value in impacts.split(",")]}


def pose_archives(current, original, pre_polish, skill_map):
    data = {}
    for run in ART_RUNS:
        folder = VOXEL / "native" / run
        manifest = folder / "runtime-manifest.json"
        inputs = lookup(manifest)
        frames = read(folder / "samples.json")
        assets = {}
        output = []
        for index, frame in enumerate(frames):
            actor = frame.get("id")
            if actor not in ACTORS:
                continue
            image = folder / f"{frame['stage']:02d}-{actor}-{frame['view']}.png"
            assert image.is_file()
            clip = frame["clip"].rsplit(".", 1)[-1]
            if frame["skill"]:
                assert clip == skill_map[actor][frame["skill"]]["selector"]
            assert frame["clip"] in json.loads(current[actor]["animation"])["animations"]
            if actor not in assets:
                binding = asset_binding(inputs, actor, current[actor], original[actor], pre_polish[actor])
                native_rig = retained_member(manifest, binding["geo"]["member"])
                if native_rig:
                    binding["skeleton_identical_to_release"] = unchanged_binding(native_rig.read_bytes(), current[actor]["geo"])
                    binding["retained_native_geo"] = reference(native_rig)
                assets[actor] = binding
            output.append({"index": index, "image": reference(image), **frame})
        data[run] = {
            "samples": reference(folder / "samples.json"), "runtime": reference(manifest),
            "assets": assets, "frames": output,
            "qualifications": [reference(p) for p in sorted(folder.glob("*.txt")) if p.name != "PASS.txt"],
        }
    return data


def dual_archives(current, original, pre_polish, skill_map):
    data = {}
    for run in DUAL:
        folder = ARCHIVE / run
        manifest = folder / "native-runtime-manifest.json"
        inputs = lookup(manifest)
        bindings = {}
        stages = []
        for host_file in sorted((folder / "host").glob("*-state.json")):
            stage = host_file.name.split("-", 1)[0]
            hosts = read(host_file)
            peer_file = folder / "peer" / host_file.name
            peers = read(peer_file)
            img, = (folder / "host").glob(f"{stage}-*.png")
            peer_img = folder / "peer" / img.name
            assert peer_img.is_file()
            assert all(hosts[k] == peers[k] for k in ("entityUUID", "stage", "start", "skill", "clip"))
            _, actor, clip = hosts["clip"].split(".")
            if actor not in current:
                continue
            binding = asset_binding(inputs, actor, current[actor], original[actor], pre_polish[actor])
            assert binding == bindings.setdefault(actor, binding)
            if hosts["skill"]:
                assert clip == skill_map[actor][hosts["skill"]]["selector"]
            stages.append({
                "host": reference(host_file), "peer": reference(peer_file),
                "host_image": reference(img), "peer_image": reference(peer_img),
                "actor": actor, "view": img.stem.split("-", 2)[2],
                "uuid": hosts["entityUUID"], "stage": hosts["stage"],
                "clip": clip, "skill": hosts["skill"], "start": hosts["start"],
                "host_phase": hosts["phase"], "peer_phase": peers["phase"],
                "host_tick": hosts["clientTime"], "peer_tick": peers["clientTime"],
                "host_age": hosts["clientTime"] - hosts["start"] if hosts["start"] >= 0 else None,
                "peer_age": peers["clientTime"] - peers["start"] if peers["start"] >= 0 else None,
            })
        data[run] = {
            "runtime": reference(manifest), "assets": bindings, "stages": stages,
            "unique_actors_in_scenes": len({s["uuid"] for s in stages}),
        }
    return data


def later_art(current, skill_map):
    results = {}
    art = VOXEL.parent
    for file, wanted in ART_LATER.items():
        sample_file = art / file
        branch = art / file.split("/", 1)[0]
        sync_file = branch / "shared-sync.json"
        sync = read(sync_file) if sync_file.exists() else {}
        hashes = dict(sync.get("syncedFiles", sync.get("synced", {})))
        cards = {}
        out = []
        for r in read(sample_file):
            actor = r.get("id")
            if actor not in wanted:
                continue
            image_prefix = f"{r['stage']:02d}-{actor}-{r['view']}.png"
            candidates = (sample_file.parent / image_prefix, sample_file.parent / ("native-" + image_prefix),
                          branch / actor / "native" / image_prefix)
            image = next((p for p in candidates if p.is_file()), None)
            if r["skill"]:
                assert r["clip"].rsplit(".", 1)[1] == skill_map[actor][r["skill"]]["selector"]
            cards[actor] = {
                k: hashes.get("src/main/resources/" + path) == digest(current[actor][k])
                for k, path in members(actor).items()
            }
            out.append({"image": reference(image) if image else None, **r})
        results[file] = {
            "frames": out, "samples": reference(sample_file),
            "sync": reference(sync_file) if sync_file.exists() else None,
            "sync_exact_members": cards,
            "scope": "Authoring/sync receipt and native pose, with no runtime manifest for these frame inputs.",
        }
    return results


def main():
    current, original, pre_polish = {}, {}, {}
    class_paths = ("TemplateMob.class", "TemplateMob$1.class", "client/TemplateMobModel.class",
                   "client/TemplateMobRenderer.class", "client/TemplateSecondaryMotion.class")
    with ZipFile(RELEASE) as release, ZipFile(REBUILD) as rebuild:
        for actor in ACTORS:
            current[actor], original[actor], pre_polish[actor] = {}, {}, {}
            for role, path in members(actor).items():
                payload = release.read(path)
                assert payload == rebuild.read(path) == (RESOURCES / path).read_bytes()
                current[actor][role] = payload
                original_name = {"geo": "original.geo.json", "animation": "original.animation.json", "texture": "texture.png"}[role]
                original[actor][role] = (VOXEL / "source" / actor / original_name).read_bytes()
                pre_polish[actor][role] = from_git(path)
        classes = {}
        for path in class_paths:
            name = f"{OWNER}/{path}"
            classes[name] = digest(release.read(name))
            assert classes[name] == digest(rebuild.read(name))
    skill_map = skills()
    poses = pose_archives(current, original, pre_polish, skill_map)
    paired = dual_archives(current, original, pre_polish, skill_map)
    later = later_art(current, skill_map)
    counts = Counter(frame["id"] for r in poses.values() for frame in r["frames"])
    clips = {
        actor: {key.rsplit(".", 1)[-1]: {"ticks": value["animation_length"] * 20, "tracked_bones": sorted(value["bones"])}
                for key, value in json.loads(current[actor]["animation"])["animations"].items()}
        for actor in ACTORS
    }
    print(json.dumps({
        "release": reference(RELEASE), "rebuilt": reference(REBUILD), "pre_polish_git": PRE_POLISH,
        "classes": classes,
        "source_bindings": [reference(JAVA / name) for name in
                            ("ArmySkills.java", "ArmyBehaviors.java", "TemplateMob.java", "PalanquinBehavior.java",
                             "WaterSerpentBehavior.java", "client/TemplateMobModel.java",
                             "client/TemplateMobRenderer.java", "client/TemplateSecondaryMotion.java")],
        "current_resources": {a: {k: {"member": members(a)[k], "sha256": digest(v)} for k, v in p.items()}
                              for a, p in current.items()},
        "registry": {a: next(i for i, row in enumerate((JAVA / "BlueprintEntities.java").read_text().splitlines(), 1)
                             if f'mob("{a}",' in row) for a in ACTORS},
        "skills": skill_map, "clips": clips, "pose_archives": poses, "dual_archives": paired,
        "later_art_sample_index": later,
        "counts": {"native_art_pose_scenes": sum(counts.values()), "per_actor": dict(counts),
                   "dual_scenes": sum(len(r["stages"]) for r in paired.values()),
                   "later_art_scenes": sum(len(r["frames"]) for r in later.values()),
                   "later_art_visible_scenes": sum(f["image"] is not None for r in later.values() for f in r["frames"])},
    }, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
