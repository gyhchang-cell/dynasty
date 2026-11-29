"""Bind new ecology reference mechanisms to existing local archives."""

from hashlib import sha1, sha256
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges


CACHE = ROOT / 'tools/cod4/ecology-acceptance/.work/gradle-home/caches/forge_gradle'
BASE_DATA = CACHE / 'minecraft_repo/versions/1.20.1/client-extra.jar'
FORGE_UNIVERSAL = CACHE / (
    'maven_downloader/net/minecraftforge/forge/1.20.1-47.4.10/forge-1.20.1-47.4.10-universal.jar'
)
AM_SOURCE = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources/AlexModGuy__AlexsMobs'
AM_CODE = 'src/main/java/com/github/alexthe666/alexsmobs/'
ARCHIVE_DIGESTS = {
    MAPPED: '1b3fbc4e77b7523058b8c03ee4c9f8d9db2a6c9bb41f4afc5277f968ad1070e0',
    BASE_DATA: 'f43d1ac034a8907edab190a17501fd4ca2b0af107d4231da364eeca8ab5ee317',
    FORGE_UNIVERSAL: 'bb2f67fc423f09c30ac3d83ab629fa5cc6743a0ce1c2febae46602530f17c8f1',
}
MC = 'net/minecraft/'
FORGE = 'net/minecraftforge/'
LEDGER = AUDIT / 'master-acceptance-ledger.json'


def source_ranges(archive, requests):
    out = {}
    for name, positions in requests.items():
        raw = archive.read(name)
        number_of_lines = len(raw.splitlines())
        for first, last in positions:
            checked(1 <= first <= last <= number_of_lines, (name, first, last))
        out[name] = {'sha256': sha256(raw).hexdigest(), 'ranges': ranges(raw, positions)}
    return out


def data_rows(data, biome, category, species):
    path = f'data/minecraft/worldgen/biome/{biome}.json'
    body = data.read(path)
    entries = json.loads(body)['spawners'][category]
    return {'member': path, 'sha256': sha256(body).hexdigest(),
            'matching_rows': [row for row in entries if row['type'] == f'minecraft:{species}']}


def parrot(archive, data):
    requests = {
        MC + 'world/entity/animal/Parrot.java': [(137, 144), (283, 285)],
        MC + 'world/entity/animal/Ocelot.java': [(226, 244)],
        MC + 'world/entity/animal/Animal.java': [(103, 109)],
        MC + 'world/entity/SpawnPlacements.java': [(53, 66), (100, 104), (177, 190)],
        MC + 'world/level/NaturalSpawner.java': [(115, 120), (167, 184), (208, 225),
                                               (275, 282), (298, 328), (340, 379), (397, 418)],
        MC + 'world/level/levelgen/Heightmap.java': [(140, 150)],
        MC + 'data/worldgen/biome/OverworldBiomes.java': [(95, 113)],
        MC + 'data/worldgen/BiomeDefaultFeatures.java': [(476, 480)],
        MC + 'world/level/block/Blocks.java': [(129, 137), (1161, 1163), (1201, 1203)],
        MC + 'world/level/block/state/BlockBehaviour.java': [(542, 544), (1001, 1003)],
        FORGE + 'common/extensions/IForgeBlockState.java': [(156, 159)],
        FORGE + 'common/extensions/IForgeBlock.java': [(245, 248)],
        FORGE + 'event/ForgeEventFactory.java': [(202, 207)],
    }
    biomes = {biome: data_rows(data, biome, 'creature', 'parrot')
              for biome in ('jungle', 'bamboo_jungle', 'sparse_jungle')}
    common = [{'type': 'minecraft:parrot', 'maxCount': 2, 'minCount': 1, 'weight': 40}]
    checked([q['matching_rows'] for q in biomes.values()] == [common, common, []], 'Parrot base rows changed')
    path = 'data/minecraft/tags/blocks/parrots_spawnable_on.json'
    raw = data.read(path)
    values = json.loads(raw)['values']
    checked(set(values) == {'minecraft:grass_block', 'minecraft:air', '#minecraft:leaves', '#minecraft:logs'},
            'Parrot habitat tag changed')
    return {
        'scope': 'Base Forge 1.20.1 natural placement and chunk-generation position selection for Parrot.',
        'source': source_ranges(archive, requests),
        'base_data': {'spawn_rows': biomes,
                      'tag': {'member': path, 'sha256': sha256(raw).hexdigest(), 'values': values}},
        'evidence_chain': [
            'Base jungle and bamboo jungle provide CREATURE rows with weight 40 and configured bounds 1–2. '
            'The shipped sparse jungle biome has no such row.',
            'ON_GROUND evaluates below-block spawn support and body/head clearance before the Parrot predicate. '
            'The leaf block predicate explicitly allows Parrot and Ocelot. The ordinary sturdy-up support predicate rejects an air block.',
            'The Parrot predicate then checks the below-block tag and raw brightness greater than 8 at the candidate. '
            'Forge placement events can alter the predicate return, with effective data/function overrides outside this base audit.',
            'Periodic NATURAL initial Y is randomly sampled using WORLD_SURFACE before species selection. '
            'The registered MOTION_BLOCKING map is consumed by the separate CHUNK_GENERATION position function. '
            'That map keeps motion-blocking leaves, unlike MOTION_BLOCKING_NO_LEAVES.',
            'Parrot finalization randomly chooses a variant per invocation and initializes a no-baby group record if missing. '
            'Admission and survival require later readbacks of the same entity.',
        ],
        'dynasty_observation': 'For jingwei_bird, record the actual chosen XYZ and ground/clearance/light conditions. '
                               'Dynasty uses NO_RESTRICTIONS for the flying spec and explicitly rejects CHUNK_GENERATION.',
        'closest_reuse': {
            'EA-0007': 'Shared multi-condition sky, substrate and structure configuration.',
            'EA-0008': 'Functional spawn entry and configured offsets.',
            'EA-0039': 'General category and budget plumbing.',
            'EA-0087': 'Tropical fish group phenotype. The Parrot variant branch is contextual, with no separate proposal.',
            'local_ocelot_candidate': 'Shares leaf exception and heightmap. Ocelot uses a random placement result plus '
                                      'post-construction grass/leaves, sea-level and liquid/obstruction checks. '
                                      'Only the two-stage substrate and light decision is considered here.',
        },
        'disposition': 'Candidate for independent semantic review. Zero formal or native credit in this receipt.',
    }


def shulker_spill(archive):
    requests = {
        MC + 'world/entity/item/ItemEntity.java': [(33, 43), (56, 66), (272, 299), (343, 362)],
        MC + 'world/entity/Entity.java': [(219, 226), (331, 335), (1819, 1832)],
        MC + 'world/item/Items.java': [(521, 537)],
        MC + 'world/item/Item.java': [(115, 118), (373, 382)],
        MC + 'world/item/ItemStack.java': [(165, 190)],
        MC + 'world/item/BlockItem.java': [(219, 238)],
        MC + 'world/item/ItemUtils.java': [(45, 52)],
        MC + 'world/inventory/ShulkerBoxSlot.java': [(11, 13)],
        MC + 'world/level/block/entity/ShulkerBoxBlockEntity.java': [(185, 199), (209, 217)],
        MC + 'world/ContainerHelper.java': [(24, 54)],
        MC + 'server/level/ServerLevel.java': [(814, 816), (855, 872)],
        MC + 'world/level/entity/PersistentEntitySectionManager.java': [(78, 105)],
        FORGE + 'common/extensions/IForgeItemStack.java': [(545, 554)],
        FORGE + 'common/extensions/IForgeItem.java': [(734, 743)],
    }
    project = ROOT / 'src/main/java/com/dynasty/expansion/ExpansionContent.java'
    raw = project.read_bytes()
    checked(b'"lantern_oil"' in raw.splitlines()[12] and b'new Item(new Item.Properties())' in raw.splitlines()[12],
            'Dynasty oil registration changed')
    return {
        'scope': 'Fatal damage to a dropped Shulker Box item whose own saved payload already contains ordinary stacks.',
        'source': source_ranges(archive, requests),
        'dynasty_oil_registration': {'file': binding(project), 'ranges': ranges(raw, [(13, 13)])},
        'evidence_chain': [
            'Box items are ordinary BlockItem instances. Applicable damage updates ItemEntity health. '
            'The lethal branch calls the stack destruction hook before discarding the box ItemEntity.',
            'The damage-aware Forge hooks delegate to BlockItem.onDestroyed. It checks actual ShulkerBoxBlock type '
            'and decodes contents only when BlockEntityTag has the typed Items list.',
            'This spill reads entries with ItemStack.of directly. Normal loading into a placed box uses the saved Slot field '
            'with ContainerHelper.loadAllItems, which is a different consumer.',
            'Server-side ItemUtils constructs a new ItemEntity for each decoded stack and requests addFreshEntity. '
            'Each constructor generates a fresh UUID and leaves pickup delay at its initial zero. The admission return value is ignored.',
            'Connect the inventory gain following a spill to the observed payload and the actual pickup UUID.',
        ],
        'limits': 'Plain Lantern Oil has the base Item destructor. The Shulker Box is the source of the spill, '
                  'and its prior storage of the original oil has to be independently observed. No historical containment, '
                  'destruction or receipt of Dynasty oil is inferred.',
        'dynasty_observation': 'Record the old loose oil ItemEntity UUID, the container ItemEntity UUID and each admitted content ItemEntity UUID. '
                               'The original-oil receipt requires an exact UUID match.',
        'closest_reuse': {
            'EA-0066': 'Exemplar-bound living Allay custody and gift. The box route reads a saved NBT payload after fatal damage.',
            'EA-0077': 'Cooking fixture destructive removal, with a different origin, storage owner and output path.',
            'EA-0088': 'Teleportation preserves ItemEntity UUID until a potential merge.',
            'prior_oil_custody': 'Hopper and backpack transfer enter inventory/storage. This covers one later transition from '
                                 'a damaged container item to new loose item entities.',
        },
        'disposition': 'Candidate for independent semantic review. Box colors and generic destruction callbacks add zero.',
    }


def monument_overrides(archive, data):
    requests = {
        MC + 'world/level/chunk/ChunkGenerator.java': [(392, 418)],
        MC + 'world/level/StructureManager.java': [(67, 80), (136, 153)],
        MC + 'world/level/NaturalSpawner.java': [(148, 166), (208, 225), (252, 273)],
        MC + 'world/level/levelgen/structure/Structure.java': [(80, 82), (213, 218)],
        MC + 'world/level/levelgen/structure/StructureSpawnOverride.java': [(9, 19)],
        MC + 'world/level/levelgen/structure/StructureStart.java': [(71, 79)],
        MC + 'world/level/levelgen/structure/StructurePiece.java': [(65, 67)],
        MC + 'world/level/levelgen/structure/structures/OceanMonumentStructure.java': [(30, 71)],
        MC + 'world/level/levelgen/structure/structures/OceanMonumentPieces.java': [(144, 150)],
        MC + 'world/entity/GlowSquid.java': [(88, 90)],
        MC + 'util/random/WeightedRandomList.java': [(35, 41)],
        FORGE + 'event/ForgeEventFactory.java': [(978, 984)],
        FORGE + 'event/level/LevelEvent.java': [(141, 201)],
    }
    monument_member = 'data/minecraft/worldgen/structure/monument.json'
    monument_raw = data.read(monument_member)
    monument = json.loads(monument_raw)
    overrides = monument['spawn_overrides']
    expected_empty = {'bounding_box': 'full', 'spawns': []}
    checked(overrides['axolotls'] == overrides['underground_water_creature'] == expected_empty,
            'Monument empty categories changed')
    checked('creature' not in overrides and monument.get('terrain_adaptation', 'none') == 'none',
            'Monument category or box expansion changed')
    checked(overrides['monster']['spawns'] ==
            [{'type': 'minecraft:guardian', 'maxCount': 4, 'minCount': 2, 'weight': 1}],
            'Monument guardian override changed')
    noise_member = 'data/minecraft/worldgen/noise_settings/overworld.json'
    noise = data.read(noise_member)
    sea_level = json.loads(noise)['sea_level']
    checked(sea_level == 63, 'Shipped Overworld sea level changed')
    return {
        'scope': 'Selective non-fallback of biome spawn tables inside an ocean monument in the pinned base version.',
        'source': source_ranges(archive, requests),
        'base_data': {'structure': {'member': monument_member, 'sha256': sha256(monument_raw).hexdigest(),
                                    'biomes': monument['biomes'], 'spawn_overrides': overrides},
                      'noise_settings': {'member': noise_member, 'sha256': sha256(noise).hexdigest(),
                                         'sea_level': sea_level}},
        'evidence_chain': [
            'At the candidate position the generator loads structure references keyed by Structure, '
            'checks that category’s override and finds a valid start matching piece or full bounds.',
            'The first matching override returns its actual list including an empty list. '
            'Only absence of any matching override falls back to the biome’s list.',
            'Base monument data explicitly returns empty lists for AXOLOTLS and UNDERGROUND_WATER_CREATURE under full containment '
            'and replaces the MONSTER list with guardians. It has no CREATURE override.',
            'Forge PotentialSpawns applies after table choice. If the resulting list is empty, getRandom returns Optional.empty. '
            'The natural loop ends that group attempt, and movement can invalidate an already selected row at the next position.',
        ],
        'reachability_limit': 'With base sea level 63, the Glow Squid predicate permits Y at most 30. '
                              'The uninflated nominal monument box starts at Y=39. The two base Y ranges are disjoint. '
                              'Modded sea levels, geometry, predicates and event listeners can change these bounds.',
        'dynasty_observation': 'For the six missing CREATURE species, capture the actual selected table/category and row at the candidate, '
                               'separately from the Dynasty habitat tag or a nearby structure start. '
                               'The monument’s explicit empty categories are axolotls and underground aquatic creatures.',
        'closest_reuse': {
            'EA-0003': 'Twilight Forest chooses conquest- and part-index-dependent landmark distributions. '
                       'The monument explicitly returns an empty category through the native override path.',
            'EA-0039': 'An open category can encounter an empty table. A closed category stops before table selection.',
            'EA-0090': 'The existing Guardian placement reference runs after list selection.',
            'local_fortress_candidate': 'Fortress is a special positive MONSTER table producer gated on nether bricks '
                                        'and structure geometry. This receipt covers the explicit empty-table branch only.',
        },
        'disposition': 'Candidate for independent semantic review, no native occurrence or suppressed-spawn credit.',
    }


def alexs_mobs_water_and_structure(archive, data):
    metadata = AM_SOURCE / 'source.json'
    manifest = AM_SOURCE / 'tree.json'
    revision = json.loads(metadata.read_bytes())['sha']
    tree = json.loads(manifest.read_bytes())
    checked(revision == tree['sha'] == '09755dade2cfbdf14839e026d3af446f9d3ff843'
            and tree['truncated'] is False, 'AlexsMobs repository pin changed')
    blobs = {row['path']: row['sha'] for row in tree['tree'] if row['type'] == 'blob'}

    def source_files(requests):
        sources = {}
        for member, positions in requests.items():
            name = AM_CODE + member
            path = AM_SOURCE / name
            raw = path.read_bytes()
            digest = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
            checked(digest == blobs[name], name)
            checked(all(1 <= first <= last <= len(raw.splitlines()) for first, last in positions), name)
            sources[member] = {'file': binding(path), 'git_blob': digest, 'ranges': ranges(raw, positions)}
        return sources

    resources = {}
    for directory in ('biome_modifier', 'structure_modifier'):
        member = f'src/main/resources/data/alexsmobs/forge/{directory}/am_mob_spawns.json'
        resources[directory] = {'path_in_tree': member, 'git_blob': blobs[member],
                                'local_raw_available': (AM_SOURCE / member).is_file()}
    with ZipFile(FORGE_UNIVERSAL) as packaged:
        coremods = packaged.read('META-INF/coremods.json')
        entry = json.loads(coremods)['field_to_method']
        transform = packaged.read(entry)
        checked(b'net.minecraft.world.level.levelgen.structure.Structure' in transform and
                b"ASMAPI.mapField('f_226555_'), 'getModifiedStructureSettings'" in transform,
                'The official structure field redirect changed')
    shipwreck_member = 'data/minecraft/worldgen/structure/shipwreck.json'
    shipwreck = data.read(shipwreck_member)
    checked(json.loads(shipwreck)['spawn_overrides'] == {}, 'Base shipwreck no longer has an empty override map')
    additional_forge = {
        MC + 'world/level/levelgen/structure/Structure.java': [(59, 70), (168, 183)],
        MC + 'world/level/levelgen/structure/BuiltinStructures.java': [(15, 16)],
        MC + 'world/level/biome/Biome.java': [(92, 94)],
        FORGE + 'common/world/ModifiableStructureInfo.java': [(37, 46), (75, 90)],
        FORGE + 'common/world/StructureSettingsBuilder.java': [(40, 57), (79, 86)],
        FORGE + 'server/ServerLifecycleHooks.java': [(91, 99), (222, 246)],
    }
    shared = {
        'source_revision': revision, 'metadata': binding(metadata), 'git_tree': binding(manifest),
        'required_modifier_resources': resources,
        'shared_entrypoints': source_files({
            'AlexsMobs.java': [(99, 106)],
            'world/AMMobSpawnBiomeModifier.java': [(13, 32)],
            'world/AMWorldRegistry.java': [(42, 57)],
            'config/BiomeConfig.java': [(108, 137)],
            'entity/AMEntityRegistry.java': [(357, 363)],
        }),
        'scope': ('Verified local Git blobs and independently pinned Forge implementation. '
                  'The AlexsMobs deployment JSON bodies and active configs were unavailable locally. '
                  'No active installation or successful transform is inferred.'),
    }
    blobfish = {
        'source': source_files({
            'entity/EntityBlobfish.java': [(67, 69), (79, 101), (135, 161), (211, 224), (245, 299), (313, 315)],
            'client/render/RenderBlobfish.java': [(22, 34)],
            'entity/AMEntityRegistry.java': [(60, 60), (178, 178)],
            'world/AMWorldRegistry.java': [(124, 126)],
            'config/AMConfig.java': [(55, 57), (322, 324)],
            'config/CommonConfig.java': [(365, 366), (500, 500)],
            'config/BiomeConfig.java': [(39, 39)],
            'config/DefaultBiomes.java': [(316, 317)],
        }),
        'mechanism': [
            'The Java modifier adds WATER_AMBIENT to a positive-weight configured biome with group bounds 2–2. Default config '
            'starts from deep ocean, weight 30, no separate instance roll, and absolute spawn Y ceiling 25.',
            'The placement predicate requires water at candidate and above plus the configured Y ceiling. SPAWNER bypasses that '
            'predicate’s environmental branch. The created mob invokes the separate instance roll and native position checks still apply.',
            'The live body update probes ten cells from current Y through current Y+9 and considers each water or solid. '
            'It recomputes the depressurized render state from the current probe. '
            'The renderer consumes it for model and texture. Ordinary NBT saves it and the bucket payload keeps scale and Slimed.',
            'Slimed modifies air handling and custom persistence separately. The mob’s appearance, scale or survival can therefore '
            'change, persist or be restored through other paths independent of initial natural admission.',
        ],
        'dynasty_observation': 'For snail_maiden, capture water-body placement at the natural callback, fresh world admission and a later same-entity observation.',
        'disposition': 'Local source comparison. Retain as a distinct candidate only if independent review accepts the split between '
                       'depth-gated admission and ongoing column-derived state. Deep-water difficulty and generic buckets alone add zero.',
    }
    skelewag = {
        'source': source_files({
            'world/AMWorldRegistry.java': [(27, 40), (277, 279)],
            'world/AMMobSpawnStructureModifier.java': [(13, 35)],
            'entity/AMEntityRegistry.java': [(129, 129), (228, 228)],
            'entity/EntitySkelewag.java': [(71, 81), (194, 196), (224, 238)],
            'config/AMConfig.java': [(159, 160), (257, 257), (426, 427), (511, 511)],
            'config/CommonConfig.java': [(467, 468), (508, 508)],
            'config/DefaultBiomes.java': [(752, 755)],
        }),
        'forge_consumer': source_ranges(archive, additional_forge),
        'forge_coremod': {'registry_member_sha256': sha256(coremods).hexdigest(), 'entry': entry,
                          'sha256': sha256(transform).hexdigest(), 'ranges': ranges(transform, [(16, 25)])},
        'base_shipwreck': {'member': shipwreck_member, 'sha256': sha256(shipwreck).hexdigest(),
                           'spawn_overrides': {}},
        'mechanism': [
            'The same configuration flag directs regular selection into either base SHIPWRECK structure overrides '
            'with group bounds 1–2, or configured biome entries with group bounds 2–3. Positive weight is required for either route. '
            'SHIPWRECK_BEACHED has a separate key. The source default enables the restriction.',
            'The Forge builder creates a missing category with PIECE containment and copies an existing category if present. '
            'After startup modifiers, the packaged Structure settings field redirect is designed to make spawnOverrides read '
            'the modified record. This is a source-and-transformer connection plus a documented missing deployment input.',
            'Both table routes use the same aquatic Skelewag placement checks and separate instance roll. '
            'The original entity finalization imposes a 15-block home in restricted mode. A possible Drowned rider '
            'is a separate creation route and earns no second candidate here.',
        ],
        'dynasty_observation': 'For night_watchman, swindler and famished_refugee, record the actual table selection, '
                               'the typed structure and exact bounds if used, and the same-entity lifecycle. '
                               'Record whether finalization comes from the NATURAL spawner or the STRUCTURE helper.',
        'disposition': 'The complementary configuration branches form one candidate. Keep zero credit and deployment unconfirmed '
                       'until the exact modifier resources and an independent semantic decision are available.',
    }
    return shared, blobfish, skelewag


def dynasty_reference_crosswalk():
    paths = {
        'src/main/java/com/dynasty/expansion/SecondarySpawnHooks.java': [(19, 36), (41, 77)],
        'src/main/java/com/dynasty/expansion/SecondaryMobs.java': [(15, 21), (34, 37), (55, 58)],
        'src/main/java/com/dynasty/blueprint/EcologyManager.java': [(46, 61)],
    }
    bindings = {}
    for name, positions in paths.items():
        path = ROOT / name
        bindings[name] = {'file': binding(path), 'ranges': ranges(path.read_bytes(), positions)}
    return {
        'dynasty_sources': bindings,
        'shared_evidence': 'Capture the actual CREATURE row at the candidate and a subsequent admitted live entity '
                           'with the same UUID. These research references add fields for the observation.',
        'species': {
            'famished_refugee': 'Record loaded ghost-site or ruin start and the 16-block expanded bounds test.',
            'swindler': 'Record the road start and the 16-block expanded bounds test.',
            'night_watchman': 'Record loaded road or military start, exact predicate position and the isDay result.',
            'herb_picker': 'Record the configured biome, actual selected row and standing space from the ordinary terrestrial branch.',
            'jingwei_bird': 'Record periodic candidate Y, body clearance and dry cell from the flying branch.',
            'snail_maiden': 'Record the center water predicate, local connected-water result and whole-footprint loaded check.',
        },
    }


def main():
    ledger = json.loads(LEDGER.read_bytes())
    accepted = {row['id']: row['semantic_key'] for row in ledger['accepted']}
    archives = {}
    for path, expected in ARCHIVE_DIGESTS.items():
        info = binding(path)
        checked(info['sha256'] == expected, path)
        archives[info['path']] = info
    with ZipFile(MAPPED) as sources, ZipFile(BASE_DATA) as data:
        candidates = {'parrot_layered_canopy_placement': parrot(sources, data),
                      'shulker_box_fatal_damage_payload_spill': shulker_spill(sources),
                      'monument_category_explicit_empty_override': monument_overrides(sources, data)}
        shared, blobfish, skelewag = alexs_mobs_water_and_structure(sources, data)
        candidates['blobfish_admission_vs_live_column_state'] = blobfish
        candidates['skelewag_config_selects_biome_or_structure_producer'] = skelewag
    previous_owner = AUDIT / 'general-frog-pixie-toretoise-ghost-existing-whole-owner-exclusions-20261110.json'

    print(json.dumps({
        'date': '2026-11-29',
        'status': 'OFFLINE_FIXED_SOURCE_CANDIDATES',
        'source_archives': archives,
        'formal_ledger': binding(LEDGER),
        'formal_count': ledger['independently_accepted'],
        'overlap_entries': {code: accepted[code] for code in
                            ('EA-0003', 'EA-0007', 'EA-0008', 'EA-0039', 'EA-0066',
                             'EA-0077', 'EA-0087', 'EA-0088', 'EA-0090')},
        'references': candidates,
        'alexs_mobs_shared_bindings': shared,
        'dynasty_reference_crosswalk': dynasty_reference_crosswalk(),
        'deduplicated_candidate': {
            'reference': 'Ice and Fire Pixie house, contained inventory and re-created actor',
            'previous_whole_owner': binding(previous_owner),
            'disposition': 'The earlier complete judgment owns capture, held stack transfer, release and production.',
        },
        'new_formal_credit': 0,
        'new_native_credit': 0,
        'historical_scenes_or_fixture_replayed': 0,
        'game_starts': 0,
    }, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
