# feature: F01
from F00_probes import write_rust_probe, run_probe, JAVASCRIPT_ASSERTIONS
"""Public JavaScript and Rust probes for structured documents."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_javascript, run_native


def check_javascript(body):
    result = run_javascript(["node"], '''
import * as A from './javascript/dist/mjs/entrypoints/fullfat_node.js';
''' + JAVASCRIPT_ASSERTIONS + '''
function assertNumeric(actual, expected) {
  if (typeof expected === 'bigint') {
    assert.ok(typeof actual === 'bigint' ||
      (typeof actual === 'number' && Number.isInteger(actual)));
    assert.equal(BigInt(actual), expected);
  } else if (typeof actual === 'bigint' && Number.isInteger(expected)) {
    assert.equal(actual, BigInt(expected));
  } else {
    assert.deepEqual(actual, expected);
  }
}
''' + body)
    assert result.returncode == 0, result.text("stderr")


@lru_cache(maxsize=1)
def _native_probe():
    # Build artifacts are infrastructure, not an observable product layout.
    dependencies = Path.cwd() / "rust/target/debug/deps"
    libraries = list(dependencies.glob("libquorvella-*.rlib"))
    assert len(libraries) == 1, f"Expected one built quorvella library: {libraries}"
    directory = Path(tempfile.mkdtemp(prefix="F01-native-"))
    source = directory / "probe.rs"
    write_rust_probe(source, NATIVE_SOURCE)
    executable = directory / "probe"
    result = run_native(["rustc", "--edition=2021", str(source), "--extern",
                         f"quorvella={libraries[0]}", "-L", f"dependency={dependencies}",
                         "-o", str(executable)], timeout=120)
    assert result.returncode == 0, result.text("stderr")
    return executable


def check_native(scenario):
    result = run_probe([str(_native_probe()), scenario])
    assert result.returncode == 0, result.text("stderr")


NATIVE_SOURCE = r'''
use quorvella::{AutoCommit, ReadDoc, ObjType, ScalarValue as S, Value, Prop, ROOT};
use quorvella::transaction::Transactable;
use std::ops::Bound::{Included as I, Excluded as E, Unbounded as U};
fn main() {
    match std::env::args().nth(1).unwrap().as_str() {
        "collections" => collections(), "scalars" => scalars(),
        "enumeration" => enumeration(), "ranges" => ranges(), _ => panic!("unknown scenario")
    }
}
fn collections() {
    let mut d = AutoCommit::new();
    assert_eq!(d.object_type(ROOT).unwrap(), ObjType::Map);
    assert_eq!(d.length(ROOT), 0);
    let map = d.put_object(ROOT, "map", ObjType::Map).unwrap();
    // The supported native collections are maps, lists and editable text.
    for obj in [&map] {
        d.put(obj, "answer", 31_i64).unwrap();
        let list = d.put_object(obj, "rows", ObjType::List).unwrap();
        d.insert(&list, 0, true).unwrap();
        let text = d.insert_object(&list, 1, ObjType::Text).unwrap();
        d.splice_text(&text, 0, 0, "nested text").unwrap();
        assert_eq!(d.get(obj, "answer").unwrap().unwrap().0.to_i64(), Some(31));
        assert_eq!(d.get(&list, 0).unwrap().unwrap().0.to_bool(), Some(true));
        assert_eq!(d.get(&list, 1).unwrap().unwrap().1, text);
        assert_eq!(d.text(&text).unwrap(), "nested text");
        d.put(obj, "answer", 42_i64).unwrap();
        assert_eq!(d.get(obj, "answer").unwrap().unwrap().0.to_i64(), Some(42));
        d.delete(obj, "answer").unwrap();
        assert!(d.get(obj, "answer").unwrap().is_none());
        assert_eq!(d.length(obj), 1);
        assert_eq!(d.keys(obj).collect::<Vec<_>>(), vec!["rows"]);
    }
}
fn scalars() {
    let mut d = AutoCommit::new();
    let cases = vec![
        ("null", S::Null), ("true", S::Boolean(true)), ("false", S::Boolean(false)),
        ("string", S::Str("opaque text".into())), ("bytes", S::Bytes(vec![0, 255, 17])),
        ("signed", S::Int(i64::MIN)), ("signed_max", S::Int(i64::MAX)),
        ("unsigned", S::Uint(u64::MAX)), ("zero_uint", S::Uint(0)),
        ("float", S::F64(-13.625)), ("counter", S::Counter(19_i64.into())),
        ("timestamp", S::Timestamp(-1234567890123))
    ];
    let list = d.put_object(ROOT, "list", ObjType::List).unwrap();
    for (i, (key, scalar)) in cases.iter().enumerate() {
        d.put(ROOT, *key, scalar.clone()).unwrap();
        d.insert(&list, i, scalar.clone()).unwrap();
    }
    for (i, (key, scalar)) in cases.iter().enumerate() {
        assert_eq!(d.get(ROOT, *key).unwrap().unwrap().0.to_scalar(), Some(scalar));
        assert_eq!(d.get(&list, i).unwrap().unwrap().0.to_scalar(), Some(scalar));
    }
    assert!(d.get(ROOT, "absent").unwrap().is_none());
    assert!(d.get(&list, cases.len()).unwrap().is_none());
}
fn enumeration() {
    let mut d = AutoCommit::new();
    let list = d.put_object(ROOT, "items", ObjType::List).unwrap();
    d.insert(&list, 0, 70_i64).unwrap();
    let child = d.insert_object(&list, 1, ObjType::Map).unwrap();
    let other = d.put_object(ROOT, "other", ObjType::Map).unwrap();
    d.put(&child, "leaf", 8_i64).unwrap();
    d.put(&other, "leaf", 9_i64).unwrap();
    d.insert(&list, 2, 10_i64).unwrap();
    assert_ne!(list, child); assert_ne!(child, other); assert_ne!(list, other);
    assert_ne!(child, ROOT);
    assert_eq!(d.get(&list, 1).unwrap().unwrap().1, child);
    let mut keys = d.keys(ROOT).collect::<Vec<_>>(); keys.sort();
    assert_eq!(keys, vec!["items", "other"]);
    assert_eq!(d.length(ROOT), 2); assert_eq!(d.length(&list), 3);
    assert_eq!(d.length(&child), 1);
    let entries = d.map_range(&child, ..).collect::<Vec<_>>();
    assert_eq!(entries.len(), 1); assert_eq!(entries[0].key, "leaf");
    assert_eq!(Value::from(entries[0].value.clone()).to_i64(), Some(8));
    let values = d.values(&list).collect::<Vec<_>>();
    assert_eq!(values.len(), 3);
    assert_eq!(values[0].0.to_i64(), Some(70));
    assert_eq!(values[1].0.to_objtype(), Some(ObjType::Map));
    assert_eq!(values[1].1, child);
    assert_eq!(values[2].0.to_i64(), Some(10));
    assert_eq!(d.parents(&child).unwrap().path(), vec![(ROOT, Prop::Map("items".into())), (list, Prop::Seq(1))]);
    assert_eq!(d.parents(&other).unwrap().path(), vec![(ROOT, Prop::Map("other".into()))]);
    assert!(d.parents(ROOT).unwrap().path().is_empty());
}
fn ranges() {
    let mut d = AutoCommit::new();
    // The supplementary character sorts after the BMP key by code point.
    let keys = ["a", "aa", "b", "é", "\u{e000}", "\u{10000}"];
    let map = d.put_object(ROOT, "map", ObjType::Map).unwrap();
    for (i,k) in keys.iter().enumerate().rev() { d.put(&map, *k, (i as i64)*11).unwrap(); }
    let bounds = vec![(U,U,0,6), (I("aa".to_string()),I("é".to_string()),1,4),
        (E("aa".to_string()),E("é".to_string()),2,3),
        (U,E("b".to_string()),0,2), (E("é".to_string()),U,4,6),
        (I("b".to_string()),I("b".to_string()),2,3),
        (I("b".to_string()),E("b".to_string()),2,2)];
    for (lo,hi,start,end) in bounds {
        let rows = d.map_range(&map,(lo,hi)).map(|r| (r.key.to_string(), Value::from(r.value).to_i64().unwrap())).collect::<Vec<_>>();
        let expected = (start..end).map(|i| (keys[i].to_string(),(i as i64)*11)).collect::<Vec<_>>();
        assert_eq!(rows, expected);
    }
    let list = d.put_object(ROOT, "list", ObjType::List).unwrap();
    for (i,v) in [91_i64,23,47,62,18].iter().enumerate() { d.insert(&list,i,*v).unwrap(); }
    d.delete(&list,0).unwrap();
    let current = [23_i64,47,62,18];
    // Supported list lower endpoints are inclusive or unbounded.
    for (lo,hi,start,end) in [(U,U,0,4),(I(1),I(2),1,3),(I(2),E(3),2,3),(U,E(2),0,2),(I(3),U,3,4),(I(2),E(2),2,2)] {
        let rows = d.list_range(&list,(lo,hi)).map(|r| (r.index,Value::from(r.value).to_i64().unwrap())).collect::<Vec<_>>();
        assert_eq!(rows,(start..end).map(|i| (i,current[i])).collect::<Vec<_>>());
    }
}
'''
