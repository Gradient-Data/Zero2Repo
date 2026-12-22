# feature: F18
"""Acceptance checks for persisted type compatibility."""

import tempfile
import shutil
from contextlib import ExitStack
from pathlib import Path

from F02_helpers import f02_build, f02_project
from _helpers import run_command


def _completed(source):
    return source.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F18 caller completed"); }\n'


def _run(source):
    with f02_project({"src/main.rs": _completed(source)}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, [m.get("message", {}).get("rendered") for m in build.messages if m["reason"] == "compiler-message"]
        with tempfile.TemporaryDirectory() as directory:
            result = run_command([build.executable("f02_storage_caller"), str(Path(directory) / "data.velnora")])
            assert result.returncode == 0, result
            assert b"F18 caller completed" in result.stdout.splitlines(), result


def test_equivalent_declarations_reopen_in_both_directions():
    _run(r'''
use velnora::{Database, ReadableDatabase, ReadableTable, TableDefinition};
fn main() {
    let path = std::env::args().nth(1).unwrap();
    let db = Database::create(&path).unwrap();
    let tx = db.begin_write().unwrap();
    { let mut t = tx.open_table(TableDefinition::<u64, &[u8; 3]>::new("borrowed")).unwrap();
      t.insert(1, b"one").unwrap(); }
    { let mut t = tx.open_table(TableDefinition::<u64, [u8; 3]>::new("owned")).unwrap();
      t.insert(2, [2, 3, 4]).unwrap(); }
    tx.commit().unwrap(); drop(db);
    let db = Database::open(&path).unwrap();
    let tx = db.begin_read().unwrap();
    let t = tx.open_table(TableDefinition::<u64, [u8; 3]>::new("borrowed")).unwrap();
    assert_eq!(t.get(1).unwrap().unwrap().value(), *b"one");
    let t = tx.open_table(TableDefinition::<u64, &[u8; 3]>::new("owned")).unwrap();
    assert_eq!(t.get(2).unwrap().unwrap().value().as_slice(), &[2, 3, 4]);
}
''')


def test_new_composites_distinguish_user_and_builtin_types():
    _run(r'''
use velnora::{Database, ReadableDatabase, TableDefinition, TableError};
#[derive(Debug)] struct User;
impl velnora::Value for User {
    type SelfType<'a> = u32; type AsBytes<'a> = [u8; 4];
    fn fixed_width() -> Option<usize> { Some(4) }
    fn from_bytes<'a>(b: &'a [u8]) -> u32 where Self: 'a { u32::from_le_bytes(b.try_into().unwrap()) }
    fn as_bytes<'a, 'b: 'a>(v: &'a u32) -> [u8; 4] where Self: 'b { v.to_le_bytes() }
    fn type_name() -> velnora::TypeName { velnora::TypeName::new("u32") }
}
macro_rules! check {
    ($path:expr, $a:ty, $b:ty, $name_a:expr, $name_b:expr) => {{
        let a = TableDefinition::<u64, $a>::new($name_a);
        let b = TableDefinition::<u64, $b>::new($name_b);
        let db = Database::create(&$path).unwrap();
        let tx = db.begin_write().unwrap();
        { tx.open_table(a).unwrap(); tx.open_table(b).unwrap(); }
        tx.commit().unwrap(); drop(db);
        let db = Database::open(&$path).unwrap();
        let tx = db.begin_read().unwrap();
        assert!(tx.open_table(a).is_ok()); assert!(tx.open_table(b).is_ok());
        assert!(matches!(tx.open_table(TableDefinition::<u64, $b>::new($name_a)), Err(TableError::TableTypeMismatch { .. })));
        assert!(matches!(tx.open_table(TableDefinition::<u64, $a>::new($name_b)), Err(TableError::TableTypeMismatch { .. })));
    }};
}
fn main() {
    let path = std::env::args().nth(1).unwrap();
    check!(path, Option<User>, Option<u32>, "option_user", "option_builtin");
    check!(path, Vec<User>, Vec<u32>, "vec_user", "vec_builtin");
    check!(path, [User; 2], [u32; 2], "array_user", "array_builtin");
    check!(path, (User, bool), (u32, bool), "tuple_user", "tuple_builtin");
}
''')


def test_optional_legacy_declarations_support_copying():
    writer = r'''
use velnora::{Database, TableDefinition};
fn main() {
    let db = Database::create(std::env::args().nth(1).unwrap()).unwrap();
    let tx = db.begin_write().unwrap();
    macro_rules! put { ($ty:ty, $name:expr, $val:expr) => {{
        let mut t = tx.open_table(TableDefinition::<u64, Option<$ty>>::new($name)).unwrap();
        t.insert(0, None).unwrap(); t.insert(1, Some($val)).unwrap();
    }} }
    put!(&str, "borrowed", "hello"); put!(String, "owned", "world".to_string());
    put!(bool, "bool", false); put!(char, "char", 'x');
    { let mut t = tx.open_table(TableDefinition::<u64, Vec<Option<bool>>>::new("nested")).unwrap();
      t.insert(2, vec![None, Some(false), Some(true)]).unwrap(); }
    tx.commit().unwrap();
}
'''
    reader = r'''
use velnora::{Database, Legacy, ReadableDatabase, ReadableTable, TableDefinition, TableError};
fn main() {
    let db = Database::open(std::env::args().nth(1).unwrap()).unwrap();
    let tx = db.begin_write().unwrap();
    macro_rules! copy { ($ty:ty, $name:expr, $dest:expr, $val:expr) => {{
        let bad = TableDefinition::<u64, Option<$ty>>::new($name);
        assert!(matches!(tx.open_table(bad), Err(TableError::TableTypeMismatch { .. })));
        let old = TableDefinition::<u64, Option<Legacy<$ty>>>::new($name);
        let new = TableDefinition::<u64, Option<$ty>>::new($dest);
        let old = tx.open_table(old).unwrap(); let mut new = tx.open_table(new).unwrap();
        assert_eq!(old.get(0).unwrap().unwrap().value(), None);
        assert_eq!(old.get(1).unwrap().unwrap().value(), Some($val));
        for k in 0..2 { let value = old.get(k).unwrap().unwrap(); new.insert(k, value.value()).unwrap(); }
        assert_eq!(new.get(0).unwrap().unwrap().value(), None);
        assert_eq!(new.get(1).unwrap().unwrap().value(), Some($val));
    }} }
    copy!(&str, "borrowed", "new_borrowed", "hello");
    copy!(String, "owned", "new_owned", "world".to_string());
    copy!(bool, "bool", "new_bool", false); copy!(char, "char", "new_char", 'x');
    let old = tx.open_table(TableDefinition::<u64, Vec<Option<Legacy<bool>>>>::new("nested")).unwrap();
    assert_eq!(old.get(2).unwrap().unwrap().value(), vec![None, Some(false), Some(true)]);
    let mut new = tx.open_table(TableDefinition::<u64, Vec<Option<bool>>>::new("new_nested")).unwrap();
    new.insert(2, old.get(2).unwrap().unwrap().value()).unwrap();
    assert_eq!(new.get(2).unwrap().unwrap().value(), vec![None, Some(false), Some(true)]);
    drop(new); drop(old); tx.commit().unwrap();
}
'''
    with f02_project({"src/main.rs": _completed(writer)}) as (old_project, cargo):
        old_build = f02_build(old_project, cargo)
        assert old_build.process.returncode == 0, old_build.process
        # A legacy-compatible declaration may wrap the optional value or the value inside it.
        inner = reader.replace('Option<Legacy<$ty>>', 'Legacy<Option<$ty>>').replace(
            'Vec<Option<Legacy<bool>>>', 'Vec<Legacy<Option<bool>>>')
        assert inner.count('Legacy<Option<') == 2, inner
        with ExitStack() as stack:
            attempts = []
            for form in (reader, inner):
                new_project, cargo = stack.enter_context(f02_project({"src/main.rs": _completed(form)}, features=("experimental-niches",)))
                new_build = f02_build(new_project, cargo)
                attempts.append(new_build.process)
                if new_build.process.returncode == 0:
                    break
            assert new_build.process.returncode == 0, attempts
            with tempfile.TemporaryDirectory() as directory:
                path = str(Path(directory) / "data.velnora")
                for build in (old_build, new_build):
                    result = run_command([build.executable("f02_storage_caller"), path])
                    assert result.returncode == 0, result
                    assert b"F18 caller completed" in result.stdout.splitlines(), result


def test_historical_database_records():
    source = r'''
use velnora::{ReadableDatabase, ReadableTable};
fn main() {
    let path = std::env::args().nth(1).unwrap();
    let db = velnora::Database::open(&path).unwrap();
    let def = velnora::TableDefinition::<u64, &str>::new("records");
    macro_rules! read_old { ($ty:ty, $name:expr, $value:expr) => {{
        let tx = db.begin_read().unwrap();
        let t = tx.open_table(velnora::TableDefinition::<u64, $ty>::new($name)).unwrap();
        assert_eq!(t.get(1).unwrap().unwrap().value(), $value);
    }} }
    read_old!(i64, "integer", -37);
    read_old!(f64, "float", 2.5);
    read_old!(&[u8], "bytes", &[0u8, 7, 255][..]);
    read_old!((), "empty", ());
    read_old!(Option<u32>, "optional", Some(42));
    read_old!([u8; 3], "array", [3, 5, 7]);
    read_old!((u32, bool), "tuple", (19, true));
    read_old!(Vec<u32>, "sequence", vec![2, 4, 8]);
    { let tx = db.begin_read().unwrap(); let t = tx.open_table(def).unwrap();
      assert_eq!(t.get(1).unwrap().unwrap().value(), "after"); }
    // FP-18.01: independently release-written branch pages and historical
    // variable vector, option and array framing.
    {
        type Composite<'a> = Vec<Option<&'a str>>;
        let tx = db.begin_read().unwrap();
        let t = tx.open_table(velnora::TableDefinition::<u64, Composite>::new("composites")).unwrap();
        let actual: Vec<_> = t.iter().unwrap().map(|r| {
            let (k,v) = r.unwrap(); let v = v.value();
            (k.value(), v.into_iter().map(|v| v.map(str::to_owned)).collect::<Vec<_>>())
        }).collect();
        let expected: Vec<_> = (0..192u64).map(|k| (k,
            vec![None, Some(String::new()), Some(format!("row-{k}-{}", "x".repeat(250 + k as usize % 17)))])).collect();
        assert_eq!(actual, expected);
        let t = tx.open_table(velnora::TableDefinition::<u64,[&str;2]>::new("text arrays")).unwrap();
        let actual: Vec<_> = t.iter().unwrap().map(|r| { let (k,v)=r.unwrap(); (k.value(),v.value().map(str::to_owned)) }).collect();
        assert_eq!(actual,(0..192u64).map(|k|(k,[format!("left-{k}"),"y".repeat(k as usize % 11)])).collect::<Vec<_>>());
    }
    let mut tx = db.begin_write().unwrap();
    let ids: std::collections::BTreeSet<_> = tx.list_persistent_savepoints().unwrap().collect();
    assert_eq!(ids, std::collections::BTreeSet::from([1]));
    let save = tx.get_persistent_savepoint(1).unwrap();
    tx.restore_savepoint(&save).unwrap(); tx.commit().unwrap(); drop(save); drop(db);
    let db = velnora::Database::open(&path).unwrap();
    { let tx = db.begin_read().unwrap();
      assert_eq!(tx.open_table(def).unwrap().get(1).unwrap().unwrap().value(), "before"); }
    let mut tx = db.begin_write().unwrap();
    assert!(tx.delete_persistent_savepoint(1).unwrap()); tx.commit().unwrap(); drop(db);
    let db = velnora::Database::open(&path).unwrap();
    let tx = db.begin_write().unwrap();
    assert!(tx.list_persistent_savepoints().unwrap().next().is_none());
    assert!(matches!(tx.get_persistent_savepoint(1), Err(velnora::SavepointError::InvalidSavepoint)));
    tx.abort().unwrap();
}
'''
    with f02_project({"src/main.rs": _completed(source)}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, [m.get("message", {}).get("rendered") for m in build.messages if m["reason"] == "compiler-message"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.velnora"
            shutil.copyfile(Path(__file__).with_name("F18_fixtures") / "F18_historical-v3.velnora", path)
            result = run_command([build.executable("f02_storage_caller"), str(path)])
            assert result.returncode == 0, result
            assert b"F18 caller completed" in result.stdout.splitlines(), result


def test_version_two_requires_upgrade_without_rewriting():
    source = r'''
use velnora::{Database, DatabaseError, ReadableDatabase, ReadableTable, StorageError};
fn main() {
    let path = std::env::args().nth(1).unwrap();
    let v1 = std::env::args().nth(2).unwrap();
    let before_v1 = std::fs::read(&v1).unwrap();
    for create in [false, true] {
        let opened = if create { Database::create(&v1) } else { Database::open(&v1) };
        assert!(matches!(opened, Err(DatabaseError::UpgradeRequired(1))));
        assert_eq!(std::fs::read(&v1).unwrap(), before_v1);
    }
    let before = std::fs::read(&path).unwrap();
    for create in [false, true] {
        let opened = if create { Database::create(&path) } else { Database::open(&path) };
        assert!(matches!(opened, Err(DatabaseError::UpgradeRequired(2))));
        assert_eq!(std::fs::read(&path).unwrap(), before);
    }
    // A version 3 file written by release 2.6.0, readable as such, then given an
    // unrecognized version in both commit slots of that release's documented
    // header layout, with each slot checksum recomputed by that layout's rule.
    let v3 = format!("{path}.v3");
    let pristine = std::fs::read(&v3).unwrap();
    {
        let db = Database::open(&v3).unwrap();
        let tx = db.begin_read().unwrap();
        let t = tx.open_table(velnora::TableDefinition::<u64, u64>::new("records")).unwrap();
        assert_eq!(t.get(5).unwrap().unwrap().value(), 91);
    }
    for version in [4u8, 0x80, 0xFF] {
        let mut data = pristine.clone();
        for slot in [64usize, 192] {
            assert_eq!(data[slot], 3, "release 2.6.0 did not write a version 3 slot");
            data[slot] = version;
            let checksum = xxhash_rust::xxh3::xxh3_128_with_seed(&data[slot..slot + 112], 0);
            data[slot + 112..slot + 128].copy_from_slice(&checksum.to_le_bytes());
        }
        std::fs::write(&v3, &data).unwrap();
        for create in [false, true] {
            let opened = if create { Database::create(&v3) } else { Database::open(&v3) };
            assert!(matches!(opened, Err(DatabaseError::Storage(StorageError::Corrupted(_)))),
                    "Unrecognized version {version} was not refused as corrupt: {:?}", opened.map(|_| ()));
            assert_eq!(std::fs::read(&v3).unwrap(), data);
        }
    }
}
'''
    with f02_project({"src/main.rs": _completed(source)}) as (project, cargo):
        manifest = project / "Cargo.toml"
        manifest.write_text(manifest.read_text().replace("[profile.dev]", 'xxhash-rust = { version = "0.8", features = ["xxh3"] }\n[profile.dev]'))
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, [m.get("message", {}).get("rendered") for m in build.messages if m["reason"] == "compiler-message"]
        with tempfile.TemporaryDirectory() as directory:
            legacy = Path(directory) / "version-one.velnora"
            # Created by release 1.5.2 after committing a table and closing it.
            shutil.copyfile(Path(__file__).with_name("F18_legacy_v1.velnora"), legacy)
            path = Path(directory) / "old.velnora"
            fixtures = Path(__file__).with_name("F18_fixtures")
            shutil.copyfile(fixtures / "F18_version-two.velnora", path)
            shutil.copyfile(fixtures / "F18_control-v3.velnora", str(path) + ".v3")
            result = run_command([build.executable("f02_storage_caller"), str(path), str(legacy)])
            assert result.returncode == 0, result
            assert b"F18 caller completed" in result.stdout.splitlines(), result
