"""Bind prior COD2/T36 offline outcomes to current release and candidate members."""

from collections import Counter
from hashlib import file_digest, sha256, sha512
from io import BytesIO
import json
from pathlib import PurePosixPath
from zipfile import ZipFile

from check_suanni_renderer_input import replay as replay_renderer
from deadline_loot_inputs import body_hash, checked, expect
from release_program import read_decoder
from run_fixture import AUDIT, JAR_SHA, PARSER, ROOT, pin
from verify_sweep_guard_merge import method_delta, normalized_methods


MEMBER = 'overrides/mods/dynasty-1.4.0.jar'
PRIOR = AUDIT / 'resume-20261204/cod2-t36-program-replay.json'
PRIOR_SHA = '08b7b2c3bf3d0712b6bcdbf547cf9943cb14619519e9e2fd6487883b55baa0f0'
CF_LOCK = ROOT / 'tools/art/curseforge.lock.json'
CF_LOCK_SHA = '04a0296c3ebe103907b88e81499e3a1bccad60bde0b85ac3e77812bfc997719e'
CF_REPORT = ROOT / 'dist/dynasty-modpack-1.4.0.validation.json'
RELEASES = {
    'modrinth_public': ('dist/dynasty-1.4.0-modrinth.mrpack',
                       '6dafd12934c9ff0a3c13fe65922cf4b5d81f921e52e3618a378af0a1d6d9d302'),
    'local_complete': ('dist/dynasty-1.4.0.mrpack',
                       '711e7ded2cec737de8a29238cff7c994f95336da38b0d48a0e39b9b662907491'),
    'curseforge': ('dist/dynasty-modpack-1.4.0.zip',
                   '7ace670973ea92df757821fc9ea649427e8e5a0fd3ff9d4258a36a26bb0424df'),
}
CANDIDATES = {
    'isolated_november_core': ('build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar',
                              '6af93944a9059913213977218430a875a80b5087e62dcd0645d3774bafa4e3fa'),
    'tianyun_december_core': ('build/tianyun-banner/core/libs/dynasty-1.4.0.jar',
                             '9be232d5bd085dd6b5338568d4aad73014cdeaa4d01c3319308f76cbccb5e7ae'),
    'tianyun_complete': ('build/tianyun-banner/Dynasty-1.4.0-天运镖局.mrpack',
                         'e0ed3907392c44c7c2cd7c47900c4edff02caf0ba156ec2e37951f9047205a89'),
    'tianyun_compact': ('build/tianyun-banner/Dynasty-1.4.0-天运镖局-无损精简.mrpack',
                        'e3e42bf93fe82b1d92f0158d4698ad9cf931e1291e374b33e7d0e97789ea9df7'),
}
COMPACT_CORE_SHA = '3848f8e4b68e5eaace088e48609fa5f9bddd5ba34ed8d60f3612d1169e3096c8'
DEFAULT_CORE = ROOT / 'build/libs/dynasty-1.4.0.jar'
DYNASTY = 'com/dynasty/'
ELITE = 'blueprint/elite/'
CLASSES = {
    'mercury': ['dungeon/' + name for name in (
        'DungeonMechanismBlock', 'DungeonMechanismBlockEntity', 'DungeonRoomController', 'DungeonStateStore',
        'DungeonMechanism', 'DungeonContent', 'DungeonHazard', 'DungeonTrapProfile', 'ChenshaMercuryMoat',
        'ChenshaEnvironment', 'ChenshaPiece', 'ChenshaStructure', 'WangsiLoop', 'WangsiSluice',
        'client/DungeonMechanismRenderer')],
    'yasha': [ELITE + name for name in ('TideYasha', 'TideVortex', 'client/TideYashaRenderer')],
    'suanni': [ELITE + name for name in ('BronzeSuanni', 'SuanniEffect', 'client/BronzeSuanniRenderer')],
    'shared_elite': [ELITE + 'EliteContent', 'blueprint/BlueprintVisualEvent', 'blueprint/combat/AttackState',
                     'blueprint/combat/TimedAttack', 'blueprint/combat/CombatGeometry',
                     'blueprint/combat/SkillDefinition'],
}
ASSET_TAGS = {
    'mercury': ('chensha', 'shootable_beast_eye', 'seal_door', 'dungeon_core', 'mercury_channel'),
    'yasha': ('fubo_xunhai_yecha', 'yasha_tidal_vortex'),
    'suanni': ('zhenmu_suanni_tonghou', 'suanni_fixed_flame_jet', 'suanni_ground_fire_crack'),
}
DEPENDENCIES = ('radium-', 'geckolib-', 'embeddium-', 'oculus-')
VANILLA_BLOCKS = ('end_portal_frame_eye', 'polished_deepslate', 'stone', 'stone_slab', 'cobblestone_wall')


def unique_files(archive):
    names = [row.filename for row in archive.infolist() if not row.is_dir()]
    expect(len(set(names)) == len(names), 'Ambiguous archive members')
    return names


def scoped(core):
    groups = {name: {} for name in CLASSES}
    for path in unique_files(core):
        for group, owners in CLASSES.items():
            if any(path == DYNASTY + owner + '.class' or path.startswith(DYNASTY + owner + '$')
                   and path.endswith('.class') for owner in owners):
                groups[group][path] = core.read(path)
            tags = ASSET_TAGS.get(group, ())
            if path.startswith(('assets/dynasty/', 'data/dynasty/')) and any(tag in path for tag in tags):
                groups[group][path] = core.read(path)
    return groups


def classify(path, left, right):
    if left is None or right is None:
        return {'status': 'added' if left is None else 'removed'}
    if left == right:
        return {'status': 'byte_identical'}
    if path.endswith('.png'):
        from PIL import Image

        with Image.open(BytesIO(left)) as original, Image.open(BytesIO(right)) as candidate:
            if (original.mode, original.size, original.tobytes()) == (
                    candidate.mode, candidate.size, candidate.tobytes()):
                return {'status': 'pixel_identical_encoding_changed', 'mode': original.mode, 'size': original.size}
    if path.endswith('.class'):
        decoder = read_decoder(PARSER)
        return {'status': 'class_changed', 'method_instruction_delta': method_delta(
            normalized_methods(decoder, left), normalized_methods(decoder, right))}
    return {'status': 'resource_changed'}


def compare(baseline, candidate):
    result = {}
    for group, before in baseline.items():
        after = candidate[group]
        selected, changes = {}, {}
        for path in sorted(before.keys() | after.keys()):
            left, right = before.get(path), after.get(path)
            status = classify(path, left, right)
            selected[path] = status['status']
            if status['status'] != 'byte_identical':
                changes[path] = status | {
                    'release_sha256': body_hash(left) if left is not None else None,
                    'candidate_sha256': body_hash(right) if right is not None else None,
                    'candidate_bytes': len(right) if right is not None else None,
                    'release_bytes': len(left) if left is not None else None,
                }
        result[group] = {'counts': dict(sorted(Counter(selected.values()).items())),
                         'class_bytes_identical': all(status == 'byte_identical'
                                                      for name, status in selected.items() if name.endswith('.class')),
                         'differences': changes}
    return result


def dependency(name):
    return next((tag.removesuffix('-') for tag in DEPENDENCIES if name.startswith(tag)), None)


def pack_details(archive, names, path, lock):
    deps = {}
    if path.suffix == '.mrpack':
        index = json.loads(archive.read('modrinth.index.json'))
        versions = index['dependencies']
        shaders = {}
        for row in index['files']:
            file = PurePosixPath(row['path'])
            if file.parent == PurePosixPath('shaderpacks'):
                shaders[file.name] = row['hashes']
            elif file.parent == PurePosixPath('mods') and (key := dependency(file.name)):
                expect(key not in deps, f'Duplicate dependency {key}')
                deps[key] = {'kind': 'indexed', 'path': row['path'], 'sha512': row['hashes']['sha512'],
                             'environment': row.get('env')}
    else:
        manifest = json.loads(archive.read('manifest.json'))
        [primary] = [row['id'] for row in manifest['minecraft']['modLoaders'] if row['primary']]
        versions = {'minecraft': manifest['minecraft']['version'], 'forge': primary.removeprefix('forge-')}
        shaders = {}
        locked = {(row['projectID'], row['fileID']): row for row in lock['files'] if row['kind'] == 'curseforge'}
        for row in manifest['files']:
            item = locked.get((row['projectID'], row['fileID']))
            if item and (key := dependency(item['filename'])):
                expect(key not in deps, f'Duplicate dependency {key}')
                deps[key] = {'kind': 'curseforge_locked_download', 'path': item['filename'],
                             'project_id': row['projectID'], 'file_id': row['fileID'], 'required': row['required'],
                             'sha512': item['hashes']['sha512']}

    for name in names:
        file = PurePosixPath(name)
        if file.parent == PurePosixPath('overrides/mods') and (key := dependency(file.name)):
            expect(key not in deps, f'Duplicate dependency {key}')
            data = archive.read(name)
            deps[key] = {'kind': 'embedded', 'path': name, 'sha256': body_hash(data),
                         'sha512': sha512(data).hexdigest()}
    options = 'overrides/config/oculus.properties'
    return {'versions': versions, 'dependencies': deps, 'shader_downloads': shaders,
            'shader_options': archive.read(options).decode().splitlines() if options in names else None}


def resource_overrides(archive, names, scope):
    result = {}
    for name in names:
        if name.startswith('overrides/resourcepacks/') and name.endswith('.zip'):
            data = archive.read(name)
            with ZipFile(BytesIO(data)) as pack:
                entries = unique_files(pack)
                result[name] = {'sha256': body_hash(data), 'matches': sorted(scope.intersection(entries)),
                                'vanilla_fixture_block_assets': sorted(path for path in entries
                                    if path.startswith('assets/minecraft/')
                                    and PurePosixPath(path).stem in VANILLA_BLOCKS)}
    return result


def read_artifact(spec, lock, *, include_core, scope=()):
    relative, digest = spec
    path = checked(ROOT / relative, digest)
    if path.suffix == '.jar':
        with ZipFile(path) as jar:
            return {'path': relative, 'sha256': digest, 'bytes': path.stat().st_size, 'core_sha256': digest}, scoped(jar)
    with ZipFile(path) as archive:
        names = unique_files(archive)
        expect(MEMBER in names, f'Missing canonical Dynasty core in {relative}')
        jar_paths = ('mods/', 'client-overrides/mods/', 'server-overrides/mods/')
        base = PurePosixPath(MEMBER).name
        expect(all(prefix + base not in names for prefix in jar_paths), f'Alternate core path in {relative}')
        with archive.open(MEMBER) as stream:
            core_sha = file_digest(stream, 'sha256').hexdigest()
        payload = None
        if include_core:
            with archive.open(MEMBER) as stream:
                # The inner ZIP directory is near the end of the compressed member.
                # Limit each forward seek's discard buffer on CPython's ZipExtFile.
                if hasattr(stream, 'MAX_SEEK_READ'):
                    stream.MAX_SEEK_READ = 1 << 20
                with ZipFile(stream) as jar:
                    payload = scoped(jar)
        details = pack_details(archive, names, path, lock)
        overlays = resource_overrides(archive, names, set(scope) | {
            member for group in (payload or {}).values() for member in group if member.startswith('assets/')})
    return {'path': relative, 'sha256': digest, 'bytes': path.stat().st_size, 'core_sha256': core_sha,
            'pack': details, 'resource_pack_slots': overlays}, payload


def confirm_prior_members(prior, baseline):
    for group, owners in CLASSES.items():
        expect(all(DYNASTY + owner + '.class' in baseline[group] for owner in owners),
               f'Prior released baseline lacks required {group} classes')
    releases = prior['cod2_mercury']['report']['inputs']['release']
    mercury = {k: body_hash(v) for k, v in baseline['mercury'].items()}
    expect(releases['jar_sha256'] == JAR_SHA and all(mercury[k] == v for k, v in releases['classes'].items()),
           'Prior Mercury result used different classes')
    yasha = prior['t36_yasha']['report']['input']
    expect(yasha['jar_sha256'] == JAR_SHA and yasha['tide_yasha_class_sha256'] == body_hash(
        baseline['yasha'][DYNASTY + ELITE + 'TideYasha.class']), 'Prior Yasha result used different classes')
    suanni = prior['t36_suanni']['report']['input']
    expect(suanni['release']['jar_sha256'] == JAR_SHA and all(
        body_hash(baseline['suanni'][name + '.class']) == digest for name, digest in suanni['classes'].items()
        if name.startswith(DYNASTY)), 'Prior Suanni result used different classes')


def main():
    prior = json.loads(checked(PRIOR, PRIOR_SHA).read_text())
    lock = json.loads(checked(CF_LOCK, CF_LOCK_SHA).read_text())
    base, baseline = read_artifact(RELEASES['modrinth_public'], lock, include_core=True)
    confirm_prior_members(prior, baseline)
    scope = {entry for group in baseline.values() for entry in group if entry.startswith('assets/')}
    distributions = {'modrinth_public': base}
    for name, spec in RELEASES.items():
        if name != 'modrinth_public':
            distributions[name], _ = read_artifact(spec, lock, include_core=False, scope=scope)
    expect({row['core_sha256'] for row in distributions.values()} == {JAR_SHA}, 'Released cores diverged')
    candidates = {}
    for name, spec in CANDIDATES.items():
        status, payload = read_artifact(spec, lock, include_core=True, scope=scope)
        candidates[name] = status | {'groups': compare(baseline, payload)}
    expect(candidates['tianyun_complete']['core_sha256'] == candidates['tianyun_december_core']['core_sha256']
           and candidates['tianyun_compact']['core_sha256'] == COMPACT_CORE_SHA, 'Candidate core binding changed')

    wrapped = distributions | {name: candidate for name, candidate in candidates.items() if 'pack' in candidate}
    expected_versions = {'minecraft': '1.20.1', 'forge': '47.4.10'}
    expect(all(row['pack']['versions'] == expected_versions for row in wrapped.values()), 'Pack platform drift')
    dependency_digest = {name: {key: row['sha512'] for key, row in wrapper['pack']['dependencies'].items()}
                         for name, wrapper in wrapped.items()}
    historical_cf = json.loads(CF_REPORT.read_text())
    sources = [pin(checked(ROOT / record['path'], record['sha256'])) | {'lines': record['lines']}
               for record in prior['source_locations']]
    research = [pin(checked(ROOT / record['path'], record['sha256'])) for record in prior['research']]
    prior_groups = {'cod2_mercury': ('mercury',), 't36_yasha': ('yasha', 'shared_elite'),
                    't36_suanni': ('suanni', 'shared_elite')}
    retest = {}
    for label, groups in prior_groups.items():
        earlier = prior[label]['report']
        retest[label] = {'production_fix_gate_met_at_pinned_review': earlier['production_fix_gate_met'],
                         'previous_result_counts': prior[label]['counts'], 'native_pending': earlier['native_pending'],
                         'candidate_scope_bytes_match': {name: all(not candidate['groups'][grp]['differences'] for grp in groups)
                                                         for name, candidate in candidates.items()}}
    renderer = replay_renderer(baseline['suanni'], prior['t36_suanni']['report']['results'])
    renderer['candidate_renderer_bytes_match'] = {
        name: not any(entry.endswith('.class') for entry in row['groups']['suanni']['differences'])
        for name, row in candidates.items()}
    print(json.dumps({
        'scope': 'COD2-DUN-01 and T36 393/451 release/candidate behavior inputs',
        'prior': pin(PRIOR), 'scoped_sources': sources, 'research': research, 'distributions': distributions,
        'default_build_input': pin(checked(DEFAULT_CORE, JAR_SHA)),
        'candidates': candidates, 'dependency_sha512_by_carrier': dependency_digest,
        'release_members': {group: {entry: {'sha256': body_hash(data), 'bytes': len(data)}
                                    for entry, data in sorted(members.items())} for group, members in baseline.items()},
        'curseforge_download_evidence': {'lock': pin(CF_LOCK), 'older_validation_receipt': pin(CF_REPORT),
                                         'receipt_binds_current_wrapper': historical_cf['sha256'] == distributions['curseforge']['sha256']},
        'earlier_offline_controls': retest,
        'replayed_prior_cases': 0,
        'new_suanni_renderer_scale_and_culling': renderer,
        'new_game_starts': 0, 'new_java_starts': 0, 'production_writes': 0,
        'limits': ['Class and resource binding can carry prior offline controls to identical inputs.',
                   'Indexed and CurseForge download hashes describe pinned metadata. No downloads or runtime classpath were observed.',
                   'Packaged resource-pack shadow checks cover selected assets only. Shader rendering, client tracking and live geometry remain open.'],
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
