"""Read-only audit for the next sweep pair. No preparation, launch or marker access."""
import ast
import gzip
from hashlib import file_digest, sha256
import io
import json
from pathlib import Path
import re
import struct
import tomllib
import uuid
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
AUDIT = ROOT / 'docs/cod4/audit-20261022'
SWEEP = AUDIT / 'sweep-native-acceptance'
OLD = SWEEP / 'launcher/sweep01-plan-not-ready02.json'
WORLD = ROOT / 'build/cod4-mob-network-20261023/run-12/host/saves/mob-qa-1793198631800'
BASE = ROOT / 'build/cod4-sweep-loopback-pair-20261120'
VIRTUAL = BASE / 'sweeplb01'
OUTPUT = SWEEP / 'loopback-pair-inputs-20261120.json'
SOURCE = SWEEP / 'launcher/source-fix02/launch_pair.py'
FOLDERS = ('mods', 'config', 'defaultconfigs', 'resourcepacks')
SHARED_OLD = '0e4fb4f244381ffe5589573e228c3bdf91ab6c2e55e29a6fcf7bfb95e760d9ba'
OPTIONS = ('soundCategory_master:0.0\npauseOnLostFocus:false\nlang:zh_cn\nguiScale:3\nmaxFps:30\n'
           'renderDistance:3\nsimulationDistance:5\ntutorialStep:none\n'
           'resourcePacks:["vanilla","mod_resources","file/dynasty-quest-guides-v3.zip"]\n')


def data_hash(data):
    return sha256(data).hexdigest()


def hash_file(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def binding(path):
    return {'path': str(path.relative_to(ROOT)), 'sha256': hash_file(path), 'bytes': path.stat().st_size}


def manifest(path):
    if path.is_symlink() or path.resolve() != path:
        raise RuntimeError(f'Unexpected alias: {path}')
    if not path.exists():
        return None
    if not path.is_dir():
        raise RuntimeError(f'Expected directory: {path}')
    result = {}
    for item in sorted(path.rglob('*')):
        if item.is_symlink() or not (item.is_file() or item.is_dir()):
            raise RuntimeError(f'Unexpected input entry: {item}')
        if item.is_file():
            result[item.relative_to(path).as_posix()] = hash_file(item)
    return result


def read(path):
    return json.loads(path.read_bytes())


def checked(item):
    path = ROOT / item['path']
    result = binding(path)
    assert item['sha256'] == result['sha256'], path
    return result


def subset(path, names, context):
    """Compile just named definitions from fixed local source, with no module or CLI entry."""
    tree = ast.parse(path.read_bytes(), filename=str(path))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {n.name for n in nodes} == set(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), context)
    return context


def mod_ids(path):
    with ZipFile(path) as jar:
        if 'META-INF/mods.toml' not in jar.namelist():
            return []
        return [row['modId'] for row in tomllib.loads(jar.read('META-INF/mods.toml').decode())['mods']]


def check():
    assert not BASE.exists() and not BASE.is_symlink(), 'Review is for a fresh namespace only'
    old = read(OLD)['snapshot']  # Archived report only, not an old prepared input or ready record.
    assert old['source_world_path'] == str(WORLD)
    world_files = manifest(WORLD)
    assert world_files == old['source_world_sha256'] and len(world_files) == 79
    current = {folder: manifest(ROOT / 'modpack' / folder) for folder in FOLDERS}
    changed = {}
    for folder in FOLDERS:
        before = old['production_source_folders_sha256'][folder] or {}
        after = current[folder] or {}
        changed[folder] = [key for key in sorted(set(before) | set(after)) if before.get(key) != after.get(key)]
    assert changed == {'mods': ['dynasty-1.4.0.jar'], 'config': [], 'defaultconfigs': [], 'resourcepacks': []}
    assert old['production_source_folders_sha256']['mods']['dynasty-1.4.0.jar'] == SHARED_OLD

    srg = SWEEP / 'loopback-driver-srg-20261120.json'
    srg_receipt = read(srg)
    combined = read(ROOT / 'build/cod4-current-combined-qa-20261120/integration.json')
    assert srg_receipt['bound_candidate']['sha256'] == combined['output_sha256']
    assert current['mods']['dynasty-1.4.0.jar'] == combined['base_sha256']
    quiet_proof = AUDIT / 'ecology-native-acceptance/preparation-20261028/verification.json'
    quiet_receipt = read(quiet_proof)
    quiet_input = AUDIT / 'ecology-native-acceptance/inputs-01/helper-integration-compile20.json'
    quiet_bundle = ROOT / quiet_receipt['jar']
    assert read(quiet_input)['to_helper_sha256'] == quiet_receipt['jar_sha256']
    inputs = {'production': checked(srg_receipt['bound_candidate']), 'qa': checked(srg_receipt['bound_qa03']),
              'driver': checked(srg_receipt['driver_srg']),
              'quiet': checked({'path': str(quiet_bundle.relative_to(ROOT)), 'sha256': quiet_receipt['jar_sha256']})}
    quiet_old = ROOT / 'build/cod4-ecology-native-20261028/inputs-01/host/mods' / quiet_bundle.name
    assert binding(quiet_old)['sha256'] == inputs['quiet']['sha256']
    assert all(hash_file(ROOT / file) == expected for file, expected in quiet_receipt['source_sha256'].items()
               if file.endswith('.java'))
    assert mod_ids(ROOT / inputs['production']['path']) == ['dynasty']
    assert mod_ids(ROOT / inputs['qa']['path']) == ['dynastysweepqa']
    assert mod_ids(ROOT / inputs['driver']['path']) == ['dynastysweepdriver']
    quiet_ids = mod_ids(ROOT / inputs['quiet']['path'])
    assert len(quiet_ids) == 1 and quiet_ids[0] not in ('dynasty', 'dynastysweepqa', 'dynastysweepdriver')
    expected_ids = {'dynasty', 'dynastysweepqa', 'dynastysweepdriver', *quiet_ids}
    production_controlled = {}
    for filename in current['mods']:
        jar = ROOT / 'modpack/mods' / filename
        if jar.suffix == '.jar':
            for mod_id in mod_ids(jar):
                if mod_id in expected_ids:
                    production_controlled.setdefault(mod_id, []).append(filename)
    assert production_controlled == {'dynasty': ['dynasty-1.4.0.jar']}

    prior_review = SWEEP / 'launcher/independent-preexec-delta02.json'
    assert hash_file(SOURCE) == read(prior_review)['source_sha256']
    shape = subset(SOURCE, {'identity', 'properties', 'require', 'check_argv'},
                   {'hashlib': __import__('hashlib'), 'uuid': uuid, 'Path': Path,
                    'JAVA': Path(old['argv']['host'][0]), 'PROFILE': Path('/Users/a15356015027/Public/.minecraft/versions/Dynasty'),
                    'MC': Path('/Users/a15356015027/Public/.minecraft')})
    nbt_file = ROOT / 'tools/cod4/journey-acceptance/old_equipment_audit.py'
    nbt = subset(nbt_file, {'read_nbt'}, {'gzip': gzip, 'io': io, 'struct': struct})['read_nbt']
    world = nbt(WORLD / 'level.dat')['Data']
    assert world['DataVersion'] == 3465 and world['GameType'] == 0 and world['hardcore'] == 0
    assert world['Player']['playerGameType'] == 0
    identities = {}
    for role in ('host', 'peer'):
        identity = shape['identity'](role)
        player = nbt(WORLD / 'playerdata' / (identity + '.dat'))
        assert player['playerGameType'] == 0 and player['Dimension'] == 'minecraft:overworld'
        identities[role] = {'uuid': identity, 'survival': True, 'dimension': player['Dimension']}

    # Test shape only. These argv are discarded after checking; no live profile files are opened.
    for role in ('host', 'peer'):
        argv = [arg.replace(old['root'] + '/', str(VIRTUAL) + '/') for arg in old['argv'][role]]
        props = shape['check_argv'](argv, VIRTUAL, role)
        assert not {'--server', '--port'} & set(argv)
        assert {k: v for k, v in props.items() if k.startswith('ecology.')} == {
            'ecology.nativeqa.enabled': 'false', 'ecology.nativegate.observe': 'false', 'ecology.bounded.observe': 'false'}
        assert props['dynasty.sweepdriver.bridge'] == str(VIRTUAL / 'bridge')

    mods = dict(current['mods'])
    for role, item in inputs.items():
        name = Path(item['path']).name
        assert (name in mods) == (role == 'production'), name
        mods[name] = item['sha256']
    assert len(mods) == 88
    cfg = dict(current['config'])
    assert not {'dynamic_fps.json', 'fml.toml'} & cfg.keys()
    cfg['dynamic_fps.json'] = data_hash(b'{"enabled":false}\n')
    cfg['fml.toml'] = data_hash(b'\nearlyWindowControl=false\n')
    expected_files = {f'{folder}/{name}': digest for folder, files in
                      (('mods', mods), ('config', cfg), ('resourcepacks', current['resourcepacks']))
                      for name, digest in files.items()}
    expected_files['options.txt'] = data_hash(OPTIONS.encode())
    assert len(expected_files) == 116
    assert world_files == manifest(WORLD) and current == {f: manifest(ROOT / 'modpack' / f) for f in FOLDERS}
    report = {
        'status': 'STATIC_PAIR_INPUTS_CHECKED_NO_PREPARATION_OR_ADMISSION',
        'next_namespace': str(BASE.relative_to(ROOT)), 'namespace_exists': False, 'future_run_pattern': '^sweeplb[0-9]{2,23}$',
        'source_checkpoint': {'path': str(WORLD.relative_to(ROOT)), 'files': world_files, 'world_dataversion': 3465,
                              'survival': True, 'hardcore': False, 'saved_allow_commands': bool(world['allowCommands']),
                              'role_data': identities},
        'production_manifest': current, 'relative_to_prior_archived_report': changed,
        'artifact_inputs': inputs, 'quiet_mod_ids': quiet_ids,
        'single_driver_by_mod_id_and_filename': True, 'expected_each_role_non_save_manifest': expected_files,
        'host_has_the_only_expected_world': True, 'generated_command_shape_checked_for_both_roles': True,
        'dynamic_port_source': 'new driver host-validated port.txt then port.json; no argv port or address',
        'bindings': [binding(f) for f in (OLD, SOURCE, prior_review, srg, quiet_proof, quiet_input, nbt_file,
                                         HERE.parent / 'prepare_pair.py', HERE.parent / 'pair_watchdog.py')],
        'copies_created': 0, 'game_starts': 0, 'old_ready_or_markers_read_or_written': 0,
        'environment_display_process_readiness_checked': False, 'runtime_profile_files_opened': False,
    }
    try:
        with OUTPUT.open('x') as file:
            json.dump(report, file, indent=2)
            file.write('\n')
    except FileExistsError:
        assert read(OUTPUT) == report, 'Stored evidence differs from current inputs'
    print(OUTPUT.relative_to(ROOT), hash_file(OUTPUT))
    print('79 owned world files, 116 expected per-role non-save files; two command shapes passed')


if __name__ == '__main__':
    check()
