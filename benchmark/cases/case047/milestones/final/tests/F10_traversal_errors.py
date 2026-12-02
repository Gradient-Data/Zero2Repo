# feature: F10
"""Traversal after a real supplied-storage read failure."""

from F02_helpers import F02_STORAGE, f02_build, f02_project
from _helpers import run_command


SOURCE = F02_STORAGE.split("const RECORDS:")[0].replace("velnora::io::Error", "std::io::Error") + r'''
const T: TableDefinition<u64, u64> = TableDefinition::new("records");
fn main() {
    let backend = Supplied::default();
    let db = Database::builder().set_cache_size(0)
        .create_with_backend(backend.clone()).unwrap();
    let write = db.begin_write().unwrap();
    {
        let mut table = write.open_table(T).unwrap();
        for key in 0..10_000u64 { table.insert(key, key + 17).unwrap(); }
    }
    write.commit().unwrap();
    let read = db.begin_read().unwrap();
    let table = read.open_table(T).unwrap();
    let mut range = table.iter().unwrap();
    let (key, value) = range.next().unwrap().unwrap();
    assert_eq!((key.value(), value.value()), (0, 17));
    drop((key, value));
    backend.0.lock().unwrap().fault = Some("read");
    let mut failed = false;
    let mut expected = 1u64;
    for _ in 0..10_000 {
        match range.next() {
            Some(Ok((key, value))) => {
                assert!(expected < 10_000, "Traversal repeated or invented a record");
                assert_eq!((key.value(), value.value()), (expected, expected + 17));
                expected += 1;
            },
            Some(Err(StorageError::Io(_))) => { failed = true; break; },
            Some(Err(error)) => panic!("expected storage read failure, got {error:?}"),
            None => { assert_eq!(expected, 10_000, "Traversal lost records"); break; },
        }
    }
    let faults = backend.0.lock().unwrap().faults;
    assert_eq!(failed, faults > 0, "Traversal misreported the actual storage outcome");
    backend.0.lock().unwrap().fault = None;
    if failed {
        for _ in 0..3 {
            assert!(matches!(range.next(), Some(Err(_))));
            assert!(matches!(range.next_back(), Some(Err(_))));
        }
    } else {
        // A traversal may already own its records. No storage failure occurred;
        // it must return the entire correct sequence, then remain exhausted.
        assert_eq!(expected, 10_000);
        assert!(range.next().is_none()); assert!(range.next_back().is_none());
    }
    drop(range); drop(table); drop(read); drop(db);
    let backend = Supplied::default();
    let db = Database::builder().set_cache_size(0).create_with_backend(backend.clone()).unwrap();
    let tx = db.begin_write().unwrap();
    { let mut table = tx.open_table(T).unwrap();
      for key in 0..10_000u64 { table.insert(key, key + 17).unwrap(); } }
    tx.commit().unwrap();
    let tx = db.begin_write().unwrap();
    { let mut table = tx.open_table(T).unwrap();
      let mut extracted = table.extract_if(|_, _| true).unwrap();
      let (key, value) = extracted.next().unwrap().unwrap();
      assert_eq!((key.value(), value.value()), (0, 17)); drop((key, value));
      backend.0.lock().unwrap().fault = Some("write");
      // Completing the removal may or may not write storage at this point; a
      // write failure that does occur here must be exposed by closing.
      let closed = extracted.close();
      let failed_at_close = backend.0.lock().unwrap().faults > 0;
      assert!(closed.is_err() == failed_at_close, "Closing misreported the storage outcome: {closed:?}");
      if failed_at_close { backend.0.lock().unwrap().fault = None; }
    }
    // Storage that still fails must fail the commit. After a failure exposed
    // at close, a successful commit holds no change beyond the returned removal.
    let failed_at_close = backend.0.lock().unwrap().faults > 0;
    let committed = tx.commit();
    assert!(backend.0.lock().unwrap().faults > 0, "The storage failure was never exercised");
    backend.0.lock().unwrap().fault = None;
    if !failed_at_close { assert!(committed.is_err(), "Commit succeeded on failing storage"); }
    if committed.is_ok() {
        let read = db.begin_read().unwrap(); let table = read.open_table(T).unwrap();
        let rows: Vec<_> = table.iter().unwrap().map(|r| { let (k, v) = r.unwrap(); (k.value(), v.value()) }).collect();
        let first = if rows.len() == 10_000 { 0 } else { 1 };
        assert_eq!(rows, (first..10_000u64).map(|k| (k, k + 17)).collect::<Vec<_>>());
    }
}
'''


def test_traversal_remains_failed_after_storage_error():
    source = SOURCE.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F10 failure caller completed"); }\n'
    with f02_project({"src/main.rs": source}) as (project, cargo):
        build = f02_build(project, cargo)
        assert build.process.returncode == 0, build.process
        result = run_command([build.executable("f02_storage_caller")])
        assert result.returncode == 0, result
        assert b"F10 failure caller completed" in result.stdout.splitlines(), result
