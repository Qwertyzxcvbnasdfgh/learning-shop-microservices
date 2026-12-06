"""Real HTTP purchase; run against monolith or Gateway, never against real payments."""
import json
import os
import secrets
import time
from pathlib import Path
from uuid import uuid4

import httpx


def env_file():
    path = Path('.env')
    return dict(line.split('=', 1) for line in path.read_text(encoding='utf-8-sig').splitlines()
                if line and not line.startswith('#') and '=' in line) if path.exists() else {}


def purchase(base='http://127.0.0.1:8000', wait=True):
    admin = os.getenv('ADMIN_KEY') or env_file().get('ADMIN_KEY')
    assert admin, 'Run scripts/init-env.ps1 first'
    with httpx.Client(base_url=base, timeout=10, trust_env=False) as c:
        def call(method, path, **kwargs):
            r = c.request(method, path, **kwargs)
            assert r.status_code < 400, f'{method} {path}: {r.status_code} {r.text}'
            return r.json()

        email = f'student-{uuid4().hex[:12]}@example.test'
        credentials = {'email': email, 'password': secrets.token_urlsafe(18)}
        user = call('POST', '/users', json=credentials)
        token = call('POST', '/auth/token', json=credentials)['access_token']
        c.headers['Authorization'] = 'Bearer ' + token
        p = call('POST', '/products', headers={'X-Admin-Key': admin}, json={'name': 'Учебная книга', 'price_cents': 1250})
        call('PUT', '/cart/items', json={'product_id': p['id'], 'quantity': 2})
        key = uuid4().hex
        o = call('POST', '/orders', headers={'Idempotency-Key': key})
        repeat = call('POST', '/orders', headers={'Idempotency-Key': key})
        assert repeat['id'] == o['id'] and o['total_cents'] == 2500
        payment = call('POST', '/payments', json={'order_id': o['id']})
        assert call('POST', '/payments', json={'order_id': o['id']})['id'] == payment['id']
        if wait:
            for _ in range(40):
                o = call('GET', '/orders/' + o['id'])
                if o['status'] == 'paid':
                    break
                time.sleep(0.5)
            assert o['status'] == 'paid', o
        else:
            o = call('GET', '/orders/' + o['id'])
        result = dict(user_id=user['id'], product_id=p['id'], order_id=o['id'], payment_id=payment['id'],
                      total_cents=o['total_cents'], status=o['status'])
        print(json.dumps(result, ensure_ascii=False))
        return result, dict(c.headers)


if __name__ == '__main__':
    purchase(os.getenv('SHOP_URL', 'http://127.0.0.1:8000'))
