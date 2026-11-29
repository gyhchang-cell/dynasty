"""Prepare a fresh private sweep pair with APFS file clones. No execution entry."""
import argparse
import ast
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import uuid
from zipfile import ZipFile

from check_inputs import BASE, FOLDERS, HERE, OLD, OPTIONS, ROOT, SOURCE, SWEEP, WORLD, binding, hash_file, manifest, read, subset
from check_command_delta import FLAGS, NEW_FLAGS, NEW_NATIVE, NEW_PROPS, OLD_NATIVE, OLD_PROPS


ENTRY = SWEEP / 'loopback-pair-entry-review-20261120.json'
ENTRY_SHA = '71048a6db0967f7da59d852630041b64dbc7d2a64d72dc7b9a554cd9dcf69ee4'
AUDIT_DIR = ROOT / 'build/cod4-sweep-loopback-preflight-20261120'
MC = Path('/Users/a15356015027/Public/.minecraft')
PROFILE = MC / 'versions/Dynasty'
JAVA = Path('/Library/Java/JavaVirtualMachines/liberica-jdk-17.jdk/Contents/Home/bin/java')
CONSTRUCTOR = ROOT / 'tools/cod4/ecology-native-acceptance/launch_once.py'
TRANSACTION_FILES = {'options.txt': OPTIONS.encode(), 'config/dynamic_fps.json': b'{"enabled":false}\n',
                     'config/fml.toml': b'\nearlyWindowControl=false\n'}


def require(value, message):
    if not value:
        raise RuntimeError(message)


def canonical(path):
    require(path.is_absolute() and path.resolve(strict=True) == path, f'Noncanonical input: {path}')
    return path


def write_new(path, raw):
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode()


def checked_item(record):
    path = canonical(ROOT / record['path'])
    require(path.is_file() and hash_file(path) == record['sha256'], f'Changed input: {path}')
    return path


def obtain_input_bindings():
    require(hash_file(ENTRY) == ENTRY_SHA, 'Reviewed entry receipt changed')
    receipt = read(ENTRY)
    for item in receipt['review_files']:
        checked_item(item)
    inputs = read(checked_item(receipt['inputs']))
    delta = read(checked_item(receipt['command_delta']))
    for item in [*inputs['bindings'], *delta['inputs']]:
        checked_item(item)
    for item in inputs['artifact_inputs'].values():
        checked_item(item)
    require(manifest(WORLD) == inputs['source_checkpoint']['files'], 'Owned world bytes changed')
    require({name: manifest(ROOT / 'modpack' / name) for name in FOLDERS} == inputs['production_manifest'],
            'Current production input manifest changed')
    return inputs, delta


def local_preflight():
    require(sys.platform == 'darwin', 'APFS clone preparation requires macOS')
    forbidden = ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH')
    require(not any(name in os.environ for name in forbidden), 'Forbidden inherited Java environment')
    ps = subprocess.check_output(['/bin/ps', '-axo', 'comm=,args='], text=True, errors='replace')
    require(not any(re.match(r'^\s*(?:\S*/)?java(?:w)?\s', line) and str(ROOT / 'build') in line
                    and 'cod4-' in line for line in ps.splitlines()), 'Existing private project QA JVM')
    device = subprocess.check_output(['/bin/df', '-P', str(ROOT / 'build')], text=True).splitlines()[-1].split()[0]
    mounts = subprocess.check_output(['/sbin/mount'], text=True).splitlines()
    require(any(line.startswith(device + ' on ') and ' (apfs,' in line for line in mounts), 'Build is not on APFS')
    return device


def commands(root, delta):
    archived = read(OLD)['snapshot']
    reviewed = read(SWEEP / 'launcher/independent-preexec-delta02.json')
    assert hash_file(SOURCE) == reviewed['source_sha256']
    source = SOURCE.read_text()
    tree = ast.parse(source)
    pins = next(n for n in tree.body if isinstance(n, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'REVIEWED_METADATA_SHA' for target in n.targets))
    require(hash_file(CONSTRUCTOR) == ast.literal_eval(pins.value)['launch_once.py'], 'Command constructor changed')
    original = ast.get_source_segment(source, next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'check_argv'))
    guard = original
    for before, after in ((OLD_NATIVE, NEW_NATIVE), (OLD_PROPS, NEW_PROPS), (FLAGS, NEW_FLAGS)):
        assert guard.count(before) == 1
        guard = guard.replace(before, after)
    assert hashlib.sha256(guard.encode()).hexdigest() == delta['draft_source_sha256']
    native_profile = canonical(PROFILE / 'Dynasty.json')
    require(hash_file(native_profile) == archived['runtime_files_sha256'][str(native_profile)], 'Installed argv metadata changed')
    # Keep HotSpot performance files out of shared system temp as well.
    assert guard.count("'-XstartOnFirstThread'}") == 1
    guard = guard.replace("'-XstartOnFirstThread'}", "'-XstartOnFirstThread', '-XX:-UsePerfData'}")
    context = {'hashlib': hashlib, 'uuid': uuid, 'Path': Path, 'JAVA': JAVA, 'PROFILE': PROFILE, 'MC': MC,
               'BASE': MC, 'ROOT': ROOT, 'os': os, 're': re, 'json': json, 'sha': hash_file}
    subset(SOURCE, {'identity', 'properties', 'require'}, context)
    subset(CONSTRUCTOR, {'command'}, context)
    exec(compile(guard, '<private-loopback-command-guard>', 'exec'), context)
    result, scratch_paths = {}, {}
    for role in ('host', 'peer'):
        instance, evidence = root / role, root / (role + '-evidence')
        scratch = root / (role + '-native-scratch')
        scratch_paths[role] = str(scratch)
        raw = context['command'](instance, evidence)
        argv = [item for item in raw['argv'] if not item.startswith('-Decology.')]
        for flag, value in (('--username', 'Cod4Mob' + role.title()), ('--uuid', context['identity'](role).replace('-', ''))):
            require(argv.count(flag) == 1, 'Role parameter is not unique')
            argv[argv.index(flag) + 1] = value
        for key in ('jna.tmpdir', 'org.lwjgl.system.SharedLibraryExtractPath', 'io.netty.native.workdir'):
            matching = [i for i, arg in enumerate(argv) if arg.startswith(f'-D{key}=')]
            require(len(matching) == 1, f'Native scratch property not unique: {key}')
            argv[matching[0]] = f'-D{key}={scratch}'
        props = context['properties'](root, role)
        argv = argv[:1] + [f'-D{key}={value}' for key, value in props.items()] + [
            f'-Djava.io.tmpdir={scratch}', '-XX:-UsePerfData'] + argv[1:]
        context['check_argv'](argv, root, role)
        require(argv.count('-XX:-UsePerfData') == 1, 'HotSpot scratch guard missing/duplicated')
        require(argv.count('--accessToken') == 1 and argv[argv.index('--accessToken') + 1] == '0', 'Unexpected auth input')
        user_files = {str(canonical(Path(name))) for flag in ('-cp', '-p') for name in argv[argv.index(flag) + 1].split(os.pathsep)}
        require(user_files <= archived['runtime_files_sha256'].keys(), 'Unbound current class/module archive')
        result[role] = argv
    return result, scratch_paths, native_profile


def runtime_inputs(profile):
    archived = read(OLD)['snapshot']
    files = {str(canonical(Path(name))): hash_file(Path(name)) for name in archived['runtime_files_sha256']}
    trees = {name: manifest(Path(name)) for name in archived['runtime_trees_sha256']}
    wrong_files = [{'path': name, 'expected_sha256': expected, 'actual_sha256': files[name]}
                   for name, expected in archived['runtime_files_sha256'].items() if files[name] != expected]
    wrong_trees = {}
    for name, expected in archived['runtime_trees_sha256'].items():
        observed = trees[name]
        require(observed is not None, f'Missing runtime tree: {name}')
        if expected != observed:
            wrong_trees[name] = {'added': sorted(observed.keys() - expected.keys()),
                                 'removed': sorted(expected.keys() - observed.keys()),
                                 'changed': sorted(k for k in observed.keys() & expected.keys() if observed[k] != expected[k])}
    asset = read(profile)['assetIndex']
    require(re.fullmatch(r'[A-Za-z0-9_-]+', asset['id']), 'Invalid asset index path')
    asset_file = canonical(MC / 'assets/indexes' / (asset['id'] + '.json'))
    require(str(asset_file) in files, 'Unbound asset index')
    raw = asset_file.read_bytes()
    asset_match = hashlib.sha1(raw).hexdigest() == asset['sha1'] and len(raw) == asset['size']
    assets = {'path': str(asset_file), 'expected_sha1': asset['sha1'], 'actual_sha1': hashlib.sha1(raw).hexdigest(),
              'bytes_match_metadata': len(raw) == asset['size'], 'matches_installed_profile': asset_match}
    return {'files': files, 'trees': trees, 'file_mismatches': wrong_files, 'tree_mismatches': wrong_trees, 'asset_index': assets,
            'reviewed': not wrong_files and not wrong_trees and asset_match}


class Cloner:
    def __init__(self):
        # Darwin's native clone API returns an error instead of falling back to a data copy.
        self.clone = ctypes.CDLL(None, use_errno=True).fclonefileat
        self.clone.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        self.clone.restype = ctypes.c_int
        self.cloned = []

    def file(self, source, target, expected):
        canonical(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        canonical(target.parent)
        with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as original:
            info = os.fstat(original.fileno())
            require(stat.S_ISREG(info.st_mode), f'Nonregular clone source: {source}')
            require(hashlib.file_digest(original, 'sha256').hexdigest() == expected, f'Clone source changed: {source}')
            original.seek(0)
            parent = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                require(info.st_dev == os.fstat(parent).st_dev, f'Cross-volume clone: {target}')
                if self.clone(original.fileno(), parent, os.fsencode(target.name), 0) != 0:
                    error = ctypes.get_errno()
                    raise OSError(error, os.strerror(error), f'fclonefileat {source} -> {target}')
            finally:
                os.close(parent)
            copied = target.lstat()
            require(stat.S_ISREG(copied.st_mode) and copied.st_nlink == 1 and copied.st_ino != info.st_ino,
                    f'Clone not an independent regular file: {target}')
            require(hash_file(target) == expected, f'Clone content mismatch: {target}')
            self.cloned.append(target)


def prepare(root, inputs, argv, scratch, runtime, cloner):
    require(not BASE.exists() or canonical(BASE) == BASE, 'Unexpected private base path')
    BASE.mkdir(exist_ok=True)
    root.mkdir(mode=0o700)  # Exclusive new run; never resume a partially prepared root.
    bridge = root / 'bridge'
    bridge.mkdir()
    substitutions = {f'mods/{Path(item["path"]).name}': ROOT / item['path'] for item in inputs['artifact_inputs'].values()}
    require(len(substitutions) == 4, 'Duplicate private artifact destinations')
    layout = inputs['expected_each_role_non_save_manifest']
    world_files = inputs['source_checkpoint']['files']
    for role in ('host', 'peer'):
        instance = root / role
        for directory in (instance, root / (role + '-evidence'), Path(scratch[role])):
            directory.mkdir(mode=0o700)
        for relative, expected in layout.items():
            target = instance / relative
            if relative in TRANSACTION_FILES:
                data = TRANSACTION_FILES[relative]
                require(hashlib.sha256(data).hexdigest() == expected, f'Generated file changed: {relative}')
                target.parent.mkdir(parents=True, exist_ok=True)
                write_new(target, data)
            else:
                source = substitutions.get(relative, ROOT / 'modpack' / relative)
                cloner.file(source, target, expected)
        if role == 'host':
            for relative, expected in world_files.items():
                cloner.file(WORLD / relative, instance / 'saves/sweep-world' / relative, expected)
        expected = dict(layout)
        if role == 'host':
            expected.update({'saves/sweep-world/' + name: digest for name, digest in world_files.items()})
        require(manifest(instance) == expected, f'Incorrect {role} input tree')
    identities = set()
    for path in (p for role in ('host', 'peer') for p in (root / role).rglob('*') if p.is_file()):
        info = path.lstat()
        identity = (info.st_dev, info.st_ino)
        require(info.st_nlink == 1 and identity not in identities, f'Linked role input: {path}')
        identities.add(identity)
    require(len(identities) == 311 and len(cloner.cloned) == 305, 'Incorrect private file count')
    require(manifest(WORLD) == world_files and {f: manifest(ROOT / 'modpack' / f) for f in FOLDERS} == inputs['production_manifest'],
            'Original input changed during preparation')
    for item in inputs['artifact_inputs'].values():
        checked_item(item)
    require(runtime_inputs(PROFILE / 'Dynasty.json') == runtime, 'Runtime files changed during preparation')
    art = {role: item['sha256'] for role, item in inputs['artifact_inputs'].items()}
    plan = {'run': root.name, 'private_root': str(root), 'host_instance': str(root / 'host'),
            'peer_instance': str(root / 'peer'), 'host_output': str(root / 'host-evidence'), 'peer_output': str(root / 'peer-evidence'),
            'host_uuid': inputs['source_checkpoint']['role_data']['host']['uuid'],
            'peer_uuid': inputs['source_checkpoint']['role_data']['peer']['uuid'],
            'saved_world': 'sweep-world', 'bootstrap_existing_world': True, 'qa_sha256': art['qa'],
            'driver_sha256': art['driver'], 'production_sha256': art['production']}
    data = json_bytes(plan)
    write_new(bridge / 'plan.json', data)
    write_new(root / 'sweep-driver-private.json', json_bytes({'run': root.name, 'plan_sha256': hashlib.sha256(data).hexdigest()}))
    result = {'status': 'PREPARED_ONLY_NOT_REVIEWED_OR_RUNTIME_READY', 'run': root.name,
              'source_own_world': str(WORLD), 'source_files_sha256': world_files, 'private_copy_no_hardlinks': True,
              'production_source_folders_sha256': inputs['production_manifest'], 'artifact_sha256': art,
              'input_files_sha256': {role: layout for role in ('host', 'peer')}, 'argv': argv,
              'native_scratch': scratch, 'runtime_files_sha256': runtime['files'], 'runtime_trees_sha256': runtime['trees'],
              'preparation_source': binding(Path(__file__).resolve()), 'plan_sha256': hashlib.sha256(data).hexdigest(),
              'clone_count': len(cloner.cloned), 'game_started': False, 'runtime_ready': False}
    write_new(root / 'prepared-inputs.json', json_bytes(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run')
    args = parser.parse_args()
    require(re.fullmatch(r'sweeplb[0-9]{2,23}', args.run), 'Only fresh sweeplbNN labels are accepted')
    root = BASE / args.run
    require(not root.exists() and not root.is_symlink(), 'Run is not fresh')
    AUDIT_DIR.mkdir(exist_ok=True)
    attempt = AUDIT_DIR / args.run
    attempt.mkdir()
    report = {'status': 'PREFLIGHT_STARTED', 'run': args.run, 'game_started': False,
              'listener_operations': 0, 'runtime_ready': False, 'clones_created': 0}
    cloner = None
    try:
        inputs, delta = obtain_input_bindings()
        report['apfs_device'] = local_preflight()
        argv, scratch, profile = commands(root, delta)
        report['argv_sha256'] = {role: hashlib.sha256(json_bytes(items)).hexdigest() for role, items in argv.items()}
        report['native_paths'] = {'library_lookup': str(PROFILE / 'natives-macos-arm64'), 'writable_private_scratch': scratch,
                                  'jvm_performance_files': 'disabled', 'cwd': {r: str(root / r) for r in argv}}
        runtime = runtime_inputs(profile)
        report['runtime'] = runtime
        require(runtime['reviewed'], 'Runtime input hashes differ; APFS cloning not attempted')
        cloner = Cloner()
        result = prepare(root, inputs, argv, scratch, runtime, cloner)
        report['status'] = result['status']
        report['prepared_input_receipt'] = binding(root / 'prepared-inputs.json')
    except Exception as exc:
        report['status'] = 'PREPARE_REFUSED_OR_ABORTED'
        report['error'] = repr(exc)
    finally:
        report['clones_created'] = len(cloner.cloned) if cloner else 0
        report['private_run_exists'] = root.exists()
        write_new(attempt / 'preflight.json', json_bytes(report))
        print((attempt / 'preflight.json').relative_to(ROOT))
    return int(report['status'] != 'PREPARED_ONLY_NOT_REVIEWED_OR_RUNTIME_READY')


if __name__ == '__main__':
    raise SystemExit(main())
