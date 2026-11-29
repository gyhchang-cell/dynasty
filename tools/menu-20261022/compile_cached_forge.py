#!/usr/bin/env python3
"""Compile the current menu and tooltip sources with existing local Forge binaries."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / 'tools/cod4/mob-load-acceptance/.work/gradle-home/caches'
MC_VERSION = '1.20.1'
FORGE = '1.20.1-47.4.10_mapped_official_1.20.1'
MAVEN = CACHE / 'modules-2/files-2.1'
CLIENT = ROOT / 'src/main/java/com/dynasty/client'
SOURCES = [CLIENT / f'{name}.java' for name in (
    'DynastyTitleMenu', 'DynastyTitleScreen', 'RoundedUi', 'DynastyWorldMenus',
    'DynastyTooltips', 'DynastyTooltipGate', 'DynastyItemInfo', 'DynastyItemUsage',
    'DynastyBlockInfo', 'DynastyInfoKeys',
)]
BASELINE = ROOT / 'build/classes/java/main'
WORK = ROOT / 'build/menu-cached-forge-20261120'


def maven_file(group, artifact, version, classifier=None):
    name = '-'.join(filter(None, (artifact, version, classifier))) + '.jar'
    candidates = sorted((MAVEN / group / artifact / version).glob('*/' + name))
    if len(candidates) > 1:
        raise RuntimeError(f'Ambiguous cached jar: {name}')
    return candidates[0] if candidates else None


def dependencies():
    repository = CACHE / 'forge_gradle/minecraft_user_repo/net/minecraftforge/forge' / FORGE
    jar = repository / f'forge-{FORGE}-recomp.jar'
    pom = repository / f'forge-{FORGE}.pom'
    assert jar.is_file() and pom.is_file()
    minecraft = CACHE / 'forge_gradle/minecraft_repo/versions' / MC_VERSION
    metadata = minecraft / 'version.json'
    extra = minecraft / 'client-extra.jar'
    assert extra.is_file()
    classpath = [jar, extra, BASELINE]
    missing_libraries = []
    namespaces = {'m': 'http://maven.apache.org/POM/4.0.0'}
    for dependency in ElementTree.parse(pom).findall('.//m:dependency', namespaces):
        fields = [dependency.findtext(f'm:{key}', namespaces=namespaces) for key in
                  ('groupId', 'artifactId', 'version', 'classifier', 'scope')]
        group, artifact, version, classifier, scope = fields
        if group == 'net.minecraft' or scope != 'compile':
            continue
        path = maven_file(group, artifact, version, classifier)
        if path is None:
            missing_libraries.append(':'.join(filter(None, fields)))
        else:
            classpath.append(path)
    for library in json.loads(metadata.read_text())['libraries']:
        if 'artifact' not in library['downloads']:
            continue
        coordinate = library['name'].split(':')
        if len(coordinate) == 4:
            # Native libraries are runtime classifiers, not Java type inputs.
            continue
        path = maven_file(*coordinate)
        if path is None:
            missing_libraries.append(library['name'])
        else:
            classpath.append(path)
    return list(dict.fromkeys(classpath)), missing_libraries, pom, metadata


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def relative(path):
    return str(path.relative_to(ROOT))


def main():
    javac = Path(sys.argv[1]).resolve()
    classpath, missing, pom, metadata = dependencies()
    assert BASELINE.is_dir()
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
    classes = run / 'classes'
    empty = run / 'empty-sourcepath'
    tmp = run / 'tmp'
    for folder in (classes, empty, tmp):
        folder.mkdir()
    vm = ['-J-Djava.awt.headless=true', '-J-Duser.language=en', '-J-Duser.country=US',
          f'-J-Djava.io.tmpdir={tmp}', '-J-XX:-UsePerfData']
    env = os.environ.copy()
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'JDK_JAVAC_OPTIONS'):
        env.pop(key, None)
    command = [str(javac), *vm, '--release', '17', '-encoding', 'UTF-8', '-g', '-proc:none',
               '-implicit:none', '-verbose', '-sourcepath', str(empty), '-d', str(classes),
               '-classpath', os.pathsep.join(map(str, classpath)), *map(str, SOURCES)]
    source_hashes = {relative(path): digest(path) for path in SOURCES}
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    (run / 'compile.log').write_text(result.stdout + result.stderr)
    assert source_hashes == {relative(path): digest(path) for path in SOURCES}
    loaded_baseline = sorted({line.split('[loading ', 1)[1].removesuffix(']')
                              for line in result.stderr.splitlines()
                              if line.startswith('[loading ' + str(BASELINE) + '/')})
    if result.returncode == 0 and not loaded_baseline:
        raise RuntimeError(f'Expected the compiler to report project class reads in {run / "compile.log"}')
    baseline_bytes = {relative(Path(path)): digest(Path(path)) for path in loaded_baseline}
    outputs = {str(path.relative_to(classes)): digest(path) for path in sorted(classes.rglob('*.class'))}
    receipt = {'status': 'PASS_TARGETED_TYPE_COMPILE' if result.returncode == 0 else 'COMPILE_FAILED',
               'exit_code': result.returncode, 'sources_sha256': source_hashes,
               'forge_pom_sha256': digest(pom), 'game_library_metadata_sha256': digest(metadata),
               'classpath_jars_sha256': {relative(path): digest(path) for path in classpath if path.is_file()},
               'unavailable_metadata_libraries': missing, 'loaded_project_class_files_sha256': baseline_bytes,
               'generated_classes_sha256': outputs, 'command': command, 'compile_log': relative(run / 'compile.log'),
               'global_build_or_runtime_executed': False, 'shared_jar_written': False}
    (run / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    print(f'{receipt["status"]}: {len(SOURCES)} sources, {len(outputs)} classes, '
          f'{len(baseline_bytes)} cached project classes, {len(missing)} unavailable metadata libraries')
    print(relative(run / 'receipt.json'))
    if result.returncode:
        print('\n'.join(line for line in result.stderr.splitlines() if not line.startswith('['))[-4800:])
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
