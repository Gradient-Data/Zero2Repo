# feature: F05
"""Public batch observations reusing the earlier preamble and process helper."""

import os

from _helpers import PROBE_TIMEOUT_SECONDS, run_command, completed_go_program, assert_probe_completed
from F00_point_helpers import POINT_PROBE_PREAMBLE


BATCH_OBSERVATIONS = r'''
var _ = context.Background
type batchReader interface { Get([]byte) ([]byte, io.Closer, error) }
func batchValue(reader batchReader, key, expected string) {
    value, closer, err := reader.Get([]byte(key)); must(err)
    actual := string(value); must(closer.Close())
    require(actual == expected, fmt.Sprintf("key %q: got %q, expected %q", key, actual, expected))
}
func batchMissing(reader batchReader, key string) {
    _, closer, err := reader.Get([]byte(key))
    if closer != nil { must(closer.Close()) }
    require(errors.Is(err, p.ErrNotFound), fmt.Sprintf("key %q: expected not-found, got %v", key, err))
}
func batchPoints(it *p.Iterator, maxPoints int) map[string]string {
    points := map[string]string{}
    steps:=0
    for ok := it.First(); ok; ok = it.Next() {
        steps++; require(steps<=maxPoints,"point iteration returned more positions than the input permits")
        point, hasRange := it.HasPointAndRange(); require(point && !hasRange,"points-only selection")
        if point { _,dup:=points[string(it.Key())]; require(!dup,"duplicate point"); points[string(it.Key())] = string(it.Value()) }
    }
    must(it.Error()); return points
}
func batchExpectPoints(it *p.Iterator, expected map[string]string) {
    got := batchPoints(it, len(expected))
    require(reflect.DeepEqual(got,expected), fmt.Sprintf("points: got %v, expected %v", got, expected))
}
func batchRange(it *p.Iterator, target string) map[string]string {
    got:=map[string]string{}
    if it.SeekGE([]byte(target)) {
        require(string(it.Key())>=target,"range seek moved backwards")
        _,hasRange:=it.HasPointAndRange()
        if hasRange {
          a,z:=it.RangeBounds(); require(string(a)<=string(it.Key()) && string(it.Key())<string(z),"noncovering range bounds")
          if string(it.Key())==target { for _,kv:=range it.RangeKeys() { _,dup:=got[string(kv.Suffix)];require(!dup,"duplicate suffix");got[string(kv.Suffix)]=string(kv.Value) };require(len(got)>0,"empty visible mapping")
          } else { require(string(a)>target,"seek skipped range coverage") }
        }
    }; must(it.Error());return got
}
func batchExpectRange(it *p.Iterator, target string, expected map[string]string) {
    got:=batchRange(it,target)
    require(reflect.DeepEqual(got,expected),fmt.Sprintf("range at %q: got %v, expected %v",target,got,expected))
}
type batchState struct { points map[string]string; ranges map[string]map[string]string }
func batchWholeState(it *p.Iterator, maxPoints int) batchState {
    points := batchPoints(it, maxPoints)
    it.SetOptions(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges})
    ranges := map[string]map[string]string{}
    for _, target := range []string{"ra", "rb", "rc", "rd", "re", "rf"} { ranges[target]=batchRange(it,target) }
    return batchState{points,ranges}
}
'''


def run_batch_probe(tmp_path, body):
    source = tmp_path / "batch_probe.go"
    preamble = POINT_PROBE_PREAMBLE.replace('"bytes"', '"bytes"; "context"; "reflect"')
    program, token = completed_go_program(preamble + BATCH_OBSERVATIONS + body)
    source.write_text(program, encoding="utf-8")
    env = os.environ.copy()
    env.update(GOTOOLCHAIN="local", GOMODCACHE="/opt/go-mod",
               GOPROXY="file:///opt/go-mod/cache/download", GOSUMDB="off")
    result = run_command(["go", "run", str(source), str(tmp_path / "db")],
                         timeout=PROBE_TIMEOUT_SECONDS, env=env)
    assert_probe_completed(result, token)
