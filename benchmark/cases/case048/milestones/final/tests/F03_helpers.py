# feature: F03
import os

from _helpers import PROBE_TIMEOUT_SECONDS, run_command, completed_go_program, assert_probe_completed
from F00_point_helpers import POINT_PROBE_PREAMBLE


def run_iteration_probe(tmp_path, body):
    imports = 'import ("context"; "github.com/velmora/velmora/sstable"; "github.com/velmora/velmora/objstorage/objstorageprovider"; "github.com/velmora/velmora/vfs")\ntype syncBeforeCloseFile struct { vfs.File }\nfunc (f syncBeforeCloseFile) Close() error { return errors.Join(f.File.Sync(), f.File.Close()) }\n'
    source = tmp_path / "iteration_probe.go"
    program, token = completed_go_program(POINT_PROBE_PREAMBLE.replace('var _ = errors.Is', imports + 'var _ = errors.Is') + body)
    source.write_text(program, encoding="utf-8")
    env = os.environ.copy()
    env.update(GOTOOLCHAIN="local", GOMODCACHE="/opt/go-mod", GOPROXY="file:///opt/go-mod/cache/download", GOSUMDB="off")
    result = run_command(["go", "run", str(source), str(tmp_path / "db")], timeout=PROBE_TIMEOUT_SECONDS, env=env)
    assert_probe_completed(result, token)
