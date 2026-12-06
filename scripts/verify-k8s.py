"""Operator acceptance checks on the NEW cluster; no source Compose volumes touched."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx

from importlib.util import spec_from_file_location, module_from_spec

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location('k8s_import', ROOT / 'scripts/import-k8s-data.py')
data_tools = module_from_spec(spec)
spec.loader.exec_module(data_tools)


def kube(*args, check=True):
    r = subprocess.run(['kubectl', '-n', 'learning-shop', *args], capture_output=True)
    if check and r.returncode:
        raise RuntimeError(r.stderr.decode(errors='replace')[-1500:])
    return r


def rollout(kind, name):
    kube('rollout', 'status', f'{kind}/{name}', '--timeout=240s')


def db_state(backup):
    manifest = json.loads((backup / 'manifest.json').read_text())
    return {db: data_tools.fingerprint(db, tables) for db, tables in manifest['databases'].items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['postgres', 'rabbit', 'failure', 'rollback'])
    parser.add_argument('--backup', type=Path, default=Path('backups/20261118T105418Z'))
    args = parser.parse_args()
    if args.action == 'postgres':
        before = db_state(args.backup)
        kube('rollout', 'restart', 'statefulset/postgres')
        rollout('statefulset', 'postgres')
        assert before == db_state(args.backup), 'PostgreSQL data changed across Pod restart'
        print('PASS PostgreSQL PVC persistence: all row hashes match after Pod restart')
    elif args.action == 'rabbit':
        publish = "import os,pika; c=pika.BlockingConnection(pika.URLParameters(os.environ['AMQP_URL'])); ch=c.channel(); ch.queue_declare(queue='learning-shop.persistence-proof',durable=True); ch.confirm_delivery(); ch.basic_publish(exchange='',routing_key='learning-shop.persistence-proof',body=b'persistent-proof',properties=pika.BasicProperties(delivery_mode=2)); c.close()"
        kube('exec', 'deployment/payment-relay', '--', 'python', '-c', publish)
        kube('rollout', 'restart', 'statefulset/rabbit')
        rollout('statefulset', 'rabbit')
        verify = "import os,pika; c=pika.BlockingConnection(pika.URLParameters(os.environ['AMQP_URL'])); ch=c.channel(); m,p,b=ch.basic_get('learning-shop.persistence-proof',auto_ack=False); assert b==b'persistent-proof'; ch.basic_ack(m.delivery_tag); c.close(); print('PASS persistent RabbitMQ message survived Pod restart')"
        kube('exec', 'deployment/payment-relay', '--', 'python', '-c', verify)
        print('PASS RabbitMQ PVC persistence; only our test message acknowledged')
    elif args.action == 'failure':
        try:
            kube('scale', 'deployment/catalog', '--replicas=0')
            time.sleep(3)
            with httpx.Client(timeout=8, trust_env=False) as c:
                assert c.get('http://127.0.0.1:18080/products').status_code == 503
        finally:
            kube('scale', 'deployment/catalog', '--replicas=1')
        rollout('deployment', 'catalog')
        print('PASS Catalog failure returns 503; replicas restored')
    else:
        subprocess.run([sys.executable, 'ci/release.py', 'snapshot'], cwd=ROOT, check=True)
        kube('set', 'image', 'deployment/catalog', 'catalog=learning-shop-ci:intentional-missing-image')
        failed = kube('rollout', 'status', 'deployment/catalog', '--timeout=35s', check=False)
        assert failed.returncode != 0, 'Expected a failed rollout'
        subprocess.run([sys.executable, 'ci/release.py', 'rollback'], cwd=ROOT, check=True)
        print('PASS failed application rollout restored previous images without schema downgrade')


if __name__ == '__main__':
    main()
