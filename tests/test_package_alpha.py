import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from package_alpha import ADDON_VERSION, INPUTS, PACKAGE, VERSION, package_alpha


class PackageAlphaTests(unittest.TestCase):
    def fixture(self, root):
        for source in INPUTS:
            path = root / source
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('public fixture ' + source, encoding='utf-8')
        (root / 'addon/ForeverDataBridge/ForeverDataBridge.toc').write_text(
            '## Version: ' + ADDON_VERSION + '\n', encoding='utf-8')
        for private in ('data/latest.json', 'data/backups/private.lua',
                        'data/reference/commerce.json', 'config.json',
                        'README.md', 'AGENTS.md', 'DISCOVERY.md',
                        'tools/private.py', 'tests/private.py', 'release/private.md'):
            path = root / private
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('PRIVATE-CANARY-DO-NOT-SHIP', encoding='utf-8')

    def test_allowlist_checksums_and_safe_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'source'
            self.fixture(root)
            result = package_alpha(root)
            archive = Path(result['archive'])
            self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), result['sha256'])
            self.assertEqual(Path(result['checksum']).read_text(), result['sha256'] + '  ' + archive.name + '\n')
            with zipfile.ZipFile(archive) as bundle:
                names = bundle.namelist()
                self.assertEqual(len(names), len(set(names)))
                self.assertEqual(set(names), {PACKAGE + '/' + name for name in INPUTS.values()} | {PACKAGE + '/MANIFEST.json'})
                manifest = json.loads(bundle.read(PACKAGE + '/MANIFEST.json'))
                self.assertEqual(manifest['package_version'], VERSION)
                self.assertEqual(manifest['addon_version'], ADDON_VERSION)
                self.assertEqual(set(manifest['files_sha256']), set(INPUTS.values()))
                for name in names:
                    self.assertFalse(PurePosixPath(name).is_absolute())
                    self.assertNotIn('..', PurePosixPath(name).parts)
                    content = bundle.read(name)
                    self.assertNotIn(b'PRIVATE-CANARY-DO-NOT-SHIP', content)
                    relative = name[len(PACKAGE) + 1:]
                    if relative != 'MANIFEST.json':
                        self.assertEqual(hashlib.sha256(content).hexdigest(), manifest['files_sha256'][relative])
                destination = Path(folder) / 'unpacked'
                bundle.extractall(destination)
                self.assertTrue((destination / PACKAGE / 'README.md').is_file())
                self.assertFalse((destination / PACKAGE / 'config.json').exists())

    def test_reproducible_despite_mtime_permissions_and_output_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'source'
            self.fixture(root)
            first = package_alpha(root, Path(folder) / 'first')
            for source in INPUTS:
                os.utime(root / source, (1, 1))
                (root / source).chmod(0o600)
            second = package_alpha(root, Path(folder) / 'second')
            self.assertEqual(Path(first['archive']).read_bytes(), Path(second['archive']).read_bytes())

    def test_missing_input_fails_before_creating_release(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.fixture(root)
            (root / 'release/CONNECT.md').unlink()
            with self.assertRaisesRegex(ValueError, 'Required release input missing'):
                package_alpha(root)
            self.assertFalse((root / 'dist').exists())

    def test_symlink_file_and_parent_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'source'
            self.fixture(root)
            original = root / 'tools/profit.py'
            original.unlink()
            try:
                original.symlink_to(root / 'config.json')
            except OSError as error:
                self.skipTest('Symlinks unavailable: ' + str(error))
            with self.assertRaisesRegex(ValueError, 'must not be a symlink'):
                package_alpha(root)
            original.unlink()
            original.write_text('public', encoding='utf-8')
            (root / 'release').rename(root / 'release-original')
            (root / 'release').symlink_to(root / 'release-original', target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'must not be a symlink'):
                package_alpha(root)

    def test_mismatched_addon_version_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.fixture(root)
            (root / 'addon/ForeverDataBridge/ForeverDataBridge.toc').write_text('## Version: 9.9.9\n')
            with self.assertRaisesRegex(ValueError, 'Addon version'):
                package_alpha(root)


if __name__ == '__main__':
    unittest.main()
