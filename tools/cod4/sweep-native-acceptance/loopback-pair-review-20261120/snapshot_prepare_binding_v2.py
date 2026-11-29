"""Bind the v2 private preparation inputs for independent review. Snapshot only."""
from hashlib import sha1, sha256
import os
from pathlib import Path
import sys

import prepare_loopback_pair as prior


HERE = Path(__file__).resolve().parent
ROOT, SWEEP, BASE, MC = prior.ROOT, prior.SWEEP, prior.BASE, prior.MC
PROPOSAL = SWEEP / 'loopback-pair-runtime-delta-20261120.json'
PROPOSAL_SHA256 = 'c3ddfc3a49013122e93c8e376be05d42e412794ebaeeb358f8a683018ffc9279'
PREP_V1 = SWEEP / 'loopback-pair-prepare-delivery-20261120.json'
PREP_V1_SHA256 = 'eeee726684fe89136c2a8faea537bebeebe95a50e40966277e38a8ee6865a767'
OUTPUT = SWEEP / 'loopback-pair-prepare-binding-v2-20261120.json'
ASSET_ROOT = ROOT / 'build/cod4-legacy-native-20261102/assets-official-5-20261109'
PUBLIC_ASSETS = MC / 'assets'
LIBRARIES = MC / 'libraries'
LIBRARY_TREE_SHA256 = 'b9fb41e5620de29c167c6bc3afb63567e3f3abb11d0aaed1079b8b59d29ccbcc'
OLD_ROOT = BASE / 'sweeplb01'
NEW_ROOT = BASE / 'sweeplb02'


def require(value, message):
    if not value:
        raise RuntimeError(message)


def hash_json(data):
    return sha256(prior.json_bytes(data)).hexdigest()


def prohibit_public_asset_open(event, args):
    """Make the snapshot fail if any code path opens the legacy asset tree."""
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        path = Path(os.path.abspath(os.fsdecode(args[0])))
        if path.is_relative_to(PUBLIC_ASSETS):
            raise RuntimeError(f'Public asset reads are excluded from v2: {path}')


def same_payload(path, expected):
    require(prior.hash_file(prior.canonical(path)) == expected, f'Changed input: {path}')


def bind_assets(proposal, profile):
    asset = proposal['private_assets']
    require(prior.canonical(ASSET_ROOT) == Path(asset['root']), 'Unexpected private asset root')
    manifest_receipt = prior.checked_item(asset['prior_asset_receipt'])
    index = prior.checked_item(asset['index'])
    require(index == ASSET_ROOT / 'indexes/5.json', 'Unexpected private index location')
    metadata = prior.read(profile)['assetIndex']
    raw = index.read_bytes()
    source = prior.read(manifest_receipt)
    require(metadata['id'] == '5' and metadata['url'] == source['official_url'], 'Profile asset binding changed')
    require(sha1(raw).hexdigest() == metadata['sha1'] == asset['declared_sha1'] and len(raw) == metadata['size'],
            'Private index no longer matches the current profile')
    observed = prior.manifest(ASSET_ROOT)
    require(observed == source['files'] and len(observed) == 3576, 'Private asset file set changed')
    require(observed['indexes/5.json'] == asset['index']['sha256'], 'Private index mismatched in manifest')
    return {'root': str(ASSET_ROOT), 'index_id': '5', 'index': prior.binding(index), 'index_sha1': metadata['sha1'],
            'manifest_receipt': prior.binding(manifest_receipt), 'manifest_sha256': hash_json(observed),
            'manifest': observed}


def bind_runtime(proposal):
    archive = prior.read(prior.OLD)['snapshot']
    runtime_files = {}
    excluded = str(PUBLIC_ASSETS / 'indexes/5.json')
    require({p for p in archive['runtime_files_sha256'] if Path(p).is_relative_to(PUBLIC_ASSETS)} == {excluded},
            'Unexpected archived public-asset input')
    for path, expected in archive['runtime_files_sha256'].items():
        if path == excluded:
            continue
        same_payload(Path(path), expected)
        runtime_files[path] = expected
    trees = {}
    for path, expected in archive['runtime_trees_sha256'].items():
        observed = prior.manifest(Path(path))
        if Path(path) == LIBRARIES:
            require(hash_json(observed) == LIBRARY_TREE_SHA256 == proposal['full_current_library_tree_sha256'],
                    'Full current library tree no longer matches the candidate')
            expected_additions = {str(LIBRARIES / n): digest for n, digest in observed.items() if n not in expected}
            require(expected_additions == proposal['additional_library_files'] and len(expected_additions) == 93,
                    'Additional library set changed')
            require(all(observed.get(item) == digest for item, digest in expected.items()), 'Previously reviewed library changed')
        else:
            require(observed == expected, f'Native or JDK tree changed: {path}')
        trees[path] = observed
    require(len(trees[str(LIBRARIES)]) == 694 and len(runtime_files) == 91, 'Unexpected runtime binding counts')
    return runtime_files, trees


def bind_commands(proposal, delta, runtime_files):
    original, _, old_profile = prior.commands(OLD_ROOT, delta)
    candidate, scratch, profile = prior.commands(NEW_ROOT, delta)
    require(profile == old_profile and prior.hash_file(profile) == proposal['profile']['sha256'], 'Profile changed')
    roles = {}
    for role, argv in candidate.items():
        old = original[role]
        for items in (old, argv):
            require(items.count('--assetsDir') == 1 and items.count('--assetIndex') == 1, 'Asset flags are not unique')
            i = items.index('--assetsDir') + 1
            require(items[i] == str(PUBLIC_ASSETS) and items[items.index('--assetIndex') + 1] == '5', 'Asset argument base changed')
            items[i] = str(ASSET_ROOT)
        expected = proposal['roles'][role]
        require(hash_json(old) == expected['review_candidate_argv_sha256'], 'Previous candidate arguments differ')
        require(argv == [arg.replace(str(OLD_ROOT) + '/', str(NEW_ROOT) + '/') for arg in old],
                'Unexpected command change outside the new private root')
        for flag, key in (('-cp', 'classpath'), ('-p', 'modulepath')):
            names = argv[argv.index(flag) + 1].split(os.pathsep)
            require({name: runtime_files[name] for name in names} == expected[key], f'Explicit {flag} inputs changed')
            require(not (set(names) & proposal['additional_library_files'].keys()), f'New library is referenced by {flag}')
        require('--server' not in argv and '--port' not in argv and argv.count('-XX:-UsePerfData') == 1,
                'Endpoint or JVM scratch guard changed')
        roles[role] = {'candidate_argv_sha256': hash_json(argv), 'argc': len(argv),
                       'assets_dir': str(ASSET_ROOT), 'asset_index_id': '5', 'private_native_scratch': scratch[role],
                       'game_dir': str(NEW_ROOT / role), 'cwd': str(NEW_ROOT / role),
                       'explicit_classpath': expected['classpath'], 'explicit_modulepath': expected['modulepath']}
    return roles, profile


def snapshot():
    require(not sys.flags.optimize, 'Snapshot requires assertions enabled in the reviewed helpers')
    require(not BASE.exists() and not BASE.is_symlink(), 'Expected no prepared v2 run namespace')
    same_payload(PROPOSAL, PROPOSAL_SHA256)
    same_payload(PREP_V1, PREP_V1_SHA256)
    proposal = prior.read(PROPOSAL)
    prep_v1 = prior.read(PREP_V1)
    prior.checked_item(proposal['refused_preflight'])
    require(proposal['refused_preflight'] == prep_v1['refusal'], 'Prior refusal binding differs')
    for item in prep_v1['tools']:
        prior.checked_item(item)
    inputs, delta = prior.obtain_input_bindings()
    runtime_files, trees = bind_runtime(proposal)
    roles, profile = bind_commands(proposal, delta, runtime_files)
    assets = bind_assets(proposal, profile)
    report = {
        'status': 'V2_PREPARATION_BINDING_SNAPSHOT_PENDING_INDEPENDENT_REVIEW',
        'date': '2026-11-20', 'virtual_run_root': str(NEW_ROOT),
        'sources': [prior.binding(path) for path in (PROPOSAL, PREP_V1, prior.ENTRY, Path(__file__).resolve())],
        'previous_refusal': proposal['refused_preflight'],
        'world_manifest': inputs['source_checkpoint'], 'production_manifest': inputs['production_manifest'],
        'artifact_inputs': inputs['artifact_inputs'], 'expected_role_files': inputs['expected_each_role_non_save_manifest'],
        'runtime_files_without_public_assets': runtime_files, 'runtime_trees': trees,
        'library_tree_summary': {'files': 694, 'sha256': LIBRARY_TREE_SHA256, 'added_files': 93, 'new_explicit_references': 0},
        'read_only_asset_input': assets, 'roles': roles,
        'public_assets_open_guard_enabled': True, 'independent_binding_reviewed': False,
        'preparation_admitted': False, 'runtime_ready': False, 'copies_created': 0,
        'new_run_root_created': False, 'game_starts': 0, 'listener_operations': 0, 'old_marker_access': 0,
    }
    require(not BASE.exists(), 'Private run root appeared during snapshot')
    return report


def main():
    sys.addaudithook(prohibit_public_asset_open)
    report = snapshot()
    try:
        prior.write_new(OUTPUT, prior.json_bytes(report))
    except FileExistsError:
        require(prior.read(OUTPUT) == report, 'Existing v2 snapshot differs from the current inputs')
    print(OUTPUT.relative_to(ROOT), prior.hash_file(OUTPUT))
    print('Private assets and complete library tree bound; independent review pending')


if __name__ == '__main__':
    main()
