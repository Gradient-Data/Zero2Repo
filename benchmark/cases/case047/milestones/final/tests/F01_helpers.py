# feature: F01
"""External Rust caller for file lifecycle observations."""

from contextlib import contextmanager
import json
import shutil

from _helpers import (
    cargo_build, parse_json_lines, rust_library_directory, run_command, rust_project,
)


F01_CALLER = r'''
use velnora::{Database, DatabaseError, ReadOnlyDatabase, ReadableDatabase,
           ReadableTable, StorageError, TableDefinition, TableHandle};
use std::path::Path;

const ACCOUNTS: TableDefinition<u64, u64> = TableDefinition::new("accounts");
const SETTINGS: TableDefinition<u64, u64> = TableDefinition::new("settings");

fn snapshot(db: &impl ReadableDatabase) {
    let tx = db.begin_read().unwrap();
    let mut names: Vec<_> = tx.list_tables().unwrap()
        .map(|table| table.name().to_string()).collect();
    names.sort();
    let accounts = tx.open_table(ACCOUNTS).unwrap();
    let settings = tx.open_table(SETTINGS).unwrap();
    let rows: Vec<[u64; 2]> = accounts.iter().unwrap().map(|row| {
        let (key, value) = row.unwrap();
        [key.value(), value.value()]
    }).collect();
    let options: Vec<[u64; 2]> = settings.iter().unwrap().map(|row| {
        let (key, value) = row.unwrap();
        [key.value(), value.value()]
    }).collect();
    let lookup = accounts.get(17).unwrap().unwrap().value();
    println!("{{\"tables\":{:?},\"accounts\":{:?},\"settings\":{:?},\"lookup\":{}}}", names, rows, options, lookup);
}

fn seed(db: &Database) {
    let tx = db.begin_write().unwrap();
    {
        let mut table = tx.open_table(ACCOUNTS).unwrap();
        table.insert(17, 731).unwrap();
        table.insert(29, 902).unwrap();
        tx.open_table(SETTINGS).unwrap().insert(6, 83).unwrap();
    }
    tx.commit().unwrap();
}

fn outcome<T>(result: Result<T, DatabaseError>) {
    match result {
        Ok(_) => println!("{{\"result\":\"ok\"}}"),
        Err(DatabaseError::DatabaseAlreadyOpen) =>
            println!("{{\"result\":\"DatabaseAlreadyOpen\"}}"),
        Err(DatabaseError::Storage(StorageError::Io(error))) => {
            let kind = match error.kind() {
                std::io::ErrorKind::NotFound => "NotFound",
                std::io::ErrorKind::InvalidData => "InvalidData",
                std::io::ErrorKind::PermissionDenied => "PermissionDenied",
                _ => panic!("Unclassified I/O failure: {error:?}"),
            };
            println!("{{\"result\":\"Storage/Io\",\"kind\":\"{kind}\"}}");
        }
        Err(error) => panic!("Unclassified database failure: {error:?}"),
    }
}

fn main() {
    let args: Vec<_> = std::env::args().collect();
    let path = Path::new(&args[2]);
    match args[1].as_str() {
        "initialize" => {
            let db = Database::create(path).unwrap();
            let tx = db.begin_read().unwrap();
            let names: Vec<_> = tx.list_tables().unwrap()
                .map(|table| table.name().to_string()).collect();
            println!("{{\"initial_tables\":{:?}}}", names);
            drop(tx);
            seed(&db);
            snapshot(&db);
        }
        "create_snapshot" => snapshot(&Database::create(path).unwrap()),
        "open_snapshot" => snapshot(&Database::open(path).unwrap()),
        "readonly_snapshot" => snapshot(&ReadOnlyDatabase::open(path).unwrap()),
        "extend" => {
            let db = Database::create(path).unwrap();
            let tx = db.begin_write().unwrap();
            tx.open_table(ACCOUNTS).unwrap().insert(41, 1207).unwrap();
            tx.commit().unwrap();
            snapshot(&db);
        }
        "open_outcome" => outcome(Database::open(path)),
        "create_outcome" => outcome(Database::create(path)),
        "hold" => {
            use std::io::{BufRead, Write};
            let db = Database::open(path).unwrap();
            snapshot(&db);
            std::io::stdout().flush().unwrap();
            let mut command = String::new();
            std::io::stdin().lock().read_line(&mut command).unwrap();
            assert_eq!(command.trim(), "\"release\"");
            drop(db);
            println!("{{\"released\":true}}");
            std::io::stdout().flush().unwrap();
            command.clear();
            std::io::stdin().lock().read_line(&mut command).unwrap();
            assert_eq!(command.trim(), "\"finish\"");
        }
        other => panic!("Unknown caller command: {other}"),
    }
}
'''


@contextmanager
def f01_database_caller():
    """Build once per feature, using the real public Rust crate offline."""
    manifest = (
        '[package]\nname = "f01_file_caller"\nversion = "0.0.0"\n'
        'edition = "2024"\n[dependencies]\n'
        f'velnora = {{ path = {json.dumps(str(rust_library_directory()))} }}\n'
    )
    cargo = shutil.which("cargo")
    if cargo is None:
        raise RuntimeError("Cargo is required for the Rust acceptance caller")
    with rust_project(manifest, {"src/main.rs": F01_CALLER}) as project:
        build = cargo_build(
            project / "Cargo.toml", cargo=cargo, target_dir=project / "target",
        )
        assert build.process.returncode == 0, build.process
        yield build.executable("f01_file_caller")


def f01_call(caller, command, path):
    """Return complete observations; product or protocol failures stay failures."""
    result = run_command([caller, command, path], timeout=30)
    assert result.returncode == 0, result
    return parse_json_lines(result.stdout)


def f01_assert_contents(observation, *, extended=False):
    # Names and records are compared as sets/maps; no enumeration order is pinned.
    assert set(observation["tables"]) == {"accounts", "settings"}
    rows = observation["accounts"]
    expected = {17: 731, 29: 902}
    if extended:
        expected[41] = 1207
    assert len(rows) == len(expected)
    assert dict(rows) == expected
    assert observation["lookup"] == 731
    assert observation["settings"] == [[6, 83]]


