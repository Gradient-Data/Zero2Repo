# feature: F17
"""Bounded observations of real replication links and data."""
import time

from _helpers import RespError, parse_info, wait_until
from F03_helpers import read_case


def replication_info(client, timeout=5):
    reply = client.execute('INFO', 'replication', timeout=timeout)
    assert not isinstance(reply, RespError), reply
    return parse_info(reply)


def await_link(client, state='up'):
    return wait_until(lambda remaining: replication_info(client, remaining).get(
        'master_link_status') == state, timeout=30, description='replication link ' + state)


def follow(client, source, command='REPLICAOF'):
    assert client.execute(command, '127.0.0.1', source.port) == b'OK'
    await_link(client)


def await_reply(client, command, expected):
    def probe(remaining):
        reply = client.execute(*command, timeout=remaining)
        assert not isinstance(reply, RespError), reply
        return reply == expected
    wait_until(probe, timeout=30, description=repr(command))


def await_case(client, case, expected):
    name, kind, _, read, normalize = case

    def probe(remaining):
        deadline = time.monotonic() + remaining
        observed = client.execute('TYPE', name, timeout=remaining)
        assert not isinstance(observed, RespError), observed
        if observed != kind:
            return False
        if name == b'tdigest':
            return read_case(client, case, timeout=remaining) == expected
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        reply = client.execute(read[0], name, *read[1:], timeout=remaining)
        assert not isinstance(reply, RespError), reply
        # Link-up can precede data arrival; absence is not normalizer input.
        return reply is not None and normalize(reply) == expected

    wait_until(probe, timeout=30, description='replicated contents of ' + repr(name))


def assert_unlinked(client, duration=3):
    # Observe the positive down/connecting carriers repeatedly, not just absent data.
    deadline = time.monotonic() + duration
    while True:
        info = replication_info(client)
        assert info['role'] == 'slave' and info['master_link_status'] == 'down', info
        role = client.execute('ROLE')
        assert role[0] == b'slave' and role[3] == b'connecting', role
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(.05, remaining))


class ReplicationRelay:
    """Transparent TCP relay with a controllable replica-to-source direction.

    REPLICAOF supplies a TCP host/port, so traffic can be held without assuming
    where either implementation keeps its workers or how its messages encode.
    Bytes are delayed intact and released in order, never parsed or fabricated.
    """
    def __init__(self, source):
        import socket
        import threading
        self.source = source
        self.listener = socket.socket()
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen()
        self.listener.settimeout(.1)
        self.port = self.listener.getsockname()[1]
        self.stopping = threading.Event()
        self.condition = threading.Condition()
        self.reverse_paused = False
        self.sockets = []
        self.threads = []
        self.errors = []

    def __enter__(self):
        import errno
        import socket
        import threading
        def pump(reader, writer, reverse):
            try:
                while not self.stopping.is_set():
                    try:
                        data = reader.recv(65536)
                    except socket.timeout:
                        continue
                    if not data:
                        return
                    if reverse:
                        # pause() and forwarding synchronize here: once it
                        # returns no future replica bytes can reach the source.
                        with self.condition:
                            while self.reverse_paused and not self.stopping.is_set():
                                self.condition.wait(.1)
                            if self.stopping.is_set():
                                return
                            writer.sendall(data)
                    else:
                        writer.sendall(data)
            except OSError as exc:
                # EOF/reset/broken-pipe are ordinary peer connection closure.
                if not self.stopping.is_set() and exc.errno not in (errno.EBADF, errno.ECONNRESET, errno.EPIPE):
                    self.errors.append(exc)
            finally:
                # A closed endpoint closes the relay connection fully. Native
                # replication may wait for full closure before reconnecting.
                for sock in (reader, writer):
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    sock.close()
        def accept():
            while not self.stopping.is_set():
                try:
                    replica, _ = self.listener.accept()
                except socket.timeout:
                    continue
                except OSError:
                    return
                upstream = socket.create_connection(self.source.address, timeout=5)
                for sock in (replica, upstream):
                    sock.settimeout(.1)
                    self.sockets.append(sock)
                for reader, writer, reverse in ((replica, upstream, True), (upstream, replica, False)):
                    thread = threading.Thread(target=pump, args=(reader, writer, reverse), daemon=True)
                    self.threads.append(thread)
                    thread.start()
        self.accept_thread = threading.Thread(target=accept, daemon=True)
        self.accept_thread.start()
        return self

    def pause(self):
        with self.condition:
            self.reverse_paused = True
        assert not self.errors, self.errors

    def resume(self):
        with self.condition:
            self.reverse_paused = False
            self.condition.notify_all()

    def __exit__(self, *exc):
        import socket
        self.stopping.set()
        self.resume()
        self.listener.close()
        self.accept_thread.join(timeout=2)
        for sock in self.sockets:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
        for thread in self.threads:
            thread.join(timeout=2)
