import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from shop.app import apply_event, create_app
from shop.models import Order, Outbox, SeenEvent, Token, User
from shop.security import password_hash, password_matches, token_digest


@pytest.fixture
def client(tmp_path):
    app = create_app('monolith', f'sqlite:///{tmp_path / "test.db"}', admin_key='test-admin')
    with TestClient(app) as c:
        yield c


def auth(c, email='student@example.test'):
    data = {'email': email, 'password': 'test-password-123'}
    assert c.post('/users', json=data).status_code == 201
    r = c.post('/auth/token', json=data)
    assert r.status_code == 200
    return {'Authorization': 'Bearer ' + r.json()['access_token']}


def product(c):
    r = c.post('/products', headers={'X-Admin-Key': 'test-admin'}, json={'name': 'Book', 'price_cents': 1250})
    assert r.status_code == 201
    return r.json()


def checkout(c, headers, key='checkout-1'):
    p = product(c)
    assert c.put('/cart/items', headers=headers, json={'product_id': p['id'], 'quantity': 2}).status_code == 200
    r = c.post('/orders', headers={**headers, 'Idempotency-Key': key})
    assert r.status_code == 201
    return r.json()


@pytest.mark.parametrize('outcome,status', [('approved', 'paid'), ('declined', 'cancelled')])
def test_purchase(client, outcome, status):
    h = auth(client)
    order = checkout(client, h)
    assert order['total_cents'] == 2500
    assert client.get('/cart', headers=h).json() == []
    retry = client.post('/orders', headers={**h, 'Idempotency-Key': 'checkout-1'})
    assert retry.json()['id'] == order['id']
    body = {'order_id': order['id'], 'outcome': outcome}
    paid = client.post('/payments', headers=h, json=body)
    assert paid.status_code == 201
    assert client.post('/payments', headers=h, json=body).json()['id'] == paid.json()['id']
    assert client.get('/orders/' + order['id'], headers=h).json()['status'] == status
    opposite = 'declined' if outcome == 'approved' else 'approved'
    assert client.post('/payments', headers=h, json={**body, 'outcome': opposite}).status_code == 409


def test_auth_validation_and_ownership(client):
    assert client.get('/cart').status_code == 401
    assert client.post('/products', json={'name': 'X', 'price_cents': 10}).status_code == 403
    h = auth(client)
    assert client.post('/users', json={'email': 'student@example.test', 'password': 'test-password-123'}).status_code == 409
    assert client.post('/auth/token', json={'email': 'student@example.test', 'password': 'wrong-password'}).status_code == 401
    assert client.post('/orders', headers={**h, 'Idempotency-Key': 'empty'}).status_code == 409
    assert client.post('/orders', headers=h).status_code == 422
    for price in (0, -1, 1.5, True):
        assert client.post('/products', headers={'X-Admin-Key': 'test-admin'}, json={'name': 'X', 'price_cents': price}).status_code == 422
    assert client.put('/cart/items', headers=h, json={'product_id': 'missing', 'quantity': 1}).status_code == 404
    assert client.put('/cart/items', headers=h, json={'product_id': 'missing', 'quantity': 0}).status_code == 422
    order = checkout(client, h)
    other = auth(client, 'other@example.test')
    assert client.get('/orders/' + order['id'], headers=other).status_code == 404
    assert client.post('/payments', headers=other, json={'order_id': order['id']}).status_code == 404
    assert client.get('/internal/orders/' + order['id']).status_code == 403


def test_token_expiry(client):
    h = auth(client)
    with client.app.state.sessions() as s:
        t = s.get(Token, token_digest(h['Authorization'][7:]))
        t.expires = int(time.time()) - 1
        s.commit()
    assert client.get('/auth/me', headers=h).status_code == 401


def test_cart_replace_delete(client):
    h = auth(client)
    p = product(client)
    for quantity in (2, 3):
        assert client.put('/cart/items', headers=h, json={'product_id': p['id'], 'quantity': quantity}).status_code == 200
    assert client.get('/cart', headers=h).json() == [{'product_id': p['id'], 'quantity': 3}]
    assert client.delete('/cart/items/' + p['id'], headers=h).status_code == 204
    assert client.get('/cart', headers=h).json() == []


def test_event_dedup_and_conflict(client):
    h = auth(client)
    order = checkout(client, h)
    event = dict(event_id=str(uuid4()), type='payment.completed', order_id=order['id'],
                 user_id=order['user_id'], total_cents=2500, outcome='approved')
    with client.app.state.sessions() as s:
        apply_event(s, event)
        apply_event(s, event)
        assert len(s.scalars(select(SeenEvent)).all()) == 1
        assert s.get(Order, order['id']).status == 'paid'
        with pytest.raises(ValueError):
            apply_event(s, {**event, 'event_id': str(uuid4()), 'outcome': 'declined'})
        s.rollback()
        with pytest.raises(ValueError):
            apply_event(s, {**event, 'event_id': str(uuid4()), 'total_cents': 1})


def test_password_hash():
    first, second = password_hash('password-123'), password_hash('password-123')
    assert first != second
    assert password_matches('password-123', first)
    assert not password_matches('wrong', first)


def test_health_schema_metrics(client):
    assert client.get('/health').status_code == 200
    assert client.get('/ready').status_code == 200
    schema = client.get('/openapi.json').json()
    assert '/orders' in schema['paths']
    assert schema['paths']['/orders']['post']['responses']['201']['content']['application/json']['schema']['$ref'].endswith('/OrderOutput')
    assert 'shop_requests_total' in client.get('/metrics').text


def test_service_table_ownership(tmp_path):
    from sqlalchemy import inspect
    from shop.models import OWNED
    for role, tables in OWNED.items():
        app = create_app(role, f'sqlite:///{tmp_path / (role + ".db")}', internal_key='test-service')
        with TestClient(app):
            assert set(inspect(app.state.engine).get_table_names()) == {t.name for t in tables}


def test_upstream_failure(tmp_path, monkeypatch):
    import httpx
    original = httpx.Client.request
    attempts = []
    def fail(self, *args, **kwargs):
        if isinstance(self, TestClient):
            return original(self, *args, **kwargs)
        attempts.append(1)
        raise httpx.ConnectError('offline')
    monkeypatch.setattr(httpx.Client, 'request', fail)
    app = create_app('orders', f'sqlite:///{tmp_path / "orders.db"}', internal_key='test-service')
    with TestClient(app) as c:
        assert c.get('/cart', headers={'Authorization': 'Bearer dummy'}).status_code == 503
    assert len(attempts) == 2


def test_gateway_blocks_internal(tmp_path):
    app = create_app('gateway', f'sqlite:///{tmp_path / "gw.db"}', internal_key='test-service')
    with TestClient(app) as c:
        assert c.get('/internal/orders/1').status_code == 404


def test_gateway_has_no_file_database(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    app = create_app('gateway', internal_key='test-service')
    with TestClient(app) as c:
        assert c.get('/ready').status_code == 200
    assert not (tmp_path / 'shop.db').exists()


def test_payment_atomic_outbox(tmp_path, monkeypatch):
    import httpx
    original = httpx.Client.request
    def remote(self, method, url, **kwargs):
        if isinstance(self, TestClient):
            return original(self, method, url, **kwargs)
        if url.endswith('/auth/me'):
            return httpx.Response(200, json={'id': 'u1'})
        return httpx.Response(200, json={'id': 'o1', 'user_id': 'u1', 'total_cents': 120, 'status': 'pending'})
    monkeypatch.setattr(httpx.Client, 'request', remote)
    app = create_app('payments', f'sqlite:///{tmp_path / "payment.db"}', internal_key='test-service')
    with TestClient(app) as c:
        for _ in range(2):
            assert c.post('/payments', headers={'Authorization': 'Bearer t'}, json={'order_id': 'o1'}).status_code == 201
        with app.state.sessions() as s:
            rows = s.scalars(select(Outbox)).all()
            assert len(rows) == 1
            assert not rows[0].sent
            assert rows[0].payload['total_cents'] == 120


def test_order_total_limit_preserves_cart(client):
    h = auth(client)
    for _ in range(3):
        p = client.post('/products', headers={'X-Admin-Key': 'test-admin'},
                        json={'name': 'Expensive training item', 'price_cents': 10_000_000}).json()
        assert client.put('/cart/items', headers=h, json={'product_id': p['id'], 'quantity': 100}).status_code == 200
    r = client.post('/orders', headers={**h, 'Idempotency-Key': 'over-limit'})
    assert r.status_code == 422
    assert len(client.get('/cart', headers=h).json()) == 3
