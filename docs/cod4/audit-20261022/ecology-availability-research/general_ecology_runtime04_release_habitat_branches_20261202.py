"""Decode the release jar's exact habitat switch and the physical placement subroutines."""

import argparse
from hashlib import sha256
import importlib.util
import inspect
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_native_callsite_map_20261202 import DECODER, check_mapping
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_private_jar_birth_inputs_20261202 import OUTPUT as PACK
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as CROSSWALK
from general_ecology_saved_origin_join_20261202 import MAPPING


OUTPUT = AUDIT / 'general-ecology-runtime04-release-six-habitat-branches-20261202.json'
HOOKS = 'com/dynasty/expansion/SecondarySpawnHooks'
WATER = 'com/dynasty/blueprint/EcologyManager'
STRUCTURE = 'com/dynasty/blueprint/LoadedStructureRegions'
STANDING = 'com/dynasty/entity/DynastySpawnPlacement'


def switch_decoder(expected_major=61):
    spec = importlib.util.spec_from_file_location('ecology_habitat_class_reader', DECODER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    src = inspect.getsource(reader.inspect_class)
    old = """            if op in (170, 171, 196):
                raise ValueError(('Unsupported variable instruction', op))"""
    new = """            if op in (170, 171):
                aligned = (pc + 3) & ~3
                default = start + struct.unpack_from('>i', code, aligned)[0]
                if op == 170:
                    low, high = struct.unpack_from('>ii', code, aligned + 4)
                    count = high - low + 1
                    pc = aligned + 12 + count * 4
                    assert 0 < count and pc <= len(code)
                    offsets = struct.unpack_from('>' + 'i' * count, code, aligned + 12)
                    cases = {str(k): start + v for k, v in zip(range(low, high + 1), offsets, strict=True)}
                else:
                    count = struct.unpack_from('>i', code, aligned + 4)[0]
                    pc = aligned + 8 + count * 8
                    assert 0 <= count and pc <= len(code)
                    cases = {str(k): start + v for k, v in struct.iter_unpack('>ii', code[aligned + 8:pc])}
                    assert len(cases) == count
                instructions.append({'pc': start, 'opcode': names[op], 'default_target': default,
                                     'cases': cases, 'bytes': code[start:pc].hex()})
                continue
            if op == 196:
                raise ValueError(('Unsupported variable instruction', op))"""
    checked(src.count(old) == src.count('assert r.u2() == 69') == 1, DECODER)
    checked(expected_major in (60, 61), expected_major)
    src = src.replace(old, new).replace('assert r.u2() == 69', f'assert r.u2() == {expected_major}')
    exec(compile(src, str(DECODER), 'exec'), vars(reader))
    return reader.inspect_class


def java_hash(text):
    value = 0
    for char in text:
        value = (31 * value + ord(char)) & 0xffffffff
    return str(value if value < 0x80000000 else value - 0x100000000)


def method(read, archive, owner, name):
    raw = archive.read(owner + '.class')
    decoded, = read(raw, {name})['selected_methods']
    ins = {step['pc']: step for step in decoded['instructions']}
    for row in ins.values():
        if 'cases' in row:
            checked(row['default_target'] in ins and set(row['cases'].values()) <= ins.keys(), row)
    metadata = {'class': owner, 'member_sha256': sha256(raw).hexdigest(), 'method': name,
                'descriptor': decoded['descriptor'], 'code_attribute_sha256': decoded['Code_attribute_sha256']}
    return ins, metadata


def verify_habitat_cases(eligible, species):
    string_switch, dispatch = eligible[346], eligible[557]
    checked(string_switch['opcode'] == 'lookupswitch' and dispatch['opcode'] == 'tableswitch', HOOKS)
    tags = {
        'famished_refugee': ((606, 'blueprint/ghost_sites'), (619, 'secondary/ruins')),
        'swindler': ((640, 'ecology/roads'),),
        'night_watchman': ((653, 'ecology/roads'), (666, 'blueprint/military_sites')),
    }
    data = {}
    for name in sorted(species):
        if name not in tags:
            checked(java_hash(name) not in string_switch['cases'] and dispatch['default_target'] == 768
                    and eligible[768]['opcode'] == 'iconst_1', name)
            data[name] = {'branch': 'default passes structure step', 'structure_tag_calls': []}
            continue
        case_start = string_switch['cases'][java_hash(name)]
        label, compare, on_mismatch, case_id, write_index = [
            ins for pc, ins in eligible.items() if case_start < pc < case_start + 13
        ]
        checked(label['resolved'] == name and compare['resolved']['name'] == 'equals'
                and on_mismatch['target'] == string_switch['default_target'] and write_index['opcode'] == 'istore',
                name)
        index = case_id['opcode'].removeprefix('iconst_')
        start = dispatch['cases'][index]
        calls = []
        for pc, tag in tags[name]:
            checked(pc - start in (2, 15) and eligible[pc]['resolved'] == tag
                    and eligible[pc + 3]['bytes'] == '1010'
                    and eligible[pc + 5]['resolved']['name'] == 'structure', (name, pc))
            calls.append({'tag': tag, 'radius': 16, 'instructions': [eligible[i] for i in (pc, pc + 3, pc + 5)]})
        data[name] = {'branch': 'needs at least one structure tag', 'string_case_start': case_start,
                      'integer_habitat_case_start': start, 'structure_tag_calls': calls}
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    pack = load(PACK)
    jar = ROOT / pack['exact_private_jar']['path']
    checked(binding(jar) == pack['exact_private_jar'], jar)
    checks = check_mapping(MAPPING, {
        'net/minecraft/world/level/Level': {'m_46461_': 'isDay'},
        'net/minecraft/server/level/ServerChunkCache': {'m_7131_': 'getChunkNow'},
        'net/minecraft/world/level/CollisionGetter': {'m_45756_': 'noCollision'},
    })
    checked(len(checks) == 3, checks)
    decoder = switch_decoder()
    with ZipFile(jar) as archive:
        eligible, e = method(decoder, archive, HOOKS, 'eligible')
        water, w = method(decoder, archive, WATER, 'connectedWater')
        standing, h = method(decoder, archive, STANDING, 'hasStandingSpace')
        structure, s = method(decoder, archive, STRUCTURE, 'contains')
    checked(eligible[295]['resolved']['name'] == 'NIGHT' and eligible[308]['resolved']['name'] == 'm_46461_'
            and eligible[935]['resolved']['name'] == 'm_7131_'
            and eligible[959]['resolved']['name'] == 'm_45756_'
            and eligible[990]['resolved']['name'] == 'connectedWater'
            and eligible[1041]['resolved']['name'] == 'flying'
            and eligible[1051]['resolved']['name'] == 'hasStandingSpace', e)
    checked(water[194]['bytes'] == '100c' and water[204]['bytes'] == '1009'
            and standing[28]['resolved']['name'] == 'UP' and standing[42]['resolved']['name'] == 'm_45756_'
            and structure[307]['bytes'] == '1040'
            and structure[89]['resolved']['name'] == structure[344]['resolved']['name'] == 'm_7131_', w)
    routed = verify_habitat_cases(eligible, pack['target_type_initializers']['specs'])
    ranges = [
        (eligible, e, (72, 106, 109, 160, 295, 308, 346, 557, 768, 832, 935, 959, 968, 979, 990, 1032, 1041, 1051, 1082)),
        (water, w, (8, 16, 49, 61, 64, 99, 114, 134, 194, 196, 204, 206, 211, 243, 246, 270)),
        (standing, h, (15, 28, 31, 34, 42)),
        (structure, s, (89, 104, 180, 193, 307, 309, 321, 344, 351, 366, 371)),
    ]
    receipt = {
        'stage': 'RUNTIME04_SEALED_RELEASE_BYTECODE_SIX_HABITAT_BRANCH_READBACK',
        'date_asia_shanghai': DATE,
        'exact_package': binding(PACK), 'private_launch_jar': binding(jar),
        'active_saved_registry': binding(REGISTRY), 'historical_candidates_and_callbacks': binding(CROSSWALK),
        'reused_decoder': binding(DECODER), 'official_mapping': binding(MAPPING),
        'fixed_call_sites': [{**meta, 'selected_instructions': [code[pc] for pc in positions]}
                             for code, meta, positions in ranges],
        'actual_compiled_species_routes': routed,
        'conditions_read_back': [
            'At the shared callback stage the release uses ServerLevel.getChunkNow, doMobSpawning and '
            'biome tag membership. The NIGHT set gates on Level.isDay before applying the switch.',
            'The loaded-structure helper reads nearby loaded structures and referenced starts using '
            'getChunkNow and returns false when the reference counter passes 64.',
            'After the habitat switch, the release tests saved geometry at an actual attempt via in-memory '
            'FULL chunk availability and noCollision. Dry non-fliers must stand on a sturdy UP face. '
            'Jingwei skips that footing branch; the general collision test still applies.',
            'For Snail Maiden, the watery feet test and six-neighbor connected water helper occur after '
            'the bounding-box collision. The water helper accepts any qualifying component with at '
            'least 12 cells and nine columns. It does not require selecting the component of the exact feet cell.',
            'These bytecodes bind the shipped default. Old direct probe positives and later saved blocks '
            'do not establish any target evaluated these branches in the historical runtime-04 native trace.',
        ],
        'births': [24, 30], 'same_uuid_pickups': [9, 10],
        'new_births': 0, 'formal_credit_added': 0, 'game_or_java_starts': 0,
    }
    text = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(text)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
