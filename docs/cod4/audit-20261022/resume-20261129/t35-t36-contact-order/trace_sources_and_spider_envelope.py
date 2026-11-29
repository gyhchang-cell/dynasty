"""Read existing T35/T36 traces and sample the current SpiderWoman drop envelope."""
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import subprocess
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
AUDIT = HERE.parent.parent
BASE = runpy.run_path(str(AUDIT / "resume-20261126/t36-boss-contact-probe.py"))
ID = "gudu_tianzhunv"
MEMBER = "overrides/mods/dynasty-1.4.0.jar"
MAIN_RES = ROOT / "src/main/resources"
PKG = "com/dynasty/"
JAVAP = Path("/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home/bin/javap")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pin(p):
    return {"path": str(p.relative_to(ROOT)), "sha256": BASE["file_sha"](p)}


def get_json(p):
    return json.loads(p.read_bytes())


def body_bindings(archive):
    paths = tuple(f"assets/dynasty/{folder}/blueprint/elite/{ID}.{suffix}"
                  for folder, suffix in (("geo", "geo.json"), ("animations", "animation.json"),
                                         ("textures/entity", "png")))
    data = [archive.read(p) for p in paths]
    assert all((MAIN_RES / p).read_bytes() == b for p, b in zip(paths, data))
    return dict(zip(paths, map(sha, data)))


def old_spider(current_assets):
    base = ROOT / "docs/blueprint-cod1/ingame"
    runs = {}
    for run in ("network53", "solo50", "solo53"):
        folder = base / f"local-20261011-spider-poses-{run}"
        path = folder / "native-runtime-manifest.json"
        manifest = get_json(path)
        pinned = {r["path"]: r["sha256"] for tree in manifest["trees"] for r in tree["entries"]}
        files = {}
        for key, new in current_assets.items():
            old = pinned[key]
            same = old == new
            frozen = next((Path(tree["runtime"]) / key for tree in manifest["trees"]
                           if any(r["path"] == key for r in tree["entries"])), None)
            checked = False
            if frozen and frozen.is_relative_to(ROOT) and frozen.is_file():
                assert BASE["file_sha"](frozen) == old
                checked = True
            files[key] = {"historical": old, "current": new, "identical": same, "retained_runtime_verified": checked}
        observed = {}
        for stage, suffix in ((7, "drop-tell"), (8, "drop-landed")):
            rows = {}
            for viewer in ("host", "peer") if run == "network53" else ("host",):
                statefile = folder / viewer / f"{stage:02d}-state.json"
                state = get_json(statefile)
                assert state["skill"] == 372 and state["stage"] == stage and state["clip"].endswith(".drop")
                shot = folder / viewer / f"{stage:02d}-spider-woman-{suffix}.png"
                marker = folder / "coord" / f"captured-{stage}-{viewer}.txt"
                assert marker.read_text().strip() == state["entityUUID"]
                rows[viewer] = {"state": state, "state_file": pin(statefile), "screenshot": pin(shot), "marker": pin(marker),
                                "skill_age_client_clock": state["clientTime"] - state["start"]}
            if "peer" in rows:
                assert all(rows["host"]["state"][k] == rows["peer"]["state"][k] for k in
                           ("stage", "run", "entityUUID", "start", "clientTime", "skill", "phase", "clip"))
            observed[str(stage)] = rows
        actors = [row["host"]["state"]["entityUUID"] for row in observed.values()]
        assert len(set(actors)) == 2
        fail = folder / "host/FAIL.txt"
        runs[run] = {"manifest": pin(path), "assets": files, "stages": observed, "same_actor": False,
                     "terminal_failure": fail.read_text().splitlines()[-1] if fail.is_file() else None}
    combat = {}
    for tag in ("network53", "solo53"):
        folder = base / f"local-20261011-spider-combat-{tag}"
        combat[tag] = {"checked_state_inputs": [pin(p) for p in sorted(folder.rglob("*.json"))
                                               if p.name in {"combat.json", "combat-live.json", "failed-samples.json",
                                                             "checkpoint.json", "restart.json"}],
                       "do_not_run_indicators": [pin(p) for p in sorted(folder.rglob("DO_NOT_RUN.txt"))]}
    assert not any(row["checked_state_inputs"] for row in combat.values())
    return {"pose_runs": runs, "autonomous_combat_archive": combat,
            "native_landing_and_contact_for_current_body": False}


def spider_envelope():
    directory = MAIN_RES / "assets/dynasty"
    geo = directory / f"geo/blueprint/elite/{ID}.geo.json"
    anim = directory / f"animations/blueprint/elite/{ID}.animation.json"
    clip = f"animation.{ID}.drop"
    assert json.loads(anim.read_bytes())["animations"][clip]["animation_length"] * 20 == 77
    result = []
    for quarter in range(77*4+1):
        tick = quarter/4
        model = BASE["r"].geometry(ID, clip, tick, geo_path=geo, animation_path=anim)
        lowest, bottom_bone = min((float(vertices[:, 1].min()) / 16, name) for vertices, _, name in model)
        highest = float(max(v[:, 1].max() for v, _, _ in model)) / 16
        result.append({"clip_tick_input": f"{tick:.2f}",
                       "pose_branch_if_sync_current": "ceiling" if tick < 12 else "ground_or_falling",
                       "upright_local_lowest_y": round(lowest, 7), "upright_local_highest_y": round(highest, 7),
                       "upright_bottom_bone": bottom_bone,
                       "upright_needed_feet_clearance_to_floor": round(max(0, -lowest), 7),
                       "inverted_local_lowest_y": round(2 - highest, 7),
                       "inverted_local_highest_y": round(2 - lowest, 7)})
    out = HERE / "t36-spider-drop-envelope.csv"
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=result[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)
    worst = max(result[48:], key=lambda r: r["upright_needed_feet_clearance_to_floor"])
    return {"rows": len(result), "at_release": result[48], "at_legacy_landed_tag": result[88],
            "greatest_clearance_requirement_after_detach": worst, "csv": pin(out)}


def jdis(jar, name, anchors):
    text = subprocess.check_output([JAVAP, "-c", "-p", "-classpath", jar, name], text=True)
    selected = {}
    for method, terms in anchors.items():
        matching = [b for b in text.split("\n\n") if method in b.splitlines()[0]] if text else []
        block, = matching
        terms_found = [next(row.strip() for row in block.splitlines() if term in row) for term in terms]
        selected[method] = terms_found
    with ZipFile(jar) as z:
        return {"class_sha256": sha(z.read(name.replace(".", "/") + ".class")), "selected_instructions": selected}


def forge_sources():
    receipt = get_json(AUDIT / "resume-20261129/t35-paired-turn-summary.json")
    path = ROOT / receipt["inputs"]["forge"]["path"]
    assert BASE["file_sha"](path) == receipt["inputs"]["forge"]["sha256"]
    requested = {
        "net.minecraft.client.multiplayer.MultiPlayerGameMode": {
            "handleInventoryButtonClick(": ["ServerboundContainerButtonClickPacket", "ClientPacketListener.send"]},
        "net.minecraft.server.network.ServerGamePacketListenerImpl": {
            "handleContainerButtonClick(": ["getContainerId", "getButtonId", "clickMenuButton", "broadcastChanges"]},
        "net.minecraft.world.entity.LivingEntity": {"public void aiStep(": ["serverAiStep:()", "travel:"]},
        "net.minecraft.world.entity.Mob": {"protected final void serverAiStep(": ["customServerAiStep:()"]},
    }
    return {"forge": pin(path), "classes": {n: jdis(path, n, terms) for n, terms in requested.items()}}


def army_sources():
    report = ROOT / "docs/cod6/verification-20261022-army.json"
    log = ROOT / "build/pr-repair-tests/cod6-scoped-final-20261022/logs/latest.log"
    content = log.read_text()
    ranges = get_json(report)["validation"]["scoped"]
    assert ranges["formation_samples"] == 171 and ranges["carriers"] == 9
    assert "All 198 required tests passed" in content
    raw = re.findall(r"COD6 native formation stage=\d+ slot=\d+ error=[\d.]+", content)
    assert not raw
    error = ranges["formation_max_settled_error"]
    return {"old_report": pin(report), "retained_required_suite_log": pin(log),
            "raw_per_slot_lines_in_retained_latest_log": len(raw),
            "historical_samples": ranges["formation_samples"], "historical_reported_max_error": error,
            "historical_square_nominal_adjacent_center_spacing": 2.5,
            "historical_settled_adjacent_center_lower_bound_only": 2.5 - (2 * error),
            "verified_command_to_client_native_frames": 0}


def main():
    release = ROOT / "dist/dynasty-1.4.0-modrinth.mrpack"
    members = ["army/ArmyRosterScreen", "army/ArmyMenu", "army/ArmyRoster", "entity/ImperialSoldier$FormationGoal",
               "client/character/DynastyCharacterRenderer", "client/character/DynastyCharacterModel",
               "blueprint/elite/SpiderWoman", "blueprint/elite/client/SpiderWomanRenderer",
               "blueprint/elite/client/SpiderWomanRenderer$1"]
    with ZipFile(release) as wrapper:
        packed = wrapper.read(MEMBER)
    with ZipFile(io.BytesIO(packed)) as archive, ZipFile(BASE["REBUILD"]) as rebuilt:
        assets = body_bindings(archive)
        assert assets == body_bindings(rebuilt)
        classes = {}
        for member in members:
            name = PKG + member + ".class"
            a, b = archive.read(name), rebuilt.read(name)
            classes[name] = {"release": sha(a), "offline_rebuild": sha(b), "identical": a == b}

    source_path = ROOT / "src/main/java/com/dynasty"
    o = {"status": "RETAINED_FRAME_AND_SOURCE_ORDER_ONLY", "original_package": pin(release),
         "embedded_release_sha256": sha(packed), "release_vs_rebuild_classes": classes,
         "source_files": [pin(source_path / name) for name in ("army/ArmyRosterScreen.java", "army/ArmyMenu.java",
                          "army/ArmyRoster.java", "entity/ImperialSoldier.java", "blueprint/elite/SpiderWoman.java",
                          "blueprint/elite/SpiderWomanGameTests.java", "blueprint/elite/client/SpiderWomanRenderer.java")],
         "historic_clip_capture_source": pin(ROOT / "tools/blueprint/qa-src/com/dynasty/client/SpiderWomanClientQa.java"),
         "forge_order": forge_sources(), "t35": army_sources(),
         "current_spider_resources": assets, "t36_old_spider": old_spider(assets),
         "t36_drop_envelope": spider_envelope(), "physical_contacts_executed": 0, "new_native_sessions": 0}
    (HERE / "t35-t36-order-readback.json").write_text(json.dumps(o, indent=2) + "\n")
    print(o["t35"]["historical_settled_adjacent_center_lower_bound_only"],
          o["t36_drop_envelope"]["greatest_clearance_requirement_after_detach"])


if __name__ == "__main__":
    main()
