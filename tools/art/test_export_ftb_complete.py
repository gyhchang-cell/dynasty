"""Offline export regression tests with synthetic jars; not game tests."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from copy_release_archives import copy_archive
from export_ftb_complete import REQUIRED, export
import export_ftb_complete


class CompletePackTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ('modpack/mods', 'tools/art', 'build/libs',
                     'modpack/config/ftbquests/quests/chapters'):
            (self.root / name).mkdir(parents=True)
        (self.root / 'gradle.properties').write_text('mod_version=1.4.0\n')
        records = []
        for index, name in enumerate(REQUIRED):
            path = self.root / 'modpack/mods' / name
            self.jar(path, 'dependency_' + str(index))
            data = path.read_bytes()
            records.append({'filename': name, 'sha1': hashlib.sha1(data).hexdigest(),
                            'sha512': hashlib.sha512(data).hexdigest(), 'size': len(data)})
        (self.root / 'tools/art/ftb_mods.json').write_text(json.dumps(records))
        (self.root / 'tools/art/qol_mods.json').write_text('[]')
        self.core = self.root / 'build/libs/dynasty-1.4.0.jar'
        self.jar(self.core, 'dynasty')
        self.jar(self.root / 'modpack/mods/dynasty-1.3.0.jar', 'stale_core')
        quests = self.root / 'modpack/config/ftbquests/quests'
        for name in ('data.snbt', 'chapter_groups.snbt', 'chapters/original.snbt'):
            (quests / name).write_text('{ id: "1234567890ABCDEF" }')

    def jar(self, path, mod_id, extra=''):
        with zipfile.ZipFile(path, 'w') as jar:
            jar.writestr('META-INF/mods.toml',
                         '[[mods]]\nmodId="' + mod_id + '"\nversion="1.0"\n' + extra)

    def test_play_archives_share_the_instance_filters_for_qa_and_source_jars(self):
        staged = self.root / 'modpack/mods'
        excluded = {'inspection-helper.jar': 'dynastyaudit', 'another-core.jar': 'dynasty',
                    'ftb-quests-forge-2001.4.22-sources.jar': 'sources',
                    'reference-javadoc.jar': 'docs'}
        for name, mod_id in excluded.items():
            self.jar(staged / name, mod_id)
        self.jar(staged / 'quest-addon.jar', 'questaddon')
        export(self.root)
        archives = list((self.root / 'dist').glob('dynasty-*'))
        self.assertEqual(3, len(archives))
        for path in archives:
            with self.subTest(archive=path.name), zipfile.ZipFile(path) as pack:
                names = {Path(member).name for member in pack.namelist() if member.endswith('.jar')}
                self.assertTrue(names.isdisjoint(excluded))
                self.assertIn('quest-addon.jar', names)
                self.assertIn(self.core.name, names)

    def test_reexport_detaches_existing_hard_link(self):
        destination = self.root / 'published' / self.core.name
        destination.parent.mkdir()
        os.link(self.core, destination)
        original = self.core.read_bytes()
        copy_archive(self.core, destination)
        self.assertFalse(destination.samefile(self.core))
        self.assertEqual(destination.read_bytes(), original)
        destination.write_bytes(b'edited')
        self.assertEqual(self.core.read_bytes(), original)

    def test_client_size_uses_effective_client_paths(self):
        pack = self.root / 'sample.mrpack'
        entries = [{'path': 'mods/test.jar', 'fileSize': 1000000},
                   {'path': 'mods/optional.jar', 'fileSize': 2000000, 'env': {'client': 'optional'}},
                   {'path': 'mods/server.jar', 'fileSize': 3000000, 'env': {'client': 'unsupported'}}]
        with zipfile.ZipFile(pack, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('modrinth.index.json', json.dumps({'files': entries}))
            archive.writestr('overrides/mods/test.jar', bytes(20000))
            archive.writestr('client-overrides/mods/test.jar', bytes(30000))
            archive.writestr('server-overrides/mods/test.jar', bytes(40000))
        with patch('builtins.print') as output:
            export_ftb_complete.report_client_size(pack)
        report = output.call_args.args[0]
        self.assertIn('导入所需外部文件 1.00', report)
        self.assertIn('安装文件 0.03', report)

    def test_stage_and_full_pack_select_the_same_build_archive(self):
        isolated = self.root / 'isolated build/libs' / self.core.name
        isolated.parent.mkdir(parents=True)
        self.jar(isolated, 'dynasty', '# isolated build with different bytes')
        stale = self.core.read_bytes()
        staging = self.root / 'modpack/mods' / self.core.name
        staging.write_bytes(stale)
        scripts = self.root / 'tools/art'
        for name in ('make_modpack.py', 'export_policy.py'):
            shutil.copyfile(Path(__file__).with_name(name), scripts / name)
        libs = self.root / 'libs'
        libs.mkdir()
        staging_dependencies = ('curios-forge-5.14.1+1.20.1.jar', 'jei-1.20.1-forge-15.59.0.210.jar',
                                'armorpointspp-forge-1.20-3.1.1.jar', 'PuzzlesLib-v8.1.33-1.20.1-Forge.jar')
        for name in staging_dependencies:
            self.jar(libs / name, 'test_dependency')
        # These are synthetic staging inputs. The full-pack check uses its own lock below.
        lock = scripts / 'ftb_mods.json'
        saved_lock = lock.read_bytes()
        lock.write_text('[]')
        jei = staging_dependencies[1]
        url = 'https://cdn.modrinth.com/data/u6dRKJwZ/versions/4vbuxppk/' + jei
        qol = scripts / 'qol_mods.json'
        qol.write_text(json.dumps([{'filename': jei, 'url': url, 'server': 'optional'}]))
        stage = [sys.executable, str(scripts / 'make_modpack.py'), '--core-jar']
        subprocess.run([*stage, str(isolated)], cwd=self.root, check=True, capture_output=True)
        self.assertEqual(staging.read_bytes(), isolated.read_bytes())
        self.assertEqual(self.core.read_bytes(), stale)
        pack = self.root / 'modpack'
        index = json.loads((pack / 'modrinth.index.json').read_bytes())
        manifest = json.loads((pack / 'curseforge-manifest.json').read_bytes())
        self.assertEqual('1.4.0', index['versionId'])
        self.assertEqual('1.4.0', manifest['version'])
        self.assertEqual(list(staging_dependencies), [f['filename'] for f in manifest['files']])
        self.assertEqual(['mods/' + n for n in staging_dependencies], [f['path'] for f in index['files']])
        self.assertEqual('optional', index['files'][1]['env']['server'])
        self.assertEqual(1, (pack / 'download_mods.sh').read_text().count(url))
        tracked = [staging, *(staging.parent / name for name in staging_dependencies)]
        identities = [(p.stat().st_ino, p.stat().st_ctime_ns) for p in tracked]
        subprocess.run([*stage, str(isolated)], cwd=self.root, check=True, capture_output=True)
        self.assertEqual(identities, [(p.stat().st_ino, p.stat().st_ctime_ns) for p in tracked])
        damaged = tracked[-1]
        saved = damaged.read_bytes()
        different = bytes([saved[0] ^ 1]) + saved[1:]
        damaged.write_bytes(different)
        def partial_copy(source, temporary):
            Path(temporary).write_bytes(Path(source).read_bytes()[:4])
        with patch.object(sys, 'argv', [*stage[1:], str(isolated)]), patch('shutil.copy2', partial_copy):
            with self.assertRaisesRegex(ValueError, '暂存期间输入发生变化'):
                runpy.run_path(str(scripts / 'make_modpack.py'), run_name='__main__')
        self.assertEqual(damaged.read_bytes(), different)
        self.assertEqual(list(damaged.parent.glob('.dynasty-stage-*')), [])
        subprocess.run([*stage, str(isolated)], cwd=self.root, check=True, capture_output=True)
        self.assertEqual(damaged.read_bytes(), saved)
        self.assertEqual(identities[:-1], [(p.stat().st_ino, p.stat().st_ctime_ns) for p in tracked[:-1]])
        qol.write_text(json.dumps([{'filename': jei, 'url': url + '?other'}]))
        conflict = subprocess.run([*stage, str(isolated)], cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(0, conflict.returncode)
        self.assertIn('不同下载地址', conflict.stderr)
        self.assertEqual(index, json.loads((pack / 'modrinth.index.json').read_bytes()))
        qol.write_text('[]')
        for name in staging_dependencies:
            (staging.parent / name).unlink()
        lock.write_bytes(saved_lock)
        output = export(self.root, mrpack_only=True, core_jar=staging)
        with zipfile.ZipFile(output) as archive:
            self.assertEqual(isolated.read_bytes(), archive.read('overrides/mods/' + self.core.name))
        isolated.unlink()
        failure = subprocess.run([*stage, str(isolated)], cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(0, failure.returncode)
        self.assertIn('缺少最新构建产物', failure.stderr)
        self.assertNotEqual(staging.read_bytes(), stale)
        previous = output.read_bytes()
        with self.assertRaisesRegex(ValueError, '缺少最新构建产物'):
            export(self.root, mrpack_only=True, core_jar=isolated)
        with self.assertRaisesRegex(ValueError, '文件名'):
            export(self.root, mrpack_only=True, core_jar=self.root/'modpack/mods/dynasty-1.3.0.jar')
        self.assertEqual(previous, output.read_bytes())

    def test_manual_entry_preserves_build_selection_in_all_three_formats(self):
        script = self.root / 'tools/art/make_manual_and_guide.py'
        shutil.copyfile(Path(__file__).with_name(script.name), script)
        (self.root / 'docs').mkdir()
        requested = self.root / 'another build' / self.core.name
        requested.parent.mkdir()
        self.jar(requested, 'dynasty', '# current build')
        args = [str(script), '--core-jar', str(requested)]
        with patch.object(sys, 'argv', args):
            runpy.run_path(str(script), run_name='__main__')
        dist = self.root / 'dist'
        outputs = {'manual.zip': 'mods/', 'complete.zip': 'overrides/mods/',
                   'complete.mrpack': 'overrides/mods/'}
        for suffix, prefix in outputs.items():
            with zipfile.ZipFile(dist / ('dynasty-1.4.0-' + suffix)) as archive:
                self.assertEqual(requested.read_bytes(), archive.read(prefix + self.core.name))
        self.assertEqual(Path(__file__).resolve().parents[2].joinpath('docs/upload.md').read_bytes(),
                         (self.root / 'docs/upload.md').read_bytes())

    def test_platform_export_preserves_full_play_archives(self):
        script = self.root / 'tools/art/make_uploadable_packs.py'
        shutil.copyfile(Path(__file__).with_name(script.name), script)
        (self.root / 'tools/art/ftb_mods.json').write_text('[]')
        shutil.copyfile(self.core, self.root / 'modpack/mods' / self.core.name)
        dist = self.root / 'dist'
        dist.mkdir()
        reserved = ['dynasty-1.4.0.mrpack', 'dynasty-1.4.0-complete.mrpack']
        for name in reserved:
            (dist / name).write_bytes(b'previous local release')
        args = [str(script), '--platform', 'modrinth']
        # Dependency resolution is covered independently. Exercise the real writer and verifier offline.
        with (patch.object(sys, 'argv', args),
              patch('modrinth_release.prepare_release', return_value=([], [], [])),
              patch('verify_release_core.release_properties', return_value={}),
              patch('verify_release_core.check_artifact', return_value=([], 'fixture')) as core_check):
            runpy.run_path(str(script), run_name='__main__')
        core_check.assert_called_once_with(self.root / 'modpack/mods' / self.core.name, {})
        with zipfile.ZipFile(dist / 'dynasty-1.4.0-modrinth.mrpack') as archive:
            self.assertEqual(self.core.read_bytes(), archive.read('overrides/mods/' + self.core.name))
        for name in reserved:
            with patch.object(sys, 'argv', [*args, '--modrinth-filename', name]), self.assertRaises(SystemExit) as error:
                runpy.run_path(str(script), run_name='__main__')
            self.assertEqual(2, error.exception.code)
            self.assertEqual(b'previous local release', (dist / name).read_bytes())

    def test_complete_pack_keeps_quests_and_fresh_core(self):
        output = export(self.root)
        with zipfile.ZipFile(output) as archive:
            self.assertTrue(all('mods/' + n in archive.namelist() for n in REQUIRED))
            self.assertNotIn('mods/dynasty-1.3.0.jar', archive.namelist())
            self.assertEqual(archive.read('mods/dynasty-1.4.0.jar'), self.core.read_bytes())
            self.assertEqual(archive.read('config/ftbquests/quests/chapters/original.snbt'),
                             b'{ id: "1234567890ABCDEF" }')

    def test_wrapped_jar_copies_and_hashes_use_bounded_reads(self):
        with zipfile.ZipFile(self.core, 'a', zipfile.ZIP_STORED) as jar:
            jar.writestr('fixture.bin', b'x' * (3 * 1024 * 1024 + 1))
        read = zipfile.ZipExtFile.read
        sizes = []
        def checked_read(stream, size=-1):
            if stream.name.endswith('.jar'):
                self.assertGreater(size, 0)
                self.assertLessEqual(size, 1024 * 1024)
                sizes.append(size)
            return read(stream, size)
        with patch.object(zipfile.ZipExtFile, 'read', checked_read):
            export(self.root)
        self.assertGreater(len(sizes), 3)

    def test_last_format_validation_failure_preserves_every_published_file(self):
        export(self.root)
        dist = self.root / 'dist'
        previous = {p.name: p.read_bytes() for p in dist.iterdir()}
        self.jar(self.core, 'dynasty', '# next build')
        verify = export_ftb_complete.verify_snapshot
        def fail_last_format(path, prefix, expected):
            if path.name.endswith('-complete.mrpack'):
                raise ValueError('injected incomplete archive')
            verify(path, prefix, expected)
        with patch.object(export_ftb_complete, 'verify_snapshot', fail_last_format):
            with self.assertRaisesRegex(ValueError, 'incomplete archive'):
                export(self.root)
        self.assertEqual(previous, {p.name: p.read_bytes() for p in dist.iterdir()})

    def test_saved_payload_rejects_stale_embedded_core_receipt_even_with_valid_crc(self):
        export(self.root)
        for path in (self.root / 'dist').iterdir():
            self.assertGreater(export_ftb_complete.verify_saved_payload(path), len(REQUIRED))
        original = self.root / 'dist/dynasty-1.4.0-complete.mrpack'
        stale = self.root / 'stale.mrpack'
        core_entry = 'overrides/mods/' + self.core.name
        with zipfile.ZipFile(original) as source, zipfile.ZipFile(stale, 'w') as target:
            for entry in source.infolist():
                data = source.read(entry)
                target.writestr(entry, bytes([data[0] ^ 1]) + data[1:] if entry.filename == core_entry else data)
        with zipfile.ZipFile(stale) as archive:
            self.assertIsNone(archive.testzip())
        with self.assertRaisesRegex(ValueError, self.core.name):
            export_ftb_complete.verify_saved_payload(stale)

    def test_publish_failure_restores_files_and_removes_new_outputs(self):
        dist = self.root / 'dist'
        dist.mkdir()
        name = 'dynasty-1.4.0-manual.zip'
        (dist / name).write_bytes(b'prior manual')
        replace = os.replace
        def fail_last_rename(source, destination):
            if Path(destination).name.endswith('-complete.mrpack'):
                raise OSError('injected rename failure')
            replace(source, destination)
        with patch.object(os, 'replace', fail_last_rename):
            with self.assertRaisesRegex(OSError, 'rename failure'):
                export(self.root)
        self.assertEqual({name: b'prior manual'}, {p.name: p.read_bytes() for p in dist.iterdir()})
        export(self.root)
        self.assertEqual(3, len(list(dist.iterdir())))

    def test_launcher_import_contains_all_ftb_and_identical_configuration(self):
        output = export(self.root)
        with zipfile.ZipFile(output) as manual, zipfile.ZipFile(
                self.root / 'dist/dynasty-1.4.0-complete.zip') as complete:
            manifest = json.loads(complete.read('manifest.json'))
            self.assertEqual('minecraftModpack', manifest['manifestType'])
            self.assertEqual('forge-47.4.10', manifest['minecraft']['modLoaders'][0]['id'])
            self.assertEqual([], manifest['files'])
            for name in manual.namelist():
                self.assertEqual(manual.read(name), complete.read('overrides/' + name))
            for name in REQUIRED:
                self.assertIn('overrides/mods/' + name, complete.namelist())

    def test_missing_dependency_preserves_previous_export(self):
        output = export(self.root)
        previous = output.read_bytes()
        (self.root / 'modpack/mods' / REQUIRED[0]).unlink()
        with self.assertRaisesRegex(ValueError, '缺少任务系统依赖'):
            export(self.root)
        self.assertEqual(output.read_bytes(), previous)

    def test_local_mrpack_embeds_every_mod_and_quest_without_downloads(self):
        output = export(self.root)
        with zipfile.ZipFile(output) as manual, zipfile.ZipFile(
                self.root / 'dist/dynasty-1.4.0-complete.mrpack') as complete:
            index = json.loads(complete.read('modrinth.index.json'))
            self.assertEqual(1, index['formatVersion'])
            self.assertEqual('minecraft', index['game'])
            self.assertEqual({'minecraft': '1.20.1', 'forge': '47.4.10'}, index['dependencies'])
            self.assertEqual([], index['files'])
            self.assertEqual(len(complete.namelist()), len(set(complete.namelist())))
            self.assertEqual({'overrides/' + n for n in manual.namelist()},
                             set(complete.namelist()) - {'modrinth.index.json'})
            for name in manual.namelist():
                self.assertEqual(manual.read(name), complete.read('overrides/' + name))
            for name in REQUIRED:
                self.assertIn('overrides/mods/' + name, complete.namelist())

    def test_corrupt_dependency_rejected(self):
        (self.root / 'modpack/mods' / REQUIRED[2]).write_bytes(b'not the locked jar')
        with self.assertRaisesRegex(ValueError, 'SHA-1'):
            export(self.root)

    def test_mrpack_only_keeps_full_content_without_extra_archives(self):
        output = export(self.root, mrpack_only=True)
        self.assertEqual(['dynasty-1.4.0.mrpack'],
                         sorted(p.name for p in (self.root / 'dist').iterdir()))
        with zipfile.ZipFile(output) as archive:
            self.assertEqual([], json.loads(archive.read('modrinth.index.json'))['files'])
            self.assertTrue(all('overrides/mods/' + n in archive.namelist() for n in REQUIRED))
            self.assertNotIn('overrides/mods/dynasty-1.3.0.jar', archive.namelist())
            self.assertEqual(self.core.read_bytes(), archive.read('overrides/mods/dynasty-1.4.0.jar'))
            self.assertEqual(b'{ id: "1234567890ABCDEF" }',
                             archive.read('overrides/config/ftbquests/quests/chapters/original.snbt'))
        before = output.read_bytes()
        (self.root / 'modpack/mods' / REQUIRED[0]).unlink()
        with self.assertRaisesRegex(ValueError, '缺少任务系统依赖'):
            export(self.root, mrpack_only=True)
        self.assertEqual(before, output.read_bytes())

    def test_duplicate_ftb_version_rejected(self):
        self.jar(self.root / 'modpack/mods/ftb-quests-forge-old.jar', 'ftbquests')
        with self.assertRaisesRegex(ValueError, '重复/非锁定'):
            export(self.root)

    def test_missing_chapters_rejected(self):
        (self.root / 'modpack/config/ftbquests/quests/chapters/original.snbt').unlink()
        with self.assertRaisesRegex(ValueError, '任务章节'):
            export(self.root)

    def test_missing_build_rejected(self):
        self.core.unlink()
        with self.assertRaisesRegex(ValueError, '最新构建产物'):
            export(self.root)

    def test_missing_transitive_dependency_rejected(self):
        self.jar(self.core, 'dynasty', '\n[[dependencies.dynasty]]\n'
                 'modId="missing_required_mod"\nmandatory=true\nversionRange="[1,)"\n')
        with self.assertRaisesRegex(ValueError, '缺少前置'):
            export(self.root)


if __name__ == '__main__':
    unittest.main()
