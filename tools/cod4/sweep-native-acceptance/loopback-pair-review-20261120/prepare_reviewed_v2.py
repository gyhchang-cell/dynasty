"""Materialize the independently reviewed sweeplb02 inputs. Preparation only."""
from hashlib import sha256
from pathlib import Path, PurePosixPath
import stat
import sys

import prepare_loopback_pair as prior
import snapshot_prepare_binding_v2 as v2


SNAPSHOT_SHA256 = 'd2c6a39f83eb04074e00325e9edf3ee2872e5f06d34518cbe60bc9e405603672'
ATTEMPT = prior.AUDIT_DIR / 'sweeplb02-v2'


def file_under(base, relative):
    path = PurePosixPath(relative)
    prior.require(not path.is_absolute() and bool(path.parts) and '..' not in path.parts,
                  f'Unexpected relative input: {relative}')
    return base / path


def read_argv(review):
    _, delta = prior.obtain_input_bindings()
    argv, scratch, profile = prior.commands(v2.NEW_ROOT, delta)
    for role, args in argv.items():
        prior.require(args.count('--assetsDir') == 1 and args.count('--assetIndex') == 1, 'Invalid asset flags')
        i = args.index('--assetsDir') + 1
        prior.require(args[i] == str(v2.PUBLIC_ASSETS), 'Unexpected metadata asset base')
        args[i] = review['read_only_asset_input']['root']
        expected = review['roles'][role]
        prior.require(v2.hash_json(args) == expected['candidate_argv_sha256'], f'{role} argv no longer matches the review')
        prior.require(scratch[role] == expected['private_native_scratch'], f'{role} native scratch changed')
    return argv, scratch, profile


def file_evidence(role, target, digest, source=None):
    st = target.lstat()
    prior.require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, f'Nonprivate role file: {target}')
    row = {'role': role, 'path': str(target.relative_to(v2.NEW_ROOT / role)), 'sha256': digest,
           'bytes': st.st_size, 'device': st.st_dev, 'inode': st.st_ino, 'links': st.st_nlink}
    if source is not None:
        old = source.lstat()
        prior.require(stat.S_ISREG(old.st_mode) and old.st_dev == st.st_dev and old.st_ino != st.st_ino,
                      f'Clone inode/volume mismatch: {target}')
        row['clone_source'] = {'path': str(source.relative_to(prior.ROOT)), 'device': old.st_dev, 'inode': old.st_ino}
    return row


def clone_pair(review, scratch, cloner, stats):
    root = v2.NEW_ROOT
    prior.require(not prior.BASE.exists() and not prior.BASE.is_symlink(), 'Private base already exists')
    prior.canonical(prior.BASE.parent)
    prior.BASE.mkdir(mode=0o700)
    root.mkdir(mode=0o700)
    bridge = root / 'bridge'
    bridge.mkdir(mode=0o700)
    layout = review['expected_role_files']
    replacements = {f'mods/{Path(item["path"]).name}': prior.ROOT / item['path']
                    for item in review['artifact_inputs'].values()}
    prior.require(len(replacements) == 4, 'Unexpected artifact count')
    world = review['world_manifest']['files']
    observed = {}
    for role in ('host', 'peer'):
        instance = root / role
        for directory in (instance, root / (role + '-evidence'), Path(scratch[role])):
            directory.mkdir(mode=0o700)
        for relative, digest in layout.items():
            target = file_under(instance, relative)
            if relative in prior.TRANSACTION_FILES:
                data = prior.TRANSACTION_FILES[relative]
                prior.require(sha256(data).hexdigest() == digest, f'Generated input changed: {relative}')
                target.parent.mkdir(parents=True, exist_ok=True)
                prior.canonical(target.parent)
                prior.write_new(target, data)
                stats.append(file_evidence(role, target, digest))
            else:
                source = replacements.get(relative, file_under(prior.ROOT / 'modpack', relative))
                cloner.file(source, target, digest)
                stats.append(file_evidence(role, target, digest, source))
        expected = dict(layout)
        if role == 'host':
            for relative, digest in world.items():
                source = file_under(prior.WORLD, relative)
                target = file_under(instance / 'saves/sweep-world', relative)
                cloner.file(source, target, digest)
                stats.append(file_evidence(role, target, digest, source))
                expected['saves/sweep-world/' + relative] = digest
        observed[role] = prior.manifest(instance)
        prior.require(observed[role] == expected, f'{role} private tree differs from plan')
    identities = {(row['device'], row['inode']) for row in stats}
    prior.require(len(stats) == len(identities) == 311 and len(cloner.cloned) == 305, 'Role count or inode collision')
    prior.require(not any(bridge.iterdir()) and not (root / 'peer/saves').exists(), 'Unexpected bridge entries or peer saves')
    return observed


def finalize(review, argv, scratch, stats, observed, profile, apfs):
    root = v2.NEW_ROOT
    prior.obtain_input_bindings()
    proposal = prior.read(v2.PROPOSAL)
    files, trees = v2.bind_runtime(proposal)
    prior.require(files == review['runtime_files_without_public_assets'] and trees == review['runtime_trees'],
                  'Runtime changed after the clones')
    prior.require(v2.bind_assets(proposal, profile) == review['read_only_asset_input'], 'Private assets changed after the clones')
    for role in ('host', 'peer'):
        prior.require(not any(Path(scratch[role]).iterdir()) and not any((root / (role + '-evidence')).iterdir()),
                      f'{role} output is not pristine')
    artifacts = {role: row['sha256'] for role, row in review['artifact_inputs'].items()}
    role_data = review['world_manifest']['role_data']
    plan = {'run': root.name, 'private_root': str(root), 'host_instance': str(root / 'host'), 'peer_instance': str(root / 'peer'),
            'host_output': str(root / 'host-evidence'), 'peer_output': str(root / 'peer-evidence'),
            'host_uuid': role_data['host']['uuid'], 'peer_uuid': role_data['peer']['uuid'],
            'saved_world': 'sweep-world', 'bootstrap_existing_world': True, 'qa_sha256': artifacts['qa'],
            'driver_sha256': artifacts['driver'], 'production_sha256': artifacts['production']}
    inode_path = ATTEMPT / 'role-file-inodes.json'
    prior.write_new(inode_path, prior.json_bytes(stats))
    plan_path = root / 'bridge/plan.json'
    prior.write_new(plan_path, prior.json_bytes(plan))
    plan_hash = prior.hash_file(plan_path)
    prior.write_new(root / 'sweep-driver-private.json', prior.json_bytes({'run': root.name, 'plan_sha256': plan_hash}))
    layout = review['expected_role_files']
    receipt = {
        'status': 'PREPARED_ONLY_NOT_REVIEWED_OR_RUNTIME_READY', 'schema': 'sweep-loopback-prepared-inputs-v2', 'run': root.name,
        'v2_snapshot': prior.binding(v2.OUTPUT), 'preparation_source': prior.binding(Path(__file__).resolve()),
        'source_own_world': str(prior.WORLD), 'source_files_sha256': review['world_manifest']['files'],
        'production_source_folders_sha256': review['production_manifest'], 'artifact_sha256': artifacts,
        'input_files_sha256': {role: layout for role in ('host', 'peer')}, 'private_complete_role_files_sha256': observed,
        'plan_sha256': plan_hash, 'argv': argv, 'native_scratch': scratch,
        'cwd': {role: str(root / role) for role in ('host', 'peer')},
        'runtime_files_sha256': files, 'runtime_trees_sha256': trees,
        'private_asset_input': {k: v for k, v in review['read_only_asset_input'].items() if k != 'manifest'},
        'apfs_device': apfs, 'clone_count': 305, 'role_files_total': 311,
        'role_file_inode_evidence': prior.binding(inode_path), 'no_hardlinks': True,
        'game_started': False, 'listener_operations': 0, 'runtime_ready': False,
    }
    prior.write_new(root / 'prepared-inputs.json', prior.json_bytes(receipt))


def main():
    sys.addaudithook(v2.prohibit_public_asset_open)
    prior.canonical(prior.AUDIT_DIR.parent)
    prior.AUDIT_DIR.mkdir(exist_ok=True)
    prior.canonical(prior.AUDIT_DIR)
    ATTEMPT.mkdir(mode=0o700)
    root = v2.NEW_ROOT
    status = {'status': 'PREFLIGHT', 'run': root.name, 'stage': 'recheck reviewed inputs', 'game_started': False,
              'listener_operations': 0, 'runtime_ready': False, 'old_marker_access': 0}
    cloner = None
    stats = []
    try:
        v2.same_payload(v2.OUTPUT, SNAPSHOT_SHA256)
        review = prior.read(v2.OUTPUT)
        prior.require(v2.snapshot() == review, 'Actual input snapshot differs from the independently reviewed v2')
        apfs = prior.local_preflight()
        status['apfs_device'] = apfs
        argv, scratch, profile = read_argv(review)
        status['stage'] = 'clone role inputs'
        cloner = prior.Cloner()
        observed = clone_pair(review, scratch, cloner, stats)
        status['stage'] = 'recheck and write preparation receipt'
        finalize(review, argv, scratch, stats, observed, profile, apfs)
        status['status'] = 'PREPARED_ONLY_NOT_REVIEWED_OR_RUNTIME_READY'
        status['prepared_inputs'] = prior.binding(root / 'prepared-inputs.json')
    except Exception as error:
        status['status'] = 'PREPARATION_REFUSED_OR_ABORTED'
        status['failure'] = repr(error)
        if stats and not (ATTEMPT / 'role-file-inodes.json').exists():
            prior.write_new(ATTEMPT / 'partial-file-inodes.json', prior.json_bytes(stats))
    finally:
        status['clone_count'] = len(cloner.cloned) if cloner else 0
        status['verified_role_file_count'] = len(stats)
        status['private_run_exists'] = root.exists()
        status_file = ATTEMPT / 'result.json'
        prior.write_new(status_file, prior.json_bytes(status))
        print(status['status'], status_file.relative_to(prior.ROOT))
    return int(status['status'] != 'PREPARED_ONLY_NOT_REVIEWED_OR_RUNTIME_READY')


if __name__ == '__main__':
    raise SystemExit(main())
