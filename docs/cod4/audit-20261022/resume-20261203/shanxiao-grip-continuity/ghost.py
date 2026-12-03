"""Qualify the ghost-carriage bird's separate native stun and phase handoff evidence."""

from collections import defaultdict
from hashlib import sha256
import json
import math
import re
from zipfile import ZipFile

from archive import ARCHIVE, ASSETS, REBUILD, RELEASE, ROOT, read, ref


ID = "guiche_jiushouniao"
ART = ROOT / "docs/art/guiche-v2/native/strict16-final"
ENTITY = ROOT / "src/main/java/com/dynasty/blueprint/elite/GhostCarriageBird.java"
CLASS = "com/dynasty/blueprint/elite/GhostCarriageBird"


def manifest_assets(manifest, assets):
    table = {e["path"]: e["sha256"] for t in read(manifest)["trees"] for e in t.get("files", t.get("entries", []))}
    return {"manifest": ref(manifest), "resource_matches_current": {key: table.get(key) == expected for key, expected in assets.items()},
            "archive_class_sha256": {key + ".class": table.get(key + ".class") for key in (CLASS, CLASS + "$1")}}


def old_run(root, resources):
    host = root / "host"
    path = host / ("restart.json" if root.name.endswith("-resume") else "combat.json")
    if not path.is_file():
        return None
    timeline = read(path)["samples"]
    episodes = defaultdict(list)
    actors = {row["actor"]["uuid"] for row in timeline}
    assert len(actors) == 1, root
    for index, row in enumerate(timeline):
        actor = row["actor"]
        deadline = int(re.search(r"StunUntil:(-?\d+)L", actor["attack"])[1])
        assert actor["phase"] != "STUN" or actor["skill"] == 0
        if actor["phase"] == "STUN":
            episodes[deadline].append((index, row))
    windows = []
    for deadline, samples in sorted(episodes.items()):
        final_index, end = samples[-1]
        later = timeline[final_index+1] if final_index+1 < len(timeline) else None
        expired = [(i,r) for i,r in samples if r["tick"] >= deadline]
        positions = [tuple(map(float, r["actor"]["position"].strip("()").split(","))) for _,r in expired]
        first_position = positions[0] if positions else None
        windows.append({"deadline": deadline, "uuid": next(iter(actors)),
                        "first_last_sample_tick": [samples[0][1]["tick"], end["tick"]],
                        "expired_stun_samples": [{"samples_index_zero_based": i, "server_tick": r["tick"], "actor": r["actor"]} for i,r in expired],
                        "maximum_observed_overrun_ticks": max((r["tick"]-deadline for _, r in expired), default=None),
                        "expired_position_chord_blocks": round(math.dist(first_position, positions[-1]), 6) if positions else None,
                        "next_raw_server_sample": later})
    capture = {}
    for role in ("host", "peer"):
        p = root / role / "observed-native.json"
        if not p.is_file():
            continue
        shot = p.with_name("combat-final.png")
        seen = read(p)
        matches = [row["tick"] for row in timeline if row["actor"] == seen["actor"]]
        capture[role] = {"source": ref(p), "frame": ref(shot) if shot.is_file() else None,
                         "copied_server_actor_matching_ticks": matches,
                         "client_clock": seen["tick"], "reported_phase_from_server_record": seen["actor"]["phase"],
                         "actual_clip_recorded": False, "screenshot_tied_to_this_sample": False}
    m = root / "native-runtime-manifest.json"
    return {"trace": ref(path), "sample_count": len(timeline), "stun_windows": windows, "client_presence": capture,
            "runtime": manifest_assets(m, resources) if m.is_file() else None}


def main():
    paths = [ASSETS / f"{d}/blueprint/elite/{ID}{s}" for d,s in (("geo", ".geo.json"), ("animations", ".animation.json"), ("textures/entity", ".png"))]
    assets = {str(p.relative_to(ASSETS.parents[1])): ref(p)["sha256"] for p in paths}
    locks = {}
    with ZipFile(RELEASE) as packaged, ZipFile(REBUILD) as rebuilt:
        for name, h in assets.items():
            assert sha256(packaged.read(name)).hexdigest() == h == sha256(rebuilt.read(name)).hexdigest()
        for name in (CLASS + ".class", CLASS + "$1.class"):
            payload = packaged.read(name)
            locks[name] = {"release_sha256": sha256(payload).hexdigest(), "same_in_rebuild": rebuilt.read(name) == payload}
    chosen = (("00", "front"), ("10", "hurt"), ("13", "stunned"))
    native = [{"state_source": ref(ART / "host" / f"{index}-state.json"),
               "state": read(ART / "host" / f"{index}-state.json"),
               "frame": ref(ART / "host" / f"{index}-ghost-bird-{clip}.png")} for index,clip in chosen]
    anchor = manifest_assets(ART / "runtime-manifest.json", assets)
    assert all(anchor["resource_matches_current"].values())
    assert native[-1]["state"]["phase"] == "STUN" and native[-1]["state"]["clip"].endswith(".stunned")
    keys = read(paths[1])["animations"]
    print(json.dumps({
        "scope": "The legacy native archive confirms selected stunned rendering and the late server phase in different runs; it has no per-frame body clock during the overrun.",
        "assets": [ref(p) for p in paths], "carrier_classes": locks, "entity": ref(ENTITY),
        "native_fixture_binding": anchor, "native_independent_fixtures": native,
        "qa_sources": [ref(ROOT / p) for p in ("tools/art/guiche/qa/com/dynasty/client/GuicheArtClientQa.java",
                                             "tools/blueprint/qa-src/com/dynasty/client/GhostBirdCombatClientQa.java")],
        "authored_body_tracks": {clip: {"period_ticks": keys[f"animation.{ID}.{clip}"]["animation_length"] * 20,
                                        "body": keys[f"animation.{ID}.{clip}"]["bones"]["body"]}
                                 for clip in ("fly", "stunned", "hurt")},
        "same_entity_runtime": {root.name: result for root in sorted(ARCHIVE.glob("local-20261011-bird-combat*"))
                                if (result := old_run(root, assets)) is not None},
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
