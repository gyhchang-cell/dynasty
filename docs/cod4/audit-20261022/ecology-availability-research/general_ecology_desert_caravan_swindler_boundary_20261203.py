"""Join real caravan starts and clicks to the separate natural Swindler rules."""

import argparse
from hashlib import sha256
import importlib.util
import json
import re
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_oil_location_habitats_20261202 import Archive, scan_tags
from general_ecology_private_jar_birth_inputs_20261202 import JAR_RELATIVE, LAUNCH, PRIVATE
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, NBT_READER, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-swindler-desert-caravan-natural-birth-boundary-20261203.json'
HISTORIC = AUDIT.parent / 'interaction-natural-acceptance'
NETWORK = AUDIT.parent / 'interaction-network-acceptance'
NETWORK_WORK = ROOT / 'tools/cod4/interaction-network-acceptance/.work'
TARGET = 'dynasty:desert_caravan'
TAGS = ('ecology/roads', 'blueprint/ghost_sites', 'secondary/ruins')
SPECIES = ('swindler', 'famished_refugee')


def numbers(encoded):
    return tuple(map(int, re.findall(r'-?\d+', encoded)))


def packed_members(requests):
    jar = PRIVATE / JAR_RELATIVE
    pin = binding(jar)
    checked(pin['sha256'] == load(LAUNCH)['final_private_files_sha256'][JAR_RELATIVE], jar)
    with ZipFile(jar) as archive:
        members = {}
        for name in sorted(requests):
            body = archive.read(name)
            members[name] = {'member_sha256': sha256(body).hexdigest(), 'value': json.loads(body)}
    return {'jar': pin, 'launch': binding(LAUNCH), 'members': members}


def deployment():
    tag_paths = {name: f'data/dynasty/tags/worldgen/structure/{name}.json' for name in TAGS}
    species_paths = {name: (f'data/dynasty/tags/worldgen/biome/secondary/{name}.json',
                           f'data/dynasty/forge/biome_modifier/secondary_{name}.json') for name in SPECIES}
    structure_path = 'data/dynasty/worldgen/structure/'
    base_paths = {'data/dynasty/worldgen/structure_set/desert_caravan.json'}
    member_ids = {'desert_caravan', 'post_house', 'ruined_battlefield', 'music_ruin'}
    pin = packed_members(set(tag_paths.values()) | {value for pair in species_paths.values() for value in pair}
                         | base_paths | {structure_path + s + '.json' for s in member_ids})
    values = {name: row['value'] for name, row in pin['members'].items()}
    targets = {name: set(values[key]['values']) for name, key in tag_paths.items()}
    adaptations = {f'dynasty:{name}': values[structure_path + name + '.json']['terrain_adaptation']
                   for name in member_ids}
    checked(TARGET in targets['ecology/roads'] and all(TARGET not in targets[k] for k in TAGS[1:]), targets)
    caravan = values[structure_path + 'desert_caravan.json']
    checked(caravan['biomes'] == ['minecraft:desert'] and caravan['style'] == 2
            and caravan['spawn_overrides'] == {}, caravan)
    for species, paths in species_paths.items():
        tag, injection = (values[key] for key in paths)
        checked('minecraft:desert' in tag['values'] and injection['spawners'] ==
                {'type': f'dynasty:{species}', 'weight': 1, 'minCount': 1, 'maxCount': 1}, species)
    return pin, targets, adaptations


def archived_native_controls():
    source = HISTORIC / 'natural_interactions.json'
    verify = HISTORIC / 'verification.json'
    historic = load(source)
    checked(load(verify)['files'][source.name] == binding(source)['sha256'] and historic['seed'] == 20261023, source)
    rows = [(i, r) for i, r in enumerate(historic['observations']) if r.get('structure') == TARGET]
    i_start, start = next((i, row) for i, row in rows if row['kind'] == 'natural_structure')
    i_boat, boat = next((i, row) for i, row in rows if row.get('id') == 'ghost_market_boat')
    first = {'raw_start': i_start, 'raw_action_target': i_boat, 'origin': numbers(start['start_chunk']),
             'bbox': numbers(start['bbox']), 'approach': numbers(boat['approach']),
             'block': numbers(boat['pos']), 'interaction': 'ghost_market_boat'}
    additional = [NETWORK / f'run-{n:02d}/additional-natural-battlefields.json' for n in (1, 2)]
    earlier, later = (load(path) for path in additional)
    more = []
    for i, (before, row) in enumerate(zip(earlier, later, strict=True)):
        checked({k: v for k, v in before.items() if k != 'observed_tick'} ==
                {k: v for k, v in row.items() if k != 'observed_tick'}, row)
        checked(row['seed'] == 20261023 and row['structure'] == TARGET and not row['scene_blocks_manually_placed']
                and row['approach_body_clear'] and row['approach_fluid_empty'] and row['approach_ground_support'], row)
        more.append({'additional_raw_index_in_both_runs': i, 'origin': numbers(row['start_chunk']),
                     'bbox': numbers(row['bbox']), 'approach': numbers(row['approach']),
                     'block': numbers(row['pos']), 'interaction': 'battlefield_remnant',
                     'observed_ticks_in_independent_network_runs': [before['observed_tick'], row['observed_tick']]})
    checked(len(more) == 2 and len({r['origin'] for r in [first, *more]}) == 3, more)
    interactions = []
    for j, spot in zip((12, 31, 43), [first, *more], strict=True):
        path = NETWORK / f'run-02/server-native-use-{j}.json'
        event = load(path)
        checked(numbers(event['block']) == spot['block'] and event['event'] ==
                'Actual server PlayerInteractEvent.RightClickBlock', path)
        interactions.append({'source': binding(path), 'world_tick': event['worldTick'],
                             'clicked_block': spot['block'], 'action': spot['interaction']})
    return [first, *more], {'original_native_structure_and_approach': binding(source), 'independent_proof': binding(verify),
                            'later_additional_structure_routes': [binding(p) for p in additional],
                            'three_actual_server_block_use_records': interactions}


def saved_routes(nbt, spots, tags, adaptation):
    archives = {}
    for world_id in (1, 2):
        save_root = NETWORK_WORK / f'run-{world_id:02d}/host/saves'
        world, = (p for p in save_root.iterdir() if (p / 'level.dat').is_file())
        level = world / 'level.dat'
        value = nbt.read(level)['Data']
        checked(value['WorldGenSettings']['seed'] == 20261023 and value['GameRules']['doMobSpawning'] == 'false',
                level)
        archive = Archive(world, nbt.Nbt)
        rows = []
        for site in spots:
            point = site['approach']
            state = archive.readback_blocks(point)
            biome = archive.readback_biome(point, 20261023)
            read = scan_tags(archive, point, tags, adaptation)
            road, = read['tags']['ecology/roads']['matching_saved_starts']
            checked(biome['saved_block_biome'] == 'minecraft:desert' and len(read['full_saved_neighbors']) == 9
                    and road['id'] == TARGET and road['point_inside'] and road['origin_chunk'] == site['origin']
                    and all(not read['tags'][key]['any_materialized_saved_box_contains_point'] for key in TAGS[1:])
                    and state == {'support': {'Name': 'minecraft:smooth_sandstone'},
                                  'feet': {'Name': 'minecraft:air'}, 'head': {'Name': 'minecraft:air'}}, site)
            rows.append({'approach': point, 'saved_tag_and_structure_details': read,
                         'saved_biome_source': biome, 'saved_state': state})
        archives[f'network_run_{world_id:02d}'] = {'level': binding(level), 'actual_saved_game_time': value['Time'],
                                                 'mob_spawning': value['GameRules']['doMobSpawning'], 'sites': rows}
    return archives


def build():
    packed, tags, adaptation = deployment()
    spots, history = archived_native_controls()
    spec = importlib.util.spec_from_file_location('caravan_archive_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    archived = saved_routes(nbt, spots, tags, adaptation)
    old = Archive(WORK / 'live-run1/world', nbt.Nbt)
    later = Archive(PRIVATE / 'saves/ecology-checkpoint', nbt.Nbt)
    for site in spots:
        checked(all(archive.open(site['origin']) is None for archive in (old, later)), site)
    source = ROOT / 'tools/cod4/interaction-network-acceptance/src/com/dynasty/armorqa/ArmorNetworkQa.java'
    raw = source.read_bytes()
    checked(b'gr.getRule(GameRules.RULE_DOMOBSPAWNING).set(false,null)' in raw.splitlines()[77], source)
    registry = load(ACCEPTANCE / 'normal-run2-observations.json')['observations']
    desert = {}
    for name in SPECIES:
        idx, entry = next((i, x) for i, x in enumerate(registry)
                          if x['kind'] == 'registered_species' and x['id'] == name)
        biome, = (row for row in entry['biomes'] if row['biome'] == 'minecraft:desert')
        checked(entry['category'] == 'creature' and
                biome['native_spawn_entries'] == [{'weight': 1, 'min': 1, 'max': 1}], name)
        desert[name] = {'observation_index': idx, **biome}
    fixed = binding(MAPPED)
    checked(fixed['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        implementation = source_ranges(archive, {
            MC + 'server/level/ServerChunkCache.java': [(349, 362)],
            MC + 'world/level/NaturalSpawner.java': [(208, 225)],
            MC + 'world/level/block/Blocks.java': [(662, 664)],
        })
    return {
        'stage': 'three_desert_caravans_separately_observed_from_natural_swindler_runtime',
        'date_asia_shanghai': '2026-12-03',
        'site_genealogies': spots, 'historical_action_sources': history, 'two_archived_non_ecology_worlds': archived,
        'same_seed_ecology_archive_origin_slots_unavailable': [site['origin'] for site in spots],
        'network_world_creation_source': {'comparison_file': binding(source), 'range': ranges(raw, [(78, 78)])},
        'sealed_ecology_deployment': packed, 'sealed_callback_branch_analysis': binding(HABITAT),
        'old_effective_desert_type_lists': {'source': binding(ACCEPTANCE / 'normal-run2-observations.json'),
                                           'two_target_types': desert},
        'fixed_native_source': {'archive': fixed, 'members': implementation},
        'interpretation': [
            'Three distinct saved desert caravan starts and actual right-click records establish the '
            'alternate Swindler site. Their three approach blocks have dry body cells and sandstone '
            'footing. The saved road reference resolves each caravan; the separate ruin tags have '
            'no qualifying saved start at those same positions.',
            'Both species have an injected CREATURE row in desert, but the caravan only qualifies '
            'for the road branch. The two host interaction archives preserve doMobSpawning=false, '
            'with the corresponding setup source. The ecology checkpoints do not have the name-matched '
            'caravan origin slots. No original weighted draw or birth can be assigned to those sites.',
            'The Ghost Market Boat click is a valid structure-interaction witness. Historical '
            'caravan use, enabled native category, a type draw and later retained native UUID '
            'are distinct observables.',
        ],
        'native_counts': {'births': '24/30', 'pickup': '9/10'},
        'native_or_formal_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(text)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
