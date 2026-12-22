# feature: F19
"""Portability observations and an independent minimal Redis RDB producer."""
from pathlib import Path
import socket

from _helpers import ManagedProcess, RespClient, RespError, Workspace, reserve_tcp_port, wait_until
from F03_helpers import keyspace_cases, read_case


def portable_cases():
    return keyspace_cases()[:7]


def restored_contents(c, case, key, expected):
    name, kind, *_ = case
    if name == b'bitmap':
        assert c.execute('TYPE', key) == b'string'
        assert c.execute('GET', key) == b'\x00\x40\x01'
    elif name == b'sortedint':
        assert c.execute('TYPE', key) == b'set'
        assert set(c.execute('SMEMBERS', key)) == {b'7', b'42'}
    else:
        assert c.execute('TYPE', key) == kind
        assert read_case(c, case, key) == expected


class RedisTarget:
    def __enter__(self):
        self.workspace = Workspace(prefix='f19-redis-')
        with reserve_tcp_port() as sock:
            self.port = sock.getsockname()[1]
        self.address = ('127.0.0.1', self.port)
        self.process = ManagedProcess(['redis-server', '--bind', '127.0.0.1', '--port', str(self.port),
                                       '--save', '', '--appendonly', 'no', '--dir', str(self.workspace.root)])
        self.process.start()
        def probe(remaining):
            with socket.create_connection(self.address, timeout=min(remaining, 1)):
                return True
        try:
            self.process.wait_ready(probe, timeout=15)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def client(self):
        return RespClient.connect(self.address)

    def __exit__(self, *exc):
        try:
            self.process.close()
        finally:
            self.workspace.close()


def exporter(source, target, namespace='__namespace'):
    output = source.root / 'export'
    output.mkdir(exist_ok=True)
    config = source.root / 'export.conf'
    config.write_text(f'daemonize no\ndata-dir {source.root}\noutput-dir {output}\n'
                      f'namespace.{namespace} 127.0.0.1 {target.port}\n')
    return ManagedProcess([str(Path.cwd() / 'build/velnora2redis'), '-c', str(config)])


def rdb_fixture(version, databases):
    # Redis RDB's public uncompressed length/string and legacy collection forms.
    # No product serializer is used to construct this independent input.
    def length(n):
        if n < 64:
            return bytes([n])
        if n < 16384:
            return bytes([0x40 | (n >> 8), n & 255])
        return b'\x80' + n.to_bytes(4, 'big')
    def string(value):
        value = value if isinstance(value, bytes) else str(value).encode()
        return length(len(value)) + value
    data = bytearray(f'REDIS{version:04d}'.encode())
    for db, prefix in databases:
        data += b'\xfe' + length(db)
        data += b'\x00' + string(prefix + b'string') + string(b'RDB\x00\xff')
        for tag, name, members in [(1, b'list', [b'first', b'second', b'first']),
                                   (2, b'set', [b'left', b'right'])]:
            if version == 10 and tag == 1:
                # Independent public quicklist2/listpack representation, one node.
                entries = b''.join(bytes([0x80 | len(m)]) + m + bytes([len(m) + 1]) for m in members)
                pack = (7 + len(entries)).to_bytes(4, 'little') + len(members).to_bytes(2, 'little') + entries + b'\xff'
                data += b'\x12' + string(prefix + name) + length(1) + length(2) + string(pack)
            else:
                data += bytes([tag]) + string(prefix + name) + length(len(members))
                data += b''.join(string(m) for m in members)
        data += b'\x04' + string(prefix + b'hash') + length(2)
        data += b''.join(string(m) for m in [b'f\x00', b'v\xff', b'g', b'w'])
        data += b'\x03' + string(prefix + b'zset') + length(2)
        data += string(b'low') + b'\x02-2' + string(b'high') + b'\x033.5'
    data += b'\xff'
    if version >= 5:
        # Retain disabled-checksum coverage alongside an independently encoded CRC.
        crc = 0
        if version == 9:
            for byte in data:
                crc ^= byte
                for _ in range(8):
                    crc = (crc >> 1) ^ (0x95AC9329AC4BC9B5 if crc & 1 else 0)
        data += crc.to_bytes(8, 'little')
    return bytes(data)


def assert_rdb_contents(c, prefix):
    assert c.execute('GET', prefix + b'string') == b'RDB\x00\xff'
    assert c.execute('LRANGE', prefix + b'list', 0, -1) == [b'first', b'second', b'first']
    assert set(c.execute('SMEMBERS', prefix + b'set')) == {b'left', b'right'}
    from F05_helpers import hash_pairs
    assert hash_pairs(c.execute('HGETALL', prefix + b'hash')) == {b'f\x00': b'v\xff', b'g': b'w'}
    from F08_helpers import scored
    assert scored(c.execute('ZRANGE', prefix + b'zset', 0, -1, 'WITHSCORES')) == [(b'low', -2.0), (b'high', 3.5)]


def await_portable(c, case, expected):
    def probe(remaining):
        present = c.execute('EXISTS', case[0], timeout=remaining)
        assert isinstance(present, int) and present in (0, 1), present
        if present == 0:
            return False
        return read_case(c, case) == expected
    wait_until(probe, timeout=30, description='exported logical value')


def backup_removed(path):
    try:
        return not any(path.iterdir())
    except FileNotFoundError:
        return True
