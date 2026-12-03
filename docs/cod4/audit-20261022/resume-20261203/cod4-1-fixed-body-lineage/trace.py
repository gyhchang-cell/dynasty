"""Read the first COD4 carrier, saved rigs, and current body primitives without building."""

import hashlib
import json
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
INITIAL = "ef1c4c210"
AUDIT = HERE.parents[1]
RESOURCES = ROOT / "src/main/resources"
SNAPSHOT = ROOT / "docs/art/secondary-cuboid-v1"
STEVE_CORE = ("head", "body", "right_arm", "left_arm", "right_leg", "left_leg")
BIRDS = ("gray_falcon", "jingwei_bird", "wooden_magpie")


def read(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def ref(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": digest(path.read_bytes())}


def git_read(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def historical(path):
    raw = git_read("show", f"{INITIAL}:{path}")
    return {"commit": INITIAL, "member": path, "sha256": digest(raw)}, raw


def bones(geo):
    return geo["minecraft:geometry"][0]["bones"]


def counts(geo):
    if "parts" in geo:
        return {"cuboids": len(geo["parts"]), "quads": len(geo["parts"]) * 6}
    cubes = [cube for bone in bones(geo) for cube in bone.get("cubes", [])]
    return {"cuboids": len(cubes), "quads": sum(len(c["uv"]) if isinstance(c["uv"], dict) else 6 for c in cubes)}


def shape(geo):
    return {b["name"]: {
        "parent": b.get("parent"), "pivot": b["pivot"], "rotation": b.get("rotation", [0, 0, 0]),
        "cubes": [{k: c[k] for k in ("origin", "size", "rotation", "pivot", "inflate") if k in c}
                  for c in b.get("cubes", [])],
    } for b in bones(geo)}


def old_template(n, ident):
    if n <= 5 or n == 14:
        return "segmented_human"
    if ident in ("giant_python", "stone_worm"):
        return "snake"
    if n in (20, 21, 22, 29):
        return "winged"
    if n in (13, 27, 28):
        return "ghost"
    if n == 23:
        return "swarm"
    if 15 <= n <= 19 and n not in (17, 19):
        return "upright_water"
    return "general_body_fish_or_insect"


def steve_parts(data):
    fields = ("name", "parent", "pivot", "rotation", "origin", "size")
    return {p["name"]: {key: p[key] for key in fields} for p in data["parts"]}


def main():
    prev = HERE.parent / "cod4-1-base-mesh-provenance/per-creature-source-and-mesh.json"
    saved = SNAPSHOT / "source-snapshot.json"
    existing = read(prev)
    source_refs = read(saved)["files"]
    specs, _ = historical("docs/cod4/request.txt")
    generator, _ = historical("tools/cod4/generate_assets.py")
    roster_ref, roster_raw = historical("docs/cod4/secondary-roster.json")
    roster = {r["id"]: r for r in json.loads(roster_raw)}
    old_base_models = {}
    prefix = "src/main/resources/assets/dynasty/geo/blueprint/"
    first_members = set(git_read("ls-tree", "-r", "--name-only", INITIAL, prefix).decode().splitlines())
    source = AUDIT / "mob-load-acceptance/run-03"
    secondaries = read(source / "native-geometry.json")["secondary"]
    bases = read(source / "native-cod1-geometry.json")
    for ident in existing["base_universe"]:
        member = f"{prefix}{ident}.geo.json"
        if member in first_members:
            item, raw = historical(member)
            old_base_models[ident] = (item, shape(json.loads(raw)))
    rows, original_geos, now = {}, {}, {}
    for ident, entry in existing["results"].items():
        snapshot = SNAPSHOT / "source" / f"{ident}.geo.json"
        member = f"src/main/resources/assets/dynasty/geo/secondary/{ident}.geo.json"
        item, raw = historical(member)
        assert raw == snapshot.read_bytes() and item["sha256"] == source_refs[member], ident
        initial_geo = json.loads(raw)
        original_geos[ident] = initial_geo
        recorded = secondaries[ident]
        runtime = RESOURCES / entry["body"]["resource_member"]
        actual = read(runtime)
        now[ident] = actual
        current_summary = ref(runtime)
        assert current_summary["sha256"] == entry["body"]["body_sha256"], ident
        assert recorded["resource"] == "dynasty:" + entry["body"]["resource_member"].split("assets/dynasty/", 1)[1]
        assert counts(actual) == {k: recorded[k] for k in ("cuboids", "quads")}, ident
        matches = [b for b, (_, base) in old_base_models.items() if shape(initial_geo) == base]
        rows[ident] = {"initial_resource": item, "snapshot": ref(snapshot),
                       "initial_template": old_template(roster[ident]["index"], ident),
                       "initial_primitives": counts(initial_geo), "current_resource": current_summary,
                       "native_primitives": recorded, "exact_initial_cod1_geometry_matches": matches}

    bandit = steve_parts(now["bandit_thug"])
    model = RESOURCES / existing["base_universe"]["zuwu_daoshou"]["resource_member"]
    soldier_data = read(model)
    soldier = steve_parts(soldier_data)
    assert ref(model)["sha256"] == existing["base_universe"]["zuwu_daoshou"]["body_sha256"]
    assert counts(soldier_data) == {k: bases["zuwu_daoshou"][k] for k in ("cuboids", "quads")}
    assert all(bandit[bone] == soldier[bone] and bandit[bone]["parent"] == "root" for bone in STEVE_CORE)

    birds = {}
    for version, geos in (("initial", original_geos), ("current", now)):
        indexed = {ident: shape(geos[ident]) for ident in BIRDS}
        first = indexed[BIRDS[0]]
        common = [n for n, bone in first.items() if all(indexed[ident].get(n) == bone for ident in BIRDS[1:])]
        birds[version] = {"unchanged_across_birds_entire_bones": common,
                          "cuboids_on_those_bones": sum(len(first[n]["cubes"]) for n in common)}
    print(json.dumps({
        "scope": "Body provenance and primitive readback. No specification pairing inferred from shared construction.",
        "source_generators": {
            "cod4_first": {**generator, "body_branch_lines": [19, 20, 45, 53, 65, 73, 78, 86]},
            "steve_core": {**ref(ROOT / "tools/art/steve-fighters-v25/create.py"), "lines": [18, 20, 27, 34]},
            "bird_family": {**ref(ROOT / "tools/art/secondary-cuboid/build_fliers.py"), "lines": [12, 101]},
        },
        "original_spec": {**specs, "face_limit_line": 21}, "original_roster": roster_ref,
        "previous_candidate_audit": ref(prev), "original_snapshot_index": ref(saved),
        "native_probe": [ref(source / name) for name in ("geometry-only-finished.json", "native-geometry.json", "native-cod1-geometry.json")],
        "old_cod1_models_existing_at_first_cod4_commit": {k: v[0] for k, v in old_base_models.items()},
        "old_cod1_models_missing_at_first_cod4_commit": sorted(set(existing["base_universe"]) - set(old_base_models)),
        "steve_shared_primitive_core": {"bone_order": list(STEVE_CORE), "cuboids": 6, "quads": 36,
                                        "soldier_current_definition": ref(model), "soldier_bake": bases["zuwu_daoshou"],
                                        "bandit_bake": secondaries["bandit_thug"], "declared_product_comparator": False},
        "bird_shared_primitive_core": {"ids": BIRDS, **birds, "all_three_are_secondary": True},
        "secondary_rows": rows,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
