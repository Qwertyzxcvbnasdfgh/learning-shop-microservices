import importlib.util
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]


def test_docker_capability_boundary():
    spec = importlib.util.spec_from_file_location('proxy_policy', ROOT / 'infra/build-proxy/policy.py')
    policy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy)
    assert policy.allowed('POST', '/v1.56/build?t=learning-shop-ci:build1&dockerfile=Dockerfile')
    assert policy.allowed('POST', '/learning-shop/load?tag=learning-shop-ci:build1')
    assert policy.allowed('GET', '/v1.56/images/get?names=learning-shop-ci%3Abuild1')
    for method, path in [('POST', '/containers/create'), ('POST', '/containers/minikube/exec'),
                         ('DELETE', '/volumes/data'), ('GET', '/secrets'),
                         ('POST', '/build?t=other:tag'), ('POST', '/build?t=learning-shop-ci:one&remote=file:///etc'),
                         ('POST', '/build?t=learning-shop-ci:one&networkmode=host'),
                         ('GET', '/images/python:3.13/get'), ('POST', '/learning-shop/load?tag=x;id')]:
        assert not policy.allowed(method, path), (method, path)


def test_kubernetes_contracts_and_rbac():
    module = runpy.run_path(str(ROOT / 'scripts/render-k8s.py'))
    apps = module['applications']()
    assert len(apps) == 7
    for deployment in apps:
        spec = deployment['spec']['template']['spec']
        assert spec['automountServiceAccountToken'] is False
        assert spec['securityContext']['runAsNonRoot']
        for c in spec['containers']:
            assert 'livenessProbe' in c and 'readinessProbe' in c
            assert c['securityContext']['capabilities']['drop'] == ['ALL']
    role = next(x for x in module['bootstrap']() if x['kind'] == 'Role')
    assert all('*' not in rule['resources'] and 'secrets' not in rule['resources'] for rule in role['rules'])
