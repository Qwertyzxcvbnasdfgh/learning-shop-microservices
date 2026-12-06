"""Quiescent PostgreSQL backup and isolated restore proof. Never deletes volumes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
DATABASES = ('users', 'catalog', 'orders', 'payments')


def run(*args, data=None, output=None, env=None):
    r = subprocess.run(list(args), input=data, stdout=output or subprocess.PIPE,
                       stderr=subprocess.PIPE, env=env, check=False)
    if r.returncode:
        raise RuntimeError(f'{args[0:3]} failed: {r.stderr.decode(errors="replace")[-1000:]}')
    return r.stdout


def fingerprint(container, database):
    tables = run('docker', 'exec', container, 'psql', '-U', 'postgres', '-d', database, '-At', '-c',
                 "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename").decode().splitlines()
    result = {}
    for table in tables:
        assert table.replace('_', '').isalnum()
        rows = run('docker', 'exec', container, 'psql', '-U', 'postgres', '-d', database, '-At', '-c',
                   f'SELECT row_to_json(t)::text FROM public."{table}" t ORDER BY row_to_json(t)::text')
        result[table] = dict(rows=len(rows.splitlines()), sha256=hashlib.sha256(rows).hexdigest())
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default='learning-shop-postgres-1')
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    destination = ROOT / 'backups' / stamp
    destination.mkdir(parents=True)
    for name in ('compose.yaml', 'compose.postgres.yaml', 'compose.monitoring.yaml'):
        (destination / name).write_bytes((ROOT / name).read_bytes())
    with (destination / 'globals.sql').open('wb') as output:
        run('docker', 'exec', args.source, 'pg_dumpall', '-U', 'postgres', '--globals-only', output=output)
    before = {}
    for db in DATABASES:
        before[db] = fingerprint(args.source, db)
        with (destination / f'{db}.dump').open('wb') as output:
            run('docker', 'exec', args.source, 'pg_dump', '-U', 'postgres', '-Fc', db, output=output)
    container = f'learning-shop-restore-{stamp.lower()}'
    volume = f'learning-shop_restore_{stamp.lower()}'
    import secrets
    env = {**os.environ, 'POSTGRES_PASSWORD': secrets.token_hex(32)}
    run('docker', 'volume', 'create', '--label', 'learning-shop.purpose=restore-proof', volume)
    run('docker', 'run', '-d', '--name', container, '--label', 'learning-shop.purpose=restore-proof',
        '--network', 'none', '--memory', '192m', '--cpus', '1', '-e', 'POSTGRES_PASSWORD',
        '--mount', f'type=volume,source={volume},target=/var/lib/postgresql/data',
        'postgres:17-alpine', env=env)
    try:
        for _ in range(60):
            ready = subprocess.run(['docker', 'exec', container, 'pg_isready', '-U', 'postgres'], capture_output=True)
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError('Restore PostgreSQL did not become ready')
        restored = {}
        for db in DATABASES:
            run('docker', 'exec', container, 'createdb', '-U', 'postgres', db)
            run('docker', 'exec', '-i', container, 'pg_restore', '-U', 'postgres', '-d', db,
                '--no-owner', '--no-acl', '--exit-on-error', '--single-transaction', data=(destination / f'{db}.dump').read_bytes())
            restored[db] = fingerprint(container, db)
        assert before == restored, 'Restore content differs from source'
        manifest = dict(created=stamp, source=args.source, isolated_container=container, isolated_volume=volume,
                        databases=before, restore_verified=True,
                        files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in destination.glob('*.dump')})
        (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        print(json.dumps(dict(backup=str(destination), restore_verified=True,
                             rows={db: {t: v['rows'] for t, v in data.items()} for db, data in before.items()})))
    finally:
        run('docker', 'stop', '--time', '30', container)


if __name__ == '__main__':
    main()
