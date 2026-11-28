#!/usr/bin/env python3
"""Install only ForeverDataBridge, backing up a prior installation first."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def install(game, dry_run=False):
    addons = game / 'Interface' / 'AddOns'
    source = ROOT / 'addon' / 'ForeverDataBridge'
    target = addons / 'ForeverDataBridge'
    if not addons.is_dir() or target.is_symlink():
        raise ValueError('AddOns directory missing or destination is a symlink')
    files = sorted(source.glob('*'))
    if {p.name for p in files} != {'Core.lua', 'ForeverDataBridge.toc'}:
        raise ValueError('Unexpected addon package contents')
    if dry_run:
        return {'target': str(target), 'backup_required': target.exists(), 'dry_run': True}
    backup = None
    if target.exists():
        if not target.is_dir() or any(p.is_symlink() for p in target.rglob('*')):
            raise ValueError('Existing addon is not a regular directory tree')
        stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
        backup_root = ROOT / 'data' / 'backups'
        backup_root.mkdir(parents=True, exist_ok=True)
        backup = Path(tempfile.mkdtemp(prefix=stamp+'-', dir=str(backup_root))) / 'ForeverDataBridge'
        shutil.copytree(target, backup)
    staging = Path(tempfile.mkdtemp(prefix='.fdb-install-', dir=str(addons)))
    displaced = staging / 'previous'
    try:
        staged = staging / 'ForeverDataBridge'
        shutil.copytree(source, staged)
        if target.exists():
            target.rename(displaced)
        try:
            staged.rename(target)
        except OSError:
            if displaced.exists():
                displaced.rename(target)
            raise
        for file in files:
            if file.read_bytes() != (target/file.name).read_bytes():
                raise ValueError('Installed contents differ from source')
    finally:
        shutil.rmtree(staging)
    return {'target': str(target), 'backup': str(backup) if backup else None,
            'files_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
            'saved_variables_modified': False,
            'next_step': 'Enable addon in the game; open profession and bank windows, /fdb scan, /reload, then extract.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--install', type=Path, default=Path('/Applications/World of Warcraft/_forever_'))
    p.add_argument('--dry-run', action='store_true')
    a = p.parse_args()
    print(json.dumps(install(a.install, a.dry_run), indent=2))


if __name__ == '__main__':
    main()
