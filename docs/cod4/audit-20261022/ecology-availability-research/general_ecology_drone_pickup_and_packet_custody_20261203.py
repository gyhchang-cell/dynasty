"""Compare fixed drone inventory transfer with actual player pickup evidence."""

import argparse
import json
from pathlib import PurePosixPath
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_mod_loose_item_identity_20261203 import PNC, PNC_COPY
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH
from general_ecology_saved_origin_join_20261202 import WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import LAST, OUTPUT as STATS, load


OUTPUT = AUDIT / 'general-ecology-drone-inventory-and-pickup-packet-custody-candidate-20261203.json'
CUSTODY = AUDIT / 'general-lantern-oil-retained-holder-inventory-20261203.json'
REVISION = '93d04cc52714742c4ef747eed82528d0fdbde581'
REVIEWED_LEDGER_KEYS = ('EA-0025', 'EA-0045', 'EA-0066', 'EA-0088', 'EA-0098')


def drone_source():
    meta = PNC / 'source.json'
    copy = PNC_COPY / 'source.json'
    info = load(meta)
    checked(info['repo'] == 'TeamPneumatic/pnc-repressurized' and info['sha'] == REVISION
            and meta.read_bytes() == copy.read_bytes(), meta)
    sources = {}
    for member, span in {
        'common/drone/ai/DroneEntityAIPickupItems.java': [(40, 52), (57, 81), (85, 110), (116, 143)],
        'common/drone/ai/DroneAIManager.java': [(353, 375)],
        'common/drone/progwidgets/ProgWidgetPickupItem.java': [(48, 63), (75, 92)],
        'common/entity/drone/DroneEntity.java': [(157, 163), (1145, 1151), (1189, 1192),
                                               (1293, 1296), (1541, 1544)],
        'common/entity/drone/AbstractDroneEntity.java': [(30, 33)],
        'common/block/entity/drone/ProgrammableControllerBlockEntity.java': [(481, 488), (500, 516),
                                                                          (573, 579), (732, 735)],
        'common/pneumatic_armor/handlers/MagnetHandler.java': [(68, 98)],
    }.items():
        rel = 'src/main/java/me/desht/pneumaticcraft/' + member
        path, duplicate = PNC / rel, PNC_COPY / rel
        raw = path.read_bytes()
        checked(raw == duplicate.read_bytes() and span[-1][1] <= len(raw.splitlines()), path)
        sources[member] = {'file': binding(path), 'ranges': ranges(raw, span), 'same_bytes_copy': binding(duplicate)}
    return {'retained_origin': binding(meta), 'retained_origin_copy': binding(copy),
            'repository': info['repo'], 'revision': REVISION, 'sources': sources}


def archived_providers():
    original = load(LAST)
    client_pin = original['bound_client_logger']
    client = ROOT / client_pin['path']
    checked(binding(client) == {k: client_pin[k] for k in ('path', 'sha256', 'bytes')}, client)
    log_files = {name: row['file'] for name, row in original['client_evidence']['recorded'].items()}
    checked(all(binding(ROOT / row['path']) == row for row in log_files.values()), log_files)
    later_pack = ROOT / ('docs/cod4/audit-20261022/ecology-native-acceptance/inputs-01/'
                         'reviewed-launch-ready-runtime-04.json')
    later_files = load(later_pack)['final_private_files_sha256']
    later_mods = [PurePosixPath(name).name for name in later_files if
                  name.startswith('mods/') and name.endswith('.jar')]
    earlier = WORK / 'live-run1/logs/debug.log'
    earlier_debug = earlier.read_bytes()
    old_fml = [line for line in earlier_debug.splitlines() if b'Creating FMLModContainer instance for' in line]
    checked(len(old_fml) > 0 and len(later_mods) > 0 and not any(
        'pneumaticcraft' in mod.lower() for mod in later_mods) and not any(
        b'pneumaticcraft' in line.lower() or b'pnc-repressurized' in line.lower()
        for line in earlier_debug.splitlines()), (len(old_fml), len(later_mods)))
    checked(load(STATS)['matching_original_oil_receiver'] is None and
            load(CUSTODY)['observed_match']['stored_holder'] is None, STATS)
    return {
        'original_client_source': {'file': binding(client), 'ranges': ranges(client.read_bytes(), [(16, 18), (27, 43)])},
        'recorded_client_actions': log_files,
        'original_debug': binding(earlier), 'original_reported_fml_containers': len(old_fml),
        'private_launch': binding(LAUNCH), 'private_launch_provider_files': binding(later_pack),
        'private_number_of_mod_jar_entries': len(later_mods),
        'player_statistics': binding(STATS), 'retained_holder_search': binding(CUSTODY),
    }


def build():
    ledger = {row['id']: row['semantic_key'] for row in load(LEDGER)['accepted']}
    checked(all(key in ledger for key in REVIEWED_LEDGER_KEYS), REVIEWED_LEDGER_KEYS)
    native = binding(MAPPED)
    checked(native['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'world/entity/item/ItemEntity.java': [(343, 364)],
            MC + 'world/entity/Mob.java': [(555, 563), (569, 601)],
            MC + 'world/entity/LivingEntity.java': [(2785, 2790)],
            MC + 'network/protocol/game/ClientboundTakeItemEntityPacket.java': [(6, 27), (33, 43)],
            MC + 'client/multiplayer/ClientPacketListener.java': [(787, 818)],
        })
    return {
        'stage': 'pinned_drone_handler_custody_candidate_with_native_take_packet_comparison',
        'date_asia_shanghai': '2026-12-03',
        'pinned_mod_source': drone_source(),
        'fixed_dynasty_version_packet_and_native_take': {'archive': native, 'ranges': source},
        'archived_provider_and_client_scope': archived_providers(),
        'mechanism': [
            'The programmable Drone goal searches its configured area for live ItemEntities, sorts '
            'by proximity and tests a stack filter plus complete simulated insertion. The goal keeps '
            'the exact ItemEntity while travelling to it or an adjacent valid cell. At contact below '
            'four squared blocks, it checks liveness and the current stack filter again.',
            'The final handler inserts into the current drone inventory and uses the returned '
            'remainder. Positive received units trigger the drone callback. A fully received stack '
            'discards the original ItemEntity. A positive partial insertion writes back the current '
            'remainder to the original ItemEntity without a new world UUID.',
            'The entity Drone receiver invokes take() on itself and saves that inventory as Inventory. '
            'The same receiver interface has a programmable-controller block implementation with '
            'an empty pickup callback and a separately saved droneItems inventory.',
            'An active-program drone magnet reuses this insertion handler after its own item '
            'delay/radius/suppression gate. Pneumatic chest armor instead moves the live item to '
            'the player and resets pickup delay. The latter establishes no slot transfer on its own.',
        ],
        'packet_observability': [
            'In the pinned Minecraft/Forge comparison, both LivingEntity equipment pickup and '
            'normal player pickup use take(). The packet holds runtime IDs of the item and '
            'recipient plus amount, despite naming the recipient field playerId. It has no UUID, '
            'slot, payload or inventory recipient type.',
            'The local client falls back to its own player when it cannot resolve the recipient ID. '
            'It plays sound, adds a particle and updates its local loose stack. This can render '
            'a local-player pickup animation without showing who received the server inventory commit.',
            'The retained client source describes attacks, status and throw-input logs. The saved '
            'records lack a take packet or acknowledged inventory change for an original oil UUID. '
            'PneumaticCraft is absent from the reviewed private launch mod JAR list and unreported '
            'in the old debug log. Its source supplies an external comparison only.',
        ],
        'formal_comparators': {key: ledger[key] for key in REVIEWED_LEDGER_KEYS},
        'dedup_review_boundary': (
            'Treat this as at most one pending handler-custody mechanism. EA-0025 joins wild taming '
            'to commanded frame routing, EA-0045 begins with a peer material gift, EA-0066 begins with '
            'wrapping or re-emitting an existing source, EA-0088 is loose-item identity restoration, '
            'and EA-0098 scopes native target reservation. The candidate needs independent review of '
            'the exact remote actor and block receipt, including lookup, partial transfer and callback.'
        ),
        'formal_or_native_credit_added': 0,
        'retained_counts': {'native_birth': '24/30', 'original_uuid_pickup': '9/10'},
        'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    rendered = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(rendered)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
