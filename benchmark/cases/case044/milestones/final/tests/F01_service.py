# feature: F01
from pathlib import Path
import os
import socket
import select
import time

from _helpers import RespClient, Workspace, encode_command, run_command
from F01_helpers import (Server, assert_closed, config_value, error_code,
                         hello_fields, make_certificates, output_limit_records,
                         streamed_echo, tls_context, tls_exchange, wait_for_client_count)


def test_f01_t01():
    for use_file in (False, True):
        settings = {"maxclients": "37"} if use_file else {}
        with Server(settings, config=use_file,
                    overrides={"maxclients": "43"} if use_file else {}) as server:
            with server.client() as client:
                assert client.execute("PING") == b"PONG"
                if use_file:
                    assert config_value(client, "maxclients") == b"43"
    with Server({"maxclients": "37"}) as server:
        with server.client() as client:
            assert config_value(client, "maxclients") == b"37"
    with Workspace(prefix="f01-start-") as work:
        binary = str(Path.cwd() / "build/velnora")
        bad = work.file("bad.conf", "maxclients -1\n")
        for args in (("-c", str(bad)), ("--maxclients", "-1"),
                     ("-c", str(work.root / "missing.conf"))):
            result = run_command([binary, *args])
            assert result.returncode == 1, result
            assert result.stderr, result


def test_f01_t02():
    changes = {"maxclients": "71", "timeout": "12", "requirepass": "f01-secret",
               "hash-encoding-mode": "field-expiration", "hash-length-mode": "approximate",
               "slowlog-log-slower-than": "17", "slowlog-max-len": "23",
               "tls-auth-clients": "optional",
               "client-output-buffer-limit": "normal 1048576 524288 5 slave 0 0 0 pubsub 2097152 1048576 7"}
    with Workspace(prefix="f01-config-certs-") as certs:
        make_certificates(certs.root)
        with Server({"tls-cert-file": str(certs.root / "server.crt"),
                     "tls-key-file": str(certs.root / "server.key"),
                     "tls-ca-cert-file": str(certs.root / "ca.crt")}) as server:
            with server.client() as client:
                for name, value in changes.items():
                    assert client.execute("CONFIG", "SET", name, value) == b"OK"
                    if name == "requirepass":
                        assert client.execute("AUTH", value) == b"OK"
                    observed = config_value(client, name)
                    if name == "client-output-buffer-limit":
                        assert output_limit_records(observed) == output_limit_records(value.encode())
                    else:
                        assert observed == value.encode()
                    if name == "requirepass":
                        with server.client() as fresh:
                            assert fresh.execute("AUTH", value) == b"OK"
                for name, value in (("no-such-setting", "1"), ("maxclients", "-1"),
                                    ("hash-encoding-mode", "invalid"), ("hash-length-mode", "invalid"),
                                    ("port", "17001"), ("bind", "127.0.0.2")):
                    error_code(client.execute("CONFIG", "SET", name, value))
                assert config_value(client, "maxclients") == b"71"
                assert config_value(client, "port") == str(server.port).encode()
                assert client.execute("CONFIG", "REWRITE") == b"OK"
            server.restart()
            with server.client() as client:
                assert client.execute("AUTH", "f01-secret") == b"OK"
                for name, value in changes.items():
                    observed = config_value(client, name)
                    if name == "client-output-buffer-limit":
                        assert output_limit_records(observed) == output_limit_records(value.encode())
                    else:
                        assert observed == value.encode()
                assert client.execute("PING") == b"PONG"
    with Server(config=False) as server:
        with server.client() as client:
            error_code(client.execute("CONFIG", "REWRITE"))
            assert client.execute("PING") == b"PONG"


def test_f01_t03():
    with Server({"rename-command": 'GET FETCHVALUE\nrename-command DEL ""'}) as server:
        with server.client() as client:
            assert client.execute("SET", "renamed", "kept") == b"OK"
            assert client.execute("FETCHVALUE", "renamed") == b"kept"
            error_code(client.execute("GET", "renamed"))
            error_code(client.execute("DEL", "renamed"))
            assert client.execute("FETCHVALUE", "renamed") == b"kept"


def test_f01_t04():
    with Workspace(prefix="f01-unix-") as work:
        path = work.root / "db.sock"
        with Server({"unixsocket": str(path)}) as server:
            with server.client() as first, server.client() as second, RespClient.connect(str(path)) as local:
                payload = b"\x00\xff\r\n*3\r\n$5\r\nhello\x80"
                for client in (first, second, local):
                    assert client.execute("PING") == b"PONG"
                    client.send("PING", payload)
                    frame = client.read_frame()
                    assert frame.kind == "$" and frame.unwrap() == payload
                    assert client.execute("ECHO", b"") == b""
                    assert client.execute("ECHO", payload) == payload
                    # Same-length requests must reflect new bytes, including across
                    # connections; a length-keyed response cache is not an echo.
                    for _ in range(3):
                        fresh = os.urandom(len(payload))
                        assert client.execute("ECHO", fresh) == fresh
                replies = first.pipeline([("SET", "wire\x00key", payload),
                                          ("GET", "wire\x00key"), ("ECHO", b"tail"), ("PING",)])
                assert [reply.kind for reply in replies] == ["+", "$", "$", "+"]
                assert [reply.unwrap() for reply in replies] == [b"OK", payload, b"tail", b"PONG"]
                assert local.execute("GET", "wire\x00key") == payload
                assert first.execute("QUIT") == b"OK"
                assert_closed(first.socket)
                assert second.execute("PING") == b"PONG"
                assert local.execute("ECHO", b"survives") == b"survives"


def test_f01_t05():
    with Server() as server:
        with server.client() as client:
            assert client.execute("SET", "protocol", "same") == b"OK"
            client.send("HGETALL", "missing-hash")
            assert client.read_frame().kind == "*"
            client.send("HELLO")
            frame = client.read_frame()
            assert frame.kind == "*"
            assert hello_fields(frame)[b"proto"] == 2
            for protocol, kind in ((3, "%"), (2, "*")):
                client.send("HELLO", protocol)
                frame = client.read_frame()
                assert frame.kind == kind
                assert hello_fields(frame)[b"proto"] == protocol
                assert client.execute("GET", "protocol") == b"same"
                client.send("HGETALL", "missing-hash")
                assert client.read_frame().kind == ("%" if protocol == 3 else "*")
                value = b"proto-" + str(protocol).encode() + b"\x00\xff"
                assert client.execute("HSET", "protocol-hash", b"f\x00", value, b"empty", b"") == (2 if protocol == 3 else 0)
                client.send("HGETALL", "protocol-hash")
                data = client.read_frame()
                assert data.kind == kind
                fields = dict(data.unwrap()) if protocol == 3 else dict(zip(data.unwrap()[::2], data.unwrap()[1::2]))
                assert fields == {b"f\x00": value, b"empty": b""}
            for unsupported in (1, 4):
                error_code(client.execute("HELLO", unsupported), b"NOPROTO")
                assert client.execute("PING") == b"PONG"
    with Server({"resp3-enabled": "no"}) as server:
        with server.client() as client:
            client.send("HELLO", 3)
            frame = client.read_frame()
            assert frame.kind == "*"
            assert hello_fields(frame)[b"proto"] == 2
            client.send("HGETALL", "missing-hash")
            assert client.read_frame().kind == "*"
            assert client.execute("SET", "fallback", "works") == b"OK"
            assert client.execute("GET", "fallback") == b"works"


def test_f01_t06():
    with Server() as server:
        with server.client() as control:
            for command in (("NOTANOPERATION",), ("ECHO",), ("PING", "a", "b"), ("GET",)):
                error_code(control.execute(*command))
                assert control.execute("PING") == b"PONG"
            for malformed in (b"*x\r\n", b"*1\r\n!4\r\nPING\r\n", b"*1\r\n$-2\r\n"):
                with server.client() as client:
                    client.send_raw(malformed)
                    error_code(client.read_reply())
                    assert_closed(client.socket)
                assert control.execute("PING") == b"PONG"
            with server.client() as client:
                client.send_raw(b"POST / HTTP/1.1\r\nHost: localhost\r\n\r\n")
                assert_closed(client.socket)
            assert control.execute("ECHO", "alive") == b"alive"


def test_f01_t07():
    with Workspace(prefix="f01-certs-") as work:
        make_certificates(work.root)
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        settings = {"tls-port": str(port), "tls-cert-file": str(work.root / "server.crt"),
                    "tls-key-file": str(work.root / "server.key"),
                    "tls-ca-cert-file": str(work.root / "ca.crt")}
        with Server(settings) as server:
            address = ("127.0.0.1", port)
            with server.client() as admin:
                for policy in (None, "yes", "optional", "no"):
                    if policy is not None:
                        assert admin.execute("CONFIG", "SET", "tls-auth-clients", policy) == b"OK"
                    for identity in ("client", None, "bad"):
                        ctx, messages = tls_context(work.root, identity)
                        reply, failure = tls_exchange(address, ctx)
                        rejected = ((policy in (None, "yes") and identity is None)
                                    or (policy != "no" and identity == "bad"))
                        if rejected:
                            assert failure is not None, (policy, identity, reply)
                        else:
                            assert failure is None and reply == b"PONG", (policy, identity, failure)
                        assert (13 in messages) == (policy != "no"), (policy, messages)
                ctx, _ = tls_context(work.root, "client")
                with RespClient.connect(address, ssl_context=ctx, server_hostname="server") as client:
                    value = b"encrypted\x00\xff"
                    assert client.execute("SET", "tls-data", value) == b"OK"
                    assert client.execute("GET", "tls-data") == value
                    assert admin.execute("GET", "tls-data") == value
                with socket.create_connection(address, timeout=5) as plain:
                    plain.sendall(encode_command("PING"))
                    assert_closed(plain)
                assert admin.execute("PING") == b"PONG"


def test_f01_t08():
    with Server() as server:
        with server.client() as admin:
            assert config_value(admin, "timeout") == b"0"
            assert config_value(admin, "tls-port") == b"0"
            limits = output_limit_records(config_value(admin, "client-output-buffer-limit"))
            assert limits[b"normal"] == (0, 0, 0)
            assert limits[b"pubsub"] == (0, 0, 0)
            admin.send("HELLO")
            assert hello_fields(admin.read_frame())[b"mode"] == b"standalone"
            assert config_value(admin, "redis-databases") == b"0"
            assert admin.execute("SET", "namespace-mode", "shared") == b"OK"
            assert admin.execute("SELECT", 17) == b"OK"
            assert admin.execute("GET", "namespace-mode") == b"shared"
            wait_for_client_count(admin, 1)
            assert admin.execute("CONFIG", "SET", "maxclients", 3) == b"OK"
            with server.client() as second, server.client() as third:
                assert second.execute("PING") == b"PONG"
                assert third.execute("PING") == b"PONG"
                with server.client() as excess:
                    error_code(excess.read_reply())
                    assert_closed(excess.socket)
                assert second.execute("PING") == b"PONG"
                assert admin.execute("CONFIG", "SET", "maxclients", 20) == b"OK"
    # Each arm starts with the same population, startup state and request order.
    # Heartbeats continue during the EOF observation; the control must not idle
    # while the subject waits for the server's periodic idle-client sweep.
    for timeout in (None, 2, 0):
        with Server() as server:
            with server.client() as control:
                if timeout is not None:
                    assert control.execute("CONFIG", "SET", "timeout", timeout) == b"OK"
                with server.client() as idle:
                    assert idle.execute("PING") == b"PONG"
                    deadline = time.monotonic() + 15
                    expired = False
                    while time.monotonic() < deadline:
                        assert control.execute("PING") == b"PONG"
                        readable, _, _ = select.select([idle.socket], [], [], 0.2)
                        if readable:
                            assert timeout == 2, "idle session closed with expiration disabled"
                            assert_closed(idle.socket, timeout=1)
                            expired = True
                            break
                    if timeout == 2:
                        assert expired, "positive idle timeout did not disconnect the idle session"
                    else:
                        assert idle.execute("PING") == b"PONG"
                    assert control.execute("PING") == b"PONG"


def test_f01_t09():
    with Server() as server, server.observe("argument-size policy"):
        with server.client() as admin:
            def reject_length(size):
                with server.client() as oversized:
                    oversized.send_raw(b"*2\r\n$4\r\nECHO\r\n$" + str(size).encode() + b"\r\n")
                    error_code(oversized.read_reply())
                    assert_closed(oversized.socket)
                assert admin.execute("PING") == b"PONG"

            assert config_value(admin, "proto-max-bulk-len") == b"536870912"
            # Preserve the default's real equality boundary before any update.
            streamed_echo(server, 536870912)
            reject_length(536870913)
            for limit in (1048576, 2097152, 4294967296):
                assert admin.execute("CONFIG", "SET", "proto-max-bulk-len", limit) == b"OK"
                assert config_value(admin, "proto-max-bulk-len") == str(limit).encode()
            for invalid in (1048575, 4294967297):
                error_code(admin.execute("CONFIG", "SET", "proto-max-bulk-len", invalid))
                # FP-01.10 permits a failed update to alter the effective value.
                assert admin.execute("CONFIG", "SET", "proto-max-bulk-len", 4294967296) == b"OK"
                assert config_value(admin, "proto-max-bulk-len") == b"4294967296"
            # Equality succeeds and +1 fails at two practical limits. Replay the
            # smaller refused length after raising the limit to isolate its effect.
            for limit in (1048576, 2097152):
                assert admin.execute("CONFIG", "SET", "proto-max-bulk-len", limit) == b"OK"
                if limit == 2097152:
                    streamed_echo(server, 1048577)
                streamed_echo(server, limit)
                reject_length(limit + 1)
            assert admin.execute("CONFIG", "SET", "proto-max-bulk-len", 4294967296) == b"OK"
            # A real binary operation under the upper setting; not a 4-GiB claim.
            streamed_echo(server, 2097169)
            reject_length(4294967297)
