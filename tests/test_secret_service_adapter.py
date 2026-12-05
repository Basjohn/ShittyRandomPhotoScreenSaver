from contextlib import contextmanager
from types import SimpleNamespace

import pytest

jeepney = pytest.importorskip('jeepney.io.blocking')
secret_util = pytest.importorskip('secretstorage.util')
from core import secret_service_key as keyring


class Socket:
    def __init__(self):
        self.timeouts = []
        self.closed = False
    def settimeout(self, value):
        self.timeouts.append(value)
    def close(self):
        self.closed = True
    def sendall(self, data):
        self.sent = data


class Selector:
    instances = []
    def __init__(self):
        self.closed = False
        self.instances.append(self)
    def register(self, sock, events):
        return object()
    def close(self):
        self.closed = True
    def select(self, timeout):
        self.timeout = timeout
        return []


def _fake_bus(monkeypatch, response):
    sock = Socket()
    monkeypatch.setattr('jeepney.bus.get_bus', lambda name: 'fake-address')
    monkeypatch.setattr(jeepney, 'prep_socket', lambda address, **kw: sock)
    monkeypatch.setattr(jeepney, 'DefaultSelector', Selector)
    monkeypatch.setattr(jeepney.DBusConnection, 'send_and_get_reply', response)
    return sock


def test_connect_bounds_hello_and_later_calls(monkeypatch):
    calls = []
    def reply(self, msg, *, timeout=None):
        calls.append((timeout, self.sock.timeouts[-1]))
        return SimpleNamespace(header=SimpleNamespace(message_type=jeepney.MessageType.method_return), body=(':1.2',))
    sock = _fake_bus(monkeypatch, reply)
    conn = keyring._connect()
    conn.send_and_get_reply(object())
    assert len(calls) == 2 and all(0 < t <= keyring.BUS_TIMEOUT and t == s for t, s in calls)
    conn.close()
    assert sock.closed


def test_failed_hello_closes_socket_and_selector(monkeypatch):
    def stall(self, msg, *, timeout=None):
        assert 0 < timeout <= keyring.BUS_TIMEOUT
        raise TimeoutError('hello')
    sock = _fake_bus(monkeypatch, stall)
    with pytest.raises(TimeoutError):
        keyring._connect()
    assert sock.closed and Selector.instances[-1].closed


def test_connect_passes_finite_budget_to_auth(monkeypatch):
    monkeypatch.setattr('jeepney.bus.get_bus', lambda name: 'fake-address')
    def auth(address, *, timeout):
        assert address == 'fake-address' and 0 < timeout <= keyring.BUS_TIMEOUT
        raise TimeoutError('auth stalled')
    monkeypatch.setattr(jeepney, 'prep_socket', auth)
    with pytest.raises(TimeoutError):
        keyring._connect()


def test_deadline_exhaustion_stops_later_io(monkeypatch):
    now = [10.0]
    monkeypatch.setattr(keyring.time, 'monotonic', lambda: now[0])
    count = []
    def reply(self, msg, *, timeout=None):
        count.append(timeout)
        return SimpleNamespace(header=SimpleNamespace(message_type=jeepney.MessageType.method_return), body=(':1.2',))
    sock = _fake_bus(monkeypatch, reply)
    conn = keyring._connect()
    now[0] += keyring.BUS_TIMEOUT + 1
    with pytest.raises(TimeoutError):
        conn.send_and_get_reply(object())
    assert len(count) == 1
    conn.close()
    assert sock.closed


@pytest.mark.parametrize('stall_send', [False, True])
def test_real_jeepney_rpc_bounds_send_and_reply(monkeypatch, stall_send):
    original = jeepney.DBusConnection.send_and_get_reply
    def hello(self, msg, *, timeout=None):
        return SimpleNamespace(header=SimpleNamespace(message_type=jeepney.MessageType.method_return), body=(':1.2',))
    sock = _fake_bus(monkeypatch, hello)
    conn = keyring._connect()
    monkeypatch.setattr(jeepney.DBusConnection, 'send_and_get_reply', original)
    if stall_send:
        def sendall(_):
            assert 0 < sock.timeouts[-1] <= keyring.BUS_TIMEOUT
            raise TimeoutError('send stalled')
        sock.sendall = sendall
    from jeepney import DBusAddress, new_method_call
    msg = new_method_call(DBusAddress('/test', bus_name='org.example.Test', interface='org.example.Test'), 'Test')
    with pytest.raises(TimeoutError):
        conn.send_and_get_reply(msg)
    if not stall_send:
        assert sock.sent and 0 <= conn.selector.timeout <= keyring.BUS_TIMEOUT
    conn.close()


def _collection(reply):
    session = SimpleNamespace(object_path='/session', encrypted=True, aes_key=bytes(range(16)))
    calls = []
    class Wire:
        def call(self, *args):
            calls.append(args)
            return reply
    return SimpleNamespace(_collection=Wire(), session=session, connection=object()), calls


def test_create_uses_real_binary_secret_format_and_no_prompt():
    collection, calls = _collection(('/item/one', '/'))
    raw = bytes(range(32))
    result = keyring._create_key(collection, raw)
    method, sig, props, secret, replace = calls[0]
    assert (method, sig, replace) == ('CreateItem', 'a{sv}(oayays)b', False)
    assert props['org.freedesktop.Secret.Item.Attributes'][1] == keyring.KEY_ATTRIBUTES
    assert secret[0] == '/session' and secret[3] == 'application/octet-stream'
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    decryptor = Cipher(algorithms.AES(collection.session.aes_key), modes.CBC(secret[1])).decryptor()
    padded = decryptor.update(secret[2]) + decryptor.finalize()
    assert padded[:-padded[-1]] == raw
    assert result.object_path == '/item/one'
    assert len(calls) == 1


def test_prompt_replies_are_refused_without_prompt_calls():
    collection, calls = _collection(('/', '/prompt/one'))
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring._create_key(collection, bytes(range(32)))
    assert [c[0] for c in calls] == ['CreateItem']
    class Item:
        def call(self, method, signature):
            assert (method, signature) == ('Delete', '')
            return ('/prompt/one',)
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring._delete_created_item(Item())


def test_real_wrapper_delete_sends_empty_signature_and_exact_path():
    messages = []
    class Connection:
        def send_and_get_reply(self, msg):
            messages.append(msg)
            return SimpleNamespace(header=SimpleNamespace(message_type=jeepney.MessageType.method_return), body=('/',))
    item = secret_util.DBusAddressWrapper('/item/created', 'org.freedesktop.Secret.Item', Connection())
    keyring._delete_created_item(item)
    assert len(messages) == 1
    assert messages[0].header.fields[jeepney.HeaderFields.path] == '/item/created'


def test_post_create_readback_failure_deletes_exact_new_path(monkeypatch):
    collection, calls = _collection(('/item/new', '/'))
    @contextmanager
    def context():
        yield collection
    reads = iter([None, RuntimeError('property failed')])
    def read(_):
        value = next(reads)
        if isinstance(value, Exception):
            raise value
        return value
    deleted = []
    monkeypatch.setattr(keyring, '_collection', context)
    monkeypatch.setattr(keyring, '_creation_lock', context)
    monkeypatch.setattr(keyring, '_read_key', read)
    monkeypatch.setattr(keyring, '_delete_created_item', lambda item: deleted.append(item.object_path))
    with pytest.raises(keyring.SecretServiceUnavailable):
        keyring.user_key(create=True)
    assert deleted == ['/item/new']
