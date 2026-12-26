# feature: F01
"""Real server fixtures and transport observations reusable by later features."""
import contextlib
import hashlib
import os
from pathlib import Path
import socket
import ssl
import time

from _helpers import (ManagedProcess, RespClient, RespError, Workspace,
                      reserve_tcp_port, run_command, parse_client_list, wait_until,
                      Invocation, run_concurrently)


class Server:
    """An isolated foreground server; no implicit authentication or data changes."""
    def __init__(self, settings=None, *, config=True, overrides=None, workspace_parent=None):
        self.workspace = Workspace(prefix="f01-", parent=workspace_parent)
        self.root = self.workspace.root
        with reserve_tcp_port() as reservation:
            self.port = reservation.getsockname()[1]
        self.address = ("127.0.0.1", self.port)
        self.settings = {"dir": str(self.root), "bind": "127.0.0.1",
                         "port": str(self.port), "daemonize": "no",
                         "log-dir": "stdout", "pidfile": str(self.root / "pid")}
        self.settings.update(settings or {})
        self.config = self.workspace.file("server.conf", "\n".join(
            f"{key} {value}" for key, value in self.settings.items()) + "\n") if config else None
        self.argv = [str(Path.cwd() / "build/velnora")]
        if config:
            self.argv += ["-c", str(self.config)]
        else:
            for key, value in self.settings.items():
                self.argv += ["--" + key, str(value)]
        for key, value in (overrides or {}).items():
            self.argv += ["--" + key, str(value)]
        self.process = ManagedProcess(self.argv)

    def client(self, **kwargs):
        return RespClient.connect(self.address, **kwargs)

    def ready(self):
        def probe(remaining):
            # Listeners may become available at different times during startup.
            # Probe transport readiness only; callers check protocol and policy.
            deadline = time.monotonic() + remaining
            addresses = [self.address]
            if self.settings.get("tls-port") and int(self.settings["tls-port"]):
                addresses.append((self.address[0], int(self.settings["tls-port"])))
            for address in addresses:
                with socket.create_connection(address, timeout=min(1, max(.001, deadline - time.monotonic()))):
                    pass
            if self.settings.get("unixsocket"):
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as local:
                    local.settimeout(min(1, max(.001, deadline - time.monotonic())))
                    local.connect(str(self.settings["unixsocket"]))
            return True
        self.process.wait_ready(probe, timeout=120)
        return self

    def __enter__(self):
        try:
            self.process.start()
            return self.ready()
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *exc):
        try:
            self.process.close()
        finally:
            self.workspace.close()

    @contextlib.contextmanager
    def observe(self, description):
        """Retain live status and logs on failure, before fixture cleanup."""
        try:
            yield
        except Exception as exc:
            status = self.process.returncode
            stdout, stderr = self.process.output()
            raise AssertionError(
                f"{description}: server returncode={status!r} "
                f"(None means still running); stdout={stdout!r}; stderr={stderr!r}"
            ) from exc

    def restart(self, *, shutdown_timeout=30):
        result = self.process.stop(timeout=shutdown_timeout)
        assert result.returncode == 0, result
        self.process.start()
        return self.ready()


def config_value(client, name):
    reply = client.execute("CONFIG", "GET", name)
    assert isinstance(reply, list) and len(reply) == 2, reply
    assert reply[0] == name.encode(), reply
    assert isinstance(reply[1], bytes), reply
    return reply[1]


def output_limit_records(value):
    """Read named output-limit records without imposing their listing order."""
    fields = value.split()
    assert len(fields) % 4 == 0, value
    result = {}
    for offset in range(0, len(fields), 4):
        name = fields[offset]
        assert name not in result, value
        result[name] = tuple(int(item) for item in fields[offset + 1:offset + 4])
    return result


def error_code(reply, code=b"ERR"):
    assert isinstance(reply, RespError), reply
    assert not reply.blob, reply
    assert reply.code == code, reply
    assert reply.data.startswith(code + b" ") and reply.data[len(code) + 1:].strip(), reply
    return reply


def assert_closed(sock, *, timeout=6):
    """A real EOF/reset is closure; timeout and unrelated socket errors fail."""
    sock.settimeout(timeout)
    try:
        data = sock.recv(1)
    except ConnectionResetError:
        return
    assert data == b"", data


def hello_fields(frame):
    assert frame.kind in ("*", "%"), frame
    result = frame.unwrap()
    if frame.kind == "*":
        assert len(result) % 2 == 0
        return dict(zip(result[::2], result[1::2]))
    return dict(result)


def make_certificates(root):
    """Create a local CA, trusted server/client, and an unrelated client identity."""
    def openssl(*args):
        result = run_command(["openssl", *map(str, args)], product_dir=root, timeout=20)
        assert result.returncode == 0, result
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
            "-subj", "/CN=Local-CA", "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout", "ca.key", "-out", "ca.crt")
    extensions = root / "leaf.ext"
    extensions.write_text("basicConstraints=critical,CA:FALSE\n"
                          "keyUsage=critical,digitalSignature,keyEncipherment\n"
                          "extendedKeyUsage=serverAuth,clientAuth\n"
                          "subjectKeyIdentifier=hash\n"
                          "authorityKeyIdentifier=keyid,issuer\n")
    for name in ("server", "client"):
        openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={name}",
                "-keyout", name + ".key", "-out", name + ".csr")
        openssl("x509", "-req", "-in", name + ".csr", "-CA", "ca.crt",
                "-CAkey", "ca.key", "-CAcreateserial", "-days", "2",
                "-extfile", extensions, "-out", name + ".crt")
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
            "-subj", "/CN=Untrusted", "-keyout", "bad.key", "-out", "bad.crt")


def tls_context(root, identity=None):
    ctx = ssl.create_default_context(cafile=str(root / "ca.crt"))
    ctx.check_hostname = False
    if identity:
        ctx.load_cert_chain(str(root / (identity + ".crt")), str(root / (identity + ".key")))
    messages = []
    # CPython exposes incoming handshake messages independently of TLS version.
    def observe(connection, direction, version, content_type, message_type, data):
        if direction == "read" and int(content_type) == 22:
            messages.append(int(message_type))
    ctx._msg_callback = observe
    return ctx, messages


def tls_exchange(address, context):
    """Capture failures from both handshake and first application operation."""
    raw = socket.create_connection(address, timeout=5)
    with contextlib.ExitStack() as stack:
        stack.callback(raw.close)
        try:
            sock = context.wrap_socket(raw, server_hostname="server")
            stack.callback(sock.close)
            client = RespClient(sock)
            reply = client.execute("PING")
            return reply, None
        except (ssl.SSLError, ConnectionResetError, BrokenPipeError) as exc:
            return None, exc
        except AssertionError as exc:
            # The shared reader wraps transport errors, preserving the cause.
            cause = exc.__cause__
            if isinstance(cause, (ssl.SSLError, ConnectionResetError, BrokenPipeError, EOFError)):
                return None, cause
            raise


def wait_for_client_count(client, count):
    """Wait for a controlled population, including the observing connection."""
    return wait_until(
        lambda remaining: len(parse_client_list(
            client.execute("CLIENT", "LIST", timeout=remaining))) == count,
        timeout=5, description="controlled client population")


def streamed_echo(server, size, *, timeout=900):
    """Send and verify a large real argument using bounded harness memory.

    Only harness memory is bounded: callers must choose a practical workload
    for a server that buffers the request. The deadline is an observation bound,
    not a throughput requirement. EOF and timeouts remain failures.
    """
    progress = {"sent": 0, "verified": 0}
    deadline = time.monotonic() + timeout
    with server.observe(f"ECHO size={size}"):
        try:
            with socket.create_connection(server.address, timeout=10) as sock:
                def budget():
                    remaining = deadline - time.monotonic()
                    assert remaining > 0, "streamed argument exceeded the observation deadline"
                    sock.settimeout(remaining)

                seed = os.urandom(32)
                def block(offset, count):
                    return hashlib.shake_128(seed + offset.to_bytes(8, "big")).digest(count)

                def send_argument():
                    budget()
                    sock.sendall(b"*2\r\n$4\r\nECHO\r\n$" + str(size).encode() + b"\r\n")
                    remaining = size
                    while remaining:
                        budget()
                        part = block(size - remaining, min(remaining, 65536))
                        sock.sendall(part)
                        remaining -= len(part)
                        progress["sent"] += len(part)
                    budget()
                    sock.sendall(b"\r\n")

                def read_echo():
                    with sock.makefile("rb") as stream:
                        budget()
                        assert stream.readline(64) == b"$" + str(size).encode() + b"\r\n"
                        remaining = size
                        while remaining:
                            budget()
                            count = min(remaining, 65536)
                            assert stream.read(count) == block(size - remaining, count)
                            remaining -= count
                            progress["verified"] += count
                        budget()
                        assert stream.read(2) == b"\r\n"

                # Drain replies while sending, accepting both streaming and buffered
                # servers without imposing either implementation's buffering strategy.
                run_concurrently([
                    Invocation("send argument", (), send_argument),
                    Invocation("read echo", (), read_echo),
                ], timeout=timeout + 1)
        except Exception as exc:
            raise AssertionError(
                f"ECHO size={size}: sent={progress['sent']}, "
                f"verified={progress['verified']}, allowance={timeout}s"
            ) from exc
