# feature: F00
"""Compile and run public Go API probes with the offline acceptance toolchain."""

import os

from _helpers import PROBE_TIMEOUT_SECONDS, run_command, completed_go_program, assert_probe_completed


POINT_PROBE_PREAMBLE = r'''package main
import (
    "bytes"
    "errors"
    "fmt"
    "io"
    "os"
    p "github.com/velmora/velmora"
)
var _ = errors.Is
var _ io.Closer
func must(err error) { if err != nil { panic(err) } }
func require(condition bool, message string) {
    if !condition { panic(message) }
}
func expectValue(db *p.DB, key, expected string) {
    value, closer, err := db.Get([]byte(key))
    must(err)
    equal := bytes.Equal(value, []byte(expected))
    actual := append([]byte(nil), value...)
    must(closer.Close())
    require(equal, fmt.Sprintf("key %q: got %q, expected %q", key, actual, expected))
}
func expectMissing(db *p.DB, key string) {
    _, closer, err := db.Get([]byte(key))
    if closer != nil { must(closer.Close()) }
    require(err == p.ErrNotFound, fmt.Sprintf("key %q: expected not-found, got %v", key, err))
}
func openPointDB(path string, options *p.Options) *p.DB {
    db, err := p.Open(path, options)
    must(err)
    return db
}
'''


def run_point_probe(tmp_path, body, *, imports=()):
    """Run assertions against public entries; preserve compiler/product errors."""
    source = tmp_path / "point_probe.go"
    preamble = POINT_PROBE_PREAMBLE.replace("import (", "import (" + "".join('\n "' + name + '"' for name in imports), 1)
    program, token = completed_go_program(preamble + body)
    source.write_text(program, encoding="utf-8")
    env = os.environ.copy()
    env.update(
        GOTOOLCHAIN="local", GOMODCACHE="/opt/go-mod",
        GOPROXY="file:///opt/go-mod/cache/download", GOSUMDB="off",
    )
    result = run_command(
        ["go", "run", str(source), str(tmp_path / "db")], timeout=PROBE_TIMEOUT_SECONDS, env=env,
    )
    assert_probe_completed(result, token)
