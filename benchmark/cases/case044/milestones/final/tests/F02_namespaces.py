# feature: F02
from contextlib import ExitStack
import shutil

from F01_helpers import Server, config_value, error_code
from F02_helpers import (add_namespace, authenticated_client, namespace_records,
                         rejected_auth)
from _helpers import run_command, parse_info, wait_until


PASSWORD = "f02-administrator"


def test_f02_t01():
    with Server({"requirepass": PASSWORD}) as server:
        with server.client() as client:
            for command in (("GET", "auth-probe"), ("SET", "auth-probe", "denied"),
                            ("CONFIG", "GET", "maxclients")):
                error_code(client.execute(*command), b"NOAUTH")
            error_code(client.execute("AUTH", "wrong-credential"))
            error_code(client.execute("GET", "auth-probe"), b"NOAUTH")
            assert client.execute("AUTH", PASSWORD) == b"OK"
            assert client.execute("GET", "auth-probe") is None
            assert client.execute("SET", "auth-probe", "authorized") == b"OK"
            assert client.execute("GET", "auth-probe") == b"authorized"
            assert client.execute("CONFIG", "SET", "maxclients", 51) == b"OK"
            assert config_value(client, "maxclients") == b"51"
        with authenticated_client(server, PASSWORD) as client:
            assert client.execute("GET", "auth-probe") == b"authorized"
    with Server() as server:
        with server.client() as client:
            assert client.execute("SET", "open", "default-data") == b"OK"
            assert client.execute("GET", "open") == b"default-data"
            assert client.execute("CONFIG", "SET", "maxclients", 53) == b"OK"
            assert config_value(client, "maxclients") == b"53"


def test_f02_t02():
    with Server({"requirepass": PASSWORD}) as server, ExitStack() as stack:
        admin = stack.enter_context(authenticated_client(server, PASSWORD))
        members = {"tenant-a": "credential-a", "tenant-b": "credential-b"}
        for name, token in members.items():
            add_namespace(admin, name, token)
        assert namespace_records(admin) == {b"__namespace": PASSWORD.encode(),
                                            **{k.encode(): v.encode() for k, v in members.items()}}
        clients = [admin] + [stack.enter_context(authenticated_client(server, token))
                             for token in members.values()]
        for i, client in enumerate(clients):
            assert client.execute("GET", "same-key") is None
            assert client.execute("SET", "same-key", f"value-{i}") == b"OK"
        for i, client in enumerate(clients):
            assert client.execute("GET", "same-key") == f"value-{i}".encode()
        # Scripts must use the invoking connection's namespace too.
        for i, client in enumerate(clients):
            value = f'script-{i}'.encode()
            assert client.execute('EVAL',
                "redis.call('SET',KEYS[1],ARGV[1]); return redis.call('GET',KEYS[1])",
                1, 'script-key', value) == value
        for i, client in enumerate(clients):
            assert client.execute('GET', 'script-key') == f'script-{i}'.encode()
        # Reauthentication replaces both namespace and privileges on one session.
        with authenticated_client(server, PASSWORD) as changing:
            for token, expected in [('credential-a', b'value-1'),
                                    ('credential-b', b'value-2'), (PASSWORD, b'value-0')]:
                assert changing.execute('AUTH', token) == b'OK'
                assert changing.execute('GET', 'same-key') == expected
                if token != PASSWORD:
                    error_code(changing.execute('CONFIG', 'GET', 'maxclients'))
                else:
                    assert config_value(changing, 'maxclients') == config_value(admin, 'maxclients')
        assert clients[1].execute("DEL", "same-key") == 1
        assert clients[2].execute("GET", "same-key") == b"value-2"
        assert admin.execute("GET", "same-key") == b"value-0"
        assert admin.execute("NAMESPACE", "SET", "tenant-b", "replacement-b") == b"OK"
        with authenticated_client(server, "replacement-b") as fresh:
            assert fresh.execute("GET", "same-key") == b"value-2"
        assert admin.execute("NAMESPACE", "DEL", "tenant-a") == b"OK"
        assert admin.execute("NAMESPACE", "GET", "tenant-a") is None
        assert b"tenant-a" not in namespace_records(admin)
        rejected_auth(server, "credential-a")


def test_f02_t03():
    with Server({"requirepass": PASSWORD}) as server, Server() as recovered:
        with authenticated_client(server, PASSWORD) as admin:
            # Establish a real saved state, then distinguish it from live data.
            assert admin.execute("SET", "backup-guard", "saved") == b"OK"
            assert admin.execute("BGSAVE") == b"OK"
            wait_until(lambda remaining: parse_info(admin.execute(
                "INFO", "persistence", timeout=remaining))["bgsave_in_progress"] == "0",
                timeout=30, description="administrator backup completion")
            assert admin.execute("SET", "backup-guard", "live") == b"OK"
            add_namespace(admin, "limited", "limited-token")
            before = namespace_records(admin)
            limit = config_value(admin, "maxclients")
            with authenticated_client(server, "limited-token") as tenant:
                assert tenant.execute("SET", "allowed", "tenant-data") == b"OK"
                for command in (("CONFIG", "GET", "maxclients"),
                                ("CONFIG", "SET", "maxclients", 19), ("CONFIG", "REWRITE"),
                                ("NAMESPACE", "GET", "*"),
                                ("NAMESPACE", "ADD", "injected", "injected-token"),
                                ("NAMESPACE", "SET", "limited", "stolen-token"),
                                ("NAMESPACE", "DEL", "limited"),
                                ("BGSAVE",), ("SLAVEOF", "127.0.0.1", 1),
                                ("SLAVEOF", "NO", "ONE")):
                    error_code(tenant.execute(*command))
                    assert tenant.execute("GET", "allowed") == b"tenant-data"
                assert namespace_records(admin) == before
                assert config_value(admin, "maxclients") == limit
                assert config_value(admin, "slaveof") == b""
                assert admin.execute("SET", "still-primary", "writable") == b"OK"
                assert admin.execute("GET", "still-primary") == b"writable"

        # A refusal must not replace the backup. Reopen the opaque saved data
        # in another instance rather than trusting the refusal or backup status.
        assert server.process.stop(timeout=30).returncode == 0
        assert recovered.process.stop(timeout=30).returncode == 0
        if (recovered.root / "db").exists():
            shutil.rmtree(recovered.root / "db")
        shutil.copytree(server.root / "backup", recovered.root / "db")
        recovered.process.start()
        recovered.ready()
        with recovered.client() as restored:
            assert restored.execute("GET", "backup-guard") == b"saved"


def test_f02_t04():
    with Server({"requirepass": PASSWORD}) as server:
        with authenticated_client(server, PASSWORD) as admin:
            add_namespace(admin, "one", "one-token")
            add_namespace(admin, "two", "two-token")
            before = namespace_records(admin)
            assert admin.execute("NAMESPACE", "ADD", "one", "one-token") == b"OK"
            for operation, name, token in (("ADD", "one", "different-token"),
                                           ("ADD", "three", "two-token"),
                                           ("SET", "one", "two-token")):
                error_code(admin.execute("NAMESPACE", operation, name, token))
                assert namespace_records(admin) == before
            for token in ("one-token", "two-token"):
                with authenticated_client(server, token) as client:
                    assert client.execute("SET", "identity", token) == b"OK"
            assert admin.execute("NAMESPACE", "SET", "one", "one-token") == b"OK"
            assert admin.execute("NAMESPACE", "SET", "one", "rotated-token") == b"OK"
            assert admin.execute("NAMESPACE", "GET", "one") == b"rotated-token"
            rejected_auth(server, "one-token")
            with authenticated_client(server, "rotated-token") as fresh:
                assert fresh.execute("GET", "identity") == b"one-token"
            with authenticated_client(server, "two-token") as other:
                assert other.execute("GET", "identity") == b"two-token"


def test_f02_t05():
    for replication in ("no", "yes"):
        with Server({"requirepass": PASSWORD, "repl-namespace-enabled": replication}) as server:
            with authenticated_client(server, PASSWORD) as admin:
                add_namespace(admin, "survivor", "initial-token")
                add_namespace(admin, "removed", "removed-token")
                assert admin.execute("NAMESPACE", "SET", "survivor", "lasting-token") == b"OK"
                assert admin.execute("NAMESPACE", "DEL", "removed") == b"OK"
            with authenticated_client(server, "lasting-token") as client:
                assert client.execute("SET", "durable", "namespace-content") == b"OK"
            server.restart()
            with authenticated_client(server, PASSWORD) as admin:
                assert namespace_records(admin) == {b"__namespace": PASSWORD.encode(),
                                                    b"survivor": b"lasting-token"}
            rejected_auth(server, "initial-token")
            rejected_auth(server, "removed-token")
            with authenticated_client(server, "lasting-token") as client:
                assert client.execute("GET", "durable") == b"namespace-content"
    with Server({"requirepass": PASSWORD}, config=False) as server:
        with authenticated_client(server, PASSWORD) as admin:
            for command in (("ADD", "absent", "token"), ("SET", "absent", "token"),
                            ("DEL", "absent")):
                error_code(admin.execute("NAMESPACE", *command))
                assert namespace_records(admin) == {b"__namespace": PASSWORD.encode()}
            assert admin.execute("CONFIG", "SET", "repl-namespace-enabled", "yes") == b"OK"
            add_namespace(admin, "now-persistent", "db-token")
        with authenticated_client(server, "db-token") as tenant:
            assert tenant.execute("SET", "live", "yes") == b"OK"
            assert tenant.execute("GET", "live") == b"yes"


def test_f02_t06():
    with Server({"redis-databases": "4", "requirepass": PASSWORD}) as server:
        with authenticated_client(server, PASSWORD) as first, authenticated_client(server, PASSWORD) as second:
            for index in range(4):
                assert first.execute("SELECT", index) == b"OK"
                assert first.execute("GET", "db-key") is None
                assert first.execute("SET", "db-key", f"db-{index}") == b"OK"
            assert second.execute("GET", "db-key") == b"db-0"
            for index in range(4):
                assert first.execute("SELECT", index) == b"OK"
                assert first.execute("GET", "db-key") == f"db-{index}".encode()
                assert second.execute("GET", "db-key") == b"db-0"
            for invalid in ("not-an-index", -1, 4):
                error_code(first.execute("SELECT", invalid))
                assert first.execute("GET", "db-key") == b"db-3"
            for command in (("GET", "*"), ("ADD", "tenant", "token"),
                            ("SET", "tenant", "token"), ("DEL", "tenant")):
                error_code(first.execute("NAMESPACE", *command))
    for extra in ({"cluster-enabled": "yes"},
                  {"requirepass": PASSWORD, "namespace.tenant": "token"}):
        server = Server({"redis-databases": "4", **extra})
        try:
            result = run_command(server.argv, timeout=20)
            assert result.returncode == 1, result
            assert result.stderr, result
        finally:
            server.workspace.close()
    with Server({"requirepass": PASSWORD}) as server:
        with authenticated_client(server, PASSWORD) as admin:
            add_namespace(admin, "selected", "selection-token")
        with authenticated_client(server, "selection-token") as tenant:
            assert tenant.execute("SET", "stay", "selected-data") == b"OK"
            for index in (0, 12, -1, "not-an-index"):
                assert tenant.execute("SELECT", index) == b"OK"
                assert tenant.execute("GET", "stay") == b"selected-data"
        with authenticated_client(server, PASSWORD) as admin:
            assert admin.execute("GET", "stay") is None


def test_f02_t07():
    with Server({"requirepass": PASSWORD, "masterauth": "upstream-secret"}) as server:
        with authenticated_client(server, PASSWORD) as admin:
            names = ["ordinary", "".join(chr(n) for n in range(32, 127)), "n" * 255]
            for i, name in enumerate(names):
                add_namespace(admin, name, f"admitted-{i}")
                with authenticated_client(server, f"admitted-{i}") as tenant:
                    assert tenant.execute("SET", "admission", str(i)) == b"OK"
                    assert tenant.execute("GET", "admission") == str(i).encode()
            before = namespace_records(admin)
            for operation in ("ADD", "SET"):
                for name, token in (("n" * 256, "too-long"), ("__namespace", "reserved"),
                                    ("admin-collision", PASSWORD),
                                    ("upstream-collision", "upstream-secret")):
                    error_code(admin.execute("NAMESPACE", operation, name, token))
                    assert namespace_records(admin) == before
            assert admin.execute("NAMESPACE", "SET", "created-by-set", "set-token") == b"OK"
            with authenticated_client(server, "set-token") as tenant:
                assert tenant.execute("SET", "created", "usable") == b"OK"
                assert tenant.execute("GET", "created") == b"usable"
            error_code(admin.execute("NAMESPACE", "DEL", "never-created"))
            assert admin.execute("NAMESPACE", "GET", "never-created") is None
        # Reload persisted definitions before exercising the password invariant.
        server.restart()
        with authenticated_client(server, PASSWORD) as admin:
            error_code(admin.execute("CONFIG", "SET", "requirepass", ""))
            assert config_value(admin, "requirepass") == PASSWORD.encode()
        with authenticated_client(server, PASSWORD) as admin:
            assert admin.execute("PING") == b"PONG"
        with authenticated_client(server, "set-token") as tenant:
            assert tenant.execute("GET", "created") == b"usable"
    for settings in ({}, {"requirepass": PASSWORD, "cluster-enabled": "yes"}):
        with Server(settings) as server:
            with ExitStack() as stack:
                admin = stack.enter_context(authenticated_client(server, PASSWORD)
                                            if settings else server.client())
                for operation in ("ADD", "SET"):
                    error_code(admin.execute("NAMESPACE", operation, "forbidden", "token"))
                assert admin.execute("NAMESPACE", "GET", "forbidden") is None
                assert config_value(admin, "requirepass") == (PASSWORD.encode() if settings else b"")
