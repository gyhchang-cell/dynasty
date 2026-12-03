"""Read the c8c43edf1 export entry points without starting any of them."""

import ast
from hashlib import sha256
import json
from pathlib import Path
from subprocess import check_output


ROOT = Path(__file__).resolve().parents[3]
COMMIT = "c8c43edf112c97368320b4a10fc14fb72463ff38"
PRIOR = "docs/cod4/audit-20261022/resume-20261203/coordinator-release-core-selection.json"


def expect(condition, message):
    if not condition:
        raise ValueError(message)


def blob(path):
    return check_output(["git", "--no-pager", "show", f"{COMMIT}:{path}"], cwd=ROOT)


def file_info(path, anchors):
    raw = blob(path)
    lines = raw.decode().splitlines()
    entries = {}
    for key, anchor in anchors.items():
        lines_found = [number for number, line in enumerate(lines, start=1) if line.strip() == anchor]
        expect(len(lines_found) == 1, f"Missing or ambiguous committed anchor: {path} / {key}")
        [number] = lines_found
        entries[key] = {"line": number, "text": anchor}
    return {"sha256": sha256(raw).hexdigest(), "anchors": entries}


def top_level_call(tree, name):
    calls = [n for stmt in tree.body for n in ast.walk(stmt)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name]
    expect(len(calls) == 1, f"Ambiguous exporter call: {name}")
    return calls[0]


def main():
    paths = {
        "build.gradle": {
            "provider": "def coreArchive = tasks.named('jar', Jar).flatMap { it.archiveFile }",
            "jar_finalizer": "finalizedBy 'reobfJar'",
            "stage_argument": "runPython('tools/art/make_modpack.py', ['--core-jar', coreArchive.get().asFile.absolutePath])",
            "pack_bundle_argument": "'--modrinth-filename', \"dynasty-${project.version}-modrinth.mrpack\", '--bundle-ftb'",
            "desktop_verification": 'throw new GradleException("导出自检未通过，未更新桌面成品：${verificationFailures.join(\'、\')}。请查看上方详细信息。")',
            "desktop_copy": 'exportNames.each { name -> new File(out, name).bytes = file("dist/${name}").bytes }',
            "jar_copy": "Files.copy(source.toPath(), temporary, StandardCopyOption.REPLACE_EXISTING)",
            "jar_replace": "Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)",
            "jar_fallback": "Files.move(temporary, target, StandardCopyOption.REPLACE_EXISTING)",
            "assembly_order": "[core.parentFile, file('modpack/mods')].each { dir ->",
            "assembly_skip_current_name": "if (f.name != core.name && f.name.endsWith('.jar') && !f.name.contains('sources') && !f.name.contains('javadoc')) {",
            "assembly_copy_core_last": "copied += copyOwnJar(instanceDir).size()",
            "assembly_manual": "['tools/art/make_manual_and_guide.py',",
            "assembly_default_public": "'tools/art/make_uploadable_packs.py'].each { script -> runPython(script) }",
        },
        "tools/art/export_policy.py": {
            "explicit_or_default": "path = Path(core_jar) if core_jar is not None else Path(root) / 'build/libs' / name",
            "name_check": "if path.name != name:",
            "regular_file_check": "if not path.is_file():",
        },
        "tools/art/make_modpack.py": {
            "stage_select": "own_source = select_core_jar(ROOT, mod_version, args.core_jar)",
            "copy_to_sibling_temp": "shutil.copy2(own_source, temporary)",
            "stage_replace": "os.replace(temporary, destination)",
        },
        "tools/art/make_manual_and_guide.py": {"manual_default": "zip_path = str(export(ROOT))"},
        "tools/art/export_ftb_complete.py": {
            "own_source": "own = select_core_jar(root, version, core_jar)",
            "exclude_other_core_names": "if release_mod(path.name) and not path.name.startswith('dynasty-'):",
            "single_full_output": "output = dist / ('dynasty-' + version + '.mrpack')",
            "manual_output": "output = dist / ('dynasty-' + version + '-manual.zip')",
            "installable_zip": "installable = dist / ('dynasty-' + version + '-complete.zip')",
            "installable_mrpack": "mrpack = dist / ('dynasty-' + version + '-complete.mrpack')",
            "standalone_own_override": "export(args.root, mrpack_only=args.mrpack_only, core_jar=args.core_jar)",
        },
        "tools/art/make_uploadable_packs.py": {
            "staging_jar": "OURS = os.path.join(MODS, OWN_JAR)",
            "full_staging": "full_snapshot = export(ROOT, mrpack_only=True, core_jar=OURS)",
            "curseforge": "cf_zip = str(export_curseforge(ROOT, CF_README, cf_zip))",
            "public_default": 'mr_zip = os.path.join(DIST, args.modrinth_filename or "dynasty-%s.mrpack" % VERSION)',
            "modrinth_new_read": 'z.write(OURS, "overrides/mods/" + OWN_JAR)',
            "modrinth_replace": "os.replace(temporary, mr_zip)",
        },
        "tools/art/curseforge_export.py": {
            "staging_inventory": "source = {p.name: p for p in (root / 'modpack/mods').glob('*.jar') if release_mod(p.name)}",
            "core_from_staging": "own = source[lock['own_filename']].read_bytes()",
            "validation_java": "result = subprocess.run(['java', '--class-path', classpath,",
            "zip_replace": "os.replace(temporary, destination)",
            "report_after_replace": "destination.with_suffix('.validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\\n')",
        },
    }
    files = {name: file_info(name, anchors) for name, anchors in paths.items()}
    prior_raw = blob(PRIOR)
    prior = json.loads(prior_raw)
    expect(all(files[r["path"]]["sha256"] == r["sha256"] for r in prior["fix_files"] if r["path"] in files),
           "Coordinator's fix-file pin differs from committed audit input")
    version, = [line.split("=", 1)[1].strip() for line in blob("gradle.properties").decode().splitlines()
                if line.startswith("mod_version=")]
    public = ast.parse(blob("tools/art/make_uploadable_packs.py"))
    manual = ast.parse(blob("tools/art/make_manual_and_guide.py"))
    bundled = top_level_call(public, "export")
    plain = top_level_call(manual, "export")
    expect(ast.unparse(bundled) == "export(ROOT, mrpack_only=True, core_jar=OURS)"
           and ast.unparse(plain) == "export(ROOT)", "Full and default paths no longer differ")
    output = f"dist/dynasty-{version}.mrpack"
    report = {
        "commit": COMMIT,
        "coordinator_receipt": {"path": PRIOR, "sha256": sha256(prior_raw).hexdigest()},
        "files": files,
        "version": version,
        "static_counterexamples": {
            "redirected_gradle_output": {
                "scenario": "The active Gradle archive and the default same-name jar have distinct bytes",
                "stage": "active Gradle archive",
                "instance_assembly": "active Gradle archive",
                "exportModpack_three_outputs": "staged active archive under serial execution",
                "dynastyModpack_manual_and_two_complete_outputs": "default build/libs archive",
                "dynastyModpack_manual_without_default_archive": "fails after stage and instance assembly",
                "archived_existing_input_choices": prior["real_archives_read_only"],
            },
            "same_output_path": {
                "exportModpack_full_local": output,
                "dynastyModpack_public_without_bundle_flag": output,
                "effect": "A successful later default public export overwrites the full local mrpack in dist",
            },
        },
        "checks_executed": ["Git blob anchors", "coordinator fix-file SHA-256 pins", "Python AST call shapes"],
        "export_executed": False,
        "new_archive_rebuilt": False,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
