import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CompanionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / 'Companion with spaces'
        for folder in ('tools', 'addon'):
            shutil.copytree(ROOT / folder, self.root / folder,
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        self.game = Path(self.temporary.name) / 'Game with spaces' / '_forever_'
        (self.game / 'Interface/AddOns/OtherAddon').mkdir(parents=True)
        (self.game / 'Interface/AddOns/OtherAddon/keep.lua').write_text('UNCHANGED')
        self.saved = self.game / 'WTF/Account/PRIVATE-ACCOUNT/SavedVariables'
        self.saved.mkdir(parents=True)
        (self.game / 'WTF/Config.wtf').write_text('PRIVATE-CREDENTIAL-CANARY')

    def run_cli(self, *args, success=True):
        result = subprocess.run([sys.executable, str(self.root / 'tools/companion.py'), *args],
                                cwd=self.temporary.name, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        return result

    def configure(self):
        return self.run_cli('setup', '--install', str(self.game), '--region', 'EU',
                            '--scan-timezone', 'UTC+01:00')

    def test_first_install_refresh_and_backup_preserve_game_data(self):
        source = self.saved / 'ForeverDataBridge.lua'
        source.write_text('''ForeverDataBridgeDB = {schema_version="1.0", characters={
            sample={source="ForeverDataBridge", observed_at=1700000000,
            identity={name="Tester", full_name="Tester Example", faction="Alliance"},
            inventory={bags={observed_at=1700000000, complete=true, items={}}}}
        }}''')
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        self.configure()
        target = self.game / 'Interface/AddOns/ForeverDataBridge'
        self.assertFalse(target.exists())
        self.assertFalse((self.root / 'data/latest.json').exists())
        self.run_cli('install', '--dry-run')
        self.assertFalse(target.exists())
        self.run_cli('install')
        self.assertEqual((target / 'Core.lua').read_bytes(),
                         (self.root / 'addon/ForeverDataBridge/Core.lua').read_bytes())
        (target / 'old-version.txt').write_text('restore me')
        result = json.loads(self.run_cli('install').stdout)
        self.assertEqual((Path(result['backup']) / 'old-version.txt').read_text(), 'restore me')
        self.assertFalse((target / 'old-version.txt').exists())
        self.run_cli('refresh')
        exported = (self.root / 'data/latest.json').read_text()
        data = json.loads(exported)
        self.assertEqual(data['characters'][0]['identity']['full_name'], 'Tester Example')
        self.assertEqual(data['characters'][0]['region_context']['value'], 'EU')
        self.assertNotIn('PRIVATE-ACCOUNT', exported)
        self.assertNotIn('PRIVATE-CREDENTIAL-CANARY', exported)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), before)
        self.assertEqual((self.game / 'Interface/AddOns/OtherAddon/keep.lua').read_text(), 'UNCHANGED')
        self.assertIn('Characters: 1', self.run_cli('status').stdout)
        report = subprocess.run([sys.executable, str(self.root / 'tools/analyze.py'),
                                 'inventory', '--character', 'Tester Example', '--json'],
                                capture_output=True, text=True)
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertEqual(json.loads(report.stdout)['result']['bags']['items'], [])

    def test_missing_configuration_and_invalid_setup_are_actionable(self):
        for command in ('install', 'refresh', 'status'):
            self.assertIn('Run setup', self.run_cli(command, success=False).stderr)
        self.run_cli('setup', '--install', str(self.game.parent),
                     '--scan-timezone', 'UTC', success=False)
        self.assertFalse((self.root / 'config.json').exists())
        self.run_cli('setup', '--install', str(self.game),
                     '--scan-timezone', 'Not/AZone', success=False)
        self.assertFalse((self.root / 'config.json').exists())

    def test_empty_export_and_corrupt_config_have_guidance(self):
        self.configure()
        self.assertIn('No export yet', self.run_cli('status').stdout)
        self.assertIn('No character snapshots found', self.run_cli('refresh').stdout)
        self.assertIn('No character snapshots found', self.run_cli('status').stdout)
        (self.root / 'config.json').write_text('{broken')
        self.assertIn('run setup again', self.run_cli('refresh', success=False).stderr)
        (self.root / 'config.json').write_text('[]')
        self.assertIn('run setup again', self.run_cli('status', success=False).stderr)


if __name__ == '__main__':
    unittest.main()
