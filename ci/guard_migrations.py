"""New/edited migrations require operator backup and review, never silent CI rollout."""
import hashlib
import json
from pathlib import Path


def verify(root):
    approved = json.loads((root / 'ci/approved-migrations.json').read_text())
    # Git can normalize Windows CRLF to LF in the Linux agent checkout.
    actual = {p.name: hashlib.sha256(p.read_text(encoding='utf-8-sig').encode()).hexdigest()
              for p in (root / 'alembic/versions').glob('*.py')}
    if actual != approved:
        raise RuntimeError('Migration changed: operator backup/restore and explicit review required before deploy')


if __name__ == '__main__':
    verify(Path(__file__).resolve().parents[1])
    print('Approved migration checksums match; no new schema changes')
