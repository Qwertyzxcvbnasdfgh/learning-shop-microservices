"""HTTP contract and authorization smoke checks through the actual Gateway."""
import os
from uuid import uuid4

import httpx

base = os.getenv('SHOP_URL', 'http://127.0.0.1:18080')
with httpx.Client(base_url=base, timeout=10, trust_env=False) as c:
    assert c.get('/cart').status_code == 401
    assert c.get('/internal/orders/anything').status_code == 404
    assert c.post('/products', json={'name': 'forbidden', 'price_cents': 1}).status_code == 403
    for service, path, model in [('users', '/users', 'UserOutput'), ('catalog', '/products', 'ProductOutput'),
                                  ('orders', '/orders', 'OrderOutput'), ('payments', '/payments', 'PaymentOutput')]:
        r = c.get('/schemas/' + service)
        assert r.status_code == 200, r.text
        schema = r.json()
        assert schema['paths'][path]['post']['responses']['201']['content']['application/json']['schema']['$ref'].endswith('/' + model)
    assert c.get('/metrics').status_code == 200
    assert c.post('/users', json={'email': 'invalid', 'password': 'short'}).status_code == 422
    print('PASS: Gateway contracts, anonymous access restrictions, internal route isolation and validation')
