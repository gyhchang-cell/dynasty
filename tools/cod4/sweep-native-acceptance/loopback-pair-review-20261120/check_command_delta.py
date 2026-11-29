"""Verify the proposed command guard with archived argv. No native profile IO."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import uuid

from check_inputs import OLD, SOURCE, SWEEP, VIRTUAL, binding, read, subset


OLD_NATIVE = '''    for key in ('java.library.path', 'jna.tmpdir', 'org.lwjgl.system.SharedLibraryExtractPath', 'io.netty.native.workdir'):
        require(props[key] == native, 'Native directory override')'''
NEW_NATIVE = '''    require(props['java.library.path'] == native, 'Native library lookup override')
    scratch = str(root / (role + '-native-scratch'))
    for key in ('jna.tmpdir', 'org.lwjgl.system.SharedLibraryExtractPath', 'io.netty.native.workdir', 'java.io.tmpdir'):
        require(props[key] == scratch, 'Native scratch must match the exact private role path')'''
OLD_PROPS = "'ignoreList', 'mergeModules', 'libraryDirectory'}"
NEW_PROPS = "'ignoreList', 'mergeModules', 'libraryDirectory', 'java.io.tmpdir'}"
FLAGS = "    game_flags = argv[main + 1::2]"
NEW_FLAGS = FLAGS + "\n    require(not {'--server', '--port'} & set(game_flags), 'Endpoint must be provided by the private driver')"


def check():
    old = read(OLD)['snapshot']
    prior = read(SWEEP / 'launcher/independent-preexec-delta02.json')
    assert binding(SOURCE)['sha256'] == prior['source_sha256']
    source = SOURCE.read_text()
    tree = ast.parse(source)
    old_check = ast.get_source_segment(source, next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'check_argv'))
    draft = old_check
    for a, b in ((OLD_NATIVE, NEW_NATIVE), (OLD_PROPS, NEW_PROPS), (FLAGS, NEW_FLAGS)):
        assert draft.count(a) == 1, a
        draft = draft.replace(a, b)
    ast.parse(draft)
    env = subset(SOURCE, {'identity', 'properties', 'require'},
                 {'hashlib': hashlib, 'uuid': uuid, 'Path': Path, 'JAVA': Path(old['argv']['host'][0]),
                  'MC': Path('/Users/a15356015027/Public/.minecraft'),
                  'PROFILE': Path('/Users/a15356015027/Public/.minecraft/versions/Dynasty')})
    exec(compile(draft, '<review-check_argv>', 'exec'), env)
    keys = ('jna.tmpdir', 'org.lwjgl.system.SharedLibraryExtractPath', 'io.netty.native.workdir')
    rejections = []
    for role in ('host', 'peer'):
        scratch = str(VIRTUAL / (role + '-native-scratch'))
        argv = [arg.replace(old['root'] + '/', str(VIRTUAL) + '/') for arg in old['argv'][role]]
        argv = [f'-D{arg[2:].split("=", 1)[0]}={scratch}'
                if arg.startswith(tuple(f'-D{k}=' for k in keys)) else arg for arg in argv]
        argv.insert(1, '-Djava.io.tmpdir=' + scratch)
        env['check_argv'](argv, VIRTUAL, role)
        main = argv.index('cpw.mods.bootstraplauncher.BootstrapLauncher')
        for label, bad in {
            'fixed-endpoint': [*argv, '--port', '25590'],
            'agent': [*argv[:main], '-javaagent:unexpected', *argv[main:]],
            'foreign-scratch': [arg.replace('-Djava.io.tmpdir=' + scratch, '-Djava.io.tmpdir=' + str(VIRTUAL)) for arg in argv],
            'old-root': [arg.replace(str(VIRTUAL) + '/', old['root'] + '/') for arg in argv],
            'enable-ecology': [arg.replace('-Decology.nativeqa.enabled=false', '-Decology.nativeqa.enabled=true') for arg in argv],
        }.items():
            try:
                env['check_argv'](bad, VIRTUAL, role)
            except (ValueError, RuntimeError) as error:
                rejections.append({'role': role, 'case': label, 'reason': str(error)})
            else:
                raise AssertionError(f'Unexpectedly passed {role}: {label}')
    patch = ''.join(difflib.unified_diff((old_check + '\n').splitlines(True), (draft + '\n').splitlines(True),
                                        'reviewed-check_argv', 'proposed-loopback-check_argv'))
    delta = Path(__file__).with_name('check_argv.review.diff')
    report = SWEEP / 'loopback-pair-command-delta-20261120.json'
    value = {'status': 'EXACT_COMMAND_GUARD_DELTA_CHECKED_OFFLINE', 'inputs': [binding(OLD), binding(SOURCE)],
             'accepted_shapes': ['host', 'peer'], 'rejected': rejections,
             'draft_source_sha256': hashlib.sha256(draft.encode()).hexdigest(),
             'diff_sha256': hashlib.sha256(patch.encode()).hexdigest(), 'live_argv_generated': False,
             'profile_files_opened': False, 'markers_touched': False, 'game_starts': 0}
    for path, raw in ((delta, patch), (report, json.dumps(value, ensure_ascii=False, indent=2) + '\n')):
        try:
            with path.open('x') as file:
                file.write(raw)
        except FileExistsError:
            assert path.read_text() == raw
    print('2 command shapes accepted, 10 intentional violations refused')


if __name__ == '__main__':
    check()
