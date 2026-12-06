"""One codebase, explicit role-based apps; databases are never shared between services."""
import hmac
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from shop.models import Base, CartItem, Order, Outbox, OWNED, Payment, Product, SeenEvent, Token, User
from shop.security import password_hash, password_matches, token_digest

logger = logging.getLogger('shop')
logging.basicConfig(level=logging.INFO, format='%(message)s')


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
    password: str = Field(min_length=10, max_length=128)


class ProductInput(BaseModel):
    name: str = Field(min_length=1, max_length=120, pattern=r'\S')
    price_cents: int = Field(gt=0, le=10_000_000, strict=True)


class CartInput(BaseModel):
    product_id: str = Field(min_length=1, max_length=36)
    quantity: int = Field(gt=0, le=100, strict=True)


class PaymentInput(BaseModel):
    order_id: str = Field(min_length=1, max_length=36)
    outcome: Literal['approved', 'declined'] = 'approved'


class Identity(BaseModel):
    id: str


class UserOutput(Identity):
    email: str


class TokenOutput(BaseModel):
    access_token: str
    token_type: Literal['bearer']
    expires_in: int


class ProductOutput(ProductInput, Identity):
    pass


class OrderLine(ProductOutput):
    quantity: int


class OrderOutput(Identity):
    user_id: str
    status: Literal['pending', 'paid', 'cancelled']
    total_cents: int
    items: list[OrderLine]


class PaymentOutput(Identity):
    order_id: str
    status: Literal['approved', 'declined']
    total_cents: int


def order_view(o):
    return dict(id=o.id, user_id=o.user_id, status=o.status, total_cents=o.total_cents, items=o.items)


def payment_view(p):
    return dict(id=p.id, order_id=p.order_id, status=p.status, total_cents=p.total_cents)


def create_app(role=None, database_url=None, *, auto_create=None, internal_key=None, admin_key=None):
    role = role or os.getenv('SERVICE', 'monolith')
    if role not in {*OWNED, 'monolith', 'gateway'}:
        raise ValueError('Unknown SERVICE')
    internal_key = internal_key or os.getenv('INTERNAL_KEY', '')
    admin_key = admin_key or os.getenv('ADMIN_KEY', '')
    if role != 'monolith' and not internal_key:
        raise RuntimeError('INTERNAL_KEY is required for service mode')
    database_url = database_url or ('sqlite://' if role == 'gateway' else os.getenv('DATABASE_URL', 'sqlite:///./shop.db'))
    args = {'check_same_thread': False, 'timeout': 10} if database_url.startswith('sqlite') else {}
    options = {'poolclass': StaticPool} if database_url in ('sqlite://', 'sqlite:///:memory:') else {}
    engine = create_engine(database_url, connect_args=args, pool_pre_ping=True, **options)
    sessions = sessionmaker(engine, expire_on_commit=False)
    tables = list(Base.metadata.sorted_tables) if role == 'monolith' else OWNED.get(role, [])
    if auto_create is None:
        auto_create = os.getenv('AUTO_CREATE', '1' if database_url.startswith('sqlite') else '0') == '1'

    @asynccontextmanager
    async def lifespan(app):
        if auto_create and tables:
            Base.metadata.create_all(engine, tables=tables)
        yield
        engine.dispose()

    app = FastAPI(title=f'Learning Shop: {role}', version='1.0.0', lifespan=lifespan)
    app.state.engine, app.state.sessions = engine, sessions

    @app.exception_handler(OperationalError)
    async def database_unavailable(request: Request, exc: OperationalError):
        return JSONResponse(status_code=503, content={'detail': 'Database unavailable'})
    registry = CollectorRegistry()
    requests = Counter('shop_requests_total', 'HTTP responses', ['service', 'method', 'route', 'status'], registry=registry)
    latency = Histogram('shop_request_seconds', 'HTTP duration', ['service'], registry=registry)

    @app.middleware('http')
    async def observe(request: Request, call_next):
        started = time.monotonic()
        request_id = str(uuid4())
        response = await call_next(request)
        elapsed = time.monotonic() - started
        route = request.scope.get('route')
        # Do not use raw user paths or tokens as labels/log fields.
        path = getattr(route, 'path', 'unmatched')
        requests.labels(role, request.method, path, response.status_code).inc()
        latency.labels(role).observe(elapsed)
        logger.info(json.dumps(dict(service=role, method=request.method, route=path,
                                    status=response.status_code, duration_ms=round(elapsed*1000, 2), request_id=request_id)))
        response.headers['X-Request-ID'] = request_id
        return response

    def db():
        with sessions() as session:
            yield session

    def internal(x_internal_key: str = Header(default='')):
        if not internal_key or not hmac.compare_digest(x_internal_key, internal_key):
            raise HTTPException(403, 'Service credentials required')

    def admin(x_admin_key: str = Header(default='')):
        if not admin_key or not hmac.compare_digest(x_admin_key, admin_key):
            raise HTTPException(403, 'Admin credentials required')

    def rpc(service, method, path, *, bearer='', payload=None):
        base = os.getenv(f'{service.upper()}_URL', f'http://{service}:8000')
        headers = {'X-Internal-Key': internal_key}
        if bearer:
            headers['Authorization'] = bearer
        # Retry only safe reads; writes require explicit business idempotency.
        for attempt in range(2 if method == 'GET' else 1):
            try:
                with httpx.Client(timeout=httpx.Timeout(3.0, connect=1.0), trust_env=False) as client:
                    result = client.request(method, base + path, headers=headers, json=payload)
                if result.status_code >= 500:
                    if method == 'GET' and attempt == 0:
                        time.sleep(0.1)
                        continue
                    raise HTTPException(503, f'{service} unavailable')
                if result.status_code >= 400:
                    raise HTTPException(result.status_code, result.json().get('detail', 'Upstream error'))
                return result.json()
            except httpx.TransportError:
                if method == 'GET' and attempt == 0:
                    time.sleep(0.1)
                    continue
                raise HTTPException(503, f'{service} unavailable') from None

    def current_user(authorization: str = Header(default='')):
        if not authorization.startswith('Bearer '):
            raise HTTPException(401, 'Bearer token required', headers={'WWW-Authenticate': 'Bearer'})
        if role != 'monolith' and role != 'users':
            return rpc('users', 'GET', '/auth/me', bearer=authorization)['id']
        with sessions() as s:
            token = s.get(Token, token_digest(authorization[7:]))
            if token is None or token.expires <= int(time.time()):
                raise HTTPException(401, 'Invalid or expired token')
            return token.user_id

    @app.get('/health')
    def health():
        return {'status': 'ok', 'service': role}

    @app.get('/ready')
    def ready():
        try:
            with engine.connect() as c:
                c.execute(text('SELECT 1'))
                for table in tables:
                    c.execute(select(table).limit(0))
        except Exception:
            raise HTTPException(503, 'Database not ready') from None
        return {'status': 'ready'}

    @app.get('/metrics', include_in_schema=False)
    def metrics():
        return Response(generate_latest(registry), media_type='text/plain; version=0.0.4')

    if role == 'gateway':
        routes = {'users': 'users', 'auth': 'users', 'products': 'catalog', 'cart': 'orders',
                  'orders': 'orders', 'payments': 'payments'}

        @app.get('/schemas/{service}')
        def schema(service: Literal['users', 'catalog', 'orders', 'payments']):
            return rpc(service, 'GET', '/openapi.json')

        @app.api_route('/{path:path}', methods=['GET', 'POST', 'PUT', 'DELETE'])
        async def proxy(path: str, request: Request):
            if path.split('/')[0] not in routes:
                raise HTTPException(404, 'Unknown resource')
            target = routes[path.split('/')[0]]
            base = os.getenv(f'{target.upper()}_URL', f'http://{target}:8000')
            # Whitelist headers: never let clients inject the service credential.
            headers = {k: v for k, v in request.headers.items()
                       if k.lower() in {'authorization', 'content-type', 'idempotency-key', 'x-admin-key'}}
            body = await request.body()
            if len(body) > 65536:
                raise HTTPException(413, 'Request too large')
            try:
                async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                    r = await client.request(request.method, base + '/' + path,
                                             params=request.query_params, content=body, headers=headers)
                return Response(r.content, status_code=r.status_code, headers={
                    k: v for k, v in r.headers.items() if k.lower() in {'content-type', 'www-authenticate'}})
            except httpx.TransportError:
                raise HTTPException(503, f'{target} unavailable') from None

    if role in ('monolith', 'users'):
        @app.post('/users', status_code=201, response_model=UserOutput)
        def register(data: Credentials, s=Depends(db)):
            u = User(id=str(uuid4()), email=data.email.strip().lower(), password_hash=password_hash(data.password))
            s.add(u)
            try:
                s.commit()
            except IntegrityError:
                s.rollback()
                raise HTTPException(409, 'Email already registered') from None
            return {'id': u.id, 'email': u.email}

        @app.post('/auth/token', response_model=TokenOutput)
        def login(data: Credentials, s=Depends(db)):
            u = s.scalar(select(User).where(User.email == data.email.strip().lower()))
            if not u or not password_matches(data.password, u.password_hash):
                raise HTTPException(401, 'Invalid credentials')
            raw = secrets.token_urlsafe(32)
            s.add(Token(digest=token_digest(raw), user_id=u.id, expires=int(time.time()) + 3600))
            s.commit()
            return {'access_token': raw, 'token_type': 'bearer', 'expires_in': 3600}

        @app.get('/auth/me', response_model=Identity)
        def me(uid=Depends(current_user)):
            return {'id': uid}

    if role in ('monolith', 'catalog'):
        @app.post('/products', status_code=201, dependencies=[Depends(admin)], response_model=ProductOutput)
        def add_product(data: ProductInput, s=Depends(db)):
            p = Product(id=str(uuid4()), **data.model_dump())
            s.add(p)
            s.commit()
            return {'id': p.id, 'name': p.name, 'price_cents': p.price_cents}

        @app.get('/products', response_model=list[ProductOutput])
        def products(limit: int = 50, s=Depends(db)):
            if not 1 <= limit <= 100:
                raise HTTPException(422, 'limit must be 1..100')
            return [dict(id=p.id, name=p.name, price_cents=p.price_cents)
                    for p in s.scalars(select(Product).order_by(Product.id).limit(limit))]

        @app.get('/products/{product_id}', response_model=ProductOutput)
        def product(product_id: str, s=Depends(db)):
            p = s.get(Product, product_id)
            if not p:
                raise HTTPException(404, 'Product not found')
            return dict(id=p.id, name=p.name, price_cents=p.price_cents)

    def get_product(pid, s):
        if role == 'monolith':
            p = s.get(Product, pid)
            if not p:
                raise HTTPException(404, 'Product not found')
            return dict(id=p.id, name=p.name, price_cents=p.price_cents)
        return rpc('catalog', 'GET', f'/products/{pid}')

    if role in ('monolith', 'orders'):
        @app.put('/cart/items', response_model=CartInput)
        def cart_put(data: CartInput, uid=Depends(current_user), s=Depends(db)):
            get_product(data.product_id, s)
            item = s.scalar(select(CartItem).where(CartItem.user_id == uid, CartItem.product_id == data.product_id))
            if item:
                item.quantity = data.quantity
            else:
                s.add(CartItem(id=str(uuid4()), user_id=uid, **data.model_dump()))
            try:
                s.commit()
            except IntegrityError:
                s.rollback()
                raise HTTPException(409, 'Concurrent cart update; retry') from None
            return {'product_id': data.product_id, 'quantity': data.quantity}

        @app.get('/cart', response_model=list[CartInput])
        def cart(uid=Depends(current_user), s=Depends(db)):
            return [dict(product_id=i.product_id, quantity=i.quantity)
                    for i in s.scalars(select(CartItem).where(CartItem.user_id == uid))]

        @app.delete('/cart/items/{product_id}', status_code=204)
        def cart_delete(product_id: str, uid=Depends(current_user), s=Depends(db)):
            item = s.scalar(select(CartItem).where(CartItem.user_id == uid, CartItem.product_id == product_id))
            if item:
                s.delete(item)
                s.commit()

        @app.post('/orders', status_code=201, response_model=OrderOutput)
        def checkout(idempotency_key: str = Header(min_length=1, max_length=128),
                     uid=Depends(current_user), s=Depends(db)):
            existing = s.scalar(select(Order).where(Order.user_id == uid, Order.idem_key == idempotency_key))
            if existing:
                return order_view(existing)
            cart = list(s.scalars(select(CartItem).where(CartItem.user_id == uid).with_for_update()))
            if not cart:
                # A concurrent checkout may have consumed the cart while we waited for its row lock.
                existing = s.scalar(select(Order).where(Order.user_id == uid, Order.idem_key == idempotency_key))
                if existing:
                    return order_view(existing)
                raise HTTPException(409, 'Cart is empty')
            lines = [dict(**get_product(i.product_id, s), quantity=i.quantity) for i in cart]
            total = sum(i['quantity'] * i['price_cents'] for i in lines)
            if total > 2_000_000_000:
                raise HTTPException(422, 'Order total exceeds training limit')
            o = Order(id=str(uuid4()), user_id=uid, idem_key=idempotency_key,
                      total_cents=total, items=lines, status='pending')
            s.add(o)
            for item in cart:
                s.delete(item)
            try:
                s.commit()
            except IntegrityError:
                s.rollback()
                existing = s.scalar(select(Order).where(Order.user_id == uid, Order.idem_key == idempotency_key))
                if existing:
                    return order_view(existing)
                raise HTTPException(409, 'Concurrent checkout; retry') from None
            return order_view(o)

        @app.get('/orders/{order_id}', response_model=OrderOutput)
        def order(order_id: str, uid=Depends(current_user), s=Depends(db)):
            o = s.get(Order, order_id)
            if not o or o.user_id != uid:
                raise HTTPException(404, 'Order not found')
            return order_view(o)

        @app.get('/internal/orders/{order_id}', dependencies=[Depends(internal)], include_in_schema=False, response_model=OrderOutput)
        def internal_order(order_id: str, s=Depends(db)):
            o = s.get(Order, order_id)
            if not o:
                raise HTTPException(404, 'Order not found')
            return order_view(o)

    if role in ('monolith', 'payments'):
        @app.post('/payments', status_code=201, response_model=PaymentOutput)
        def pay(data: PaymentInput, uid=Depends(current_user), s=Depends(db)):
            existing = s.scalar(select(Payment).where(Payment.order_id == data.order_id))
            if existing:
                if existing.user_id != uid:
                    raise HTTPException(404, 'Order not found')
                if existing.status != data.outcome:
                    raise HTTPException(409, 'Payment outcome already fixed')
                return payment_view(existing)
            if role == 'monolith':
                obj = s.get(Order, data.order_id)
                o = order_view(obj) if obj else None
            else:
                o = rpc('orders', 'GET', f'/internal/orders/{data.order_id}')
            if not o or o['user_id'] != uid:
                raise HTTPException(404, 'Order not found')
            if o['status'] != 'pending':
                raise HTTPException(409, 'Order not payable')
            p = Payment(id=str(uuid4()), order_id=data.order_id, user_id=uid,
                        status=data.outcome, total_cents=o['total_cents'])
            event = dict(event_id=str(uuid4()), type='payment.completed', order_id=p.order_id,
                         user_id=uid, total_cents=p.total_cents, outcome=p.status)
            s.add(p)
            if role == 'monolith':
                obj.status = 'paid' if p.status == 'approved' else 'cancelled'
            else:
                s.add(Outbox(id=event['event_id'], payload=event, sent=False))
            try:
                s.commit()
            except IntegrityError:
                s.rollback()
                existing = s.scalar(select(Payment).where(Payment.order_id == data.order_id))
                if not existing or existing.user_id != uid or existing.status != data.outcome:
                    raise HTTPException(409, 'Conflicting payment') from None
                return payment_view(existing)
            return payment_view(p)

    return app


def apply_event(session, event):
    """Dedup and state transition commit together; callers acknowledge only after commit."""
    if event.get('type') != 'payment.completed' or event.get('outcome') not in ('approved', 'declined'):
        raise ValueError('Unsupported event')
    if session.get(SeenEvent, event['event_id']):
        return
    order = session.scalar(select(Order).where(Order.id == event['order_id']).with_for_update())
    if not order or order.user_id != event['user_id'] or order.total_cents != event['total_cents']:
        raise ValueError('Event does not match order')
    target = 'paid' if event['outcome'] == 'approved' else 'cancelled'
    if order.status not in ('pending', target):
        raise ValueError('Conflicting order transition')
    order.status = target
    session.add(SeenEvent(id=event['event_id']))
    session.commit()
