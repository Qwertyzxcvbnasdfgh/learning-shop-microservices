"""Namespaced rollout verification and image-only rollback. No schema downgrade."""
import argparse
import json
from pathlib import Path
import sys
import subprocess
import time

from kubernetes import client, config

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from e2e import purchase

NS = 'learning-shop'
NAMES = ('users', 'catalog', 'orders', 'payments', 'gateway', 'payment-relay', 'order-consumer')
ARTIFACTS = Path('artifacts')


def wait_ready(api):
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        deployments = [api.read_namespaced_deployment(name, NS) for name in NAMES]
        if all(d.status.observed_generation == d.metadata.generation and
               d.status.updated_replicas == d.spec.replicas and
               d.status.available_replicas == d.spec.replicas for d in deployments):
            return
        time.sleep(3)
    raise RuntimeError('Rollout did not become available')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['snapshot', 'verify', 'rollback'])
    action = parser.parse_args().action
    ARTIFACTS.mkdir(exist_ok=True)
    config.load_kube_config()
    api = client.AppsV1Api()
    if action == 'snapshot':
        data = {}
        for name in NAMES:
            deployment = api.read_namespaced_deployment(name, NS)
            data[name] = {section: {c.name: c.image for c in getattr(deployment.spec.template.spec, section) or []}
                          for section in ('containers', 'init_containers')}
        (ARTIFACTS / 'previous-images.json').write_text(json.dumps(data, indent=2))
    elif action == 'rollback':
        previous = json.loads((ARTIFACTS / 'previous-images.json').read_text())
        for name, sections in previous.items():
            assert name in NAMES
            spec = {'containers': [dict(name=k, image=v) for k, v in sections['containers'].items()]}
            if sections['init_containers']:
                spec['initContainers'] = [dict(name=k, image=v) for k, v in sections['init_containers'].items()]
            api.patch_namespaced_deployment(name, NS, {'spec': {'template': {'spec': spec}}})
        wait_ready(api)
        (ARTIFACTS / 'rollback.json').write_text(json.dumps({'status': 'application_images_restored', 'schema_downgraded': False}))
    else:
        wait_ready(api)
        tunnel = subprocess.Popen(['kubectl', '-n', NS, 'port-forward', 'svc/gateway',
                                   '--address=127.0.0.1', '18080:8000'], stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
        try:
            import httpx
            for _ in range(30):
                if tunnel.poll() is not None:
                    raise RuntimeError('Port-forward exited')
                try:
                    if httpx.get('http://127.0.0.1:18080/health', timeout=2, trust_env=False).status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(1)
            result, _ = purchase('http://127.0.0.1:18080')
        finally:
            tunnel.terminate()
            tunnel.wait(timeout=15)
        (ARTIFACTS / 'release.json').write_text(json.dumps(dict(status='passed', purchase=result)))


if __name__ == '__main__':
    main()
