"""Check target spawn decision offsets in the fixed Forge class-file archive without Java."""

import argparse
from hashlib import sha256
import importlib.util
import inspect
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE
from general_ecology_saved_origin_join_20261202 import MAPPING, WORK
from general_fixed_ecology_references_20261129 import MC


OUTPUT = AUDIT / 'general-ecology-forge-native-selection-and-admission-callsites-20261202.json'
DECODER = AUDIT.parent / 'program-feedback-review-20261101/batch-120-native-save-contract-static-reader-20261110.py'
SRG = WORK / ('gradle-home/caches/forge_gradle/minecraft_user_repo/net/minecraftforge/forge/'
              '1.20.1-47.4.10/forge-1.20.1-47.4.10-srg.jar')
SPAWNER = MC + 'world/level/NaturalSpawner'
PLACEMENTS = MC + 'world/entity/SpawnPlacements'


def load_decoder():
    spec = importlib.util.spec_from_file_location('ecology_static_class_reader', DECODER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    code = inspect.getsource(module.inspect_class)
    checked(code.count('assert r.u2() == 69') == 1, DECODER)
    # Reuse the file-format decoder with the expected Java 17 class version.
    code = code.replace('assert r.u2() == 69', 'assert r.u2() == 61')
    exec(compile(code, str(DECODER), 'exec'), vars(module))
    return module.inspect_class


def check_mapping(path, owner_methods):
    owner = None
    found = {}
    for line in path.read_text().splitlines():
        if line.startswith('\t\t'):
            continue
        if not line.startswith('\t'):
            owner = line.split()[0]
            continue
        parts = line.split()
        if owner in owner_methods and len(parts) == 3 and parts[0] in owner_methods[owner]:
            srg, desc, mapped = parts
            checked(mapped == owner_methods[owner][srg], (owner, line))
            found[owner, srg] = desc
    return found


def method_view(decoded, descriptors, owner, srg, mapping, requests, branches):
    method = next(m for m in decoded['selected_methods'] if m['name'] == srg)
    checked(method['descriptor'] == descriptors[owner, srg], (owner, srg))
    instructions = {r['pc']: r for r in method['instructions']}
    view = []
    for phase, pc, name in requests:
        ins = instructions[pc]
        checked(ins['opcode'].startswith('invoke') and ins['resolved']['name'] == name, (srg, ins, name))
        view.append({'role': phase, **ins})
    conditions = []
    for pc, op, dest in branches:
        ins = instructions[pc]
        checked(ins['opcode'] == op and ins['target'] == dest, (srg, ins))
        conditions.append(ins)
    return {'srg': srg, 'official': mapping[owner][srg], 'descriptor': method['descriptor'],
            'code_attribute_sha256': method['Code_attribute_sha256'], 'selected_calls': view,
            'selected_branches': conditions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    srg_pin = binding(SRG)
    mapping_pin = binding(MAPPING)
    checked(srg_pin['sha256'] == '0040e7adc08e31da5c07b9c5e264a2847881c6a896a002616674adea868566d6',
            SRG)
    checked(mapping_pin['sha256'] == 'f44ff54ae6accb5a61c90562190afa68f69e36cc2450730272505538abc06954',
            MAPPING)
    mapping = {
        SPAWNER: {'m_47038_': 'spawnCategoryForPosition', 'm_220421_': 'isValidSpawnPostitionForType',
                  'm_46991_': 'isValidPositionForMob'},
        PLACEMENTS: {'m_217074_': 'checkSpawnRules'},
    }
    descriptors = check_mapping(MAPPING, mapping)
    decode = load_decoder()
    class_files = {}
    decoded = {}
    with ZipFile(SRG) as archive:
        for owner, ids in mapping.items():
            member = owner + '.class'
            body = archive.read(member)
            decoded[owner] = decode(body, set(ids))
            checked(decoded[owner]['class_name'] == owner and decoded[owner]['major'] == 61, member)
            class_files[member] = {'sha256': sha256(body).hexdigest(), 'bytes': len(body)}
    requests = [
        (SPAWNER, 'm_47038_', [
            ('native distance gate', 240, 'm_47024_'),
            ('weighted row lookup at group center', 263, 'm_220429_'),
            ('read selected row', 281, 'get'),
            ('per-attempt type and position check', 331, 'm_220421_'),
            ('spawn budget test at attempted block', 347, 'm_47106_'),
            ('allocate actual entity', 361, 'm_46988_'),
            ('allocated instance position and obstruction', 403, 'm_46991_'),
            ('finalize with NATURAL reason', 430, 'm_6518_'),
            ('request world add with passengers', 444, 'm_47205_'),
            ('apply post-attempt accounting', 452, 'm_47100_'),
        ], [(243, 'ifeq', 481), (248, 'ifnonnull', 319), (273, 'ifeq', 279), (276, 'goto', 487),
            (334, 'ifeq', 481), (352, 'ifeq', 481), (406, 'ifeq', 481)]),
        (SPAWNER, 'm_220421_', [
            ('selected row revalidated at member location', 70, 'm_220436_'),
            ('native placement geometry', 90, 'm_47051_'),
            ('NATURAL placement callback', 110, 'm_217074_'),
            ('entity-type bounding-box collision check', 150, 'm_45772_'),
        ], [(73, 'ifeq', 154), (93, 'ifne', 98), (113, 'ifne', 118)]),
        (SPAWNER, 'm_46991_', [('Forge instance position check', 42, 'checkSpawnPosition')],
         [(24, 'ifle', 37), (32, 'ifeq', 37)]),
        (PLACEMENTS, 'm_217074_', [('Forge arbitration over the default callback', 53, 'checkSpawnPlacements')], []),
    ]
    receipt = {
        'stage': 'EXACT_LOCAL_SRG_BYTECODE_CALLSITE_BINDING_NO_RUNTIME',
        'date_asia_shanghai': DATE,
        'srg_archive': srg_pin, 'official_name_mapping': mapping_pin,
        'reused_static_decoder': binding(DECODER), 'class_members': class_files,
        'method_views': [method_view(decoded[owner], descriptors, owner, srg, mapping, calls, branches)
                         for owner, srg, calls, branches in requests],
        'query_boundaries': [
            'A weighted row is drawn for a group center once in this loop and reused on later member attempts. '
            'The selected type needs a separate attempt key at each effective position. A new group can be formed '
            'in the same chunk scope and a failed stage may produce no placement event.',
            'The wrapper placement event happens only after checking actual list membership and native geometry. '
            'Its callback is followed by a bounding-box check and native SpawnPredicate. A later instance position '
            'result invokes a different method and can fail before finalization.',
            'The native loop has no Boolean add result at the selected call site. The subsequent accounting call '
            'does not independently prove the UUID was admitted. Keep a separate same-object level readback and '
            'later saved UUID checkpoint. The debug overload m_151612_ bypasses normal cap callbacks.',
            'The listed offsets are for the retained cache JAR. Runtime-04 used transformed classes. The offsets '
            'cannot be applied to a later executable until its actual members and transforms are bound. Existing '
            'archives lack the weighted row and first rejection fields needed by the six missing species.',
        ],
        'earlier_phase_receipt': binding(AUDIT / 'general-ecology-six-observed-phase-boundaries-20261202.json'),
        'native_credit_added': 0, 'formal_credit_added': 0, 'game_or_java_starts': 0,
    }
    payload = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == payload, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(payload)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
