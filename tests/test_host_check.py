import dash
import pandas as pd
import pytest
from jaal import Jaal
from jaal.host_check import is_allowed_host_header

EDGES = pd.DataFrame({'from': ['a'], 'to': ['b']})


@pytest.fixture
def plot(monkeypatch):
    """Call plot() without starting the server, and return a client for it"""
    def _plot(**kwargs):
        apps = []
        monkeypatch.setattr(dash.Dash, 'run', lambda self, **kw: apps.append(self))
        Jaal(EDGES).plot(**kwargs)
        return apps[0].server.test_client()
    return _plot


def status(client, host, path='/'):
    return client.get(path, headers={'Host': host}).status_code


@pytest.mark.parametrize("host", [
    'localhost', 'localhost:8050', 'LOCALHOST:8050', '127.0.0.1', '127.0.0.1:8050',
    '127.0.0.2:8050', '[::1]', '[::1]:8050'])
def test_loopback_names_are_accepted(plot, host):
    assert status(plot(), host) == 200


@pytest.mark.parametrize("host", [
    'rebind.attacker.test', 'rebind.attacker.test:8050', 'localhost.attacker.test:8050',
    '127.0.0.1.attacker.test', '192.168.1.5:8050', '0.0.0.0:8050', '[::2]:8050',
    'attacker.test@127.0.0.1', ''])
def test_other_names_are_refused(plot, host):
    client = plot()
    assert status(client, host) == 403
    assert client.post('/_dash-update-component', json={}, headers={'Host': host}).status_code == 403


@pytest.mark.parametrize("host", ['localhost:8050:1', 'localhost:x', '[::1', '::1', ':8050'])
def test_malformed_names_are_refused(host):
    assert not is_allowed_host_header(host, '127.0.0.1')


@pytest.mark.parametrize("bind", ['localhost', '127.0.0.1', '127.0.0.5', '127.1', '::1', None])
def test_every_loopback_bind_is_checked(plot, monkeypatch, bind):
    monkeypatch.delenv('HOST', raising=False)
    client = plot(host=bind)
    assert status(client, 'localhost:8050') == 200
    assert status(client, 'rebind.attacker.test:8050') == 403


@pytest.mark.parametrize("bind", ['0.0.0.0', '192.168.1.5', '::'])
def test_other_binds_are_not_checked(plot, bind):
    assert status(plot(host=bind), 'my-server.test:8050') == 200


def test_create_is_not_checked():
    assert status(Jaal(EDGES).create().server.test_client(), 'my-server.test') == 200
