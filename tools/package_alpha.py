#!/usr/bin/env python3
"""Build the public alpha from an explicit allowlist in the development checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.0.3-alpha.1'
ADDON_VERSION = '1.0.3'
PACKAGE = 'ForeverDataBridge-' + VERSION

# Never discover release inputs recursively: this checkout contains personal data.
PUBLIC_FILES = (
    'tools/analyze.py', 'tools/extract.py', 'tools/install.py',
    'tools/lua_data.py', 'tools/profit.py', 'tools/companion.py',
    'tools/adapters/auctionator.py', 'tools/adapters/cbor_data.py',
    'tools/adapters/foreverrecipes.py', 'tools/adapters/reciperadar.py',
    'addon/ForeverDataBridge/Core.lua',
    'addon/ForeverDataBridge/ForeverDataBridge.toc',
    'schemas/character.schema.json', 'schemas/market.schema.json',
    'schemas/snapshot.schema.json',
    'data/reference/commerce.example.json',
    'data/reference/vendor-prices.example.json',
    'tests/test_auctionator.py', 'tests/test_integration.py',
    'tests/test_lua_data.py', 'tests/test_profit.py', 'tests/test_recipes.py',
    'tests/test_companion.py', 'tests/addon_smoke.lua',
)
RELEASE_DOCS = {
    'release/START_HERE.md': 'README.md',
    'release/AGENTS.md': 'AGENTS.md',
    'release/.gitignore': '.gitignore',
    'release/CONNECT.md': 'CONNECT.md',
    'release/ALPHA_NOTES.md': 'ALPHA_NOTES.md',
}
INPUTS = dict((name, name) for name in PUBLIC_FILES)
INPUTS.update(RELEASE_DOCS)


def package_alpha(root=ROOT, output=None):
    """Return artifact paths after validating all inputs and writing a stable ZIP."""
    root = Path(root)
    output = Path(output) if output is not None else root / 'dist'
    contents = {}
    for source, destination in INPUTS.items():
        path = root
        for part in Path(source).parts:
            path = path / part
            if path.is_symlink():
                raise ValueError('Release input must not be a symlink: ' + source)
        if not path.is_file():
            raise ValueError('Required release input missing: ' + source)
        contents[destination] = path.read_bytes()
    toc = contents['addon/ForeverDataBridge/ForeverDataBridge.toc'].decode('utf-8')
    if '## Version: ' + ADDON_VERSION not in toc.splitlines():
        raise ValueError('Addon version does not match release metadata')
    manifest = {
        'package_version': VERSION,
        'addon_version': ADDON_VERSION,
        'files_sha256': {name: hashlib.sha256(data).hexdigest()
                         for name, data in sorted(contents.items())},
    }
    contents['MANIFEST.json'] = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode('utf-8')
    output.mkdir(parents=True, exist_ok=True)
    archive = output / (PACKAGE + '.zip')
    fd, temporary = tempfile.mkstemp(prefix='.fdb-release-', dir=str(output))
    os.close(fd)
    try:
        # Stored entries avoid zlib-version differences; metadata never uses host mtimes.
        with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_STORED) as bundle:
            for name, data in sorted(contents.items()):
                info = zipfile.ZipInfo(PACKAGE + '/' + name, (2026, 11, 27, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                bundle.writestr(info, data)
        digest = hashlib.sha256(Path(temporary).read_bytes()).hexdigest()
        os.replace(temporary, archive)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    checksum = archive.with_suffix('.zip.sha256')
    checksum.write_text(digest + '  ' + archive.name + '\n', encoding='utf-8')
    return {'version': VERSION, 'archive': str(archive), 'sha256': digest,
            'checksum': str(checksum), 'file_count': len(contents)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    args = parser.parse_args()
    try:
        result = package_alpha(output=args.output)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
