"""Read original native meshes without treating separate fixtures as a contiguous walk."""
import csv
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parents[1]
sys.path.insert(0, str(AUDIT / 'resume-20261203/cod1-marsh-procession-body'))
from evidence import REBUILD, RELEASE, ROOT, digest, lookup, read, reference

ART = ROOT / 'docs/art/guard-proportion-v3'
ARCHIVE = ART / 'native/guard-proportion-final-02'
QA = ROOT / 'tools/art/secondary-cuboid/qa/com/dynasty/client'
CHARACTER = 'com/dynasty/client/character/'
VIEWS = ((19, 'front'), (20, '45'), (21, 'side'), (22, 'back'))


def mean(points):
    return tuple(sum(values) / len(values) for values in zip(*points))


def foot(mesh, side):
    boot = next(c for c in mesh['cubes'] if c['joint'] == f'{side}_foot' and c['index'] == 0)
    vertices = boot['vertices']
    # The base box has anatomical toe at local -Z (its decorative cap is further -Z).
    # GuardStyleProof enumerates vertices in X, Y, Z order; local +Y is down.
    toe = mean([vertices[i] for i in (2, 6)])
    heel = mean([vertices[i] for i in (3, 7)])
    vector = tuple(t - h for t, h in zip(toe, heel))
    return {
        'sole_toe': toe, 'sole_heel': heel, 'boot_center': mean(vertices),
        'toe_down_from_heel': vector[1],
        'toe_down_pitch_degrees': math.degrees(math.atan2(vector[1], math.hypot(vector[0], vector[2]))),
        'lowest_sole_y_model_down': max(toe[1], heel[1]),
    }


def frames(directory):
    baseline_mesh = directory / '17-mesh.json'
    baseline = None
    if baseline_mesh.exists():
        standing = read(baseline_mesh)
        baseline = {'source': reference(baseline_mesh),
                    'feet': {side: foot(standing, side) for side in ('left', 'right')}}
    rows = []
    for stage, view in VIEWS:
        mesh = directory / f'{stage}-mesh.json'
        state = directory / f'{stage}-state.json'
        server = directory / f'{stage}-server-t80.json'
        png = directory / f'{stage}-live-walk-{view}.png'
        state_row = read(state)
        server_row = read(server)
        assert state_row['serverMovement'] == [server_row]
        assert len(server_row['entities']) == 1 and not state_row['noAi']
        entity = server_row['entities'][0]
        assert set(state_row['actualKneeRange']) == {str(entity['id'])}
        assert state_row['renderedCountMin'] == state_row['renderedCountMax'] == 1
        assert state_row['mainHand'] == '1 crossbow'
        joints = {side: foot(read(mesh), side) for side in ('left', 'right')}
        if baseline:
            for side, joint in joints.items():
                joint['change_in_lowest_sole_down_vs_standing'] = (
                    joint['lowest_sole_y_model_down'] - baseline['feet'][side]['lowest_sole_y_model_down'])
        left, right = (joints[side]['boot_center'] for side in ('left','right'))
        yaw = state_row['bodyYaw']
        rows.append({
            'stage': stage, 'fixture_entity_id': entity['id'], 'view': view, 'body_yaw_raw_deg': yaw,
            'body_yaw_normalized_deg': (yaw + 180) % 360 - 180, 'feet': joints,
            'longitudinal_boot_separation_blocks': abs(left[2] - right[2]),
            'width_between_boot_centers_blocks': abs(left[0] - right[0]),
            'actual_right_knee_range_rad_not_frame_specific': next(iter(state_row['actualKneeRange'].values())),
            'first_original_server_sample': server_row,
            'original_files': [reference(p) for p in (mesh, state, server, png)],
        })
    return baseline, rows


def collect():
    old_manifest = ARCHIVE / 'runtime-manifest.json'
    frozen = lookup(old_manifest)
    files = ('DynastyCharacterModel', 'DynastyCharacterRenderer')
    release_checks = {}
    production = ROOT / 'build/libs/dynasty-1.4.0.jar'
    old_source = {v['path']: v['sha256'] for v in read(ART / 'primary-sync.json')['files']}
    with ZipFile(RELEASE) as installed, ZipFile(REBUILD) as rebuilt, ZipFile(production) as packed:
        for name in files:
            source = ROOT / f'src/main/java/{CHARACTER}{name}.java'
            member = f'{CHARACTER}{name}.class'
            local = reference(source)
            assert old_source[local['path']] == local['sha256']
            sha = digest(installed.read(member))
            assert sha == digest(rebuilt.read(member)) == digest(packed.read(member))
            release_checks[member] = {'historical_dev_class': frozen[member], 'current_packed_class': sha,
                                      'same_source_as_original_publication': local}
    baseline, rows = frames(ARCHIVE)
    controls = {}
    for folder in (ARCHIVE.parent / 'guard-proportion-final-01',
                   ROOT / 'docs/art/guard-style-v2/native/guard-style-final-03'):
        manifest = folder / 'runtime-manifest.json'
        bindings = lookup(manifest)
        control_base, control_rows = frames(folder)
        controls[folder.name] = {
            'original_runtime_manifest': reference(manifest),
            'original_model_class': bindings[f'{CHARACTER}DynastyCharacterModel.class'],
            'stationary_control': control_base,
            'original_close_frames': control_rows,
        }
    first_control = controls['guard-proportion-final-01']['original_close_frames']
    front, side = (first_control[i]['original_files'][0] for i in (0, 2))
    assert front['sha256'] == side['sha256']
    assert first_control[0]['fixture_entity_id'] != first_control[2]['fixture_entity_id']
    assert len({r['fixture_entity_id'] for r in rows}) == len(rows)
    assert len({r['body_yaw_normalized_deg'] for r in rows}) == 1
    assert all(.22 < r['longitudinal_boot_separation_blocks'] < .48 for r in rows)
    # Only ordinal navigation checkpoints are keyed to the same eighteen numeric IDs.
    groups = [read(ARCHIVE / f'18-server-t{age}.json') for age in (80, 150, 300)]
    per_stage = [{r['id']: r for r in group['entities']} for group in groups]
    assert all(set(group) == set(per_stage[0]) for group in per_stage)
    segments = []
    for i, (a,b) in enumerate(zip(per_stage, per_stage[1:])):
        for actor in sorted(a):
            p, q = (v[actor]['position'] for v in (a,b))
            dx,dz = q[0]-p[0],q[2]-p[2]
            segments.append({'from_settled': groups[i]['settled'], 'to_settled': groups[i+1]['settled'],
                             'fixture_entity_id': actor, 'displacement': [dx,dz],
                             'trajectory_heading_deg': math.degrees(math.atan2(-dx,dz)),
                             'navigation_done_at_end': b[actor]['navigationDone']})
    return {
        'binding': release_checks, 'original_runtime_manifest': reference(old_manifest),
        'qa_sources': [reference(QA / name) for name in ('GuardProportionClientQa.java', 'GuardStyleProof.java')],
        'guard_stationary_control': baseline,
        'four_original_close_frames': rows,
        'comparison_with_earlier_body_classes': controls,
        'same_model_pose_hash_in_two_independent_earlier_views': front['sha256'],
        'eighteen_ordinary_follower_trace': {'net_displacements': segments,
            'original_sources': [reference(ARCHIVE / f'18-server-t{age}.json') for age in (80, 150, 300)],
            'overhead_original': reference(ARCHIVE / '18-18-follow-ai-load.png')},
        'limits': ['Model-local coordinates only. No floor or contact position stored in mesh.',
                   'Heading from a long server checkpoint interval is displacement heading, not body yaw.',
                   'Four close frames have distinct numeric IDs. Stages reuse a fixture UUID by source.',
                   'Group capture stores no fixture identity for the final mesh; never join it to a particular foot.',
                   'No paid roster ID, slot, yaw order or matching group video.'],
    }


def main():
    data = collect()
    (HERE / 't35-original-boots.json').write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')
    fields = ('stage', 'fixture_entity_id', 'view', 'body_yaw_normalized_deg', 'longitudinal_boot_separation_blocks',
              'left_toe_down_deg', 'right_toe_down_deg', 'left_lowest_sole_vs_standing', 'right_lowest_sole_vs_standing')
    with (HERE / 't35-boot-metrics.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        for row in data['four_original_close_frames']:
            l,r = (row['feet'][i] for i in ('left', 'right'))
            writer.writerow([*(row[key] for key in fields[:5]), l['toe_down_pitch_degrees'],
                r['toe_down_pitch_degrees'], l['change_in_lowest_sole_down_vs_standing'],
                r['change_in_lowest_sole_down_vs_standing']])


if __name__ == '__main__':
    main()
