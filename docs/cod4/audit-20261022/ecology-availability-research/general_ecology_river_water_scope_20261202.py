"""Compare actual archived River Imp origins with the Snail Maiden water envelope."""

from collections import defaultdict
import importlib.util
from itertools import product
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, MAPPED, binding, checked, ranges
from general_ecology_oil_location_habitats_20261202 import Archive, ORIGINAL, block_pos, battlefield_category_records, frozen_json
from general_ecology_saved_origin_join_20261202 import PRIVATE, NBT_READER, actual_spawner_stack
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_historical_field_join_20261129 import record


BASE=AUDIT.parent/'ecology-acceptance/live-run1'
NEIGHBORS=((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1))


def archive_controls():
    summary=BASE/'summary.json'
    source=BASE/'events.jsonl'
    baseline=AUDIT/'general-oil-historical-player-slot-join-20261129.json'
    checked(binding(source)==json.loads(baseline.read_bytes())['events']['source'],source)
    rows=next(r['proofs'] for r in json.loads(summary.read_bytes())['material_proofs'] if r['id']=='kappa_scale')
    by_line={r['natural_spawn_event_line']:r for r in rows
             if r['species']=='dynasty:river_imp' and r['spawn_biome']=='minecraft:river'}
    origins=[]
    offset=0
    with source.open('rb') as f:
        for n,raw in enumerate(f,1):
            if n in by_line:
                native=json.loads(raw)
                checked(native['kind']=='confirmed_natural_spawn' and native['loaded_from_disk'] is False
                        and actual_spawner_stack(native['native_spawn_stack'])
                        and native['biome']=='minecraft:river' and native['uuid']==by_line[n]['natural_mob_uuid'],n)
                pos=block_pos(map(float,native['pos'].strip('()').split(', ')))
                origins.append({'raw':record(n,offset,raw),'uuid':native['uuid'],'species':native['species'],
                                'historical_biome':native['biome'],'world_tick':native['game_tick'],'pos':pos})
            offset+=len(raw)
            if n>=max(by_line):
                break
    checked(len(origins)==len(by_line) and len(origins)==len({r['pos'] for r in origins}),source)
    return {'summary':binding(summary),'events':binding(source),'origins':origins}


def wet_components(archive,pos):
    x,y,z=pos
    block_window = {}
    for dx,dy,dz in product(range(-3,4),range(-1,2),range(-3,4)):
        point=(x+dx,y+dy,z+dz)
        block_window[point]=archive.readback_block(point)
    wet={point for point, converted in block_window.items() if converted and converted['Name']=='minecraft:water'}
    wet_mask=sum(1 << index for index, point in enumerate(block_window) if point in wet)
    components=[]
    while wet:
        seed=wet.pop()
        cells={seed}
        pending=[seed]
        while pending:
            a,b,c=pending.pop()
            for dx,dy,dz in NEIGHBORS:
                point=(a+dx,b+dy,c+dz)
                if point in wet:
                    wet.remove(point)
                    pending.append(point)
                    cells.add(point)
        components.append({'center_cell_in_component':pos in cells,'count':len(cells),
                           'distinct_xz_columns':len({(a,c) for a,_,c in cells})})
    components.sort(key=lambda r:(not r['center_cell_in_component'],-r['count'],-r['distinct_xz_columns']))
    return {
        'unknown_saved_cells':sum(v is None for v in block_window.values()),
        'feet_state':block_window[pos],'upper_state':block_window[(x,y+1,z)],
        'water_only_six_face_components':components,'literal_water_mask_hex':f'{wet_mask:037x}',
        'center_component_reaches_threshold':any(r['center_cell_in_component'] and r['count']>=12 and r['distinct_xz_columns']>=9
                                                  for r in components),
    }


def main():
    spec=importlib.util.spec_from_file_location('river_saved_nbt',NBT_READER)
    api=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    controls=archive_controls()
    available={}
    candidates=defaultdict(dict)
    for label,world in [('live_run1',ORIGINAL),('later_private',PRIVATE)]:
        archive=Archive(world,api.Nbt)
        level=world/'level.dat'
        seed=api.read(level)['Data']['WorldGenSettings']['seed']
        checked(seed==20261023,level)
        validated=[]
        for row in controls['origins']:
            pos=row['pos']
            blocks=wet_components(archive,pos)
            biome=archive.readback_biome(pos,seed)
            x,_,z=pos
            reserved=sorted({((x+dx)//16,(z+dz)//16) for dx,dz in product((-4,4),repeat=2)})
            opened=[archive.open(key) for key in reserved]
            full=all(chunk and chunk[0]['Status']=='minecraft:full' for chunk in opened)
            static_ok=(biome['saved_block_biome']=='minecraft:river' and blocks['center_component_reaches_threshold']
                       and not blocks['unknown_saved_cells'] and full)
            candidates[row['raw']['line']][label]=static_ok
            validated.append({'live_river_imp_birth_raw_line':row['raw']['line'],'point':pos,'biome':biome,
                              'water':blocks,'chunks_covering_four_block_body_margin':reserved,
                              'all_margin_chunks_saved_full':full})
        available[label]={'level':binding(level),'regions':[binding(p) for p in sorted(archive.paths)],'rows':validated}
    shared=defaultdict(list)
    for r in controls['origins']:
        if all(candidates[r['raw']['line']].values()):
            x,y,z=r['pos']
            shared[(x//16,z//16)].append([x,y,z])
    biome,biome_bind=frozen_json('tags/worldgen/biome/secondary/snail_maiden.json')
    modifier,mod_bind=frozen_json('forge/biome_modifier/secondary_snail_maiden.json')
    checked('#minecraft:is_river' in biome['values'] and modifier['spawners']['type']=='dynasty:snail_maiden',biome)
    pinned=binding(MAPPED)
    checked(pinned['sha256']==ARCHIVE_DIGESTS[MAPPED],MAPPED)
    with ZipFile(MAPPED) as z:
        fluid=source_ranges(z,{MC+'world/level/biome/BiomeManager.java':[(23,25),(31,65),(85,103)],
                               MC+'world/level/chunk/PalettedContainer.java':[(184,201),(309,348)],
                               MC+'world/entity/SpawnPlacements.java':[(177,181)]})
    window=battlefield_category_records(shared,'water_points_in_chunks')
    land=AUDIT/'general-ecology-oil-location-habitats-20261202.json'
    land_window=json.loads(land.read_bytes())['runtime_chunk_category_overlap']
    checked(window['native_gate_log']==land_window['native_gate_log'],land)
    def scope_ids(part):
        return {item['scope'] for item in part['matching_scopes_in_observation_window']}
    shared_scopes=scope_ids(window) & scope_ids(land_window)
    code={'src/main/java/com/dynasty/blueprint/EcologyManager.java':[(47,61)],
          'src/main/java/com/dynasty/expansion/SecondarySpawnHooks.java':[(31,36),(53,70)],
          'src/main/java/com/dynasty/expansion/SecondaryMobs.java':[(32,35),(55,58)]}
    report={
        'stage':'SAVED_RIVER_COLUMNS_CORRELATED_TO_REAL_NATIVE_CONTROL_ORIGINS','date_asia_shanghai':'2026-12-02',
        'historical_river_imp_control':controls,'archived_readback':available,
        'water_mask_order':'Low-to-high bits enumerate dx=-3..3, then dy=-1..1, with dz=-3..3 the innermost loop.',
        'matching_water_and_biome_point_count':sum(map(len,shared.values())),
        'battlefield_native_category_distinct_overlap':window,
        'overlap_with_dry_battlefield_readback':{'report':binding(land),'same_native_scope_ids':sorted(shared_scopes),
                                               'distinct_native_scopes_across_both_reports':len(scope_ids(window) | scope_ids(land_window))},
        'active_and_frozen_spawner_data':[biome_bind,mod_bind],
        'fixed_archive':pinned,'range_checks':fluid,
        'dynasty_source':[{'file':binding(ROOT/p),'ranges':ranges((ROOT/p).read_bytes(),spans)} for p,spans in code.items()],
        'interpretation':[
            'These coordinates come from actual vanilla NaturalSpawner calls for River Imp. The origin record carries the historical river biome. The later Snail Maiden comparison uses saved blocks at the same coordinates.',
            'Only literal water blocks count in this positive lower bound. Submerged plants or waterlogged states can contribute to the live rule independently. Each qualifying center-connected component suffices for the configured any-component threshold of 12 blocks and 9 columns.',
            'The stored biome and footprint support choosing a scene. Neither existing River Imp births nor CATEGORY records can substitute for an independent Snail Maiden placement, accepted admission or later same-object readback.',
        ],
        'preserved_counts':{'formal':'94/1000','natural_births':'24/30','same_uuid_pickup':'9/10'},
        'formal_credit_added':0,'native_credit_added':0,'game_or_java_starts':0,
    }
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
