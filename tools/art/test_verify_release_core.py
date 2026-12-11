"""Exercise the offline release gate against controlled class and archive inputs."""

from hashlib import sha1, sha256
from pathlib import Path
import json
import runpy
import shutil
from struct import pack
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from verify_release_core import (
    BUS, DIST, HANDLERS, MOD, SUBSCRIBE, SUBSCRIBER, check_artifact, release_properties,
)


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).with_name('verify_release_core.py')
MAIN_CLASS = 'com/dynasty/Dynasty'
PROGRESSION = 'com/dynasty/LegacyPlayerProgression'


def class_fixture(owner, annotation, params, *, handler=None, handler_flags=9, tag=True, ref=None, receipt=True):
    """Assemble only the class declarations that the validator consumes."""
    constants = []

    def add(typ, body):
        constants.append(pack('>B', typ) + body)
        return len(constants)

    def utf(value):
        raw = value.encode()
        return add(1, pack('>H', len(raw)) + raw)

    def classname(name):
        return add(7, pack('>H', utf(name)))

    def attribute(name, payload):
        return pack('>HI', utf(name), len(payload)) + payload

    def visible(descriptor, args):
        data = pack('>HHH', 1, utf(descriptor), len(args))
        for name, value in args.items():
            data += pack('>H', utf(name))
            if isinstance(value, str):
                data += b's' + pack('>H', utf(value))
            elif value[0] == 'array':
                entries = value[1:]
                data += b'[' + pack('>H', len(entries))
                for kind, member in entries:
                    data += b'e' + pack('>HH', utf(kind), utf(member))
            else:
                data += b'e' + pack('>HH', utf(value[0]), utf(value[1]))
        return attribute('RuntimeVisibleAnnotations', data)

    definition = pack('>HHHHH', 0x21, classname(owner), classname('java/lang/Object'), 0, 0)
    if ref:
        target, name, signature = ref
        named = add(12, pack('>HH', utf(name), utf(signature)))
        add(10, pack('>HH', classname(target), named))
    if receipt and owner == PROGRESSION:
        utf('dynasty_manual_given')
    if handler:
        name, descriptor = handler
        code = attribute('Code', pack('>HHI', 0, 2, 1) + b'\xb1' + pack('>HH', 0, 0))
        definition += pack('>HHHHH', 1, handler_flags, utf(name), utf(descriptor), 2 if tag else 1) + code
        if tag:
            definition += visible(SUBSCRIBE, {})
    else:
        definition += pack('>H', 0)
    definition += pack('>H', 1) + visible(annotation, params)
    return pack('>IHHH', 0xcafebabe, 0, 61, len(constants) + 1) + b''.join(constants) + definition


class ReleaseCoreTest(unittest.TestCase):
    def setUp(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        temp = TemporaryDirectory(prefix='verify-core-test-', dir=ROOT / 'build')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.properties = release_properties(ROOT)
        self.mod = self.properties['mod_id']
        self.version = self.properties['mod_version']
        self.core = self.root / f'{self.mod}-{self.version}.jar'

    def test_direct_platform_export_rejects_stale_core_before_writing(self):
        exporter = self.root / 'tools/art/make_uploadable_packs.py'
        exporter.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPT.with_name(exporter.name), exporter)
        shutil.copyfile(ROOT / 'gradle.properties', self.root / 'gradle.properties')
        stale = self.root / 'modpack/mods' / self.core.name
        stale.parent.mkdir(parents=True)
        shutil.copyfile(self.jar(omit=HANDLERS), stale)
        dist = self.root / 'dist'
        dist.mkdir()
        previous = dist / f'dynasty-{self.version}.mrpack'
        previous.write_bytes(b'current player download')
        for platform in ('both', 'modrinth', 'curseforge'):
            with self.subTest(platform=platform):
                with (patch.object(sys, 'argv', [str(exporter), '--platform', platform]),
                      patch('sys.stderr') as stderr, self.assertRaises(SystemExit) as error):
                    runpy.run_path(str(exporter), run_name='__main__')
                self.assertEqual(1, error.exception.code)
                diagnostic = ''.join(call.args[0] for call in stderr.write.call_args_list)
                for owner in HANDLERS:
                    self.assertIn(owner, diagnostic)
                self.assertEqual([previous], list(dist.iterdir()))
                self.assertEqual(b'current player download', previous.read_bytes())

    def jar(self, *, omit=(), change=None, toml_version=None, manifest_version=None, extra=''):
        p = self.properties
        data = {
            'META-INF/mods.toml': (
                f'modLoader="javafml"\nloaderVersion="{p["loader_version_range"]}"\n'
                f'[[mods]]\nmodId="{self.mod}"\nversion="{toml_version or self.version}"\n'
                + ''.join(f'[[dependencies.{self.mod}]]\nmodId="{dep}"\nmandatory=true\nversionRange="{p[key]}"\n'
                          for dep, key in (('forge', 'forge_version_range'), ('minecraft', 'minecraft_version_range')))
            ),
            'META-INF/MANIFEST.MF': f'Manifest-Version: 1.0\r\nSpecification-Title: {self.mod}\r\n'
                                    f'Implementation-Version: {manifest_version or self.version}\r\n\r\n',
            MAIN_CLASS + '.class': class_fixture(MAIN_CLASS, MOD, {'value': self.mod}),
            'identity.txt': extra,
        }
        for owner, (name, signature, ref) in HANDLERS.items():
            if owner in omit:
                continue
            args = {'owner': owner, 'annotation': SUBSCRIBER, 'params': {'modid': self.mod},
                    'handler': (name, signature), 'ref': ref}
            if owner == PROGRESSION and change:
                args.update(change)
            data[owner + '.class'] = class_fixture(**args)
        with ZipFile(self.core, 'w') as jar:
            for name, payload in data.items():
                jar.writestr(name, payload)
        return self.core

    def wrapper(self, raw, *, filename='candidate.mrpack', forge=None, locations=('overrides/mods/',),
                override_root='overrides', downloads=()):
        p = self.properties
        output = self.root / filename
        with ZipFile(output, 'w') as archive:
            if output.suffix == '.mrpack':
                archive.writestr('modrinth.index.json', json.dumps({'versionId': self.version, 'files': downloads,
                    'dependencies': {'minecraft': p['minecraft_version'], 'forge': forge or p['forge_version']}}))
            elif locations == ('overrides/mods/',):
                archive.writestr('manifest.json', json.dumps({'version': self.version, 'overrides': override_root, 'minecraft': {
                    'version': p['minecraft_version'],
                    'modLoaders': [{'id': 'forge-' + (forge or p['forge_version']), 'primary': True}]}}))
            for folder in locations:
                archive.writestr(folder + self.core.name, raw)
        return output

    def test_verified_build_mrpack_cf_and_manual_have_same_core(self):
        raw = self.jar().read_bytes()
        digest = sha256(raw).hexdigest()
        for artifact in (self.core, self.wrapper(raw), self.wrapper(raw, filename='cf.zip'),
                         self.wrapper(raw, filename='manual.zip', locations=('mods/',))):
            with self.subTest(artifact=artifact):
                self.assertEqual(([], digest), check_artifact(artifact, self.properties, digest))

    def test_compressed_core_verified_without_loading_the_entire_member(self):
        raw = self.jar().read_bytes()
        path = self.root / 'manual.zip'
        member = 'mods/' + self.core.name
        with ZipFile(path, 'w', compression=ZIP_DEFLATED) as archive:
            archive.writestr(member, raw)
        read = ZipFile.read

        def read_metadata(archive, name, *args, **kwargs):
            self.assertNotEqual(name, member, 'The embedded core must be streamed')
            return read(archive, name, *args, **kwargs)

        with patch.object(ZipFile, 'read', read_metadata):
            self.assertEqual(([], sha256(raw).hexdigest()), check_artifact(path, self.properties))

    def test_real_complete_pack_writer_outputs_pass_the_same_guard(self):
        from export_ftb_complete import REQUIRED, export
        from test_sync_instance_mods import write_jar

        candidate = self.jar(extra='selected reobfuscated build')
        candidate_sha = sha256(candidate.read_bytes()).hexdigest()
        staged = self.root / 'modpack/mods'
        scripts = self.root / 'tools/art'
        quests = self.root / 'modpack/config/ftbquests/quests'
        for folder in (staged, scripts, quests / 'chapters'):
            folder.mkdir(parents=True)
        (self.root / 'gradle.properties').write_text(f'mod_version={self.version}\n')
        records = []
        for index, name in enumerate(sorted(REQUIRED)):
            raw = write_jar(staged / name, f'dependency_{index}').read_bytes()
            records.append({'filename': name, 'sha1': sha1(raw).hexdigest()})
        (scripts / 'ftb_mods.json').write_text(json.dumps(records))
        (scripts / 'qol_mods.json').write_text('[]')
        stale = write_jar(staged / candidate.name, self.mod, 'older same-name stage').read_bytes()
        for name in ('data.snbt', 'chapter_groups.snbt', 'chapters/fixture.snbt'):
            (quests / name).write_text('{ id: "1234567890ABCDEF" }')

        export(self.root, core_jar=candidate)
        export(self.root, mrpack_only=True, core_jar=candidate)
        base = self.root / 'dist' / f'dynasty-{self.version}'
        for tail in ('-manual.zip', '-complete.zip', '-complete.mrpack', '.mrpack'):
            path = base.with_name(base.name + tail)
            with self.subTest(artifact=path):
                self.assertEqual(([], candidate_sha), check_artifact(path, self.properties, candidate_sha))
        self.assertEqual(stale, (staged / candidate.name).read_bytes())

    def test_old_package_reports_both_missing_subscribers_and_exits_nonzero(self):
        self.jar(omit=HANDLERS)
        wrapped = self.wrapper(self.core.read_bytes())
        result = subprocess.run([sys.executable, '-B', SCRIPT, wrapped], capture_output=True, text=True)
        self.assertEqual(1, result.returncode)
        for owner in HANDLERS:
            self.assertIn(owner + '.class', result.stdout)

    def test_rejects_incompatible_runtime_declarations(self):
        bad = (
            ({'params': {'modid': 'dynastyaudit'}}, '双端 Forge'),
            ({'params': {'modid': self.mod, 'bus': (BUS, 'MOD')}}, '双端 Forge'),
            ({'params': {'modid': self.mod, 'value': ('array', (DIST, 'CLIENT'))}}, '双端 Forge'),
            ({'tag': False}, 'public static @SubscribeEvent'),
            ({'handler_flags': 1}, 'public static @SubscribeEvent'),
            ({'owner': 'unrelated/StubOwner'}, '实际类名'),
            ({'ref': ('net/minecraft/nbt/CompoundTag', 'putBoolean', '(Ljava/lang/String;Z)V')}, 'Forge SRG'),
            ({'receipt': False}, 'dynasty_manual_given'),
        )
        for change, expected in bad:
            with self.subTest(change=change):
                errors, _ = check_artifact(self.jar(change=change), self.properties)
                self.assertTrue(any(expected in error for error in errors), errors)

    def test_declared_core_and_wrapper_versions_must_match_properties(self):
        raw = self.jar(toml_version='1.3.0', manifest_version='1.2.0').read_bytes()
        errors, _ = check_artifact(self.wrapper(raw, forge='47.1.0'), self.properties)
        self.assertTrue(any('mods.toml 应声明' in error for error in errors))
        self.assertTrue(any('implementation-version' in error for error in errors))
        self.assertTrue(any('Minecraft 或 Forge 不符' in error for error in errors))

    def test_valid_but_wrong_build_bytes_fail_the_package_gate(self):
        actual = self.jar(extra='current build').read_bytes()
        different = self.jar(extra='different reobf output').read_bytes()
        errors, _ = check_artifact(self.wrapper(different), self.properties, sha256(actual).hexdigest())
        self.assertEqual(1, len(errors))
        self.assertIn('SHA-256 不一致', errors[0])

    def test_missing_primary_loader_name_is_reported(self):
        archive = self.root / 'malformed-cf.zip'
        raw = self.jar().read_bytes()
        with ZipFile(archive, 'w') as pack_file:
            pack_file.writestr('manifest.json', json.dumps({'version': self.version, 'overrides': 'overrides', 'minecraft': {
                'version': self.properties['minecraft_version'], 'modLoaders': [{'primary': True}]}}))
            pack_file.writestr('overrides/mods/' + self.core.name, raw)
        result = subprocess.run([sys.executable, '-B', SCRIPT, archive], capture_output=True, text=True)
        self.assertEqual(1, result.returncode)
        self.assertIn('Minecraft 或 Forge 不符', result.stdout)
        self.assertNotIn('Traceback', result.stderr)

    def test_ambiguous_archives_cannot_supply_the_core(self):
        actual = self.jar().read_bytes()
        with self.assertRaisesRegex(ValueError, '恰好内嵌一个'):
            check_artifact(self.wrapper(actual, locations=('mods/', 'overrides/mods/')), self.properties)
        with self.assertRaisesRegex(ValueError, '须位于 overrides/mods'):
            check_artifact(self.wrapper(actual, locations=('mods/',)), self.properties)

    def test_launcher_metadata_cannot_redirect_or_overwrite_the_validated_core(self):
        raw = self.jar().read_bytes()
        for options in ({'locations': ('overrides/mods/', 'client-overrides/mods/')},
                        {'locations': ('overrides/mods/', 'server-overrides/mods/')},
                        {'downloads': [{'path': 'mods/' + self.core.name}]}):
            with self.subTest(options=options):
                errors, _ = check_artifact(self.wrapper(raw, **options), self.properties)
                self.assertTrue(any('再次写入同一本体' in error for error in errors), errors)
        errors, _ = check_artifact(self.wrapper(raw, filename='cf.zip', override_root='another-root'), self.properties)
        self.assertTrue(any('未指向实际内嵌本体' in error for error in errors), errors)

    def test_release_tasks_check_reobf_and_bind_outputs_before_copy_or_handoff(self):
        gradle = (ROOT / 'build.gradle').read_text()
        task = gradle.split("tasks.register('verifyReleaseCore')", 1)[1].split('def verifyExportedCores', 1)[0]
        self.assertIn("dependsOn 'jar', 'reobfJar'", task)
        self.assertIn("runPython('tools/art/verify_release_core.py', [coreArchive.get().asFile.absolutePath])", task)
        self.assertIn("'--expected-core', coreArchive.get().asFile.absolutePath", gradle)
        for entry in ('exportMod', 'syncHmcl', 'exportModpack', 'dynastyModpack'):
            body = gradle.split(f"tasks.register('{entry}')", 1)[1].split("tasks.register('", 1)[0]
            self.assertIn("dependsOn 'build', verifyReleaseCore", body)
            if entry == 'exportModpack':
                self.assertLess(body.index('verifyExportedCores(exportNames)'), body.index("new File(dynastyExportDir"))
            if entry == 'dynastyModpack':
                self.assertLess(body.index('verifyExportedCores('), body.index('syncPlayMods(instanceDir)'))
                self.assertLess(body.index('verifyExportedCores('), body.index('syncHmcl()'))


if __name__ == '__main__':
    unittest.main()
