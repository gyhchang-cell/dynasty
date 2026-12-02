"""Read saved structure and biome prerequisites around archived natural oil observations."""

from collections import defaultdict
from hashlib import sha256
import importlib.util
import json
from math import floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, MAPPED, binding, checked, ranges
from general_ecology_saved_origin_join_20261202 import WORK, PRIVATE, NBT_READER
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_destination_fields_20261202 import ORIGINAL, read_chunk
from general_oil_historical_field_join_20261129 import record


TAGS = ('ecology/roads', 'blueprint/military_sites', 'blueprint/ghost_sites', 'secondary/ruins')
SPECIES = ('night_watchman', 'swindler', 'famished_refugee', 'lantern_ghost')
MASK64 = (1 << 64) - 1
DATA = ROOT/'src/main/resources/data/dynasty'
FROZEN_DATA = WORK/'frozen/src/main/resources/data/dynasty'


def block_pos(pos):
    return tuple(floor(v) for v in pos)


def chunks_near_block(pos):
    x, _, z = pos
    return [(x // 16 + dx, z // 16 + dz) for dx in (-1,0,1) for dz in (-1,0,1)]


def frozen_json(relative):
    active, frozen = DATA/relative, FROZEN_DATA/relative
    raw = active.read_bytes()
    checked(raw == frozen.read_bytes(), relative)
    return json.loads(raw), {'workspace': binding(active), 'frozen': binding(frozen)}


def next_seed(seed, salt):
    return (seed * (seed * 6364136223846793005 + 1442695040888963407) + salt) & MASK64


def winning_quart(pos, world_seed):
    seed = int.from_bytes(sha256(world_seed.to_bytes(8,'little',signed=True)).digest()[:8],'little')
    adjusted = tuple(v - 2 for v in pos)
    base = tuple(v >> 2 for v in adjusted)
    fractions = tuple((v & 3) / 4 for v in adjusted)
    best, winning = float('inf'), base
    for n in range(8):
        flags = tuple(int(bool(n & bit)) for bit in (4,2,1))
        q = tuple(a + b for a,b in zip(base,flags))
        reduced = seed
        for value in q + q:
            reduced = next_seed(reduced,value)
        offsets=[]
        for _ in range(3):
            offsets.append((((reduced >> 24) & 1023) / 1024 - 0.5) * 0.9)
            reduced=next_seed(reduced,seed)
        terms=[f - flip + offset for f,flip,offset in zip(fractions,flags,offsets)]
        d=terms[2]**2 + terms[1]**2 + terms[0]**2
        if d < best:
            best, winning = d, q
    return winning


class Archive:
    def __init__(self, world, parser):
        self.world=world
        self.parser=parser
        self.decoded={}
        self.paths=set()

    def open(self, coord):
        if coord not in self.decoded:
            x,z=coord
            rel=f'region/r.{x//32}.{z//32}.mca'
            self.decoded[coord]=read_chunk(self.world,rel,coord,self.parser)
            if self.decoded[coord]:
                self.paths.add(self.world/rel)
        return self.decoded[coord]

    def readback_biome(self, pos, seed):
        qx,qy,qz=winning_quart(pos,seed)
        opened=self.open((qx//4,qz//4))
        checked(opened is not None, (self.world, pos, qx,qy,qz))
        chunk, loc=opened
        section,= [s for s in chunk['sections'] if s['Y']==qy//4]
        values=section['biomes']
        palette=values['palette']
        if len(palette)==1:
            value=palette[0]
        else:
            bits=(len(palette)-1).bit_length()
            cells_per_word=64//bits
            index=((qy & 3) << 4) | ((qz & 3) << 2) | (qx & 3)
            word,cell=divmod(index,cells_per_word)
            value=palette[(values['data'][word] >> (cell*bits)) & ((1 << bits)-1)]
        return {'saved_block_biome':value,'chosen_noise_quart':[qx,qy,qz],'section_y':qy//4,'raw_chunk':loc}

    def readback_block(self, pos):
        x,y,z=pos
        opened=self.open((x//16,z//16))
        if opened is None or opened[0]['Status']!='minecraft:full':
            return None
        chunk,_=opened
        section,=[s for s in chunk['sections'] if s['Y']==y//16]
        storage=section['block_states']
        values=storage['palette']
        if len(values)==1:
            return values[0]
        bits=max(4,(len(values)-1).bit_length())
        index=((y & 15)<<8) | ((z & 15)<<4) | (x & 15)
        word,slot=divmod(index,64//bits)
        return values[(storage['data'][word]>>(slot*bits)) & ((1<<bits)-1)]

    def readback_blocks(self, pos):
        x,y,z=pos
        return {name:self.readback_block((x,y+offset,z))
                for name,offset in [('support',-1),('feet',0),('head',1)]}


def reference_coord(packed):
    lo=packed & 0xffffffff
    return (lo - (1<<32) if lo>=1<<31 else lo, packed>>32)


def scan_tags(archive, pos, by_tag, adapt):
    full = {}
    for coord in chunks_near_block(pos):
        loaded=archive.open(coord)
        if loaded and loaded[0]['Status']=='minecraft:full':
            full[coord]=loaded
    summaries = {}
    for tag, allowed in by_tag.items():
        raw_ref_count=0
        references=defaultdict(set)
        direct=set()
        kinds_by_coord=defaultdict(set)
        for coord,(chunk,_) in full.items():
            entries=chunk['structures']
            for kind, start in entries['starts'].items():
                if kind in allowed and start.get('Children'):
                    direct.add((kind,coord))
            for kind, values in entries['References'].items():
                if kind not in allowed:
                    continue
                for val in values:
                    raw_ref_count+=1
                    target=reference_coord(val)
                    references[(kind,target)].add(coord)
                    kinds_by_coord[target].add(kind)
        starts=[]
        for kind, coord in sorted(direct | set(references)):
            loaded=archive.open(coord)
            if not loaded or loaded[0]['Status']!='minecraft:full':
                starts.append({'id':kind,'origin_chunk':coord,'has_full_saved_start':False})
                continue
            body,raw=loaded
            start=body['structures']['starts'].get(kind,{})
            boxes=[child['BB'] for child in start.get('Children',())]
            inside=False
            inside_without_terrain_padding=False
            query_bbox=None
            if boxes:
                checked(start['id']==kind and (start['ChunkX'],start['ChunkZ'])==coord,(kind,coord))
                padding=16 + (12 if adapt[kind]!='none' else 0)
                query_bbox=[min(b[i] for b in boxes)-padding for i in range(3)]
                query_bbox += [max(b[i] for b in boxes)+padding for i in range(3,6)]
                inside=all(query_bbox[i]<=pos[i]<=query_bbox[i+3] for i in range(3))
                terrain_pad=padding-16
                inside_without_terrain_padding=all(query_bbox[i]+terrain_pad<=pos[i]<=query_bbox[i+3]-terrain_pad
                                                   for i in range(3))
            starts.append({'id':kind,'origin_chunk':coord,'has_full_saved_start':bool(boxes),'origin_raw_chunk':raw,
                           'is_direct_at_a_neighbor': (kind,coord) in direct,
                           'referenced_from_saved_chunks':sorted(references[(kind,coord)]),
                           'child_bounding_boxes':boxes,'inclusive_query_box':query_bbox,'point_inside':inside,
                           'point_inside_if_only_16_expansion':inside_without_terrain_padding})
        ambiguous=any(len(kinds)>1 for kinds in kinds_by_coord.values()) or raw_ref_count>64
        summaries[tag]={'saved_reference_count_before_dedup':raw_ref_count,'matching_saved_starts':starts,
                        'any_materialized_saved_box_contains_point':any(s.get('point_inside') is True for s in starts),
                        'dedup_or_budget_can_depend_on_live_iteration':ambiguous}
    indexed=sorted(full)
    seen={k for root,_ in full.values() for bucket in root['structures'].values() for k in bucket}
    return {'full_saved_neighbors':indexed,'all_stored_structure_keys_in_full_neighbors':sorted(seen),'tags':summaries}


def known_native_biomes(archive, log_binding, previous, seed):
    path=ROOT/log_binding['path']
    origin_rows=previous['events']['origin_rows']
    controls=[]
    with path.open('rb') as reader:
        for origin in origin_rows:
            meta=origin['natural_birth']['raw']
            reader.seek(meta['byte_offset'])
            raw=reader.read(meta['bytes'])
            checked(sha256(raw).hexdigest()==meta['sha256'], meta['line'])
            row=json.loads(raw)
            pos=block_pos(map(float,row['pos'].strip('()').split(', ')))
            biome=archive.readback_biome(pos,seed)
            checked(biome['saved_block_biome']==row['biome'], (meta['line'],row['biome'],biome))
            controls.append({'native_birth_line':meta,'raw_biome':row['biome'],'readback':biome})
    return controls


def runtime_chunk_join(saved_review):
    original_points={tuple(r['pos']) for r in saved_review['live_run1']['distinct_block_points']
                     if r['two_air_cells_above_grass_or_sand']}
    later_points={tuple(r['pos']) for r in saved_review['later_private']['distinct_block_points']
                  if r['two_air_cells_above_grass_or_sand']}
    selected=original_points & later_points
    destination=defaultdict(list)
    for x,y,z in sorted(selected):
        destination[(x//16,z//16)].append([x,y,z])
    return battlefield_category_records(destination,'seven_dry_points_in_chunks')


def battlefield_category_records(destination, points_key):
    root=AUDIT.parent/'ecology-native-acceptance/inputs-01/runtime-04'
    phase=root/'native-driver.jsonl'
    gated=root/'native-gates/native-gates.jsonl'
    boundaries={}
    offset=0
    with phase.open('rb') as reader:
        for n,line in enumerate(reader,1):
            row=json.loads(line)
            if row.get('scene')=='battlefield' and row['kind'] in {'scene_window_started','scene_window_ended'}:
                checked(row['kind'] not in boundaries, phase)
                boundaries[row['kind']]={'raw':record(n,offset,line),'value':row}
            offset+=len(line)
    start,end=(boundaries[key]['value']['game_time'] for key in ('scene_window_started','scene_window_ended'))
    known={
        'native_persistent_chunk_opportunity',
        'actual_native_creature_category_return',
        'native_chunk_loop_return',
    }
    matching=defaultdict(dict)
    offset=0
    with gated.open('rb') as reader:
        for n,line in enumerate(reader,1):
            row=json.loads(line)
            chunk=tuple(row.get('chunk',()))
            tick=row.get('overworld_game_time')
            if chunk in destination and row['kind'] in known and start <= tick < end:
                scope=matching[(row['scope_id'],chunk,tick)]
                checked(row['kind'] not in scope, (n,row['kind']))
                scope[row['kind']]={'raw':record(n,offset,line),'value':row}
            offset+=len(line)
    paired=[]
    for (sid,chunk,tick),scope in sorted(matching.items()):
        checked(set(scope)==known,(sid,chunk))
        entry=scope['native_persistent_chunk_opportunity']
        cat=scope['actual_native_creature_category_return']
        terminal=scope['native_chunk_loop_return']
        checked(entry['value']['dimension']=='minecraft:overworld' and entry['value']['native_spawn_friendlies']
                and entry['value']['native_persistent_phase'] and entry['value']['native_calculator_identity_observed']
                and terminal['value']['paired_return'] and terminal['value']['creature_category_return_count']==1
                and entry['raw']['line']<cat['raw']['line']<terminal['raw']['line'],sid)
        closed=cat['value']['actual_category_return'] is False
        paired.append({'scope':sid,'chunk':chunk,'game_tick':tick,'candidate_saved_points_here':destination[chunk],
                       'creature_category_closed_before_selection':closed,
                       'local_result_observed':cat['value']['local_evaluation_observed'],
                       'records':scope})
    return {'driver_log':binding(phase),'native_gate_log':binding(gated),'archived_battlefield_window':boundaries,
            points_key:[{'chunk':k,'points':v} for k,v in sorted(destination.items())],
            'matching_scopes_in_observation_window':paired,
            'reading':'The source scopes are exact matching chunks of the previous native battlefield scene. '
                      'A closed category precedes choosing any species or candidate position. '
                      'This joint read does not assign a per-position rejection or claim every game tick was sampled.'}


def main():
    oil=AUDIT/'general-oil-original-uuid-destination-fields-20261202.json'
    positions=json.loads(oil.read_bytes())['recorded_original_uuid_scope']
    ref=AUDIT/'general-oil-historical-player-slot-join-20261129.json'
    previous=json.loads(ref.read_bytes())
    observations=AUDIT.parent/'ecology-acceptance/normal-run2-observations.json'
    active={}
    for row in json.loads(observations.read_bytes())['observations']:
        if row.get('kind')=='registered_species' and row['id'] in SPECIES:
            active[row['id']]=sorted(b['biome'] for b in row['biomes'])
    checked(set(active)==set(SPECIES),observations)
    tags={}
    adaptation={}
    resources={}
    for tag in TAGS:
        obj, refs=frozen_json(f'tags/worldgen/structure/{tag}.json')
        checked(all(x.startswith('dynasty:') for x in obj['values']),tag)
        tags[tag]=set(obj['values'])
        resources[tag]=refs
    for val in sorted(set().union(*tags.values())):
        name=val.split(':',1)[1]
        obj,refs=frozen_json(f'worldgen/structure/{name}.json')
        adaptation[val]=obj.get('terrain_adaptation','none')
        resources[val]=refs
    spec=importlib.util.spec_from_file_location('habitat_nbt',NBT_READER)
    parser=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    report={}
    for label,world in [('live_run1',ORIGINAL),('later_private',PRIVATE)]:
        archive=Archive(world,parser.Nbt)
        leveldata=parser.read(world/'level.dat')
        seed=leveldata['Data']['WorldGenSettings']['seed']
        checked(seed==20261023,world)
        points=[]
        standing={}
        counts=defaultdict(int)
        controls=known_native_biomes(archive,positions['raw_source'],previous,seed) if label=='live_run1' else []
        for anchor in positions['first_and_last_known_live_positions']:
            pos=block_pos(anchor['pos'])
            biome=archive.readback_biome(pos,seed)
            if pos not in standing:
                standing[pos]=archive.readback_blocks(pos)
            scanned=scan_tags(archive,pos,tags,adaptation)
            inside={k:v['any_materialized_saved_box_contains_point'] for k,v in scanned['tags'].items()}
            branches={
                'night_watchman': inside[TAGS[0]] or inside[TAGS[1]], 'swindler': inside[TAGS[0]],
                'famished_refugee': inside[TAGS[2]] or inside[TAGS[3]], 'lantern_ghost': inside[TAGS[2]] or inside[TAGS[3]],
            }
            matches={k: {'saved_region_gate': f,'registered_in_biome_at_prior_native_scan':biome['saved_block_biome'] in active[k]}
                     for k,f in branches.items()}
            for key,val in matches.items():
                counts[key]+=all(val.values())
            points.append({'original_oil_uuid':anchor['uuid'],'point_stage':anchor['end'],'raw_line':anchor['raw']['line'],
                           'block_pos':pos,'biome':biome,'region_lookup_readback':scanned,'partial_matches':matches})
        report[label]={'level':binding(world/'level.dat'),'native_biome_controls':controls,'anchors':points,
                       'counts_where_saved_structure_and_biome_match':dict(counts),
                       'distinct_block_points':[{'pos':pos,'states':blocks,
                           'two_air_cells_above_grass_or_sand':blocks['feet']['Name']=='minecraft:air'
                           and blocks['head']['Name']=='minecraft:air'
                           and blocks['support']['Name'] in {'minecraft:grass_block','minecraft:sand'}}
                           for pos,blocks in sorted(standing.items())],
                       'ordered_region_bindings':[binding(path) for path in sorted(archive.paths)]}
    native=binding(MAPPED)
    checked(native['sha256']==ARCHIVE_DIGESTS[MAPPED],MAPPED)
    with ZipFile(MAPPED) as z:
        spans=source_ranges(z,{
            MC+'world/level/biome/BiomeManager.java':[(23,25),(31,65),(85,103)],
            MC+'util/LinearCongruentialGenerator.java':[(3,10)],
            MC+'world/level/chunk/PalettedContainer.java':[(184,201),(309,348)],
            MC+'world/level/NaturalSpawner.java':[(99,119)],
            MC+'world/level/levelgen/structure/Structure.java':[(76,82)],
            MC+'world/level/levelgen/structure/StructureStart.java':[(71,79),(116,118)],
        })
    definitions={
        'src/main/java/com/dynasty/expansion/SecondarySpawnHooks.java':[(31,59),(64,77)],
        'src/main/java/com/dynasty/expansion/SecondaryMobs.java':[(15,19),(55,58)],
        'src/main/java/com/dynasty/entity/DynastySpawnPlacement.java':[(34,48)],
        'src/main/java/com/dynasty/blueprint/LoadedStructureRegions.java':[(12,38)],
        'src/main/java/com/dynasty/structure/BattlefieldStructure.java':[(11,29)],
    }
    print(json.dumps({
        'stage':'READ_ONLY_BIOME_AND_SAVED_STRUCTURE_PREREQUISITES','date_asia_shanghai':'2026-12-02',
        'source_oil_receipt':binding(oil),'raw_event_baseline':binding(ref),'observed_biome_table':binding(observations),
        'source_tag_and_terrain_adaptation':resources,'reviewed_snapshots':report,'native_source':native,'native_spans':spans,
        'runtime_chunk_category_overlap':runtime_chunk_join(report),
        'dynasty_predicate_sources':[{'file':binding(ROOT/file),'ranges':ranges((ROOT/file).read_bytes(),loc)} for file,loc in definitions.items()],
        'interpretation': [
            'Each position belongs to an observed live oil item after the source death. It is an archived search anchor, independently of any later target spawning attempt.',
            'The block-state records describe the support and two body cells at the saved coordinates. They do not recreate a live collision query or full chunk residency.',
            'Saved FULL, biome lookup, starts and structure tags establish file-backed prerequisites only. Actual loaded neighbor and start chunks, nighttime, body collision, local density, native category access and same-object admission remain separate.',
            'The unobserved cases remain open. The audit collects no formal or game credit and does not run a scene.',
        ],
        'counts_preserved':{'formal':'94/1000','natural_births':'24/30','same_uuid_pickup':'9/10'},
        'formal_credit_added':0,'native_credit_added':0,'game_or_java_starts':0,
    },ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
