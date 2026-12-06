import os
from alembic import context
from sqlalchemy import create_engine, pool
from shop.models import Base, OWNED

role = os.getenv('SERVICE', 'monolith')
tables = OWNED[role] if role != 'monolith' else Base.metadata.sorted_tables

def include_object(obj, name, type_, reflected, compare_to):
    return type_ != 'table' or name in {t.name for t in tables}

engine = create_engine(os.environ['DATABASE_URL'], poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, include_object=include_object,
                      compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
