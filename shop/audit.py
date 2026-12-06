"""Run inside a service container: verifies table ownership and PostgreSQL isolation."""
import json
import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from shop.models import OWNED


def main():
    role = os.environ['SERVICE']
    url = make_url(os.environ['DATABASE_URL'])
    engine = create_engine(url)
    expected = {t.name for t in OWNED[role]}
    if url.get_backend_name() == 'postgresql':
        expected.add('alembic_version')
    actual = set(inspect(engine).get_table_names())
    assert actual == expected, (role, actual, expected)
    with engine.connect() as connection:
        if 'alembic_version' in actual:
            assert connection.execute(text('select version_num from alembic_version')).scalar() == '0001'
    if url.get_backend_name() == 'postgresql':
        other = 'catalog' if role != 'catalog' else 'users'
        foreign = create_engine(url.set(database=other), connect_args={'connect_timeout': 3})
        try:
            try:
                with foreign.connect():
                    pass
            except OperationalError:
                print(json.dumps({'service': role, 'foreign_database_access': 'denied'}))
            else:
                raise AssertionError('Unexpected cross-database access')
        finally:
            foreign.dispose()
    engine.dispose()
    print(json.dumps({'service': role, 'owned_tables': sorted(actual), 'status': 'PASS'}))


if __name__ == '__main__':
    main()
