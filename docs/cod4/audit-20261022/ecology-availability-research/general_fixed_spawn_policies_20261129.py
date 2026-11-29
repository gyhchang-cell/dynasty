"""Bind additional ecology readings to the retained project source archives."""

from hashlib import sha1, sha256
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, MAPPED, binding, checked, ranges
from general_fixed_ecology_references_20261129 import (
    AM_CODE, ARCHIVE_DIGESTS, BASE_DATA, FORGE, LEDGER, MC, data_rows, source_ranges,
)

MIRRORS = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources'
GOETY_JAVA = 'src/main/java/com/Polarice3/Goety/'
AOA_JAVA = 'source/'


def bind_mirror(label, revision, prefix, spans, data_paths):
    root = MIRRORS / label
    manifest = root / 'source.json'
    tree_path = root / 'tree.json'
    source, tree = (json.loads(path.read_bytes()) for path in (manifest, tree_path))
    checked(source['sha'] == tree['sha'] == revision and tree['truncated'] is False, label)
    by_path = {row['path']: row for row in tree['tree'] if row['type'] == 'blob'}
    source_files = {}
    data_files = {}
    for relative, selected in spans.items():
        path = prefix + relative
        node = by_path[path]
        raw = (root / path).read_bytes()
        git_blob = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        checked(node['sha'] == git_blob and node['size'] == len(raw), path)
        checked(all(1 <= first <= last <= len(raw.splitlines()) for first, last in selected), path)
        source_files[path] = {'file': binding(root / path), 'git_blob': git_blob, 'ranges': ranges(raw, selected)}
    for path in data_paths:
        node = by_path[path]
        local = root / path
        record = {'git_blob': node['sha'], 'bytes': node['size'], 'local_bytes_read': False}
        if local.is_file():
            raw = local.read_bytes()
            checked(node['sha'] == sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest(), path)
            record.update({'local_bytes_read': True, 'file': binding(local)})
        data_files[path] = record
    return {'repo': source['repo'], 'revision': revision, 'manifest': binding(manifest),
            'recursive_tree': binding(tree_path), 'source': source_files, 'data': data_files}


def wight():
    mirror = bind_mirror(
        'Polarice3__Goety-2', '02adbe7491767210f63857fa763a6f1de1262cbd', GOETY_JAVA,
        {
            'common/events/ModEvents.java': [(163, 164), (460, 470), (488, 513)],
            'common/events/WightSpawner.java': [(25, 80), (82, 107)],
            'common/entities/ModEntityType.java': [(1533, 1536)],
            'common/entities/hostile/Wight.java': [(83, 84), (1122, 1148)],
            'common/entities/ally/Summoned.java': [(226, 241)],
            'init/ModTags.java': [(205, 205), (270, 271)],
            'config/MainConfig.java': [(128, 129)],
            'config/MobsConfig.java': [(995, 1002)],
            'utils/BlockFinder.java': [(106, 120), (456, 491)],
            'utils/SEHelper.java': [(80, 91), (187, 194)],
        },
        ('src/main/resources/data/goety/tags/entity_types/mini_bosses.json',
         'src/main/resources/data/goety/tags/worldgen/biome/mob_spawn/wight.json',
         'src/main/resources/data/goety/tags/worldgen/biome/mob_spawn/wight_exclude.json'),
    )
    return {
        'stage': 'STATIC_SOURCE_CANDIDATE_DATA_NOT_READ',
        'mechanism': 'Per-level timer and a selected player’s personal soul-energy ratio drive a bounded hostile EVENT encounter.',
        'observations': [
            'The Forge subscriber installs a new spawner per ServerLevel at load and removes it at unload. '
            'Its LevelTickEvent handler lacks a phase filter. It can run on both phases when the host dispatches both; '
            'the value 24000 is a decrement count and cannot independently establish a one-day calendar interval.',
            'The timing interval is debited before the next RNG, availability, game rule and per-player checks. '
            'The chosen player can fail for creative or spectator status, biome allow/exclude tags or a boss-labelled '
            'actor in the inflated 64-block AABB. The energy getter reads the active soul capability or a located totem.',
            'Threshold uses Java float division by configurable max Arca souls, then integer truncation after multiplying by '
            '100. At 9–19 it attempts one and adds a further interval. At 20–89 it attempts one normally. At 90 or above '
            'it attempts one or two. At 15 or above the new actor also changes combat attributes.',
            'Each attempt probes up to sixteen back-direction positions. LOS means an eye-to-target collision ray; the '
            'last probe bypasses it. Position search queries terrain before the final isLoaded and dry-block gates.',
            'The direct finalize call carries EVENT. The helper returns addFreshEntity’s boolean, but the regular scheduler '
            'ignores it and returns 1 for an attempted threshold branch, including failure or two attempted actors. '
            'A separate force command checks that boolean.',
        ],
        'dedup': {
            'EA-0033': 'Phantom uses rest debt and environmental/vanilla placement gates. Wight ties count, timing and strength to soul-ratio tiers.',
            'EA-0034': 'Patrol uses world day and player-village restrictions for a captain-first encounter.',
            'EA-0052': 'Goety grave-soil uses a block tick, local undead table and admission-conditioned source depletion.',
        },
        'evidence_gap': (
            'Source establishes tag checks and phase-neutral subscriber logic. The snapshot omits the three JSON blobs, '
            'installed version and event/actor readback. A separately bound runtime and resources would be needed to claim '
            'actual phase frequency, allowed biome IDs or admitted Wight. The EVENT trigger supplies no NATURAL evidence for Dynasty.'
        ),
        'mirror': mirror,
    }


def pixon():
    mirror = bind_mirror(
        'Tslat__Advent-Of-Ascension', '7919b5fe48599e6105c5740937ce36c36ef21d16', AOA_JAVA,
        {
            'common/registration/AoARegistries.java': [(98, 99), (194, 198)],
            'common/registration/entity/AoACustomSpawners.java': [(14, 24)],
            'common/registration/entity/AoAMiscEntities.java': [(25, 25)],
            'common/registration/entity/variant/PixonVariant.java': [(41, 64)],
            'content/entity/misc/PixonEntity.java': [(105, 125), (127, 145)],
            'content/world/spawner/AoACustomSpawner.java': [(31, 47), (65, 99)],
            'content/world/spawner/PixonSpawner.java': [(35, 77), (79, 119), (121, 153)],
            'event/GlobalEvents.java': [(28, 38), (45, 50)],
        },
        tuple(f'data/aoa3/aoa3/custom_spawner/{name}.json' for name in
              ('t0_pixons', 't1_pixons', 't1_pixons_precasia', 't2_pixons', 't3_pixons', 't4_pixons')),
    )
    return {
        'stage': 'STATIC_SOURCE_CANDIDATE_DATA_NOT_READ',
        'mechanism': 'Data-dispatched custom spawner attempts finite misc Pixon birth with Luck-adjusted search, weighted variant and attempt-based backoff.',
        'observations': [
            'NeoForge modification listener filters registry instances by dimension/flat policy and copies each accepted '
            'configuration into a fresh spawner instance. The type is registered under pixons; the entity itself uses misc.',
            'Eligible ticks use server game time, the passive switch and the mob-spawning gamerule. An attempt sets '
            'its next base time before selecting candidates. Each alive non-spectator player has a chance, then sampled '
            'probe count plus integer-cast Luck. A nonpositive probe count executes no search.',
            'The helper uses offset draws independently on each axis, a ceiling or heightmap path and position checks. '
            'The call’s 40 and 128 are helper arguments, not proof of a Euclidean search annulus. Pixon additionally '
            'checks configured biome, block/support/fluid/collision and optional block-light and sky-light limits.',
            'A factory call passes NATURAL and the Pixon-specific finalizer selects a weighted variant, or a fallback '
            'predicate variant if none is supplied. It then initializes magnitude. After addFreshEntityWithPassengers '
            'is requested, the spawner incurs extra delay and increments its count without an admission boolean.',
            'Subsequent actor tick enforces survival and a magnitude-dependent lifetime. Admission and later living '
            'readback are distinct, and a NATURAL argument in this custom route cannot identify the vanilla cap loop.',
        ],
        'dedup': {
            'EA-0031': 'Cat replenishment anchors to settlement or structure occupancy and local density.',
            'EA-0034': 'Vanilla patrol uses a chosen player and captain-led additional attempts.',
            'EA-0087': 'School spawn data inherits an initial fish phenotype through group finalization; Pixon draws its variant per actor.',
        },
        'evidence_gap': (
            'Tree identifies six configuration blobs, but their bytes and the installed NeoForge dispatch are outside the '
            'retained source set. Do not infer active tiers, concrete rules, release version or successful births from this receipt.'
        ),
        'mirror': mirror,
    }


def mantis_shrimp(archive):
    prefix = 'src/main/resources/data/alexsmobs/'
    mirror = bind_mirror(
        'AlexModGuy__AlexsMobs', '09755dade2cfbdf14839e026d3af446f9d3ff843', AM_CODE,
        {
            'entity/EntityMantisShrimp.java': [(134, 145), (159, 161), (559, 578), (605, 607)],
            'entity/AMEntityRegistry.java': [(72, 72), (188, 188), (357, 363)],
            'world/AMMobSpawnBiomeModifier.java': [(14, 23)],
            'world/AMWorldRegistry.java': [(46, 59), (157, 159)],
            'misc/AMTagRegistry.java': [(209, 209), (229, 229)],
            'config/BiomeConfig.java': [(50, 50)],
            'config/DefaultBiomes.java': [(447, 450)],
            'config/AMConfig.java': [(78, 79), (345, 346)],
        },
        tuple(prefix + path for path in ('forge/biome_modifier/am_mob_spawns.json',
                                        'tags/blocks/mantis_shrimp_spawns.json',
                                        'tags/worldgen/biome/spawns_white_mantis_shrimp.json')),
    )
    return {
        'stage': 'STATIC_SOURCE_CANDIDATE_DATA_NOT_READ',
        'mechanism': 'Water column floor probe uses substrate and a biome-dependent placement veto, with an independent instance rule and phenotype assignment.',
        'observations': [
            'Configured biome insertion requires positive weight, default 15, and adds a WATER_CREATURE group from '
            'one to four. The entity uses that category and registers IN_WATER. Base placement tests water at the '
            'candidate and the block above, while the species-specific predicate performs a distinct vertical scan.',
            'The scan starts at the candidate and walks downward through any nonempty fluid until it stops or '
            'reaches Y=1. It tests the stopping block against a substrate tag and its elevation against sea level '
            'plus one. It samples no horizontal positions. The Y=1 cutoff belongs to this source version.',
            'In the white-variant biome tag, placement rejects on a roll below 0.5. A later instance-side roll '
            'has its own config, default 0, and spawn reason bypass for SPAWNER. The actor obstruction test '
            'calls isUnobstructed independently.',
            'Finalization chooses variant 3 for the tagged biome, one of 0–2 otherwise, and one of 0–3 from a spawn '
            'egg. Natural placement evaluates the candidate position; finalization reads the actor position. The '
            'white reduction changes eligibility, while finalization chooses appearance.',
        ],
        'dedup': {
            'EA-0007': 'Prior record covers a shared biome, dimension, sky, substrate and structure intersection. The distinctive tests here are the vertical search and biome-tag-linked rate and phenotype.',
            'EA-0026': 'Seal is the primary actor in a feeding-entitlement and underwater material-return mechanism. Its shared tag-registry excerpt includes the Mantis Shrimp substrate declaration.',
            'EA-0090': 'The Guardian record uses sky exposure and a placement roll. The new candidate searches for a submerged substrate and uses its biome tag both to suppress attempts and choose the variant.',
        },
        'dynasty_use': (
            'Use the vertical-only policy to frame a comparison against the Snail Maiden horizontal connected-water '
            'predicate and its earlier CREATURE category gate. Keep registration, resolved per-biome rows, placement, '
            'instance and admission as separate checkpoints.'
        ),
        'evidence_gap': 'The pinned tree binds three unavailable data blobs. Tag contents, Forge resolution and runtime readback remain open.',
        'host_placement_comparator': source_ranges(archive, {
            MC + 'world/entity/MobCategory.java': [(7, 14)],
            MC + 'world/entity/SpawnPlacements.java': [(177, 190)],
            MC + 'world/level/NaturalSpawner.java': [(307, 315)],
        }),
        'mirror': mirror,
    }


def stray(archive, data):
    exact = {
        MC + 'world/entity/monster/Skeleton.java': [(16, 21), (27, 42), (44, 95)],
        MC + 'world/entity/monster/Stray.java': [(24, 32)],
        MC + 'world/entity/monster/Monster.java': [(96, 98)],
        MC + 'world/entity/Mob.java': [(1067, 1075), (1205, 1249), (1505, 1509)],
        MC + 'world/entity/Entity.java': [(220, 224), (440, 447), (2438, 2440), (3295, 3305)],
        MC + 'world/entity/LivingEntity.java': [(2610, 2618)],
        MC + 'world/level/block/PowderSnowBlock.java': [(53, 68)],
        MC + 'world/entity/SpawnPlacements.java': [(115, 117)],
        MC + 'server/level/ServerLevel.java': [(814, 816), (855, 866)],
        MC + 'world/level/entity/PersistentEntitySectionManager.java': [(61, 105)],
        FORGE + 'event/ForgeEventFactory.java': [(836, 844)],
    }
    checked(all(token not in archive.read(MC + member) for member in
                ('world/entity/monster/Skeleton.java', 'world/entity/Mob.java')
                for token in (b'canLivingConvert(', b'onLivingConvert(')), 'Conversion hook was added')
    biomes = [data_rows(data, biome, 'monster', 'stray') for biome in ('ice_spikes', 'snowy_plains')]
    checked(all(row['matching_rows'] == [{'type': 'minecraft:stray', 'weight': 80, 'minCount': 4, 'maxCount': 4}]
                for row in biomes), 'Base stray biome data changed')
    return {
        'stage': 'CANDIDATE_READY_FOR_INDEPENDENT_SOURCE_REVIEW',
        'mechanism': 'A living skeleton’s uninterrupted powder-snow flag drives preparatory exposure and a separately persisted transformation timer.',
        'observations': [
            'The block collision sets the specific powder-snow flag. Skeleton checks it before its super.tick. It is '
            'independent of ordinary freeze damage: Skeleton overrides canFreeze to false while its transformation keeps running.',
            'A living, AI-enabled server skeleton starts shaking when its exposure counter reaches 140, then counts from '
            '300 until negative. One observed out-of-snow branch resets exposure to -1 and deactivates the timer. '
            'The save stores an active countdown or -1, and load resumes only a nonnegative countdown. Pre-threshold '
            'exposure starts from the new instance counter. A reopened actor still needs the powder-snow flag when evaluated.',
            'The mapped Skeleton path directly calls Mob.convertTo(STRAY, true). It allocates a distinct object and copies '
            'position and selected state and empties carried slots into the new actor. It requests add and discards the old actor '
            'without checking the add result. Neither of those source methods calls the Forge LivingConversionEvent helpers.',
            'The natural Stray route instead has a registered monster placement predicate, with sky visibility tested from '
            'below the first non-powder block above, and a distinct SPAWNER exception to the sky predicate. The pinned biome '
            'rows independently allow normal spawning. Neither template presence nor a Stray type identifies its origin.',
        ],
        'dedup': {
            'EA-0020': 'Tusklin conversion keys off dimension exposure with its own handoff; the shared replacement API alone gives no second credit.',
            'EA-0047': 'Zombie reinforcement is a damage, position and chance-debit path that keeps the caller. Water conversion appears in its exclusions.',
        },
        'native_credit_condition': 'A new actor requires a confirmed index admission and readback. NATURAL evidence additionally requires the originating NaturalSpawner call, not a transformation, source row, event or effect.',
        'base_biomes': biomes,
        'source': source_ranges(archive, exact),
    }


def main():
    input_files = {path: binding(path) for path in (MAPPED, BASE_DATA, LEDGER)}
    for path in (MAPPED, BASE_DATA):
        checked(input_files[path]['sha256'] == ARCHIVE_DIGESTS[path], path)
    ledger = json.loads(LEDGER.read_bytes())
    checked(ledger['independently_accepted'] == len(ledger['accepted']) == 91, 'Ledger count moved')
    accepted = {(row.get('formal_id') or row['id']): row for row in ledger['accepted']}
    with ZipFile(MAPPED) as archive, ZipFile(BASE_DATA) as data:
        findings = {'stray_powder_snow_conversion': stray(archive, data),
                    'goety_wight_player_soul_threshold': wight(), 'aoa_pixon_custom_passive_spawner': pixon(),
                    'mantis_shrimp_fluid_column_floor': mantis_shrimp(archive)}
        phase_contract = source_ranges(archive, {
            MC + 'server/MinecraftServer.java': [(890, 899)],
            FORGE + 'event/ForgeEventFactory.java': [(948, 956)],
        })
    for reviewed in findings.values():
        comparison = {}
        for item_id, difference in reviewed['dedup'].items():
            row = accepted[item_id]
            prior = binding(ROOT / row['batch'])
            checked(prior['sha256'] == row['batch_sha256'], item_id)
            comparison[item_id] = {'semantic_key': row['semantic_key'], 'accepted_batch': prior, 'difference': difference}
        reviewed['dedup'] = comparison
    report = {
        'date_asia_shanghai': '2026-11-29', 'stage': 'OFFLINE_CANDIDATES_PENDING_INDEPENDENT_REVIEW',
        'inputs': {file['path']: file for file in input_files.values()},
        'forge_level_tick_phase_comparator': phase_contract,
        'findings': findings, 'preserved_counts': {'formal': '91/1000', 'native_births': '24/30',
                                                  'same_uuid_pickup': '9/10'},
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_starts': 0,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
