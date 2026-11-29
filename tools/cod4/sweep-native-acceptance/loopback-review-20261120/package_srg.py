"""Reobfuscate the bound private QA draft without starting Gradle or Minecraft."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
AUDIT = ROOT / 'docs/cod4/audit-20261022'
SWEEP = AUDIT / 'sweep-native-acceptance'
WORK = ROOT / 'build/cod4-sweep-loopback-srg-20261120'
OLD_BUILD = ROOT / 'build/cod4-sweep-native-20261029/driver-build01/reobfSweepStageDriverJar'
RENAMER = ROOT / ('tools/cod4/ecology-acceptance/.work/client-build/gradle-home/caches/'
                  'forge_gradle/maven_downloader/net/minecraftforge/renamer/2.0.4/renamer-2.0.4-all.jar')
JDK = Path('/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home')


def sha(data):
    return sha256(data).hexdigest()


def binding(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes())}


def verify(item):
    path = ROOT / item['path']
    assert sha(path.read_bytes()) == item['sha256'], path
    return path


def package(run):
    draft_file = SWEEP / 'loopback-driver-draft-20261120.json'
    draft = json.loads(draft_file.read_bytes())
    for entry in [*draft['draft'], *draft['generated_sources'], draft['existing_driver']]:
        verify(entry)
    compile_file = verify(draft['compile_receipt'])
    compiled = json.loads(compile_file.read_bytes())
    assert compiled['status'] == 'DRAFT_TYPE_COMPILE_PASS'
    assert draft['classes'] == compiled['classes_sha256']
    qa_file = SWEEP / 'coordinator-reobf03.json'
    qa = json.loads(qa_file.read_bytes())
    qa_jar = ROOT / qa['jar']
    assert sha(qa_jar.read_bytes()) == qa['jar_sha256'] == compiled['qa03_srg_sha256']
    integration = verify(next(entry for entry in draft['evidence'] if entry['path'].endswith('/integration.json')))
    info = json.loads(integration.read_bytes())
    candidate = ROOT / info['output']
    assert sha(candidate.read_bytes()) == info['output_sha256'] == draft['candidate_binding']
    with ZipFile(candidate) as archive:
        assert info['replaced_entries'] == draft['four_sweep_srg_sha256_verified']
        assert all(sha(archive.read(n)) == s for n, s in info['replaced_entries'].items())

    old_file = SWEEP / 'driver/coordinator-reobf01.json'
    old = json.loads(old_file.read_bytes())
    old_jar = ROOT / old['jar']
    assert sha(old_jar.read_bytes()) == old['jar_sha256']
    rebuilt = {}
    resources = {}
    with ZipFile(old_jar) as archive:
        for name in ('META-INF/MANIFEST.MF', 'META-INF/mods.toml', 'pack.mcmeta'):
            data = archive.read(name)
            assert sha(data) == old['archive_entries_sha256'][name]
            rebuilt[name] = data
            resources[name] = sha(data)
    for name, expected in draft['classes'].items():
        data = (compile_file.parent / 'classes' / name).read_bytes()
        assert name.startswith('com/dynasty/sweepdriver/') and sha(data) == expected
        rebuilt[name] = data
    assert len(rebuilt) == 8

    basis_file = AUDIT / 'legacy-native-acceptance/reobf-20261102T130148-997818Z.json'
    basis = json.loads(basis_file.read_bytes())
    mapping = OLD_BUILD / 'mappings.tsrg'
    assert sha(mapping.read_bytes()) == basis['mapping_sha256'], mapping
    assert sha(RENAMER.read_bytes()) == basis['tool_sha256'], RENAMER
    old_log = OLD_BUILD / 'log.txt'
    original_libraries = [Path(line.removeprefix('lib: ')) for line in old_log.read_text().splitlines()
                          if line.startswith('lib: ')]
    reviewed = {metadata['origin']: metadata['sha256'] for metadata in basis['libraries'].values()}
    assert len(original_libraries) == len(set(original_libraries)) == 109
    libraries = []
    for path in original_libraries:
        entry = binding(path)
        assert entry['sha256'] == reviewed[str(path)], path
        libraries.append(entry)

    mapped = run / 'sweep-loopback-driver-official.jar'
    output = run / 'dynasty-sweep-stage-driver-loopback-srg.jar'
    with ZipFile(mapped, 'x') as archive:
        for name, data in sorted(rebuilt.items()):
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            archive.writestr(entry, data)

    tmp = run / 'tmp'
    tmp.mkdir()
    java = JDK / 'bin/java'
    command = [str(java), '-Djava.awt.headless=true', f'-Djava.io.tmpdir={tmp}', '-XX:-UsePerfData',
               '-cp', str(RENAMER), 'net.minecraftforge.renamer.Main',
               '--input', str(mapped), '--output', str(output), '--names', str(mapping), '--disable-abstract-param']
    for dependency in original_libraries:
        command += ['--lib', str(dependency)]
    (run / 'command.json').write_text(json.dumps(command, indent=2) + '\n')
    env = {k: v for k, v in os.environ.items() if k not in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS')}
    result = subprocess.run(command, cwd=run, env=env, capture_output=True, timeout=60)
    raw_log = result.stdout + result.stderr
    (run / 'renamer.log').write_bytes(raw_log)
    if result.returncode:
        raise RuntimeError(f'Renamer exit {result.returncode}; see {run / "renamer.log"}')
    warnings = [line for line in raw_log.decode().splitlines() if 'mapping for ' in line or 'Cant Find Class:' in line]
    retained_entries = {}
    with ZipFile(output) as archive:
        files = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
        assert len(files) == len(set(files)) and set(files) == set(rebuilt) and archive.testzip() is None
        for name in files:
            data = archive.read(name)
            if name in resources:
                assert sha(data) == resources[name], name
            retained_entries[name] = sha(data)
    for protected in [*draft['draft'], draft['existing_driver'], *libraries]:
        verify(protected)
    for name, data in [(candidate, draft['candidate_binding']), (qa_jar, qa['jar_sha256']), (old_jar, old['jar_sha256'])]:
        assert sha(name.read_bytes()) == data
    return {
        'status': 'PRIVATE_DRIVER_SRG_PACKAGED_AWAITING_LINKAGE',
        'draft': binding(draft_file), 'compile_receipt': binding(compile_file), 'input': binding(mapped),
        'candidate': binding(candidate), 'qa03': binding(qa_jar), 'old_driver': binding(old_jar),
        'renamer': binding(RENAMER), 'mapping': binding(mapping), 'java': {'path': str(java), 'sha256': sha(java.read_bytes())},
        'old_library_log': binding(old_log), 'library_hash_baseline': binding(basis_file),
        'ordered_libraries': libraries, 'output': binding(output), 'entry_sha256': retained_entries,
        'warnings': warnings, 'log': binding(run / 'renamer.log'),
        'game_started': False, 'candidate_classes_executed': False, 'listener_operations': 0,
        'packets_sent': 0, 'ready_or_markers_changed': False,
    }


def main():
    run = WORK / 'run-001'
    run.mkdir(parents=True, exist_ok=False)
    try:
        result = package(run)
    except Exception as failure:
        (run / 'failure.json').write_text(json.dumps({'error': repr(failure)}, indent=2) + '\n')
        raise
    (run / 'package.json').write_text(json.dumps(result, indent=2) + '\n')
    print(result['output']['path'], result['output']['sha256'])
    print('Archive entries:', len(result['entry_sha256']), 'Renamer warnings:', len(result['warnings']))


if __name__ == '__main__':
    main()
