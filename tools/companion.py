#!/usr/bin/env python3
"""Configure, install, and refresh the local Forever Data Bridge alpha."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from adapters.auctionator import resolve_timezone
from extract import atomic_json
import install as addon_installer

ROOT = Path(__file__).resolve().parents[1]
REFRESH_GUIDANCE = ('Enable Forever Data Bridge, log into your character, open your own '
                    'professions and personal bank as needed, run /fdb scan and /reload, '
                    'then run this refresh command again.')


def validate_config(config):
    if not isinstance(config, dict) or config.get('version') != 1:
        raise ValueError('Invalid config.json; run setup again.')
    for field in ('install', 'region', 'scan_timezone'):
        if not isinstance(config.get(field), str) or not config[field].strip():
            raise ValueError('Invalid config.json field %s; run setup again.' % field)
    game = Path(config['install'])
    if not game.is_absolute() or not (game / 'Interface' / 'AddOns').is_dir():
        raise ValueError('Game folder missing Interface/AddOns; run setup --install with the correct _forever_ folder.')
    resolve_timezone(config['scan_timezone'])
    return config


def load_config():
    path = ROOT / 'config.json'
    if not path.is_file():
        raise ValueError('Run setup --install "PATH_TO_FOREVER" --scan-timezone "YOUR_TIMEZONE" first.')
    try:
        config = json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, UnicodeError):
        raise ValueError('Cannot read config.json; run setup again.') from None
    return validate_config(config)


def setup(args):
    config = validate_config({'version': 1, 'install': str(args.install.expanduser().resolve()),
                              'region': args.region.strip(), 'scan_timezone': args.scan_timezone})
    atomic_json(ROOT / 'config.json', config)
    print('Saved local config.json. No addon or game saves changed.')
    print('Next: run tools/companion.py install --dry-run, then tools/companion.py install.')


def refresh(config):
    command = [sys.executable, str(ROOT / 'tools' / 'extract.py'),
               '--install', config['install'], '--output', str(ROOT / 'data'),
               '--region', config['region'], '--scan-timezone', config['scan_timezone'], '--json']
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise ValueError('Refresh failed. Check game folder access and retry after /reload. '
                         'For diagnostics run tools/extract.py with your configured --install and --scan-timezone.')
    summary = json.loads(result.stdout)
    print(json.dumps(summary, indent=2))
    if summary['characters'] == 0:
        print('No character snapshots found. ' + REFRESH_GUIDANCE)
    else:
        print('Ready: use data/latest.json with the connection instructions in CONNECT.md.')
    if summary['markets'] == 0:
        print('No market snapshots found. Optional Auctionator scans must be saved with /reload before refresh.')


def status(config):
    target = Path(config['install']) / 'Interface' / 'AddOns' / 'ForeverDataBridge'
    print('Configured game folder: ' + config['install'])
    print('Region context: %s; scan timezone: %s' % (config['region'], config['scan_timezone']))
    print('Addon files present: ' + ('yes' if (target / 'Core.lua').is_file()
                                   and (target / 'ForeverDataBridge.toc').is_file() else 'no'))
    latest = ROOT / 'data' / 'latest.json'
    if not latest.is_file():
        print('No export yet. ' + REFRESH_GUIDANCE)
        return
    try:
        data = json.loads(latest.read_text(encoding='utf-8'))
        if (not isinstance(data, dict) or data.get('schema_version') != '1.0'
                or not isinstance(data.get('characters'), list)
                or not isinstance(data.get('markets'), list)):
            raise ValueError('Invalid export')
    except (ValueError, UnicodeError):
        raise ValueError('Cannot read data/latest.json; run refresh again.') from None
    print('Latest export: %s' % latest)
    print('Characters: %d; markets: %d; extracted_at: %s' % (
        len(data['characters']), len(data['markets']), data.get('extracted_at')))
    print('Extraction time is not dataset observation time; check dataset timestamps and warnings.')
    for warning in data.get('warnings', []):
        print('Warning: ' + str(warning))
    if not data['characters']:
        print('No character snapshots found. ' + REFRESH_GUIDANCE)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    configure = commands.add_parser('setup', help='Save local configuration; does not install or extract')
    configure.add_argument('--install', type=Path, required=True, help='Game folder containing Interface/AddOns and WTF')
    configure.add_argument('--scan-timezone', required=True, help='IANA zone or UTC offset at January 1, 2020, e.g. UTC-05:00')
    configure.add_argument('--region', default='US', help='User-supplied context (default US)')
    installation = commands.add_parser('install', help='Install only ForeverDataBridge, backing up any existing copy')
    installation.add_argument('--dry-run', action='store_true')
    commands.add_parser('refresh', help='Read persisted game data into this package’s data folder')
    commands.add_parser('status', help='Show local setup and export status')
    args = parser.parse_args(argv)
    try:
        if args.command == 'setup':
            setup(args)
        else:
            config = load_config()
            if args.command == 'install':
                print(json.dumps(addon_installer.install(Path(config['install']), args.dry_run), indent=2))
            elif args.command == 'refresh':
                refresh(config)
            else:
                status(config)
    except (OSError, ValueError) as error:
        parser.exit(2, 'Error: %s\n' % error)
    return 0


if __name__ == '__main__':
    sys.exit(main())
