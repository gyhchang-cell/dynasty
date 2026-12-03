"""Regression coverage for ordinary instance sync with isolated JARs."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from sync_instance_mods import MANIFEST, plan_sync, sync_mods


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).with_name('sync_instance_mods.py')


def write_jar(path, mod_id, label=''):
    with ZipFile(path, 'w') as jar:
        jar.writestr('META-INF/mods.toml', f'[[mods]]\nmodId="{mod_id}"\nversion="1.4.0"\n')
        jar.writestr('fixture.txt', label)
    return path


class InstanceModSyncTest(unittest.TestCase):
    def setUp(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        temp = TemporaryDirectory(prefix='instance-mod-sync-test-', dir=ROOT / 'build')
        self.addCleanup(temp.cleanup)
        work = Path(temp.name)
        built = work / 'libs'
        self.stage = work / 'stage'
        self.target = work / 'instance'
        for directory in (built, self.stage, self.target):
            directory.mkdir()
        self.core = write_jar(built / 'dynasty-1.4.0.jar', 'dynasty', 'selected build')
        write_jar(self.stage / self.core.name, 'dynasty', 'stale staging core')
        self.forge = write_jar(self.stage / 'forge-utility.jar', 'utility', 'from staging')
        write_jar(built / self.forge.name, 'utility', 'shadow from build/libs')
        self.helpers = [write_jar(built / name, 'dynastyaudit') for name in
                        ('dynasty-playtest-helper-1.4.0.jar', 'dynasty-audit-ui-1.4.0.jar')]

    def test_normal_cli_only_copies_selected_core_and_filtered_staging(self):
        write_jar(self.stage / self.helpers[0].name, 'dynastyaudit')
        write_jar(self.stage / 'renamed-qa.jar', 'dynastyaudit')
        write_jar(self.stage / 'renamed-older-dynasty.jar', 'dynasty')
        for name in ('worldedit-7.jar', 'PREFAB-test.jar', 'overflowingbars-1.jar',
                     'utility-1-sources.jar', 'utility-1-javadoc.jar'):
            write_jar(self.stage / name, 'exclude')
        result = subprocess.run([sys.executable, '-B', SCRIPT, '--core-jar', self.core,
                                 '--staged-mods', self.stage, '--target', self.target],
                                text=True, capture_output=True, check=True)
        self.assertIn('2 个普通游玩 JAR', result.stdout)
        self.assertEqual({self.core.name, self.forge.name}, {p.name for p in self.target.glob('*.jar')})
        self.assertEqual(self.core.read_bytes(), (self.target / self.core.name).read_bytes())
        self.assertEqual(self.forge.read_bytes(), (self.target / self.forge.name).read_bytes())
        self.assertTrue(all(path.is_file() for path in self.helpers))

    def test_removes_only_managed_stale_entries_and_explicit_hmcl_exclusions(self):
        stale = write_jar(self.target / self.helpers[0].name, 'dynastyaudit')
        incompatible = write_jar(self.target / 'legacy-filter.jar', 'legacy_filter')
        user_mod = write_jar(self.target / 'installed-by-user.jar', 'manual')
        outside = write_jar(self.target.parent / 'outside.jar', 'outside')
        (self.target / MANIFEST).write_text(f'{stale.name}\n../{outside.name}\n')
        sync_mods(self.core, self.stage, self.target, (incompatible.name,))
        self.assertFalse(stale.exists())
        self.assertFalse(incompatible.exists())
        self.assertTrue(user_mod.is_file())
        self.assertTrue(outside.is_file())
        self.assertEqual([self.core.name, self.forge.name], (self.target / MANIFEST).read_text().splitlines())

    def test_existing_unmanaged_qa_remains_and_sync_fails_before_copy(self):
        installed = write_jar(self.target / 'custom-audit.jar', 'dynastyaudit')
        with self.assertRaisesRegex(ValueError, installed.name):
            sync_mods(self.core, self.stage, self.target)
        self.assertEqual([installed], list(self.target.iterdir()))

    def test_duplicate_mod_ids_are_rejected_before_copy(self):
        duplicate = write_jar(self.stage / 'same-mod-another-filename.jar', 'utility')
        with self.assertRaisesRegex(ValueError, f'utility:.*{duplicate.name}'):
            sync_mods(self.core, self.stage, self.target)
        self.assertEqual([], list(self.target.iterdir()))

    def test_manually_installed_old_core_is_reported_instead_of_overwritten(self):
        stale = write_jar(self.target / 'dynasty-1.3.0.jar', 'dynasty')
        with self.assertRaisesRegex(ValueError, stale.name):
            plan_sync(self.core, self.stage, self.target)
        self.assertEqual([stale], list(self.target.iterdir()))

    def test_staging_and_build_folders_are_read_only_inputs(self):
        for target in (self.stage, self.core.parent):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, '实例目标'):
                sync_mods(self.core, self.stage, target)
        with self.assertRaisesRegex(ValueError, '唯一的 Dynasty'):
            sync_mods(self.helpers[0], self.stage, self.target)

    def test_retry_can_remove_a_partially_copied_jar_after_staging_changes(self):
        copied = write_jar(self.stage / 'extra.jar', 'extra')
        real_copy = shutil.copy2

        def interrupt_after_extra(source, destination):
            if source == self.forge:
                raise OSError('fixture copy interrupted')
            return real_copy(source, destination)

        with patch('sync_instance_mods.shutil.copy2', side_effect=interrupt_after_extra):
            with self.assertRaisesRegex(OSError, 'fixture copy interrupted'):
                sync_mods(self.core, self.stage, self.target)
        self.assertTrue((self.target / copied.name).is_file())
        copied.unlink()
        sync_mods(self.core, self.stage, self.target)
        self.assertEqual({self.core.name, self.forge.name}, {p.name for p in self.target.glob('*.jar')})

    def test_normal_gradle_tasks_share_synchronizer_and_qa_uses_explicit_sources(self):
        gradle = (ROOT / 'build.gradle').read_text()
        assembly = gradle.split("tasks.register('dynastyModpack')", 1)[1].split('repositories {', 1)[0]
        self.assertIn("runPython('tools/art/sync_instance_mods.py', args)", gradle)
        self.assertIn('syncPlayMods(instanceDir)', assembly)
        self.assertIn('syncPlayMods(dir, blacklist)', gradle)
        self.assertNotIn('core.parentFile', assembly)
        for folder, helper in (('ui-qa-20261020', 'dynasty-audit-ui'),
                               ('playtest-20261018', 'dynasty-playtest-helper')):
            qa = ROOT / 'tools' / folder
            self.assertIn(f"archiveBaseName='{helper}'", (qa / 'audit.init.gradle').read_text())
            self.assertIn(helper, (qa / 'launch.py').read_text())


if __name__ == '__main__':
    unittest.main()
