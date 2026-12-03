"""Inspect existing migration delivery inputs and model the current instance-copy filter."""

import ast
from io import BytesIO
import json
import sys
import tomllib
from zipfile import ZipFile

from audit_release_migration_build_inputs import (
    AUDIT, HANDLERS, PARSER, ROOT, body_hash, checked, expect, git, jar_contents, pin, read_decoder,
)
from replay_progression_event_chain import RELEASE_BUILD, RELEASE_BUILD_SHA, SCOPE_HEAD

sys.path.insert(0, str(ROOT / "tools/art"))
from export_policy import release_mod, select_core_jar
from quest_snbt import inline_fields, list_compounds, object_id


VERSION = "1.4.0"
FIX = "46e49da43"
STAGE_BASE = "239650966"
PRIOR_EXPORT = "resume-20261203/coordinator-manual-and-public-pack-selection.json"
CORE_NAME = f"dynasty-{VERSION}.jar"
CORE_IDS = {"dynasty", "dynastyaudit"}
RANK_CHAPTER = "config/ftbquests/quests/chapters/dynasty_c5.snbt"
RANK_TASKS = {"dynasty:rank_official": ("100000000000012d", "200000000000012d"),
              "dynasty:rank_scholar": ("100000000000012c", "200000000000012c")}


def source(relative):
    # This report describes the original packaging counterexample, even after the
    # live Gradle and export policy have been repaired.
    committed = git("show", f"{SCOPE_HEAD}:{relative}")
    return committed.decode(), {"path": relative, "sha256": body_hash(committed)}


def required_ftb():
    relative = "tools/art/export_ftb_complete.py"
    committed = git("show", f"{SCOPE_HEAD}:{relative}")

    def requirement_list(text):
        [entry] = [statement.value for statement in ast.parse(text).body if isinstance(statement, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "REQUIRED" for t in statement.targets)]
        return ast.literal_eval(entry)

    names = requirement_list(committed)
    expect(len(names) == 7 and len(set(names)) == 7, "Unexpected locked FTB requirement list")
    expect(requirement_list((ROOT / relative).read_bytes()) == names, "Current required FTB dependency set differs")
    return names, {"path": relative, "sha256": body_hash(committed), "revision": SCOPE_HEAD,
                   "working_tree_required_set_matches_committed": True}


def entry_points(default_path, stage_path, alternate):
    old = git("show", "c8c43edf112c97368320b4a10fc14fb72463ff38:build.gradle").decode()
    gradle, gradle_ref = source("build.gradle")
    manual, manual_ref = source("tools/art/make_manual_and_guide.py")
    upload, upload_ref = source("tools/art/make_uploadable_packs.py")
    _, policy_ref = source("tools/art/export_policy.py")
    stage_name = "tools/art/make_modpack.py"
    committed_stage = git("show", f"{STAGE_BASE}:{stage_name}")
    stage = (ROOT / stage_name).read_text()
    expect("['tools/art/make_manual_and_guide.py'," in old, "Lost historical assembly entry")
    current = gradle.partition("tasks.register('dynastyModpack')")[2]
    expect("runPython('tools/art/make_manual_and_guide.py', ['--core-jar', core.absolutePath])" in current,
           "Manual entry no longer receives selected Gradle core")
    expect("flatMap { it.archiveFile }" in gradle and "finalizedBy 'reobfJar'" in gradle
           and "runPython('tools/art/make_modpack.py', ['--core-jar', coreArchive.get().asFile.absolutePath])" in gradle,
           "Gradle must select and stage the reobfuscated archive")
    [manual_call] = [ast.unparse(node.value) for node in ast.parse(manual).body
                     if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                     and isinstance(node.value.func, ast.Name) and node.value.func.id == "export"]
    expect(manual_call == "export(ROOT, core_jar=args.core_jar)", "Manual tool dropped --core-jar")
    expect(all(line in stage and line in committed_stage.decode() for line in (
        "own_source = select_core_jar(ROOT, mod_version, args.core_jar)", "os.replace(temporary, destination)")),
           "Working-tree staging core selection or replacement changed")
    expect("args.modrinth_filename or f'dynasty-{VERSION}-modrinth.mrpack'" in upload
           and "if mr_filename.casefold() in {f'dynasty-{VERSION}.mrpack', f'dynasty-{VERSION}-complete.mrpack'}:" in upload,
           "Public output can overwrite a local file again")
    expect('z.write(OURS, "overrides/mods/" + OWN_JAR)' in upload and "core_jar=OURS" in upload,
           "Public archive no longer consumes staging")
    chosen = select_core_jar(ROOT, VERSION, alternate).resolve()
    implicit = select_core_jar(ROOT, VERSION).resolve()
    expect(chosen == alternate and implicit == default_path and stage_path != implicit,
           "Export core selector ignored explicit input")
    return {"sources": [gradle_ref, manual_ref, upload_ref, policy_ref,
                        {"path": stage_name, "sha256": body_hash(committed_stage), "revision": STAGE_BASE,
                         "working_tree_core_selection_matches": True}],
            "coordinator_fix": FIX, "manual_entry_forwards_cli": manual_call,
            "pure_core_selector": {"explicit_gradle_core": pin(chosen), "implicit_default": pin(implicit),
                                   "existing_staging": pin(stage_path)},
            "reserved_modrinth_names": [f"dynasty-{VERSION}.mrpack", f"dynasty-{VERSION}-complete.mrpack"],
            "public_default": f"dynasty-{VERSION}-modrinth.mrpack"}


def distribution(research, required, decoder):
    records = []
    for source in research["carriers"]:
        path = checked(ROOT / source["path"], source["sha256"])
        with ZipFile(path) as archive:
            names = archive.namelist()
            expect(len(names) == len(set(names)) and names.count(source["nested"]) == 1, "Ambiguous installed archive")
            payload = archive.read(source["nested"])
            expect(body_hash(payload) == source["core_sha256"], "Core digest changed since previous archive readback")
            with ZipFile(BytesIO(payload)) as core:
                information = jar_contents(core, decoder)
                [mod_id] = mod_ids(core)
            expect(mod_id == "dynasty" and not any(information["subscribers"].values()),
                   "Current wrapper already contains implementation; update the release evidence")
            manifest_name = "modrinth.index.json" if path.suffix == ".mrpack" else "manifest.json"
            manifest = json.loads(archive.read(manifest_name))
            chapter = archive.read("overrides/" + RANK_CHAPTER)
            embedded = [name for name in required if "overrides/mods/" + name in names]
            records.append({"archive": pin(path), "core_member": source["nested"], "core_sha256": body_hash(payload),
                            "core_toml_mod_id": mod_id, "migration_subscribers": information["subscribers"],
                            "locked_ftb_jars_in_overrides": embedded, "manifest_entries": len(manifest["files"]),
                            "quest_config_members": sum(n.startswith("overrides/config/ftbquests/") for n in names),
                            "rank_quest_chapter_sha256": body_hash(chapter),
                            "rank_advancement_consumers": rank_tasks(chapter)})
    expected = {f"dynasty-{VERSION}-modrinth.mrpack", f"dynasty-{VERSION}.mrpack"}
    expect({(ROOT / row["archive"]["path"]).name for row in records if row["locked_ftb_jars_in_overrides"] == list(required)}
           == expected, "Existing Modrinth/local embedded FTB payload changed")
    complete = []
    for kind in ("complete.zip", "complete.mrpack", "manual.zip"):
        path = ROOT / "dist" / f"dynasty-{VERSION}-{kind}"
        if not path.is_file():
            complete.append({"path": str(path.relative_to(ROOT)), "present": False})
            continue
        with ZipFile(path) as out:
            members = [name for name in ("overrides/mods/" + CORE_NAME, "mods/" + CORE_NAME) if name in out.namelist()]
            expect(len(members) == 1 and out.namelist().count(members[0]) == 1, "Ambiguous local pack core")
            digest = out.read(members[0])
            with ZipFile(BytesIO(digest)) as inner:
                metadata = jar_contents(inner, decoder)
        complete.append({**pin(path), "present": True, "core_member": members[0],
                         "core_sha256": body_hash(digest), "migration_subscribers": metadata["subscribers"]})
    return records, complete


def mod_ids(archive):
    name = "META-INF/mods.toml"
    if name not in archive.namelist():
        return []
    expect(archive.namelist().count(name) == 1, "Ambiguous mods.toml")
    return sorted({m["modId"] for m in tomllib.loads(archive.read(name).decode())["mods"]})


def rank_tasks(chapter):
    found = {}
    for quest in list_compounds(chapter.decode(), "quests"):
        quest_id = object_id(quest)
        if quest_id not in {value[0] for value in RANK_TASKS.values()}:
            continue
        normalized = "\n".join(line[2:] if line.startswith("\t\t") else line for line in quest.splitlines())
        [task] = list_compounds(normalized, "tasks")
        fields = inline_fields(task)
        advancement = json.loads(fields["advancement"])
        expect((quest_id, object_id(task)) == RANK_TASKS[advancement]
               and json.loads(fields["type"]) == "advancement", "Rank quest no longer reads the original advancement")
        expect(advancement not in found, "Repeated rank task ID")
        found[advancement] = {"quest_id": quest_id, "task_id": object_id(task),
                              "reward_ids": [object_id(value) for value in list_compounds(normalized, "rewards")]}
    expect(found.keys() == RANK_TASKS.keys(), "One packaged rank advancement consumer is missing")
    return found


def historical_advancements():
    uid = "380df991-f603-344c-a090-369bad2a924a"
    advancement = f"advancements/{uid}.json"
    original = ROOT / "build/cod4-legacy-native-20261102/read02-current-candidate/host/saves/legacy-copy" / advancement
    historical = AUDIT / "old-world-acceptance" / f"run-04/{uid}.json"
    source = AUDIT / "old-world-acceptance/post-fix-fresh-copy-input.json"
    expected = json.loads(source.read_text())["source_files_sha256"][advancement]
    expect(expected == "6eb2a75fcfaba81ae3195bd7c94ac4fa0d1ffa276c215ae43c54cee446302732",
           "Original advancement manifest drifted")
    rows = {}
    for key, info in (("historical_input", checked(original, expected)), ("old_native_reopen", historical)):
        record = json.loads(info.read_text())
        rows[key] = {"file": pin(info), "data_version": record["DataVersion"],
                     "rank_done": {rank: record.get(rank, {}).get("done") for rank in RANK_TASKS}}
    expect(all(v is None for v in rows["historical_input"]["rank_done"].values())
           and all(v is True for v in rows["old_native_reopen"]["rank_done"].values()),
           "Archival advancement records changed")
    return rows


def assembly(core):
    gradle, _ = source("build.gradle")
    body = gradle.partition("tasks.register('dynastyModpack')")[2]
    expect("if (f.name != core.name && f.name.endsWith('.jar') && !f.name.contains('sources') && !f.name.contains('javadoc')) {" in body
           and "[core.parentFile, file('modpack/mods')].each { dir ->" in body
           and "copied += copyOwnJar(instanceDir).size()" in body,
           "Local instance copy filter changed")
    selected = {}
    for directory in (core.parent, ROOT / "modpack/mods"):
        for path in directory.iterdir():
            if path.name != core.name and path.name.endswith(".jar") and not any(t in path.name for t in ("sources", "javadoc")):
                selected[path.name] = path
    selected[core.name] = core
    providers = {kind: [] for kind in sorted(CORE_IDS)}
    for path in sorted(selected.values()):
        with ZipFile(path) as jar:
            matching = CORE_IDS & set(mod_ids(jar))
        for kind in sorted(matching):
            providers[kind].append(pin(path) | {"public_release_mod_filter": release_mod(path.name)})
    return {"input_core": pin(core), "providers": providers,
            "duplicate_mod_ids": [kind for kind, files in providers.items() if len(files) > 1]}


def main():
    reference = checked(AUDIT / RELEASE_BUILD, RELEASE_BUILD_SHA)
    research = json.loads(reference.read_text())
    decoder = read_decoder(PARSER)
    built = research["builds"]
    default, stage, isolated = [checked(ROOT / row["path"], row["sha256"]) for row in (
        built["default_build"], built["project_staging"], built["verified_isolated_build"]["jar"])]
    required, required_ref = required_ftb()
    current_artifacts, missing = distribution(research, required, decoder)
    paths = entry_points(default, stage, isolated)
    model = {"default_parent": assembly(default), "retained_isolated_parent": assembly(isolated)}
    expect(model["default_parent"]["duplicate_mod_ids"] == ["dynastyaudit"] and
           {row["path"].rsplit("/", 1)[-1] for row in model["default_parent"]["providers"]["dynastyaudit"]} ==
           {"dynasty-audit-ui-1.4.0.jar", "dynasty-playtest-helper-1.4.0.jar"} and
           model["retained_isolated_parent"]["duplicate_mod_ids"] == [], "Current QA helper overlap changed")
    expect(all(not p["public_release_mod_filter"] for p in model["default_parent"]["providers"]["dynastyaudit"]),
           "Helper should be excluded by the public filter")
    print(json.dumps({"retained_archive_baseline": pin(reference), "source_commit": SCOPE_HEAD,
                      "prior_export_writers_test_receipt": pin(AUDIT / PRIOR_EXPORT),
                      "existing_release_wrappers": current_artifacts,
                      "current_complete_format_paths": missing, "required_ftb_source": required_ref,
                      "historical_rank_advancement_files": historical_advancements(),
                      "working_tree_rank_advancement_consumers": rank_tasks((ROOT / "modpack" / RANK_CHAPTER).read_bytes()),
                      "export_routes": paths, "predicted_local_instance_copy": model,
                      "scope": "Reads the actual archives and mod declarations. Exercises only the pure core selector. "
                               "The local assembly inventory predicts what current inputs would copy into an empty target. "
                               "Existing external instance contents, Gradle task execution and Forge duplicate rejection are outside the audit.",
                      "exports_executed": 0, "shared_archive_writes": 0, "game_starts": 0},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
