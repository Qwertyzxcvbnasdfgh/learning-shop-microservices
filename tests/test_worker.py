import pytest

from shop import worker


def test_stale_readiness_is_removed_before_bounded_reconnect(monkeypatch):
    state = {'ready': True, 'attempts': 0}
    class Heartbeat:
        def unlink(self, missing_ok=False):
            state['ready'] = False
    def offline():
        assert not state['ready'], 'A previous process heartbeat must not imply readiness'
        state['attempts'] += 1
        raise ConnectionError('broker offline')
    monkeypatch.setenv('SERVICE', 'payments')
    monkeypatch.setenv('INTERNAL_KEY', 'test-only-key')
    monkeypatch.setenv('DATABASE_URL', 'sqlite://')
    monkeypatch.setattr(worker, 'Path', lambda _: Heartbeat())
    monkeypatch.setattr(worker, 'connect', offline)
    monkeypatch.setattr(worker.time, 'sleep', lambda _: None)
    monkeypatch.setattr(worker.signal, 'signal', lambda *args: None)
    with pytest.raises(SystemExit, match='retry budget exhausted'):
        worker.main()
    assert state['attempts'] == 5
    assert not state['ready']
