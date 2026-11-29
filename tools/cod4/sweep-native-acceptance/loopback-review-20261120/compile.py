"""Apply the review patch to a private copy and type-check it. Never run the classes."""
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
RECEIPTS = ROOT / 'docs/cod4/audit-20261022/sweep-native-acceptance'
DRIVER = HERE.parent / 'driver/src/com/dynasty/sweepdriver/SweepStageDriver.java'
PATCH = HERE / 'SweepStageDriver.patch'
HELPER = HERE / 'SweepLoopback.java'
WORK = ROOT / 'build/cod4-sweep-loopback-draft-20261120/compile'
JDK = Path('/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def relative(path):
    return str(path.relative_to(ROOT))


def main():
    current = ROOT / 'build/cod4-current-combined-qa-20261120/integration.json'
    candidate = json.loads(current.read_bytes())
    archive = ROOT / candidate['output']
    assert digest(archive) == candidate['output_sha256']
    for name, expected in candidate['production_sources'].items():
        assert digest(ROOT / name) == expected
    prior = json.loads((RECEIPTS / 'loopback-port-design-20261120.json').read_bytes())
    original_hash = digest(DRIVER)
    assert original_hash == prior['existing_sweep_driver']['source']['sha256']
    qa_manifest = json.loads((RECEIPTS / 'offline-compile02.json').read_bytes())
    qa = ROOT / qa_manifest['work'] / 'classes'
    assert all(digest(qa / name) == expected for name, expected in qa_manifest['classes'].items())
    qa_srg = json.loads((RECEIPTS / 'coordinator-reobf03.json').read_bytes())
    assert digest(ROOT / qa_srg['jar']) == qa_srg['jar_sha256']

    cached = runpy.run_path(str(ROOT / 'tools/menu-20261022/compile_cached_forge.py'))
    forge, missing, pom, metadata = cached['dependencies']()
    assert not missing
    classpath = [qa, archive, *(path for path in forge if path.is_file())]
    WORK.mkdir(parents=True, exist_ok=True)
    for index in range(1, 1000):
        run = WORK / f'run-{index:03d}'
        try:
            run.mkdir()
            break
        except FileExistsError:
            continue
    else:
        raise RuntimeError('No unused compile directory')
    frozen = run / 'copy'
    renamed = frozen / DRIVER.relative_to(ROOT)
    renamed.parent.mkdir(parents=True)
    renamed.write_bytes(DRIVER.read_bytes())
    subprocess.run(['git', 'apply', '--directory=' + relative(frozen), str(PATCH)], cwd=ROOT, check=True)
    helper = renamed.with_name(HELPER.name)
    helper.write_bytes(HELPER.read_bytes())

    tmp, empty, classes = (run / name for name in ('tmp', 'empty-sourcepath', 'classes'))
    for folder in (tmp, empty, classes):
        folder.mkdir()
    env = {k: v for k, v in os.environ.items()
           if k not in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'JDK_JAVAC_OPTIONS')}
    jvm = ['-J-Djava.awt.headless=true', '-J-Duser.language=en', '-J-Duser.country=US',
           f'-J-Djava.io.tmpdir={tmp}', '-J-XX:-UsePerfData']
    compile_command = [str(JDK / 'bin/javac'), *jvm, '--release', '17', '-proc:none', '-implicit:none',
                       '-encoding', 'UTF-8', '-g', '-sourcepath', str(empty),
                       '-classpath', os.pathsep.join(map(str, classpath)), '-d', str(classes),
                       str(renamed), str(helper)]
    result = subprocess.run(compile_command, cwd=ROOT, env=env, capture_output=True, timeout=60)
    (run / 'compile.log').write_bytes(result.stdout + result.stderr)
    if result.returncode:
        print(result.stderr.decode())
        return result.returncode

    for name in ('SweepLoopback', 'SweepStageDriver'):
        javap = [str(JDK / 'bin/javap'), *jvm, '-p', '-c', '-s', '-classpath', str(classes),
                 'com.dynasty.sweepdriver.' + name]
        (run / f'{name}.javap.txt').write_bytes(subprocess.check_output(javap, env=env, timeout=15))
    assert digest(DRIVER) == original_hash and digest(archive) == candidate['output_sha256']
    outputs = {str(path.relative_to(classes)): digest(path) for path in sorted(classes.rglob('*.class'))}
    receipt = {
        'status': 'DRAFT_TYPE_COMPILE_PASS', 'original_driver_unchanged': original_hash,
        'patch_sha256': digest(PATCH), 'new_helper_sha256': digest(HELPER),
        'staged_driver_sha256': digest(renamed), 'classes_sha256': outputs,
        'classpath_sha256': {relative(path): digest(path) for path in classpath if path.is_file()},
        'qa_compile_receipt_sha256': digest(RECEIPTS / 'offline-compile02.json'),
        'qa03_srg_sha256': qa_srg['jar_sha256'], 'pom_sha256': digest(pom), 'libraries_sha256': digest(metadata),
        'command': compile_command, 'game_or_compiled_code_executed': False,
        'old_runner_or_markers_modified': False, 'runtime_or_srg_packaging_verified': False,
    }
    (run / 'compile.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(f'PASS: two private QA sources produced {len(outputs)} classes; {relative(run)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
