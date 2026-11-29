"""Review existing asset and runtime inputs without admitting a preparation."""
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re

from prepare_loopback_pair import (AUDIT_DIR, BASE, MC, OLD, ROOT, SWEEP, binding, canonical, commands,
                                   hash_file, json_bytes, manifest, obtain_input_bindings, read, runtime_inputs, write_new)


ASSET_RECEIPT = SWEEP.parent / 'legacy-native-acceptance/coordinator-private-official-assets-preparation-20261109.json'
ASSET_ROOT = ROOT / 'build/cod4-legacy-native-20261102/assets-official-5-20261109'
FAILED = AUDIT_DIR / 'sweeplb01/preflight.json'
OUTPUT = SWEEP / 'loopback-pair-runtime-delta-20261120.json'


def verify_assets(profile):
    receipt = read(ASSET_RECEIPT)
    require_root = canonical(ASSET_ROOT)
    assert str(require_root) == receipt['root'] and require_root.is_relative_to(ROOT / 'build')
    actual = manifest(ASSET_ROOT)
    assert actual == receipt['files'] and len(actual) == 3576
    asset = read(profile)['assetIndex']
    assert asset['id'] == '5' and asset['url'] == receipt['official_url']
    index = ASSET_ROOT / 'indexes' / (asset['id'] + '.json')
    data = index.read_bytes()
    assert sha1(data).hexdigest() == asset['sha1'] == receipt['official_source']['sha1']
    assert len(data) == asset['size']
    sizes = {}
    all_entries = json.loads(data)['objects']
    for item in all_entries.values():
        digest = item['hash']
        assert re.fullmatch(r'[a-f0-9]{40}', digest)
        assert sizes.setdefault(digest, item['size']) == item['size']
    relative_objects = {f'objects/{digest[:2]}/{digest}' for digest in sizes}
    assert set(actual) == {'indexes/5.json'} | relative_objects
    for digest, expected_size in sizes.items():
        payload = (ASSET_ROOT / 'objects' / digest[:2] / digest).read_bytes()
        assert len(payload) == expected_size and sha1(payload).hexdigest() == digest
    return {'root': str(ASSET_ROOT), 'prior_asset_receipt': binding(ASSET_RECEIPT), 'index': binding(index),
            'declared_sha1': asset['sha1'], 'logical_entries': len(all_entries), 'unique_objects': len(sizes),
            'file_count': len(actual), 'sum_unique_object_bytes': sum(sizes.values()), 'matches_current_profile': True}


def check():
    assert not BASE.exists() and not BASE.is_symlink()
    failed = read(FAILED)
    assert failed['status'] == 'PREPARE_REFUSED_OR_ABORTED' and not failed['private_run_exists'] and failed['clones_created'] == 0
    _, delta = obtain_input_bindings()
    # Identical virtual roots verify the refused observation, while the local-assets
    # candidate is emitted as hashes only and never passed to the preparation function.
    argv, scratch, profile = commands(BASE / 'sweeplb01', delta)
    assert {r: sha256(json_bytes(args)).hexdigest() for r, args in argv.items()} == failed['argv_sha256']
    runtime = runtime_inputs(profile)
    assert runtime == failed['runtime'], 'Inputs changed since refused preflight'
    old = read(OLD)['snapshot']
    library_root = MC / 'libraries'
    extras = runtime['tree_mismatches'][str(library_root)]
    assert not extras['changed'] and not extras['removed']
    extra_files = {str(library_root / path): runtime['trees'][str(library_root)][path] for path in extras['added']}
    assets = verify_assets(profile)
    link = {}
    for role, args in argv.items():
        split = {}
        for flag in ('-cp', '-p'):
            assert args.count(flag) == 1
            paths = [str(canonical(Path(p))) for p in args[args.index(flag) + 1].split(os.pathsep)]
            assert len(paths) == len(set(paths))
            split[flag] = {p: hash_file(Path(p)) for p in paths}
            assert all(old['runtime_files_sha256'][p] == v == runtime['files'][p] for p, v in split[flag].items())
        path_set = set(split['-cp']) | set(split['-p'])
        assert not path_set & set(extra_files)
        assert args.count('--assetsDir') == 1 and args[args.index('--assetsDir') + 1] == str(MC / 'assets')
        assert args[args.index('--assetIndex') + 1] == '5'
        proposed = list(args)
        proposed[args.index('--assetsDir') + 1] = str(ASSET_ROOT)
        link[role] = {'classpath': split['-cp'], 'modulepath': split['-p'], 'union_files': len(path_set),
                      'extra_library_files_used_explicitly': [], 'review_candidate_argv_sha256': sha256(json_bytes(proposed)).hexdigest(),
                      'writable_private_scratch': scratch[role]}
    assert link['host']['classpath'] == link['peer']['classpath'] and link['host']['modulepath'] == link['peer']['modulepath']
    report = {'status': 'RUNTIME_DELTA_CANDIDATE_REVIEW_ONLY_NO_PREPARE_ADMISSION', 'refused_preflight': binding(FAILED),
              'profile': {'path': str(profile), 'sha256': hash_file(profile), 'index_id': '5'},
              'private_assets': assets, 'proposed_single_asset_parameter_change': {'from': str(MC / 'assets'), 'to': str(ASSET_ROOT)},
              'roles': link, 'additional_library_files': extra_files,
              'full_current_library_tree_sha256': sha256(json_bytes(runtime['trees'][str(library_root)])).hexdigest(),
              'preexisting_runtime_library_files_unchanged': True,
              'runtime_input_receipt': binding(Path(__file__).with_name('prepare_loopback_pair.py')),
              'actual_library_directory_still_shared': True,
              'needs_independent_current_binding': ['Exact private assets root and forgeclient asset flag delta',
                   'Current full library tree with additions despite no explicit -cp/-p intersection',
                   'Role scratch paths and fresh prepare-only acceptance'],
              'private_run_created': False, 'clones_created': 0, 'game_starts': 0,
              'listener_operations': 0, 'old_ready_or_markers_read_or_written': 0}
    try:
        write_new(OUTPUT, json_bytes(report))
    except FileExistsError:
        assert read(OUTPUT) == report, 'Stored candidate review differs from current inputs'
    print('private assets:', assets['file_count'], 'validated files')
    print('per role:', len(link['host']['classpath']), 'classpath,', len(link['host']['modulepath']), 'modulepath,',
          link['host']['union_files'], 'unique; extra libraries explicitly referenced:', 0)
    print(OUTPUT.relative_to(ROOT), hash_file(OUTPUT))


if __name__ == '__main__':
    check()
