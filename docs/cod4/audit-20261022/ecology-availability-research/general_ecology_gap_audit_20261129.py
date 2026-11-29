"""Reproduce the 2026-11-29 offline ecology evidence audit from project files."""

import ast
from collections import defaultdict
from copy import deepcopy
import gzip
from hashlib import file_digest, sha256
import importlib.util
import json
from pathlib import Path
import struct
import tomllib
from uuid import UUID
from zipfile import ZipFile
import zlib


ROOT = Path(__file__).resolve().parents[4]
AUDIT = Path(__file__).resolve().parent
NATIVE_DOCS = AUDIT.parent / 'ecology-native-acceptance/inputs-01'
PRIVATE = ROOT / 'build/cod4-ecology-native-20261028/inputs-01/host'
JAVA = ROOT / 'src/main/java/com/dynasty'
RESOURCES = ROOT / 'src/main/resources'
MAPPED = ROOT / (
    'tools/cod4/mob-load-acceptance/.work/gradle-home/caches/forge_gradle/minecraft_user_repo/'
    'net/minecraftforge/forge/1.20.1-47.4.10_mapped_official_1.20.1/'
    'forge-1.20.1-47.4.10_mapped_official_1.20.1-sources.jar'
)
SPECIES = ('famished_refugee', 'herb_picker', 'jingwei_bird', 'night_watchman',
           'snail_maiden', 'swindler', 'lantern_ghost')
STRUCTURE_TAGS = ('blueprint/ghost_sites', 'secondary/ruins', 'ecology/roads',
                  'blueprint/military_sites')


def checked(condition, reason):
    if not condition:
        raise ValueError(reason)


def binding(path):
    with path.open('rb') as stream:
        return {'path': str(path.relative_to(ROOT)),
                'bytes': path.stat().st_size, 'sha256': file_digest(stream, 'sha256').hexdigest()}


def ranges(raw, spans):
    lines = raw.splitlines(keepends=True)
    return [{'lines': [first, last],
             'sha256': sha256(b''.join(lines[first - 1:last])).hexdigest()}
            for first, last in spans]


def pinned_native_sources():
    archive = binding(MAPPED)
    checked(archive['sha256'] == '1b3fbc4e77b7523058b8c03ee4c9f8d9db2a6c9bb41f4afc5277f968ad1070e0',
            'Forge source archive changed')
    request = {
        'net/minecraft/world/level/StructureManager.java':
            ([(46, 80)], [b'Map<Structure, LongSet>', b'getStartForStructure(p_220514_)']),
        'net/minecraft/world/level/chunk/ChunkGenerator.java':
            ([(420, 437), (476, 487)], [b'possibleStructureSets().forEach', b'Structure structure =']),
        'net/minecraft/world/entity/item/ItemEntity.java':
            ([(102, 108), (343, 362), (388, 401)],
             [b'hook == 1 || i <= 0 ||', b'firePlayerItemPickupEvent', b'itemstack.setCount(i)']),
        'net/minecraftforge/event/ForgeEventFactory.java':
            ([(491, 496), (913, 916)], [b'new EntityItemPickupEvent', b'Result.ALLOW ? 1 : 0']),
    }
    members = {}
    with ZipFile(MAPPED) as source:
        for name, (spans, signatures) in request.items():
            raw = source.read(name)
            checked(all(sig in raw for sig in signatures), name)
            members[name] = {'sha256': sha256(raw).hexdigest(), 'ranges': ranges(raw, spans)}
    return {'archive': archive, 'members': members}


def check_pack_resources():
    ready = NATIVE_DOCS / 'reviewed-launch-ready-runtime-04.json'
    expected = json.loads(ready.read_bytes())['final_private_files_sha256']
    jar_relative = 'mods/dynasty-1.4.0.jar'
    paths = [PRIVATE / jar_relative, ROOT / 'modpack' / jar_relative]
    private, shared = (binding(path) for path in paths)
    checked(private['sha256'] == expected[jar_relative], 'Archived runtime-04 Dynasty JAR changed')
    names = [f'data/dynasty/forge/biome_modifier/secondary_{name}.json' for name in SPECIES]
    names += [f'data/dynasty/tags/worldgen/biome/secondary/{name}.json' for name in SPECIES]
    names += [f'data/dynasty/tags/worldgen/structure/{tag}.json' for tag in STRUCTURE_TAGS]
    names += [f'data/dynasty/loot_tables/entities/{name}.json' for name in ('lantern_ghost', 'night_watchman')]

    resources = {}
    with ZipFile(paths[0]) as historical, ZipFile(paths[1]) as installed:
        for name in names:
            bodies = [historical.read(name), installed.read(name), (RESOURCES / name).read_bytes()]
            decoded = [json.loads(body) for body in bodies]
            resources[name] = {'private_runtime04_sha256': sha256(bodies[0]).hexdigest(),
                               'shared_pack_sha256': sha256(bodies[1]).hexdigest(),
                               'working_source_sha256': sha256(bodies[2]).hexdigest(),
                               'parsed_json_equal': decoded[0] == decoded[1] == decoded[2],
                               'working_source_value': decoded[2]}
        helper = 'com/dynasty/blueprint/LoadedStructureRegions.class'
        helper_hashes = {key: sha256(z.read(helper)).hexdigest()
                         for key, z in [('private_runtime04', historical), ('shared_pack', installed)]}
    return {'ready_manifest': binding(ready), 'private_runtime04_jar': private, 'shared_pack_jar': shared,
            'structure_helper_class_sha256': helper_hashes, 'resources': resources,
            'scope': 'Only the named archive members and working-tree JSON. Effective live pack order needs native evidence.'}


def check_backpack_inputs():
    ready = json.loads((NATIVE_DOCS / 'reviewed-launch-ready-runtime-04.json').read_bytes())
    class_members = {
        'mods/sophisticatedbackpacks-1.20.1-3.26.3.2157.jar': {
            'net/p3pp3rf1y/sophisticatedbackpacks/SophisticatedBackpacks.class':
                '7263f9174e210db70c56095f7509b809248e79774071a8b2e8e849066531ea04',
            'net/p3pp3rf1y/sophisticatedbackpacks/common/CommonEventHandler.class':
                'cc43dc9b08f5b1d6c352eb851892607bc79f704b52accddf066a2edbbd44a7f0',
        },
        'mods/sophisticatedcore-1.20.1-1.5.1.2335.jar': {
            'net/p3pp3rf1y/sophisticatedcore/upgrades/pickup/PickupUpgradeWrapper.class':
                'ec71b18a5c1c8bfc00e513d1d5a5061ae0954becde3e88b583431c82d414f213',
        },
    }
    archives = {}
    for name, members in class_members.items():
        path = ROOT / 'modpack' / name
        archive = binding(path)
        checked(archive['sha256'] == ready['final_private_files_sha256'][name], name)
        with ZipFile(path) as z:
            for member, expected in members.items():
                checked(sha256(z.read(member)).hexdigest() == expected, member)
        archives[name] = {'archive': archive, 'class_member_sha256': members}
    config_name = 'serverconfig/sophisticatedbackpacks-server.toml'
    config = PRIVATE / 'saves/ecology-checkpoint' / config_name
    config_binding = binding(config)
    checked(config_binding['sha256'] == ready['world_files_sha256'][config_name],
            'Backpack server config changed')
    section = tomllib.loads(config.read_text())['server']['nerfs']
    checked(section['onlyWornBackpackTriggersUpgrades'] is False, 'Backpack scope changed')
    return {
        'packaged_archives': archives,
        'preserved_private_server_config': config_binding,
        'onlyWornBackpackTriggersUpgrades': section['onlyWornBackpackTriggersUpgrades'],
        'handler_bytecode_readback': {
            'constructor_calls_register_handlers_at_offset': 74,
            'register_handlers_adds_EntityItemPickupEvent_listener_at_offset': 26,
            'on_item_pickup': [
                'Simulated walk of eligible backpack upgrades, then stack count comparison at offsets 75–95.',
                'On a predicted change, actual insert walk at 148, replacement with the remainder at 160, cancel at 165.',
                'The pickup upgrade tests the stack filter and returns the handler insertion remainder.',
            ],
        },
        'scope': ('This configuration permits access beyond worn backpacks subject to the registered providers. '
                  'The archived files do not establish any particular player upgrade, filter, storage write or oil interception.'),
    }


def structure_reference_scan(rows, typed_key, budget_before_dedup):
    """Model only the reference loop after direct starts fail to match."""
    seen = set()
    count = 0
    for structure, packed_chunk, matches in rows:
        if budget_before_dedup:
            count += 1
            if count > 64:
                return 'reference_budget_exhausted', count
        key = (structure, packed_chunk) if typed_key else packed_chunk
        if key in seen:
            continue
        if not budget_before_dedup:
            count += 1
            if count > 64:
                return 'reference_budget_exhausted', count
        seen.add(key)
        if matches:
            return 'reference_matched', count
    return 'references_scanned_no_match', count


def check_structure_fixtures():
    source = JAVA / 'blueprint/LoadedStructureRegions.java'
    raw = source.read_bytes()
    checked(b'if(++references>64)return false;' in raw and
            b'if(!visited.add(packed))continue;' in raw and
            b'getStartForStructure(entry.getKey())' in raw, 'Structure reference logic changed')
    a = 'dynasty:post_house'
    b = 'dynasty:desert_caravan'
    fixtures = [
        ('same_structure_and_start_deduplicates', [(a, 7, False), (a, 7, False), (b, 8, True)],
         ('reference_matched', 3), ('reference_matched', 2)),
        ('different_structure_same_start_chunk', [(a, 7, False), (b, 7, True)],
         ('references_scanned_no_match', 2), ('reference_matched', 2)),
        ('different_structure_same_start_chunk_reverse_order', [(b, 7, True), (a, 7, False)],
         ('reference_matched', 1), ('reference_matched', 1)),
        ('duplicate_refs_fill_reference_budget', [(a, chunk, False) for _ in range(8) for chunk in range(1, 9)]
         + [(b, 9, True)], ('reference_budget_exhausted', 65), ('reference_matched', 9)),
        ('65_distinct_refs_remain_bounded', [(a, chunk, False) for chunk in range(64)]
         + [(b, 66, True)], ('reference_budget_exhausted', 65), ('reference_budget_exhausted', 65)),
    ]
    results = []
    for name, rows, expected_current, expected_comparison in fixtures:
        current = structure_reference_scan(rows, False, True)
        comparison = structure_reference_scan(rows, True, False)
        checked((current, comparison) == (expected_current, expected_comparison), name)
        results.append({'name': name, 'reference_rows': len(rows), 'current_source_model': current,
                        'typed_dedup_comparison': comparison})
    return {'source': binding(source), 'ranges': ranges(raw, [(12, 37)]), 'fixture_results': results,
            'unresolved': ('No archived row proves colliding starts or duplicate budget exhaustion in a target scene. '
                           'Structure-generation placement, tags and exclusion zones can constrain actual overlap. '
                           'These fixtures exercise the source loop, and the comparison is not a production change.')}


def frozen_structure_routes():
    """Read the historical fixture's chunk references, without importing its old audit runner."""
    case = AUDIT / 'general-six-creature-native-gates-and-private-inputs-20261122.json'
    private = json.loads(case.read_bytes())['private_input']
    manifest = ROOT / private['source_manifest']['path']
    decoder = ROOT / private['source_nbt_decoder']['path']
    manifest_binding, decoder_binding = binding(manifest), binding(decoder)
    checked(manifest_binding['sha256'] == private['source_manifest']['sha256'], 'Frozen manifest changed')
    checked(decoder_binding['sha256'] == private['source_nbt_decoder']['sha256'], 'NBT decoder changed')
    expected = json.loads(manifest.read_bytes())['files']
    world = ROOT / private['source_world']
    parser = ast.parse(decoder.read_bytes(), filename=str(decoder))
    parse_nbt = next(node for node in parser.body if isinstance(node, ast.FunctionDef) and node.name == 'nbt')
    scope = {'gzip': gzip, 'struct': struct}
    exec(compile(ast.Module(body=[parse_nbt], type_ignores=[]), str(decoder), 'exec'), scope)
    regions = {}
    region_bindings = {}
    chunks = {}

    def get_chunk(x, z):
        key = x, z
        if key in chunks:
            return chunks[key]
        relative = f'region/r.{x // 32}.{z // 32}.mca'
        path = world / relative
        if not path.is_file() and relative not in expected:
            chunks[key] = None
            return None
        if relative not in regions:
            raw = path.read_bytes()
            bound = binding(path)
            checked(sha256(raw).hexdigest() == bound['sha256'] == expected[relative], relative)
            regions[relative], region_bindings[relative] = raw, bound
        raw = regions[relative]
        header = 4 * ((x % 32) + (z % 32) * 32)
        offset = 4096 * int.from_bytes(raw[header:header + 3], 'big')
        if not offset:
            chunks[key] = None
            return None
        length = int.from_bytes(raw[offset:offset + 4], 'big')
        compression = raw[offset + 4]
        payload = raw[offset + 5:offset + 4 + length]
        checked(0 < length and len(payload) == length - 1 and compression in (1, 2, 3), (x, z, compression))
        if compression == 1:
            payload = gzip.decompress(payload)
        elif compression == 2:
            payload = zlib.decompress(payload)
        chunk = scope['nbt'](payload)
        checked((chunk.get('xPos'), chunk.get('zPos')) == key, f'Chunk header and NBT coordinates disagree: {key}')
        chunks[key] = chunk
        return chunk

    def unpack(packed):
        x, z = packed & 0xffffffff, packed >> 32
        return (x - (1 << 32) if x >= 1 << 31 else x, z)

    tags = {}
    for tag in STRUCTURE_TAGS:
        raw = (RESOURCES / f'data/dynasty/tags/worldgen/structure/{tag}.json').read_bytes()
        tags[tag] = set(json.loads(raw)['values'])
    scenes = {}
    for scene, entry in private['scenes'].items():
        x, z = entry['chunk']
        scan = {}
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                scan[x + dx, z + dz] = get_chunk(x + dx, z + dz)
        full = {coords: chunk.get('structures', {}) for coords, chunk in scan.items()
                if chunk is not None and chunk['Status'] == 'minecraft:full'}
        result = {}
        for tag, allowed in tags.items():
            refs = defaultdict(list)
            direct = []
            for coords, structures in full.items():
                for kind, value in structures.get('starts', {}).items():
                    if kind in allowed and value.get('Children'):
                        direct.append([kind, list(coords)])
                for kind, packed in structures.get('References', {}).items():
                    if kind in allowed:
                        for start in packed:
                            refs[kind, start].append(list(coords))
            distinct_types = defaultdict(set)
            anchors = []
            for (kind, packed), positions in sorted(refs.items()):
                distinct_types[packed].add(kind)
                coords = unpack(packed)
                chunk = get_chunk(*coords)
                start = chunk.get('structures', {}).get('starts', {}).get(kind, {}) if chunk else {}
                anchors.append({'structure': kind, 'start_chunk': list(coords), 'references_from': positions,
                                'saved_status': chunk.get('Status') if chunk else None,
                                'piece_boxes': [piece['BB'] for piece in start.get('Children', [])]})
            result[tag] = {'direct_typed_starts': sorted(direct), 'typed_references': anchors,
                           'raw_reference_count': sum(len(v) for v in refs.values()),
                           'packed_chunks_with_multiple_matching_types':
                               [[list(unpack(packed)), sorted(kinds)] for packed, kinds in sorted(distinct_types.items())
                                if len(kinds) > 1]}
        scenes[scene] = {'saved_position': entry['position'], 'full_saved_chunks_in_3_by_3': len(full),
                         'total_saved_chunks_in_3_by_3': sum(chunk is not None for chunk in scan.values()),
                         'structure_tags': result}
    return {'prior_scene_receipt': binding(case), 'manifest': manifest_binding, 'nbt_decoder': decoder_binding,
            'read_regions': list(region_bindings.values()), 'scenes': scenes,
            'scope': ('Reads the saved FULL status of an isolated historical fixture. This cannot establish live loaded state, '
                      'query iteration order, adjusted StructureStart bounding boxes, a current spawn or pickup.')}


def check_oil_fixtures():
    cli = AUDIT / 'general_oil_pickup_audit_20261126.py'
    spec = importlib.util.spec_from_file_location('ecology_oil_gap_consumer', cli)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    session, item, owner, world, mob = (str(UUID(int=n)) for n in range(101, 106))
    common = dict(session_uuid=session, item_uuid=item, world_uuid=world,
                  dimension='minecraft:overworld', stack_key='4' * 64)
    scope = dict(common, player_uuid=owner, position=[3, 1])
    empty = {slot: 0 for slot in sorted(module.SLOTS, key=int)}
    full = dict(
        schema=module.SCHEMA, session_uuid=session, expected_player=owner, contact=scope,
        origin=dict(common, mob_uuid=mob, item_id=module.ITEM, admission_position=[1, 1], units=5,
                    natural_source=True, item_admitted=True),
        lineage=dict(session_uuid=session, complete=True, from_position=[1, 1],
                     through_position=[3, 2], mutations=[]),
        inventory=dict(scope=scope, actual_original_stack_call=False, before_position=[3, 2],
                       after_position=[3, 3], before_world_units=5, after_world_units=0,
                       before_slots=empty.copy(), after_slots=empty.copy(),
                       attributed_slot_gains={}, add_return=False),
        pickup_receipt=None,
    )
    partial = deepcopy(full)
    partial['inventory']['after_world_units'] = 2
    later = deepcopy(full)
    later['lineage']['mutations'] = [dict(kind='debit', position=[2, 1], units=3,
                                         donor_uuid=item, receiver_uuid=None)]
    later['inventory'].update(actual_original_stack_call=True, before_world_units=2,
                              attributed_slot_gains={'12': 2}, add_return=True)
    later['inventory']['after_slots']['12'] = 2
    later['pickup_receipt'] = dict(scope=scope, observed_position=[3, 4], units=2)
    missing_debit = deepcopy(later)
    missing_debit['lineage']['mutations'] = []
    overcounted = deepcopy(later)
    overcounted['pickup_receipt']['units'] = 5
    forced_allow = deepcopy(full)
    forced_allow['inventory']['after_world_units'] = 5
    forced_allow['pickup_receipt'] = dict(scope=scope, observed_position=[3, 4], units=0)
    bystander_gain = deepcopy(later)
    bystander_gain['inventory'].update(actual_original_stack_call=False, attributed_slot_gains={}, add_return=False)
    fixtures = [
        ('full_storage_before_native_call', full, 'unbound_native_inventory_call'),
        ('partial_storage_before_native_call', partial, 'unbound_native_inventory_call'),
        ('actual_later_native_call_with_two_remaining_units', later, 'candidate_for_independent_review'),
        ('later_call_without_storage_debit_in_lineage', missing_debit, 'lineage_incomplete_or_inconsistent'),
        ('later_call_claims_all_five_units', overcounted, 'pickup_receipt_mismatch'),
        ('forge_allow_post_without_inventory_call', forced_allow, 'unbound_native_inventory_call'),
        ('post_event_and_matching_slot_delta_without_call', bystander_gain, 'unbound_native_inventory_call'),
    ]
    results = []
    for name, fixture, verdict in fixtures:
        result = module.audit(fixture)
        checked(result['verdict'] == verdict and result['live_credit_added'] == 0, name)
        results.append({'name': name, 'verdict': verdict,
                        'retained_original_units': result['lineage_units_before_contact'],
                        'world_debit': result['world_debit'],
                        'actual_original_stack_call': fixture['inventory']['actual_original_stack_call'],
                        'observed_post_units': fixture['pickup_receipt']['units'] if fixture['pickup_receipt'] else None,
                        'live_credit_added': result['live_credit_added']})
    return {'consumer': binding(cli), 'fixtures_are_synthetic': True, 'fixture_results': results}


def compare_stray_placement():
    request = {
        'net/minecraft/world/entity/monster/Stray.java': ([(24, 32)], b'Blocks.POWDER_SNOW'),
        'net/minecraft/world/entity/monster/Husk.java': ([(24, 26)], b'canSeeSky(p_219000_)'),
        'net/minecraft/world/entity/monster/Monster.java': ([(81, 98)], b'monsterSpawnBlockLightLimit'),
        'net/minecraft/world/entity/monster/Skeleton.java': ([(44, 89)], b'convertTo(EntityType.STRAY, true)'),
        'net/minecraft/world/entity/SpawnPlacements.java': ([(115, 117)], b'Stray::checkStraySpawnRules'),
        'net/minecraft/data/worldgen/biome/BiomeData.java': ([(18, 19)], b'Biomes.ICE_SPIKES'),
        'net/minecraft/data/worldgen/biome/OverworldBiomes.java': ([(184, 203)], b'BiomeDefaultFeatures.snowySpawns'),
        'net/minecraft/data/worldgen/BiomeDefaultFeatures.java': ([(438, 444)], b'EntityType.STRAY, 80, 4, 4'),
        'net/minecraft/world/level/NaturalSpawner.java':
            ([(167, 182), (205, 224)], b'MobSpawnType.NATURAL'),
    }
    members = {}
    with ZipFile(MAPPED) as archive:
        for name, (spans, signature) in request.items():
            raw = archive.read(name)
            checked(signature in raw, name)
            members[name] = {'sha256': sha256(raw).hexdigest(), 'ranges': ranges(raw, spans)}
    ledger = AUDIT / 'master-acceptance-ledger.json'
    accepted = json.loads(ledger.read_bytes())['accepted']
    comparisons = {
        'EA-0007': 'Mowzie uses multiple configured gates including sky, and separate support/body/head checks.',
        'EA-0008': 'Cold Sweat uses configured offsets in a functional check after the original predicate succeeds.',
        'EA-0020': 'Tusklin conversion concerns an existing actor and is outside the Stray natural-placement candidate.',
        'EA-0039': 'Natural category/local budget and population accounting are shared plumbing.',
        'EA-0090': ('Guardian uses a sea-level projection, tests the intervening underwater column, '
                    'and probabilistically waives exposure. Stray walks contiguous powder snow above the candidate, '
                    'preserves darkness at the original coordinate and uses a spawn-reason sky exemption.'),
    }
    nearest = {row['id']: {'semantic_key': row['semantic_key'], 'difference': comparisons[row['id']]}
               for row in accepted if row['id'] in comparisons}
    checked(nearest.keys() == comparisons.keys(), 'Referenced overlap entries changed')
    return {
        'status': 'LOCAL_FIXED_SOURCE_CANDIDATE_ONLY',
        'members_in_pinned_forge_source_archive': members,
        'formal_ledger_binding_for_overlap': binding(ledger),
        'nearest_accepted_overlap': nearest,
        'mechanism': [
            'Snowy Plains and Ice Spikes call the snowy spawn helper, which registers a MONSTER entry '
            'of weight 80 with configured group bounds 4–4.',
            'The on-ground predicate scans upward from one block above the candidate while blocks are powder snow. '
            'For natural spawning the sky argument is one block below the first non-powder block. '
            'The shared monster predicate still measures difficulty and darkness at the original candidate.',
            'SPAWNER bypasses the sky check after the shared predicate, but still executes the powder-snow scan. '
            'Skeleton freezing takes a separate persisted conversion path and calls convertTo.',
        ],
        'native_neighbor': ('Husk checks sky at the candidate itself. The probe position differs when contiguous '
                            'powder snow above a candidate causes Stray to shift it.'),
        'transferable_evidence': ('If a habitat probe uses a different coordinate from the intended birth, record both positions '
                                  'and each check result. In Dynasty, placement approval still requires a distinct fresh '
                                  'admission and same-entity world readback.'),
        'allowed_credit': 0,
    }


def resumable_runtime_evidence():
    tools = ROOT / 'tools/cod4/ecology-native-acceptance'
    attempts = {}
    for ready in sorted(NATIVE_DOCS.glob('reviewed-launch-ready*.json')):
        suffix = ready.stem.removeprefix('reviewed-launch-ready')
        marker = ready.with_name(f'execution-started{suffix}.json')
        attempts[suffix.removeprefix('-') or 'runtime-01'] = {
            'ready': binding(ready), 'existing_one_attempt_marker': binding(marker) if marker.exists() else None,
        }
    mixins = tools / 'resources/ecology-native-qa.mixins.json'
    mixin_doc = json.loads(mixins.read_bytes())
    return {
        'launcher_source': binding(tools / 'launch_once.py'),
        'present_attempts': attempts,
        'unconsumed_ready_attempts': [name for name, row in attempts.items()
                                     if row['existing_one_attempt_marker'] is None],
        'helper_mixin_config': binding(mixins),
        'helper_server_mixin_class_names': mixin_doc['mixins'],
        'native_follow_up': [
            'Bind a new approved private attempt to current binaries, inputs and observation scope.',
            'For a birth, collect the category and actual target selection when evaluated, finalization and later same-entity readback.',
            'For oil, collect admitted original item lineage and an observed call of Inventory.add on its exact stack, '
            'including pre/post counts, slot attribution and the same-contact pickup receipt.',
        ],
    }


def main():
    outcome = NATIVE_DOCS / 'runtime-04/outcome.json'
    ledger = AUDIT / 'continuation.json'
    outcome_doc, current = (json.loads(path.read_bytes()) for path in (outcome, ledger))
    report = {'recorded_on': '2026-11-29', 'status': 'OFFLINE_SOURCE_AND_SYNTHETIC_EVIDENCE_ONLY',
              'historical_runtime': binding(outcome), 'formal_counter_source': binding(ledger),
              'existing_counts': {
                  'native_births': [outcome_doc['remaining_birth_credit'], outcome_doc['required_birth_credit']],
                  'same_uuid_pickups': [outcome_doc['remaining_material_credit'], outcome_doc['required_material_credit']],
                  'formal_references': [current['independently_accepted'], current['objective']],
              },
              'pinned_forge_sources': pinned_native_sources(), 'pack_resources': check_pack_resources(),
              'structure_reference_boundary': check_structure_fixtures(), 'archived_structure_routes': frozen_structure_routes(),
              'oil_contact_boundary': check_oil_fixtures(), 'backpack_boundary': check_backpack_inputs(),
              'additional_fixed_source_candidate': compare_stray_placement(),
              'resumable_runtime_evidence': resumable_runtime_evidence(),
              'credit_added': 0, 'game_or_java_starts': 0}
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
