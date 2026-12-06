"""Real HTTP race checks for PostgreSQL mode (do not use SQLite for this acceptance)."""
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx

from e2e import env_file

base = os.getenv('SHOP_URL', 'http://127.0.0.1:18080')
with httpx.Client(base_url=base, timeout=15, trust_env=False) as c:
    data = {'email': f'race-{uuid4().hex[:12]}@example.test', 'password': secrets.token_urlsafe(18)}
    assert c.post('/users', json=data).status_code == 201
    token = c.post('/auth/token', json=data).json()['access_token']
    headers = {'Authorization': 'Bearer ' + token}
    p = c.post('/products', headers={'X-Admin-Key': env_file()['ADMIN_KEY']},
               json={'name': 'Race test', 'price_cents': 100}).json()
    assert c.put('/cart/items', headers=headers, json={'product_id': p['id'], 'quantity': 1}).status_code == 200
    key = uuid4().hex
    def checkout(_):
        r = c.post('/orders', headers={**headers, 'Idempotency-Key': key})
        assert r.status_code == 201, (r.status_code, r.text)
        return r.json()['id']
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(checkout, range(2)))
    assert ids[0] == ids[1], ids
    def pay(_):
        r = c.post('/payments', headers=headers, json={'order_id': ids[0]})
        assert r.status_code == 201, (r.status_code, r.text)
        return r.json()['id']
    with ThreadPoolExecutor(max_workers=2) as pool:
        payments = list(pool.map(pay, range(2)))
    assert payments[0] == payments[1], payments
    print('PASS: concurrent checkout/payment each returned a single resource identity')
