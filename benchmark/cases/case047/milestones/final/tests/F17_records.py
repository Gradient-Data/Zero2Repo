# feature: F17
"""Acceptance tests for derived application record support."""

from contextlib import ExitStack
import json

from F02_helpers import f02_build, f02_project
from _helpers import product_directory, run_command


def _derive_dependency(project):
    manifest = project / "Cargo.toml"
    text = manifest.read_text()
    path = json.dumps(str(product_directory() / "crates/velnora-derive"))
    manifest.write_text(text.replace('[profile.dev]', f'velnora-derive = {{ path = {path} }}\n[profile.dev]'))


def _run(source):
    source = source.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F17 caller completed"); }\n'
    with f02_project({"src/main.rs": source}) as (project, cargo):
        _derive_dependency(project)
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, [m.get("message", {}).get("rendered") for m in build.messages if m["reason"] == "compiler-message"]
        result = run_command([build.executable("f02_storage_caller")])
        assert result.returncode == 0, result
        assert b"F17 caller completed" in result.stdout.splitlines(), result


def test_derived_values_preserve_fields():
    _run(r'''
use velnora::{Database, ReadableDatabase, ReadableTable, TableDefinition};
use velnora::backends::InMemoryBackend;
use velnora_derive::Value;
#[derive(Value, Debug, PartialEq)] struct Named { n: i32, text: String, flag: bool }
#[derive(Value, Debug, PartialEq)] struct Pair(u64, String);
#[derive(Value, Debug, PartialEq)] struct Empty;
#[derive(Value, Debug, PartialEq)] struct Borrowed<'a> { text: &'a str, bytes: &'a [u8] }
#[derive(Value, Debug, PartialEq)] struct Outer<'a> { inner: Borrowed<'a>, pair: Pair, number: i16 }
macro_rules! check { ($db:expr, $ty:ty, $value:expr, $name:expr) => {{
    let value = $value;
    let def: TableDefinition<u64, $ty> = TableDefinition::new($name);
    let tx = $db.begin_write().unwrap();
    { let mut t = tx.open_table(def).unwrap(); t.insert(7, value).unwrap(); }
    tx.commit().unwrap();
    let tx = $db.begin_read().unwrap(); let t = tx.open_table(def).unwrap();
    assert_eq!(t.get(7).unwrap().unwrap().value(), $value);
}} }
fn main() {
    let db = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
    check!(db, Named, Named { n: -41, text: "hello水".into(), flag: true }, "named");
    check!(db, Pair, Pair(982, "tuple".into()), "pair");
    check!(db, Empty, Empty, "empty");
    check!(db, Borrowed, Borrowed { text: "borrowed", bytes: &[0, 255, 3] }, "borrowed");
    check!(db, Outer, Outer { inner: Borrowed { text: "nested", bytes: &[7, 0] }, pair: Pair(91, "inner".into()), number: -17 }, "outer");
}
''')


def test_derived_keys_follow_caller_order():
    _run(r'''
use velnora::{Database, ReadableDatabase, ReadableTable, TableDefinition};
use velnora::backends::InMemoryBackend;
use velnora_derive::{Key, Value};
use std::cmp::Ordering;
#[derive(Value, Key, Debug, PartialEq, Eq)] struct K { number: u32 }
impl Ord for K { fn cmp(&self, other: &Self) -> Ordering { other.number.cmp(&self.number) } }
impl PartialOrd for K { fn partial_cmp(&self, other: &Self) -> Option<Ordering> { Some(self.cmp(other)) } }
fn main() {
    let db = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
    let def: TableDefinition<K, u32> = TableDefinition::new("keys");
    let tx = db.begin_write().unwrap();
    { let mut t = tx.open_table(def).unwrap();
      for n in [1, 256, 4] { t.insert(K { number: n }, n + 10).unwrap(); }
      assert_eq!(t.insert(K { number: 256 }, 99).unwrap().unwrap().value(), 266);
    }
    tx.commit().unwrap();
    let tx = db.begin_read().unwrap(); let t = tx.open_table(def).unwrap();
    assert_eq!(t.get(K { number: 256 }).unwrap().unwrap().value(), 99);
    let rows: Vec<_> = t.iter().unwrap().map(|r| { let (k,v) = r.unwrap(); (k.value().number,v.value()) }).collect();
    assert_eq!(rows, vec![(256,99), (4,14), (1,11)]);
}
''')


def test_unsupported_definitions_are_rejected():
    good = 'use velnora_derive::{Value, Key};\n#[derive(Value, Key, Debug, PartialEq, Eq, PartialOrd, Ord)] struct Good(u32);\nfn main() {}\n'
    cases = [
        '#[derive(Value, Debug)] enum Bad { A }',
        '#[derive(Value)] union Bad { a: u32 }',
        "#[derive(Value, Debug)] struct Bad<T>(T) where T: velnora::Value + std::fmt::Debug + 'static, for<'a> T: velnora::Value<SelfType<'a> = T>;",
        '#[derive(Value, Debug)] struct Bad<const N: usize>([u8; N]);',
        '#[derive(Value, Debug)] struct Bad(UnsupportedField);',
        '#[derive(Key, Debug)] enum Bad { A }',
        '#[derive(Key)] union Bad { a: u32 }',
    ]
    value_impl = '''
impl velnora::Value for Bad {
    type SelfType<'a> = u32; type AsBytes<'a> = [u8; 4];
    fn fixed_width() -> Option<usize> { Some(4) }
    fn from_bytes<'a>(b: &'a [u8]) -> u32 where Self: 'a { u32::from_le_bytes(b.try_into().unwrap()) }
    fn as_bytes<'a, 'b: 'a>(v: &'a u32) -> [u8; 4] where Self: 'b { v.to_le_bytes() }
    fn type_name() -> velnora::TypeName { velnora::TypeName::new("Bad") }
}
'''
    with f02_project({"src/main.rs": good}) as (project, cargo):
        _derive_dependency(project)
        entry = project / "src/main.rs"
        baseline = f02_build(project, cargo)
        assert baseline.process.returncode == 0, [m.get("message", {}).get("rendered") for m in baseline.messages if m["reason"] == "compiler-message"]
        for declaration in cases:
            is_key = '#[derive(Key' in declaration
            plain = declaration.replace('#[derive(Value)] ', '').replace('#[derive(Value, Debug)] ', '#[derive(Debug)] ').replace('#[derive(Key)] ', '').replace('#[derive(Key, Debug)] ', '#[derive(Debug)] ')
            support = ('impl std::fmt::Debug for Bad { fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { f.write_str("Bad") } }\n' if 'union' in declaration else '') + (value_impl if is_key else '') + ('#[derive(Debug)] struct UnsupportedField;\n' if 'UnsupportedField' in declaration else '')
            entry.write_text(good + plain + '\n' + support)
            control = f02_build(project, cargo)
            assert control.process.returncode == 0, (declaration, control.process)
            entry.write_text(good + declaration + '\n' + support)
            result = f02_build(project, cargo)
            assert result.process.returncode != 0, (declaration, result.process)
            errors = [m["message"] for m in result.messages if m["reason"] == "compiler-message" and m["message"]["level"] == "error"]
            assert errors and any(any(s["is_primary"] and s["file_name"].endswith("src/main.rs") for s in e["spans"]) for e in errors), (declaration, errors)
        entry.write_text(good)
        restored = f02_build(project, cargo)
        assert restored.process.returncode == 0, restored.process


def test_distinct_field_identities_cannot_reopen_each_others_tables(tmp_path):
    # FP-17.04: vary only the field's persisted identity, not the outer
    # Rust path, field spelling, fixed width, or application value bytes.
    source = r'''
use velnora::{Database, ReadableDatabase, ReadableTable, TableDefinition, TableError};
mod custom {
    #[derive(Debug)] pub struct Text(pub std::string::String);
    impl From<&str> for Text { fn from(s: &str) -> Self { Self(s.to_owned()) } }
    impl AsRef<str> for Text { fn as_ref(&self) -> &str { &self.0 } }
    impl velnora::Value for Text {
        type SelfType<'a> = Text; type AsBytes<'a> = &'a [u8];
        fn fixed_width() -> Option<usize> { None }
        fn from_bytes<'a>(b: &'a [u8]) -> Text where Self: 'a {
            Text(std::str::from_utf8(b).unwrap().to_owned())
        }
        fn as_bytes<'a, 'b: 'a>(v: &'a Text) -> &'a [u8] where Self: 'b { v.0.as_bytes() }
        fn type_name() -> velnora::TypeName { velnora::TypeName::new("String") }
    }
}
type Field = FIELD_TYPE;
mod schema {
    #[derive(Debug, velnora_derive::Value)]
    pub struct Record { pub field: super::Field }
}
const T: TableDefinition<u32, schema::Record> = TableDefinition::new("record");
const TEXT: &str = "persisted field 水 with variable width";
fn main() {
    let a: Vec<_> = std::env::args().collect();
    match a[1].as_str() {
        "create" => {
            let db = Database::create(&a[2]).unwrap();
            let tx = db.begin_write().unwrap();
            { tx.open_table(T).unwrap().insert(7, schema::Record { field: Field::from(TEXT) }).unwrap(); }
            tx.commit().unwrap();
        },
        "read" => {
            let db = Database::open(&a[2]).unwrap();
            let tx = db.begin_read().unwrap(); let t = tx.open_table(T).unwrap();
            let record = t.get(7).unwrap().unwrap().value();
            let text: &str = record.field.as_ref(); assert_eq!(text, TEXT);
        },
        "reject" => {
            let db = Database::open(&a[2]).unwrap(); let tx = db.begin_read().unwrap();
            assert!(matches!(tx.open_table(T), Err(TableError::TableTypeMismatch { .. })));
        },
        _ => panic!("unknown operation"),
    }
    println!("F17 caller completed");
}
'''
    with ExitStack() as stack:
        callers = []
        for field in ("String", "custom::Text"):
            project, cargo = stack.enter_context(f02_project({"src/main.rs": source.replace("FIELD_TYPE", field)}))
            _derive_dependency(project)
            build = f02_build(project, cargo)
            assert build.process.returncode == 0, [m.get("message", {}).get("rendered") for m in build.messages if m["reason"] == "compiler-message"]
            callers.append(build.executable("f02_storage_caller"))
        paths = [tmp_path / "builtin.velnora", tmp_path / "user.velnora"]
        for caller, path in zip(callers, paths):
            for operation in ("create", "read"):
                result = run_command([caller, operation, path])
                assert result.returncode == 0, result
                assert b"F17 caller completed" in result.stdout.splitlines(), result
        for caller, path in zip(callers, reversed(paths)):
            result = run_command([caller, "reject", path])
            assert result.returncode == 0, result
            assert b"F17 caller completed" in result.stdout.splitlines(), result
