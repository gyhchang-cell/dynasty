"""Trace the migration subscribers through retained compilation and package inputs."""

from datetime import datetime
from functools import partial
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/cod4/program-release-regression"))
from deadline_loot_inputs import RELEASE_SHA, SHARED, SHARED_SHA, body_hash, checked, expect
from release_program import CompiledClass, read_decoder
from run_fixture import AUDIT, PARSER, pin
from verify_sweep_guard_merge import SUBSCRIBE, SUBSCRIBER, annotations, parse


BUILD = "resume-20261122/current-main-offline-gradle-build-and-t45-drift-20261122.json"
DISTRIBUTIONS = "resume-20261126/program-distribution-mercury-immune-heavy-readback.json"
PREVIOUS = {
    BUILD: "05561e67e258102ac3d74a4d517daac75e828a9fe85026f407748596f4d40368",
    DISTRIBUTIONS: "d2d4a8d38a50807b5abe5e8f3119ccb2ce0f435490fc7d327c715f739b98dd2a",
    "resume-20261126/coordinator-legacy-release-overlay-readback.json":
        "43b3119766d1b24457e8c9108a1499eba24c9f947ae6d382f786a0529c1a674c",
    "resume-20261126/coordinator-release-forge-migration-discovery.json":
        "b09c8099ac735083af913169fbce54b27f855b824c0ab5dd47d0af37a688d1da",
}
ADDED = "6b15700a0cedbead43d2c79019e80ac86edd98be"
OCT21 = "1622fb35781ca9285f1f02be2f094684fb347a65"
# This is the tree inspected when the historical release receipt was written.
SELECTION_BASE = "1bd8efbaef2cec8d4792a07da4af617c2ca5a7f7"
HANDLERS = {"com/dynasty/LegacyItemMappings": "missingItems", "com/dynasty/LegacyPlayerProgression": "clonePlayer"}
CORE = "build/libs/dynasty-1.4.0.jar"
COMPILED = "build/dynasty-gradle-offline-check-20261122/output/classes/java/main"


def anchors(relative, fragments, *, exact=False, revision=None):
    raw = git("show", f"{revision}:{relative}") if revision else (ROOT / relative).read_bytes()
    lines = raw.decode().splitlines()
    result = []
    for fragment in fragments:
        selected = [dict(line=n, text=line.strip()) for n, line in enumerate(lines, 1)
                    if (fragment == line.strip() if exact else fragment in line)]
        expect(len(selected) == 1, f"Ambiguous packaging anchor: {relative} / {fragment}")
        result.extend(selected)
    return {"path": relative, "sha256": body_hash(raw), "lines": result}


def git(*args):
    return subprocess.check_output(["git", "--no-pager", *args], cwd=ROOT)


def tracked_sources():
    paths = ["src/main/java/" + owner + ".java" for owner in HANDLERS]
    parent = git("rev-parse", ADDED + "^").decode().strip()
    old_tree = git("ls-tree", "-r", "--name-only", OCT21, "--", *paths).decode().splitlines()
    parent_tree = git("ls-tree", "-r", "--name-only", parent, "--", *paths).decode().splitlines()
    tree = git("diff-tree", "--no-commit-id", "--name-status", "-r", ADDED, "--", *paths).decode().splitlines()
    expect(not old_tree and not parent_tree and tree == ["A\t" + path for path in paths], "Tracked source history changed")
    return {"october21_commit": OCT21, "tracked_in_october21": old_tree, "absent_from_november_parent": parent,
            "introduced_in_commit": ADDED, "commit_date": git("show", "-s", "--format=%cI", ADDED).decode().strip(),
            "sources": [{"path": path, "sha256": body_hash(git("show", f"{SELECTION_BASE}:{path}")),
                         "added_blob_sha256": body_hash(git("show", f"{ADDED}:{path}"))}
                        for path in paths]}


def jar_contents(archive, decoder):
    manifest = archive.read("META-INF/MANIFEST.MF").decode()
    time, = re.findall(r"^Implementation-Timestamp: (.+)$", manifest, re.M)
    results = {}
    for owner, handler in HANDLERS.items():
        entry = owner + ".class"
        count = archive.namelist().count(entry)
        if not count:
            results[owner] = None
            continue
        expect(count == 1, f"Duplicate migration subscriber: {entry}")
        raw = archive.read(entry)
        cls = parse(raw)
        symbol = CompiledClass.read(decoder, raw).scope["sym"]
        [signature] = [key for key in cls["methods"] if key[0] == handler]
        results[owner] = {"sha256": body_hash(raw), "subscriber": annotations(cls, symbol).get(SUBSCRIBER),
                          "handler": list(signature),
                          "subscribe_annotation": SUBSCRIBE in annotations(cls["methods"][signature], symbol)}
    return {"implementation_timestamp": datetime.strptime(time.strip(), "%Y-%m-%dT%H:%M:%S%z").isoformat(),
            "subscribers": results}


def archived_build(prior, decoder):
    compiled = prior["reobfuscated_artifact"]
    path = checked(ROOT / compiled["path"], compiled["sha256"])
    records = {row["path"].rsplit("/", 1)[-1]: row for row in prior["opts_and_logs"]}
    logs = {}
    for name, wanted in {
        "project-output.init.gradle": ("project.layout.buildDirectory.set(", 'dir("build/dynasty-gradle-offline-check-20261122/output")'),
        "retry.log": ("> Task :compileJava", "> Task :jar", "> Task :reobfJar", "BUILD SUCCESSFUL in 25s"),
        "retry-command.json": ('"build"', '"--no-build-cache"'),
    }.items():
        row = records[name]
        checked(ROOT / row["path"], row["sha256"])
        logs[name] = anchors(row["path"], wanted, exact=(name == "retry.log"))
    with ZipFile(path) as pack:
        info = jar_contents(pack, decoder)
    expect(all(row and row["subscriber"] and row["subscribe_annotation"] for row in info["subscribers"].values()),
           "Retained reobfuscated build has lost its subscriber annotations")
    raw_classes = {owner: pin(ROOT / COMPILED / (owner + ".class")) for owner in HANDLERS}
    return {"head": prior["head"], "jar": pin(path) | info, "compile_classes": raw_classes, "build_receipts": logs}


def distribution(prior, default, decoder):
    output = []
    for entry in prior["current_local_release_files"]:
        path = checked(ROOT / entry["path"], entry["sha256"])
        name = entry["nested_jar"]["path"]
        with ZipFile(path) as pack:
            expect(pack.namelist().count(name) == 1, "Ambiguous packaged core")
            raw = pack.read(name)
        digest = body_hash(raw)
        with ZipFile(BytesIO(raw)) as core:
            info = jar_contents(core, decoder)
        expect(digest == entry["nested_jar"]["sha256"] == default["sha256"] and info == default["inspection"],
               "Archive does not embed the same old default-path core bytes")
        output.append(pin(path) | {"nested": name, "core_sha256": digest, "matches_default_build_jar": True})
    expect(len(output) == 3, "Incomplete release carriers")
    return output


def selection_controls(default, staging, isolated):
    # Reproduce only the source choice. No package writer is imported.
    rows = {"isolated_build_then_hardcoded_export": (default, staging),
            "fresh_default_output_then_export": (isolated, staging)}
    result = {}
    for name, (build, stage) in rows.items():
        instance = {}
        for selected in (build, stage):
            instance["dynasty-1.4.0.jar"] = selected
        result[name] = {"build_input": build, "isolated_output": isolated,
                        "copied_instance_before_packaging": instance["dynasty-1.4.0.jar"],
                        "modpack_staging_after_make_modpack": build,
                        "CurseForge_and_public_Modrinth_core": build, "complete_FTB_core_from_build_libs": build}
    expect(result["isolated_build_then_hardcoded_export"]["CurseForge_and_public_Modrinth_core"] == default
           and result["fresh_default_output_then_export"]["copied_instance_before_packaging"] == staging,
           "Selection control changed")
    return result


def main():
    prior = {name: json.loads(checked(AUDIT / name, sha).read_text()) for name, sha in PREVIOUS.items()}
    decoder = read_decoder(PARSER)
    paths = {"default_build": checked(ROOT / CORE, RELEASE_SHA), "project_staging": checked(SHARED, SHARED_SHA)}
    selected = {}
    for label, path in paths.items():
        with ZipFile(path) as archive:
            selected[label] = pin(path) | {"inspection": jar_contents(archive, decoder)}
    expect(all(not any(x["inspection"]["subscribers"].values()) for x in selected.values()),
           "Default build or staging now includes the classes")
    rebuilt = archived_build(prior[BUILD], decoder)
    historical = partial(anchors, revision=SELECTION_BASE)
    rules = {
        "gradle": historical("build.gradle", (
            "sourceSets.main.resources", "it.name == " + '"dynasty-' + "$" + '{mod_version}.jar"',
            "tasks.register('exportModpack')", "runPython('tools/art/make_modpack.py')",
            "[file('build/libs'), file('modpack/mods')]",
            "finalizedBy 'reobfJar'",
        )),
        "stage": historical("tools/art/make_modpack.py", ('own_dir = os.path.join(ROOT, "build/libs")',
                         'shutil.copy2(own_source, os.path.join(MODS, own_jar))')),
        "modrinth": historical("tools/art/make_uploadable_packs.py", ('OURS = os.path.join(MODS, OWN_JAR)',
                              'z.write(OURS, "overrides/mods/" + OWN_JAR)')),
        "curseforge": historical("tools/art/curseforge_export.py", ("own = source[lock['own_filename']].read_bytes()",
                               "z.writestr('overrides/mods/' + lock['own_filename'], own)")),
        "complete_ftb": historical("tools/art/export_ftb_complete.py", ("own = root / 'build/libs'",
                                  "sources = {'mods/' + own.name: own}")),
    }
    carriers = distribution(prior[DISTRIBUTIONS], selected["default_build"], decoder)
    print(json.dumps({"scope": "COD4 release input selection for the two absent migration subscribers",
                      "support": [pin(AUDIT / name) for name in PREVIOUS], "source_history": tracked_sources(),
                      "builds": selected | {"verified_isolated_build": rebuilt}, "rules": rules, "carriers": carriers,
                      "selection_controls": selection_controls(selected["default_build"]["sha256"],
                                                                selected["project_staging"]["sha256"],
                                                                rebuilt["jar"]["sha256"]),
                      "native_game_status": "NOT_RUN", "production_writes": 0, "new_builds": 0,
                      "limits": ["Verifies actual archived bytes and static selection rules. No rebuild or export. "
                                 "The October untracked source inventory is unknown.",
                                 "The isolated build demonstrates normal compilation without an overlay. Its "
                                 "other code and resource differences are outside this acceptance.",
                                 "The same-name instance overwrite is a rule prediction; the archived run command "
                                 "for the current exported bytes has not been recovered."]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
