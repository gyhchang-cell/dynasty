"""Bind the new release guard to retained inputs and replay a migrated first-kill receipt."""

from copy import deepcopy
import json
from struct import unpack_from
import sys
from zipfile import ZipFile

from audit_release_migration_build_inputs import AUDIT, PARSER, ROOT, body_hash, checked, expect, pin
from check_release_migration_overlay import LOOKUP, MIGRATION
from deadline_loot_inputs import FORGE_SHA, SRG
from replay_progression_event_chain import NESTED, NbtTag, Replay, archive_frames, compound, input_classes
from release_program import CompiledClass, read_decoder
from run_army_first_kill_research import BOSS, FIRST, FIRST_KILL, FLAG, FirstKillWorld, first_kill_table
from run_army_native_loot import INVENTORY, NATIVE
from verify_sweep_guard_merge import method_delta, normalized_methods, parse

sys.path.insert(0, str(ROOT / 'tools/art'))
from sync_instance_mods import QA_ID, forge_ids, plan_sync
from verify_release_core import HANDLERS, check_artifact, release_properties


PRIOR_ASSEMBLY = ('cod4-legacy-current-delivery-and-assembly.json',
                  'fa353a4b77e1c824f23d71f8b722fc84d1c270f2394422077b78a736f2e49b23')
PRIOR_EVENTS = ('cod4-legacy-player-event-chain.json',
                '67b648e4f92e52b2133593dcaf6a50751b5d7f2cc34584588a043336e467e030')
PRIOR_MAPPING = ('resume-20261129/coordinator-quest-and-migration.json',
                 'd34f771ba0f701a48ca327cc1667e53edfe7cca6e53f1e6a1f300f0d4e62b88d')
PRIOR_FORGE_SCAN = ('resume-20261126/coordinator-release-forge-migration-discovery.json',
                    'b09c8099ac735083af913169fbce54b27f855b824c0ab5dd47d0af37a688d1da')
QA_SNAPSHOTS = {
    'build/ui-client-20261020-first/mods': 'dynasty-audit-ui-1.4.0.jar',
    'build/playtest-full-20261018-d/mods': 'dynasty-playtest-helper-1.4.0.jar',
}


def prior(name_and_digest):
    name, digest = name_and_digest
    return checked(AUDIT / 'resume-20261203' / name, digest)


def instance_plan(candidate, assembly):
    staged = ROOT / 'modpack/mods'
    instance = ROOT / '整合包实例/mods'
    sources, stale = plan_sync(candidate, staged, instance)
    previous = assembly['predicted_local_instance_copy']['default_parent']['providers'][QA_ID]
    expected_helpers = set(QA_SNAPSHOTS.values())
    expect({(ROOT / row['path']).name for row in previous} == expected_helpers,
           'The historical assembly report does not contain both known helpers')
    for row in previous:
        expect(QA_ID in forge_ids(checked(ROOT / row['path'], row['sha256'])), 'Build helper changed')
    expect(sources.get(candidate.name) == candidate and expected_helpers.isdisjoint(sources),
           'Ordinary sync would include an audit helper or replace the selected core')
    qa = {}
    for folder, helper in QA_SNAPSHOTS.items():
        providers = [path for path in sorted((ROOT / folder).glob('*.jar')) if QA_ID in forge_ids(path)]
        expect([path.name for path in providers] == [helper], f'Changed QA providers: {folder}')
        qa[folder] = pin(providers[0])
    return {'target': str(instance.relative_to(ROOT)), 'selected_count': len(sources),
            'selected': {name: str(path.relative_to(ROOT)) for name, path in sorted(sources.items())},
            'stale': sorted(stale), 'previous_build_helpers': previous, 'existing_qa_snapshots': qa}


def check_releases(candidate, assembly, properties, expected):
    issues, digest = check_artifact(candidate, properties)
    expect(not issues and digest == expected, f'Retained migration core failed the production guard: {issues}')
    checks = []
    for row in assembly['existing_release_wrappers']:
        old = row['archive']
        path = checked(ROOT / old['path'], old['sha256'])
        issues, digest = check_artifact(path, properties, expected)
        expect(digest == row['core_sha256'] and len(issues) == 2
               and any(all(owner + '.class' in issue for owner in HANDLERS) for issue in issues)
               and any('SHA-256' in issue for issue in issues), f'Unexpected rejection for {path}: {issues}')
        checks.append({'archive': old, 'old_core_sha256': digest, 'errors': issues})
    return checks


def first_kill_classes(candidate, old_core):
    decoder = read_decoder(PARSER)
    classes, hashes = {}, {}
    with ZipFile(candidate) as accepted, ZipFile(old_core) as released:
        for owner in (BOSS, FIRST):
            member = owner + '.class'
            raw = accepted.read(member)
            expect(raw == released.read(member), f'First-kill class changed independently of migration: {member}')
            hashes[member] = body_hash(raw)
            classes[owner] = CompiledClass.read(decoder, raw)
    member = INVENTORY + '.class'
    with ZipFile(checked(SRG, FORGE_SHA)) as forge:
        raw = forge.read(member)
    hashes[member] = body_hash(raw)
    expect(hashes[member] == NATIVE[INVENTORY], 'First-kill inventory binding changed')
    classes[INVENTORY] = CompiledClass.read(decoder, raw)
    return classes, hashes


def verified_mapping_link(candidate, binding):
    mapping_path = checked(AUDIT / PRIOR_MAPPING[0], PRIOR_MAPPING[1])
    scan_path = checked(AUDIT / PRIOR_FORGE_SCAN[0], PRIOR_FORGE_SCAN[1])
    mapping = json.loads(mapping_path.read_text())['migration']
    scan = json.loads(scan_path.read_text())
    lookup = binding['overlay']
    expect(lookup in scan['inputs'], 'Original Forge scan used a different class overlay')
    owner = 'com/dynasty/LegacyItemMappings'
    member = owner + '.class'
    expect(MIGRATION[member] in mapping['fixture'], 'Original mapping tests used different class bytes')
    decoder = read_decoder(PARSER)
    with ZipFile(checked(LOOKUP, lookup['sha256'])) as overlay, ZipFile(candidate) as core:
        prior_class, accepted_class = overlay.read(member), core.read(member)
    classes = [parse(raw) for raw in (prior_class, accepted_class)]
    definitions = [normalized_methods(decoder, raw) for raw in (prior_class, accepted_class)]
    delta = method_delta(*definitions)
    expect(not any(delta.values()), f'Accepted mapping class changed a previously exercised method: {delta}')
    expect(body_hash(prior_class) == MIGRATION[member]
           and body_hash(accepted_class) == binding['candidate_subscribers'][owner]['sha256'],
           'Wrong mapping class inputs')

    def linkage(cls):
        return tuple(cls[key] for key in ('name', 'parent', 'interfaces', 'access', 'major', 'minor')) + (
            {signature: row['access'] for signature, row in cls['fields'].items()},
            {signature: row['access'] for signature, row in cls['methods'].items()},
        )

    expect(linkage(classes[0]) == linkage(classes[1]), 'Accepted mapping class changed a linkage signature')
    for cls in classes:
        for row in cls['methods'].values():
            code = row['attributes']['Code']
            size, = unpack_from('>I', code, 4)
            exceptions, = unpack_from('>H', code, 8 + size)
            expect(exceptions == 0, 'Mapping methods now have exception handlers requiring independent comparison')
    return {'direct_mapping_receipt': pin(mapping_path), 'forge_discovery_receipt': pin(scan_path),
            'older_class_sha256': body_hash(prior_class), 'guarded_core_class_sha256': body_hash(accepted_class),
            'normalized_method_signatures': sorted(definitions[1]), 'linkage_equal': True,
            'no_method_exception_handlers': True}


def keep_first_kill(classes, consumer_classes, frame, receipt_location, end_return):
    _, historic, identity = frame
    image = deepcopy(historic)
    data = image.value['ForgeData'].value
    expect(FLAG not in data and FLAG not in data.get(NESTED, compound()).value,
           'The private frame now contains the synthetic control flag')
    if receipt_location == 'root':
        data[FLAG] = NbtTag(1, 1)
    elif receipt_location == 'nested':
        data.setdefault(NESTED, compound()).value[FLAG] = NbtTag(1, 1)

    replay = Replay(classes)
    original = replay.load(identity, image)
    replacement = replay.respawn_command_branch(original, end_return=end_return)
    restored = replay.load(identity, replay.save(replacement))
    expect(replacement is not original and restored.fields['uuid'] == identity
           and replay.posts[-1]['was_death'] == (not end_return), 'Wrong player-replacement event')
    restored_data = replay.data(restored)
    saved_root = bool(restored_data.get(FLAG, NbtTag(1, 0)).value)
    saved_nested = bool(restored_data.get(NESTED, compound()).value.get(FLAG, NbtTag(1, 0)).value)

    # Hand the reloaded typed flag to the existing combat fixture. The actual method
    # reads both locations; inventory and other dependencies remain controlled.
    world = FirstKillWorld(consumer_classes, first_records={'rebel_general': first_kill_table(consumer_classes)},
                           inventory=61)
    player_data = world.player.fields['persisted']
    if saved_root:
        player_data[FLAG] = True
    if saved_nested:
        player_data[NESTED] = {FLAG: True}
    world.vm.invoke(FIRST_KILL, None, [world.player, 'rebel_general'])
    initial = world.outcome()
    world.vm.invoke(FIRST_KILL, None, [world.player, 'rebel_general'])
    expect(world.outcome() == initial and initial['has_first_kill'], 'Repeat call issued another award')

    already_paid = saved_root or saved_nested
    expect((initial['first_kill_merit'], initial['trophy_inventory'] - 61, world.notice_count)
           == ((0, 0, 0) if already_paid else (240, 1, 1)), 'Unexpected reward consumer outcome')
    return {'clone_event': replay.posts[-1], 'reloaded_root_receipt': saved_root, 'reloaded_nested_receipt': saved_nested,
            'merit_granted': initial['first_kill_merit'], 'items_granted': initial['trophy_inventory'] - 61,
            'repeated_call_granted_more': False}


def main():
    assembly_path, events_path = prior(PRIOR_ASSEMBLY), prior(PRIOR_EVENTS)
    assembly, earlier = (json.loads(path.read_text()) for path in (assembly_path, events_path))
    retained = earlier['input_binding']['isolated_rebuilt_core']
    candidate = ROOT / retained['path']
    old = assembly['predicted_local_instance_copy']['default_parent']['input_core']
    old_core = checked(ROOT / old['path'], old['sha256'])
    properties = release_properties(ROOT)
    releases = check_releases(candidate, assembly, properties, retained['sha256'])
    variants, binding = input_classes()
    expect(binding['isolated_rebuilt_core'] == retained, 'Previous handbook replay used different candidate bytes')
    classes, consumer_hashes = first_kill_classes(candidate, old_core)
    frame = archive_frames()['last_snapshot']
    controls = []
    for label in ('distribution', 'isolated_full_build'):
        for end_return in (False, True):
            for location in ('root', 'nested', 'missing'):
                trial = keep_first_kill(variants[label], classes, frame, location, end_return)
                already_paid = location == 'nested' or location == 'root' and label == 'isolated_full_build'
                expect(trial['items_granted'] == (0 if already_paid else 1),
                       f'Changed first-kill result: {label}, {location}, {end_return}')
                controls.append({'core': label, 'input_receipt': location, **trial})
    prior_matrix = earlier['matrix']['isolated_full_build']
    deliveries = {name: len(prior_matrix[name]['manual_deliveries']) for name in
                  ('last_snapshot_death', 'last_snapshot_end_return')}
    expect(set(deliveries.values()) == {1}, 'Existing guarded core replayed the manual receipt')
    print(json.dumps({
        'historical_assembly': pin(assembly_path), 'historical_event_replay': pin(events_path),
        'ordinary_instance_copy_plan': instance_plan(candidate, assembly), 'accepted_core': retained,
        'release_properties': properties, 'rejected_wrappers': releases,
        'previously_reviewed_item_mapping': verified_mapping_link(candidate, binding),
        'handbook_deliveries_with_same_core_in_existing_replay': deliveries,
        'first_kill_after_player_replacement': {'player_frame': frame[0], 'receipt_is_injected': True,
                                                'consumer_class_sha256': consumer_hashes, 'controls': controls},
        'limits': ['Player ForgeData is reloaded in memory from one archived identity. Boss choice and past receipt '
                   'were injected. Forge dispatch, stack admission, merit tracking and inventory are controlled.',
                   'The ordinary local target was read for planning only. QA instances are pre-existing snapshots.',
                   'The accepted core is a prior isolated build. No replacement wrapper was produced.'],
        'java_starts': 0, 'game_starts': 0, 'shared_archive_writes': 0,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
