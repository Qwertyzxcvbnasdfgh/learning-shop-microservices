"""Initial role-specific schemas; keep this revision independent of application models."""
import os
from alembic import op
import sqlalchemy as sa

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    role = os.getenv('SERVICE', 'monolith')
    if role in ('users', 'monolith'):
        op.create_table('users', sa.Column('id', sa.String(36), primary_key=True),
                        sa.Column('email', sa.String(254), nullable=False, unique=True),
                        sa.Column('password_hash', sa.String(256), nullable=False))
        op.create_table('tokens', sa.Column('digest', sa.String(64), primary_key=True),
                        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
                        sa.Column('expires', sa.Integer, nullable=False))
    if role in ('catalog', 'monolith'):
        op.create_table('products', sa.Column('id', sa.String(36), primary_key=True),
                        sa.Column('name', sa.String(120), nullable=False),
                        sa.Column('price_cents', sa.Integer, nullable=False))
    if role in ('orders', 'monolith'):
        op.create_table('cart_items', sa.Column('id', sa.String(36), primary_key=True),
                        sa.Column('user_id', sa.String(36), nullable=False),
                        sa.Column('product_id', sa.String(36), nullable=False),
                        sa.Column('quantity', sa.Integer, nullable=False), sa.UniqueConstraint('user_id', 'product_id'))
        op.create_table('orders', sa.Column('id', sa.String(36), primary_key=True),
                        sa.Column('user_id', sa.String(36), nullable=False),
                        sa.Column('idem_key', sa.String(128), nullable=False),
                        sa.Column('status', sa.String(20), nullable=False),
                        sa.Column('total_cents', sa.Integer, nullable=False),
                        sa.Column('items', sa.JSON, nullable=False), sa.UniqueConstraint('user_id', 'idem_key'))
        op.create_table('seen_events', sa.Column('id', sa.String(36), primary_key=True))
    if role in ('payments', 'monolith'):
        op.create_table('payments', sa.Column('id', sa.String(36), primary_key=True),
                        sa.Column('order_id', sa.String(36), nullable=False, unique=True),
                        sa.Column('user_id', sa.String(36), nullable=False),
                        sa.Column('status', sa.String(20), nullable=False),
                        sa.Column('total_cents', sa.Integer, nullable=False))
        op.create_table('outbox', sa.Column('id', sa.String(36), primary_key=True),
                        sa.Column('payload', sa.JSON, nullable=False), sa.Column('sent', sa.Boolean, nullable=False))


def downgrade():
    role = os.getenv('SERVICE', 'monolith')
    groups = {'payments': ['outbox', 'payments'], 'orders': ['seen_events', 'orders', 'cart_items'],
              'catalog': ['products'], 'users': ['tokens', 'users']}
    for name, tables in groups.items():
        if role in (name, 'monolith'):
            for table in tables:
                op.drop_table(table)
