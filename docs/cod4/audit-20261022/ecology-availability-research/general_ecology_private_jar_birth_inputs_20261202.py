"""Recover exactly what the sealed Dynasty runtime-04 jar registers for the six targets."""

import argparse
from hashlib import sha256
import json
import struct
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, PRIVATE, ROOT, binding, checked
from general_ecology_native_callsite_map_20261202 import load_decoder
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_saved_origin_join_20261202 import NATIVE_LOGS, SIX


OUTPUT = AUDIT / 'general-ecology-runtime04-private-jar-six-birth-inputs-20261202.json'
LAUNCH = NATIVE_LOGS / 'reviewed-launch-ready-runtime-04.json'
JAR_RELATIVE = 'mods/dynasty-1.4.0.jar'
PACKAGE = 'com/dynasty/expansion/'
RESOURCE = 'data/dynasty/'
TARGETS = {entry.partition(':')[2] for entry in SIX}


def read_method(parsed, name):
    return next(row for row in parsed['selected_methods'] if row['name'] == name)


def selected(parsed, name, offsets):
    method = read_method(parsed, name)
    rows = {r['pc']: r for r in method['instructions']}
    checked(set(offsets) <= rows.keys(), (parsed['class_name'], name))
    return {'descriptor': method['descriptor'], 'code_attribute_sha256': method['Code_attribute_sha256'],
            'instructions': [rows[pc] for pc in offsets]}


def specifications(parsed):
    code = read_method(parsed, '<clinit>')
    rows = code['instructions']
    specs = {}
    for i, row in enumerate(rows):
        if not isinstance(row.get('resolved'), str) or row['resolved'] not in TARGETS:
            continue
        name = row['resolved']
        ctor = rows[i + 11]
        checked(name not in specs and ctor['opcode'] == 'invokespecial', name)
        width, height = [struct.unpack('>f', bytes.fromhex(ins['resolved']))[0] for ins in rows[i + 6:i + 8]]
        flags = [ins['opcode'] for ins in rows[i + 8:i + 11]]
        checked(ctor['resolved']['descriptor'] == '(Ljava/lang/String;Ljava/lang/String;DDDDFFZZZ)V'
                and ctor['resolved']['owner'] == PACKAGE + 'SecondaryMobs$Spec'
                and all(flag in {'iconst_0', 'iconst_1'} for flag in flags), (name, flags))
        specs[name] = {'family': rows[i + 1]['resolved'], 'body_width_and_height': [width, height],
                       'neutral': flags[0] == 'iconst_1', 'flying': flags[1] == 'iconst_1',
                       'aquatic': flags[2] == 'iconst_1', 'spec_init_instructions': rows[i:i + 12]}
    checked(set(specs) == TARGETS and all(row['neutral'] for row in specs.values())
            and [k for k, v in specs.items() if v['flying']] == ['jingwei_bird']
            and [k for k, v in specs.items() if v['aquatic']] == ['snail_maiden'], specs)
    return {'code_attribute_sha256': code['Code_attribute_sha256'], 'specs': specs}


def check_key_rows(category, predicate, registration, obstruction):
    cat = {row['pc']: row for row in category['instructions']}
    checked(cat[7]['resolved']['name'] == 'neutral' and cat[10]['target'] == 19
            and cat[13]['resolved']['name'] == 'CREATURE' and cat[19]['resolved']['name'] == 'MONSTER',
            category)
    rule = {row['pc']: row for row in predicate['instructions']}
    checked(rule[1]['resolved']['name'] == 'CHUNK_GENERATION' and rule[4]['target'] == 45
            and rule[8]['resolved']['name'] == 'NATURAL'
            and rule[15]['resolved'] == 'net/minecraft/server/level/ServerLevel'
            and rule[35]['resolved']['name'] == 'eligible' and rule[45]['opcode'] == 'iconst_0',
            predicate)
    mode = {row['pc']: row for row in registration['instructions']}
    checked(mode[51]['resolved']['name'] == 'aquatic' and mode[58]['resolved']['name'] == 'flying'
            and mode[64]['resolved']['name'] == 'NO_RESTRICTIONS' and mode[70]['resolved']['name'] == 'ON_GROUND'
            and mode[73]['resolved']['name'] == 'MOTION_BLOCKING_NO_LEAVES'
            and mode[82]['resolved']['name'] == 'REPLACE', registration)
    bodies = {row['pc']: row for row in obstruction['instructions']}
    checked(bodies[11]['resolved']['name'] == 'aquatic' and bodies[14]['target'] == 27
            and bodies[19]['resolved']['name'] == 'm_45784_'
            and bodies[29]['resolved']['name'] == 'm_6914_', obstruction)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    jar = PRIVATE / JAR_RELATIVE
    checked(jar.resolve() == jar, jar)
    jar_binding = binding(jar)
    checked(jar_binding['sha256'] == load(LAUNCH)['final_private_files_sha256'][JAR_RELATIVE], LAUNCH)
    decoder = load_decoder()
    with ZipFile(jar) as archive:
        classes = {}
        for name, methods in {
            'SecondaryMobs': {'<clinit>', 'lambda$static$4'},
            'SecondarySpawnHooks': {'<clinit>', 'register', 'lambda$register$1'},
            'SecondaryMob': {'m_6914_'},
        }.items():
            member = PACKAGE + name + '.class'
            body = archive.read(member)
            classes[name] = {'metadata': {'member': member, 'bytes': len(body), 'sha256': sha256(body).hexdigest()},
                             'class': decoder(body, methods)}
        rows = {}
        for name in sorted(TARGETS):
            key = RESOURCE + f'forge/biome_modifier/secondary_{name}.json'
            tag = RESOURCE + f'tags/worldgen/biome/secondary/{name}.json'
            rows[name] = {}
            for member in (key, tag):
                raw = archive.read(member)
                current = ROOT / 'src/main/resources' / member
                checked(current.read_bytes() == raw, (name, member))
                rows[name][member] = {'local': binding(current), 'payload': json.loads(raw)}
            spawner = rows[name][key]['payload']
            checked(spawner['type'] == 'forge:add_spawns' and spawner['biomes'] == f'#dynasty:secondary/{name}'
                    and spawner['spawners'] == {'type': f'dynasty:{name}', 'weight': 1, 'minCount': 1, 'maxCount': 1},
                    spawner)
    mobs = classes['SecondaryMobs']['class']
    hooks = classes['SecondarySpawnHooks']['class']
    creature = selected(mobs, 'lambda$static$4', (7, 10, 13, 19, 22))
    phase = selected(hooks, 'lambda$register$1', (1, 4, 8, 11, 15, 18, 35, 38, 41, 45, 46))
    register = selected(hooks, 'register', (51, 54, 58, 61, 64, 70, 73, 82, 85))
    water = selected(classes['SecondaryMob']['class'], 'm_6914_', (11, 14, 19, 24, 29, 32))
    check_key_rows(creature, phase, register, water)
    night = selected(hooks, '<clinit>', (32, 35, 38, 41, 44, 47, 50, 53, 56))
    checked(night['instructions'][0]['resolved'] == 'night_watchman'
            and night['instructions'][-1]['resolved']['name'] == 'NIGHT', night)
    receipt = {
        'stage': 'SEALED_PRIVATE_RUNTIME_04_JAR_REGISTRATION_READBACK',
        'date_asia_shanghai': DATE,
        'private_launch_manifest': binding(LAUNCH), 'exact_private_jar': jar_binding,
        'internal_class_files': [v['metadata'] for v in classes.values()],
        'target_type_initializers': specifications(mobs),
        'category_supplier': creature, 'placement_registration': register, 'reason_dispatch': phase,
        'night_set_initialization': night, 'aquatic_instance_obstruction': water,
        'packaged_biome_resources_equal_project': rows,
        'finding': [
            'The six type initializers and the supplier bytecode in the jar admitted by the archived launch '
            'all route neutral specs to CREATURE. Packaged biome modifiers and tags match the current project files.',
            'The release registration applies REPLACE with NO_RESTRICTIONS for flying and aquatic specs and '
            'ON_GROUND for the others. Its default CHUNK_GENERATION branch returns false. NATURAL dispatches '
            'to the eligible method only for ServerLevel. Night Watchman is declared in the NIGHT set.',
            'The aquatic instance obstruction method uses the LevelReader isUnobstructed path instead of the '
            'Mob default liquid veto. The branch is separate from static placement geometry. These are class '
            'and data inputs, not proof of what the combined event bus or transformed code returned in a live trace.',
            'The SHA and inputs establish the historical private jar. Only the selected methods, class constants '
            'and resource members were audited. No user instance assets or shared modpack jar were opened.',
        ],
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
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
