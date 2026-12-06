import os
import subprocess
import sys

import pytest
from sqlalchemy import create_engine, inspect

from shop.models import OWNED


@pytest.mark.parametrize('role', list(OWNED))
def test_migration_roundtrip(tmp_path, role):
    url = f'sqlite:///{tmp_path / (role + ".db")}'
    env = {**os.environ, 'SERVICE': role, 'DATABASE_URL': url}
    def migrate(target):
        subprocess.run([sys.executable, '-m', 'alembic', *target], env=env, check=True, capture_output=True)
    migrate(['upgrade', 'head'])
    engine = create_engine(url)
    assert set(inspect(engine).get_table_names()) == {t.name for t in OWNED[role]} | {'alembic_version'}
    engine.dispose()
    migrate(['check'])
    migrate(['downgrade', 'base'])
    engine = create_engine(url)
    assert set(inspect(engine).get_table_names()) == {'alembic_version'}
    engine.dispose()
