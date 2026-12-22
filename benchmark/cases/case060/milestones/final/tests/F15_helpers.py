# feature: F15
"""Real Serde consumers with opaque snapshots and separate restore processes."""
from pathlib import Path

import pytest

from _helpers import parse_json, rust_project
from F03_helpers import F03_RUST

# Reuse the existing application database, view, and application-owned call log.
# The earlier consumer's #[test] functions are not compiled into this binary.
F15_RUST = F03_RUST + r'''
use std::io::{Read, Write};
use serde::{Serialize, Deserialize};

#[velnora::input(persist, singleton)]
struct SavedInput {
    #[returns(copy)] number: i64,
    text: String,
}
#[velnora::interned(persist)]
struct SavedName<'db> { text: String }
#[velnora::tracked(persist)]
struct SavedRow<'db> { text: String, #[tracked] #[returns(copy)] number: i64 }
#[velnora::tracked(persist, returns(copy))]
fn saved_name(db: &dyn View) -> SavedName<'_> {
    db.record("saved_name"); SavedName::new(db, "persistent name".to_owned())
}
#[velnora::tracked(persist, returns(copy))]
fn saved_row(db: &dyn View) -> SavedRow<'_> {
    db.record("saved_row");
    let i = SavedInput::get(db);
    SavedRow::new(db, i.text(db).clone(), i.number(db) * 2)
}
#[velnora::tracked(persist, returns(copy))]
fn direct(db: &dyn View) -> i64 {
    db.record("direct"); SavedInput::get(db).number(db) * 3 + 2
}
#[velnora::tracked(returns(copy))]
fn transient(db: &dyn View) -> i64 {
    db.record("transient"); SavedInput::get(db).number(db) * 4 - 1
}
#[velnora::tracked(persist, returns(copy))]
fn partial(db: &dyn View) -> i64 {
    db.record("partial"); transient(db) + 9
}
fn save(db: &mut AppDb) -> Result<String, serde_json::Error> {
    serde_json::to_string(&<dyn velnora::Database>::as_serialize(db))
}
fn restore(db: &mut AppDb, text: &str) -> Result<(), serde_json::Error> {
    <dyn velnora::Database>::deserialize(db, &mut serde_json::Deserializer::from_str(text))
}
fn stdin_text() -> String {
    let mut text = String::new(); std::io::stdin().read_to_string(&mut text).unwrap(); text
}
fn graph_save(mode: &str, n: i64, text: &str) {
    let mut db = AppDb::default();
    SavedInput::new(&db, n, text.to_owned());
    match mode {
        "entities" => {
            assert_eq!(saved_name(&db).text(&db), "persistent name");
            let row = saved_row(&db);
            assert_eq!(row.text(&db), text); assert_eq!(row.number(&db), n * 2);
            assert_eq!(direct(&db), n * 3 + 2);
            assert_eq!((db.count("saved_name"), db.count("saved_row"), db.count("direct")), (1,1,1));
        }
        "direct" => { assert_eq!(direct(&db), n * 3 + 2); assert_eq!(db.count("direct"), 1); }
        "partial" => {
            assert_eq!(partial(&db), n * 4 + 8);
            assert_eq!((db.count("partial"), db.count("transient")), (1,1));
        }
        _ => panic!("Unknown graph"),
    }
    println!("{}", save(&mut db).unwrap());
}
fn graph_restore(mode: &str) {
    let mut db = AppDb::default(); restore(&mut db, &stdin_text()).unwrap();
    let i = SavedInput::get(&db);
    let mut report = serde_json::json!({
        "number": i.number(&db), "text": i.text(&db).clone(),
    });
    match mode {
        "entities" => {
            let name = saved_name(&db);
            let row = saved_row(&db);
            report["name"] = name.text(&db).clone().into();
            report["name_equal"] = (name == SavedName::new(&db, "persistent name".to_owned())).into();
            report["name_distinct"] = (name != SavedName::new(&db, "different name".to_owned())).into();
            report["row_text"] = row.text(&db).clone().into();
            report["row_number"] = row.number(&db).into();
            report["direct"] = direct(&db).into();
            report["executions"] = serde_json::json!({
                "saved_name": db.count("saved_name"), "saved_row": db.count("saved_row"),
                "direct": db.count("direct")});
        }
        "direct" | "partial" => {
            let (query, label): (fn(&dyn View)->i64, &str) =
                if mode == "direct" { (direct, "direct") } else { (partial, "partial") };
            report["restored"] = query(&db).into();
            report["restored_executions"] = db.count(label).into();
            let mut updated = Vec::new();
            for n in [-4_i64, 13] {
                i.set_number(&mut db).to(n);
                updated.push(serde_json::json!([n, query(&db)]));
            }
            report["updated"] = updated.into();
        }
        _ => panic!("Unknown graph"),
    }
    println!("{report}");
}

#[velnora::input(singleton)]
struct UnsavedInput { #[returns(copy)] value: i64 }
#[velnora::tracked(persist, returns(copy))]
fn invalid_input(db: &dyn View) -> i64 { UnsavedInput::get(db).value(db) + 2 }
fn unsupported_entities() {
    // A valid live save follows the identical public saving path.
    let mut good = AppDb::default(); SavedInput::new(&good, 7, "good".into());
    let good_direct = direct(&good);
    let good_saved = matches!(catch_unwind(AssertUnwindSafe(|| save(&mut good))), Ok(Ok(_)));
    let mut computed = Vec::new(); let mut refused = Vec::new();
    for frozen in [false,true] {
        let mut db = AppDb::default();
        let _input = UnsavedInput::builder(11).durability(if frozen { velnora::Durability::NEVER_CHANGE } else { velnora::Durability::LOW }).new(&db);
        computed.push(invalid_input(&db));
        refused.push(catch_unwind(AssertUnwindSafe(|| save(&mut db))).is_err());
    }
    println!("{}", serde_json::json!({"good_direct": good_direct, "good_saved": good_saved,
                                      "computed": computed, "refused": refused}));
}
#[velnora::tracked(persist, returns(copy), specify)]
fn specified<'db>(_db: &'db dyn View, _row: SavedRow<'db>) -> i64 { -1 }
#[velnora::tracked(returns(copy))]
fn unsaved_owner(db: &dyn View) -> i64 {
    let row = SavedRow::new(db,"owned".into(),19);
    specified::specify(db,row,71); specified(db,row)
}
#[velnora::tracked(persist, returns(copy))]
fn saved_owner(db: &dyn View) -> i64 {
    let row = SavedRow::new(db,"owned".into(),19);
    specified::specify(db,row,71); specified(db,row)
}
fn unsupported_owner() {
    let mut good = AppDb::default(); let good_value = saved_owner(&good); let text = save(&mut good).unwrap();
    let mut restored = AppDb::default(); restore(&mut restored,&text).unwrap();
    let restored_value = saved_owner(&restored);
    let mut bad = AppDb::default(); let bad_value = unsaved_owner(&bad);
    let refused = catch_unwind(AssertUnwindSafe(|| save(&mut bad))).is_err();
    println!("{}", serde_json::json!({"good": good_value, "restored": restored_value,
                                      "bad": bad_value, "refused": refused}));
}

// This application type deliberately has no Serde implementation.
#[derive(Clone, Debug, PartialEq, Eq, velnora::VelnoraValue)]
struct Secret { number: i64, text: String }
static SAVE_FAIL: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
static LOAD_FAIL: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
static RECEIVED: Mutex<Vec<(String,i64,String)>> = Mutex::new(Vec::new());
fn encode<S: serde::Serializer>(fields: &(Secret,), serializer: S) -> Result<S::Ok,S::Error> {
    if SAVE_FAIL.load(std::sync::atomic::Ordering::SeqCst) { return Err(serde::ser::Error::custom("application-save-cause")); }
    ("application-v1", fields.0.number, &fields.0.text).serialize(serializer)
}
fn decode<'de,D: serde::Deserializer<'de>>(deserializer: D) -> Result<(Secret,),D::Error> {
    let wire = <(String,i64,String)>::deserialize(deserializer)?;
    if LOAD_FAIL.load(std::sync::atomic::Ordering::SeqCst) { return Err(serde::de::Error::custom("application-load-cause")); }
    if wire.0 != "application-v1" { return Err(serde::de::Error::custom("unknown application representation")); }
    RECEIVED.lock().unwrap().push(wire.clone());
    Ok((Secret { number: wire.1, text: wire.2 },))
}
#[velnora::input(singleton, persist(serialize = encode, deserialize = decode))]
struct Custom { value: Secret }
fn custom_db() -> AppDb {
    let db = AppDb::default(); Custom::new(&db,Secret { number: -17, text: "payload λ \"\\\n".into() }); db
}
fn custom_report(db: &AppDb) -> serde_json::Value {
    let value = Custom::get(db).value(db);
    let received = RECEIVED.lock().unwrap().clone();
    serde_json::json!({"number": value.number, "text": value.text, "received": received})
}
fn error_report(error: &serde_json::Error) -> serde_json::Value {
    serde_json::json!({"is_io": error.is_io(), "is_data": error.is_data(),
                       "io_kind_other": error.io_error_kind() == Some(std::io::ErrorKind::Other),
                       "display": error.to_string()})
}
struct BrokenReader { bytes: std::io::Cursor<Vec<u8>>, remaining: usize }
impl Read for BrokenReader {
    fn read(&mut self, out: &mut [u8]) -> std::io::Result<usize> {
        if self.remaining == 0 { return Err(std::io::Error::other("reader-origin-cause")); }
        let limit = out.len().min(self.remaining);
        let n = self.bytes.read(&mut out[..limit])?; self.remaining -= n; Ok(n)
    }
}
struct BrokenWriter { remaining: usize }
impl Write for BrokenWriter {
    fn write(&mut self, bytes: &[u8]) -> std::io::Result<usize> {
        if self.remaining == 0 { return Err(std::io::Error::other("writer-origin-cause")); }
        let n = bytes.len().min(self.remaining); self.remaining -= n; Ok(n)
    }
    fn flush(&mut self) -> std::io::Result<()> { Ok(()) }
}
fn load_errors() {
    let text = save(&mut custom_db()).unwrap();
    let mut good = AppDb::default(); restore(&mut good,&text).unwrap();
    let good = custom_report(&good);
    let mut db = AppDb::default();
    let reader = BrokenReader { bytes: std::io::Cursor::new(text.as_bytes().to_vec()), remaining: 8 };
    let reader = <dyn velnora::Database>::deserialize(&mut db, &mut serde_json::Deserializer::from_reader(reader)).unwrap_err();
    LOAD_FAIL.store(true,std::sync::atomic::Ordering::SeqCst);
    let conversion = restore(&mut AppDb::default(),&text).unwrap_err();
    println!("{}", serde_json::json!({"good": good, "reader": error_report(&reader),
                                      "conversion": error_report(&conversion)}));
}
fn save_errors() {
    let mut db = custom_db(); let text = save(&mut db).unwrap();
    let mut good = AppDb::default(); restore(&mut good,&text).unwrap();
    let good = custom_report(&good);
    let writer = serde_json::to_writer(BrokenWriter { remaining: 8 }, &<dyn velnora::Database>::as_serialize(&mut db)).unwrap_err();
    SAVE_FAIL.store(true,std::sync::atomic::Ordering::SeqCst);
    let conversion = save(&mut db).unwrap_err();
    println!("{}", serde_json::json!({"good": good, "writer": error_report(&writer),
                                      "conversion": error_report(&conversion)}));
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    match args[1].as_str() {
        "save" => graph_save(&args[2], args[3].parse().unwrap(), &args[4]), "restore" => graph_restore(&args[2]),
        "entities_error" => unsupported_entities(), "owner_error" => unsupported_owner(),
        "custom_save" => println!("{}",save(&mut custom_db()).unwrap()),
        "custom_restore" => { let mut db = AppDb::default(); restore(&mut db,&stdin_text()).unwrap(); println!("{}", custom_report(&db)); }
        "load_errors" => load_errors(), "save_errors" => save_errors(),
        _ => panic!("Unknown operation"),
    }
}
'''


@pytest.fixture(scope="module")
def f15_client():
    with rust_project(product_dir=Path('/app'), product_name='velnora',
                      cargo=Path('/usr/local/bin/cargo'),
                      product_features=('persistence',),
                      dependencies={'serde': {'version': '1', 'features': ['derive']},
                                    'serde_json': '1'},
                      sources={'src/main.rs': F15_RUST}) as project:
        built = project.build()
        yield project, built.executable('suite_client')


# Expected restored values follow from the application definitions above:
# direct = 3n + 2, saved_row.number = 2n, partial = (4n - 1) + 9.
F15_QUERIES = {
    "direct": lambda n: 3 * n + 2,
    "partial": lambda n: 4 * n + 8,
}


def f15_roundtrip(client, graph, number, text):
    """Save in one process, restore in another, and return the restore report."""
    project, executable = client
    saved = project.run(executable, args=('save', graph, str(number), text)).require_success()
    # Validate JSON without interpreting the database's snapshot layout.
    parse_json(saved.stdout)
    restored = project.run(executable, args=('restore', graph),
                           input_text=saved.stdout).require_success()
    report = parse_json(restored.stdout)
    assert (report["number"], report["text"]) == (number, text), report
    return report


def f15_operation(client, operation, input_text=None):
    """Run one operation and return its JSON report."""
    project, executable = client
    result = project.run(executable, args=(operation,), input_text=input_text).require_success()
    return parse_json(result.stdout)


def f15_check_failure(report, *, io, cause):
    """A failure of the stated kind that carries the caller's original cause."""
    assert report["is_io"] is io and report["is_data"] is (not io), report
    if io:
        assert report["io_kind_other"] is True, report
    assert cause in report["display"], report
