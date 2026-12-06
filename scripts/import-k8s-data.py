"""Restore verified snapshots only into empty NEW Kubernetes databases."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def kexec(*command, data=None):
    r = subprocess.run(['kubectl', '-n', 'learning-shop', 'exec', '-i', 'postgres-0', '--', *command],
                       input=data, capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors='replace')[-1000:])
    return r.stdout


def fingerprint(database, tables):
    result = {}
    for table in tables:
        assert table.replace('_', '').isalnum()
        rows = kexec('psql', '-U', 'postgres', '-d', database, '-At', '-c',
                     f'SELECT row_to_json(t)::text FROM public."{table}" t ORDER BY row_to_json(t)::text')
        result[table] = dict(rows=len(rows.splitlines()), sha256=hashlib.sha256(rows).hexdigest())
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--backup', type=Path, required=True)
    args = p.parse_args()
    manifest = json.loads((args.backup / 'manifest.json').read_text())
    assert manifest['restore_verified']
    for database, tables in manifest['databases'].items():
        dump = args.backup / (database + '.dump')
        assert hashlib.sha256(dump.read_bytes()).hexdigest() == manifest['files'][dump.name]
        existing = kexec('psql', '-U', 'postgres', '-d', database, '-At', '-c',
                         "SELECT count(*) FROM pg_tables WHERE schemaname='public'").decode().strip()
        if existing != '0':
            assert fingerprint(database, tables) == tables, f'{database}: existing data differs; refusing overwrite'
            print(database + ': identical snapshot already present, no restore needed')
            continue
        kexec('pg_restore', '-U', 'postgres', '-d', database, '--role', database,
              '--no-owner', '--no-acl', '--exit-on-error', '--single-transaction', data=dump.read_bytes())
        assert fingerprint(database, tables) == tables, f'{database}: restored content mismatch'
        print(database + ': restore verified, all rows match')


if __name__ == '__main__':
    main()
