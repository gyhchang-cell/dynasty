"""Check the five driver classes against the exact candidate, QA03 and SRG dependencies."""
from collections import Counter
from contextlib import ExitStack
from functools import lru_cache
import json
from pathlib import Path
import runpy
from zipfile import ZipFile

from package_srg import ROOT, WORK, SWEEP, JDK, binding, sha, verify


RUN = WORK / 'run-001'
SERVER_LINK = 'net/minecraft/server/network/ServerConnectionListener'
PLAYER_LIST = 'net/minecraft/server/players/PlayerList'
TCP_BIND = ('method', SERVER_LINK, 'm_9711_', '(Ljava/net/InetAddress;I)V')
RUNNING_FIELD = ('field', SERVER_LINK, 'f_9700_', 'Z')
PERMISSION_PACKET = ('method', PLAYER_LIST, 'm_11289_', '(Lnet/minecraft/server/level/ServerPlayer;)V')
LOCAL_ADDRESS = ('method', 'io/netty/channel/Channel', 'localAddress', '()Ljava/net/SocketAddress;')
CLOSE = ('method', 'io/netty/channel/Channel', 'close', '()Lio/netty/channel/ChannelFuture;')


def check():
    package_file = RUN / 'package.json'
    package = json.loads(package_file.read_bytes())
    assert package['status'] == 'PRIVATE_DRIVER_SRG_PACKAGED_AWAITING_LINKAGE'
    for key in ('draft', 'compile_receipt', 'input', 'renamer', 'mapping', 'old_library_log', 'library_hash_baseline', 'log'):
        verify(package[key])
    project = {role: verify(package[entry]) for role, entry in
               [('driver', 'output'), ('qa03', 'qa03'), ('candidate', 'candidate')]}
    cfg = runpy.run_path(str(ROOT / 'tools/cod4/legacy-migration-acceptance/check_private_srg.py'))
    parse, srg = cfg['parse'], cfg['SRG']
    mapped = [verify(entry) for entry in package['ordered_libraries']]
    libraries = [srg, *(jar for jar in mapped if '_mapped_official_' not in jar.name)]
    paths = [*project.values(), *libraries, *sorted((JDK / 'jmods').glob('*.jmod'))]
    with ExitStack() as stack:
        archives = {p: stack.enter_context(ZipFile(p)) for p in dict.fromkeys(paths)}
        entries = {p: set(archive.namelist()) for p, archive in archives.items()}
        loaded = {}
        unresolved, resolutions = [], []

        @lru_cache(None)
        def locate(name):
            source = project.values() if name.startswith('com/dynasty/') else archives
            for path in source:
                prefix = 'classes/' if path.suffix == '.jmod' else ''
                entry = prefix + name + '.class'
                if entry in entries[path]:
                    data = archives[path].read(entry)
                    obj = parse(data)
                    assert obj['name'] == name
                    obj['archive'] = path
                    loaded[(path, entry)] = sha(data)
                    return obj

        def resolve(owner, name, descriptor, kind, visited=None):
            if owner.startswith('[') and kind == 'method' and name == 'clone' and descriptor == '()Ljava/lang/Object;':
                return owner, 1
            visited = set() if visited is None else visited
            if owner in visited:
                return None
            visited.add(owner)
            cls = locate(owner)
            if cls is None:
                return None
            member = cls[kind + 's'].get((name, descriptor))
            if member is not None:
                return owner, member['access']
            if name != '<init>':
                for parent in [cls['parent'], *cls['interfaces']]:
                    if parent:
                        found = resolve(parent, name, descriptor, kind, visited)
                        if found:
                            return found

        observed = set()
        archive = archives[project['driver']]
        with ZipFile(verify(package['old_driver'])) as old:
            assert old.read('META-INF/mods.toml') == archive.read('META-INF/mods.toml')
        actual_entries = {n: sha(archive.read(n)) for n in entries[project['driver']] if not n.endswith('/')}
        assert actual_entries == package['entry_sha256'] and len(actual_entries) == 8
        draft = json.loads(verify(package['draft']).read_bytes())
        assert package['candidate']['sha256'] == draft['candidate_binding']
        for n, expected in draft['four_sweep_srg_sha256_verified'].items():
            assert sha(archives[project['candidate']].read(n)) == expected
        for name in sorted(n for n in actual_entries if n.endswith('.class')):
            cls = locate(name[:-6])
            assert cls['archive'] == project['driver'] and cls['major'] == 61
            for dependency in sorted(cls['classes']):
                if not locate(dependency):
                    unresolved.append({'source': cls['name'], 'missing_class': dependency})
            for ref in cls['refs']:
                observed.add(tuple(ref[k] for k in ('kind', 'owner', 'name', 'descriptor')))
                found = resolve(ref['owner'], ref['name'], ref['descriptor'], ref['kind'])
                row = {'source': cls['name'], **ref, 'declared_in': found[0] if found else None}
                if not found:
                    unresolved.append(row)
                elif ref['owner'].startswith('com/dynasty/'):
                    target = locate(found[0])
                    if target['archive'] != cls['archive'] and not (target['access'] & 1 and found[1] & 1):
                        unresolved.append({**row, 'cross_archive_symbol_not_public': True})
                resolutions.append(row)

        # Reflection passes a literal SRG field name; it cannot be inferred from Memberref alone.
        loopback = archive.read('com/dynasty/sweepdriver/SweepLoopback.class')
        listener_field = locate(SERVER_LINK)['fields'][('f_9703_', 'Ljava/util/List;')]
        assert b'f_9703_' in loopback and listener_field['access'] & 0x12 == 0x12
        assert {TCP_BIND, RUNNING_FIELD, PERMISSION_PACKET, LOCAL_ADDRESS, CLOSE} <= observed
        for kind, owner, name, desc in (TCP_BIND, RUNNING_FIELD, PERMISSION_PACKET):
            resolved = resolve(owner, name, desc, kind)
            assert resolved and resolved[1] & 1
        assert all(owner not in ('java/net/ServerSocket', 'java/net/DatagramSocket',
                                 'net/minecraft/client/server/LanServerPinger')
                   and not (owner == 'net/minecraft/client/server/IntegratedServer' and (name == 'publishServer' or desc == '(Lnet/minecraft/world/level/GameType;ZI)Z'))
                   for _, owner, name, desc in observed)
        main = archive.read('com/dynasty/sweepdriver/SweepStageDriver.class')
        assert draft['candidate_binding'].encode() in main
        assert not any(name in ('startTcpServerListener', 'sendPlayerPermissionLevel') for _, _, name, _ in observed)
        old_warnings = [line for line in verify(package['old_library_log']).read_text().splitlines()
                        if 'mapping for ' in line or 'Cant Find Class:' in line]
        assert Counter(package['warnings']) == Counter(old_warnings)
        report = {
            'status': 'PRIVATE_DRIVER_SRG_STATIC_LINKAGE_PASS' if not unresolved else 'PRIVATE_DRIVER_SRG_LINKAGE_FAILED',
            'package': binding(package_file), 'candidate': package['candidate'], 'qa03': package['qa03'],
            'output': package['output'], 'srg_forge': binding(srg), 'driver_classes': 5,
            'member_reference_count': len(resolutions), 'unresolved': unresolved,
            'per_class': dict(Counter(row['source'] for row in resolutions)), 'resolutions': resolutions,
            'loaded_class_sha256': [{'archive': str(p), 'entry': n, 'sha256': d} for (p, n), d in sorted(loaded.items())],
            'reflected_listener_field': 'ServerConnectionListener.f_9703_:Ljava/util/List;',
            'required_srg_and_endpoint_references_verified': True,
            'legacy_warning_set_matched': True, 'renamer_warnings': len(old_warnings),
            'game_starts': 0, 'listener_operations': 0, 'packets_sent': 0, 'ready_or_markers_changed': False,
            'runtime_verified': False,
        }
    receipt = RUN / 'linkage.json'
    try:
        with receipt.open('x') as file:
            json.dump(report, file, indent=2)
            file.write('\n')
    except FileExistsError:
        assert json.loads(receipt.read_bytes()) == report, 'Earlier linkage receipt differs'
    print(report['status'], report['member_reference_count'], 'references,', len(unresolved), 'unresolved')
    if unresolved:
        print(json.dumps(unresolved, indent=2))
    return bool(unresolved)


if __name__ == '__main__':
    raise SystemExit(check())
