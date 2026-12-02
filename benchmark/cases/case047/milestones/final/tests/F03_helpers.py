# feature: F03
"""External typed callers; all verdicts consume public table results."""

from contextlib import contextmanager
from F02_helpers import f02_project, f02_build
from _helpers import run_command


F03_PREAMBLE = r'''
use velnora::{Database, ReadableDatabase, TableDefinition, MultimapTableDefinition, ReadableTable,
    ReadableMultimapTable, Value, Key, TypeName, StorageError, MutInPlaceValue};
use velnora::backends::InMemoryBackend;
use std::num::*;
use std::cmp::Ordering;

macro_rules! values {
    ($ty:ty, $data:expr) => {{
        let expected: Vec<<$ty as Value>::SelfType<'_>> = $data;
        let db = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
        let def: TableDefinition<u64, $ty> = TableDefinition::new("values");
        let tx = db.begin_write().unwrap();
        {
            let mut table = tx.open_table(def).unwrap();
            for (i, v) in expected.iter().cloned().enumerate() { table.insert(i as u64, v).unwrap(); }
        }
        tx.commit().unwrap();
        let tx = db.begin_read().unwrap();
        let table = tx.open_table(def).unwrap();
        for (i, v) in expected.iter().enumerate() {
            assert_eq!(&table.get(i as u64).unwrap().unwrap().value(), v, "{} row {}", stringify!($ty), i);
        }
        assert!(table.get(expected.len() as u64).unwrap().is_none());
    }};
}
// Input is an independently specified ascending semantic sequence. Insert in
// reverse order, then check full native keys, their associated ranks and range.
macro_rules! ordered {
    ($ty:ty, $data:expr) => {{
        let expected: Vec<<$ty as Value>::SelfType<'_>> = $data;
        let db = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
        let def: TableDefinition<$ty, u64> = TableDefinition::new("keys");
        let tx = db.begin_write().unwrap();
        {
            let mut table = tx.open_table(def).unwrap();
            for (i, k) in expected.iter().cloned().enumerate().rev() { table.insert(k, i as u64).unwrap(); }
        }
        tx.commit().unwrap();
        let tx = db.begin_read().unwrap();
        let table = tx.open_table(def).unwrap();
        for (i, k) in expected.iter().enumerate() {
            assert_eq!(table.get(k.clone()).unwrap().unwrap().value(), i as u64, "{} lookup", stringify!($ty));
        }
        let mut count = 0;
        for (i, row) in table.iter().unwrap().enumerate() {
            let (k, v) = row.unwrap();
            assert!(i < expected.len());
            assert_eq!(&k.value(), &expected[i], "{} order", stringify!($ty));
            assert_eq!(v.value(), i as u64); count += 1;
        }
        assert_eq!(count, expected.len());
        if expected.len() > 1 {
            let mut count = 0;
            for (i, row) in table.range(expected[1].clone()..).unwrap().enumerate() {
                let (k, v) = row.unwrap();
                assert!(i + 1 < expected.len());
                assert_eq!(&k.value(), &expected[i+1]); assert_eq!(v.value(), (i+1) as u64);
                count += 1;
            }
            assert_eq!(count, expected.len()-1);
        }
    }};
}
'''


def f03_scalar_source():
    lines = ['fn scalars() {']
    for prefix in ('i', 'u'):
        for bits in (8, 16, 32, 64, 128):
            ty = f'{prefix}{bits}'
            nums = f'vec![{ty}::MIN, {ty}::MAX, 0, 1' + (', -1]' if prefix == 'i' else ']')
            lines.append(f'values!({ty}, {nums});')
            nz = f'NonZero{prefix.upper()}{bits}'
            nznums = f'vec![{ty}::MAX, 1' + (f', {ty}::MIN, -1]' if prefix == 'i' else ']')
            lines.append(f'values!({nz}, {nznums}.into_iter().map(|v| {nz}::new(v).unwrap()).collect());')
    for ty in ('f32', 'f64'):
        lines.append(f'values!({ty}, vec![{ty}::MIN, {ty}::MAX, 0.0, -0.0, 1.5, -23.25, {ty}::MIN_POSITIVE, {ty}::INFINITY, {ty}::NEG_INFINITY]);')
    for ty in ('f32', 'f64'):
        lines.append(r'''{
let db = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
let def: TableDefinition<u8, FLOAT> = TableDefinition::new("float_special");
let tx = db.begin_write().unwrap();
{ let mut t = tx.open_table(def).unwrap(); t.insert(0, -0.0).unwrap(); t.insert(1, FLOAT::NAN).unwrap(); t.insert(2, 0.0).unwrap(); }
tx.commit().unwrap();
let tx = db.begin_read().unwrap(); let t = tx.open_table(def).unwrap();
assert!(t.get(0).unwrap().unwrap().value().is_sign_negative());
assert!(t.get(1).unwrap().unwrap().value().is_nan());
assert!(t.get(2).unwrap().unwrap().value().is_sign_positive());
}'''.replace('FLOAT', ty))
    lines += [r'''values!(bool, vec![false, true]);
values!(char, vec!['\0', 'A', '界', '\u{10ffff}']);
values!(&str, vec!["", "a\0z", "é水🦀"]);
values!(String, vec![String::new(), "é水\0owned".into()]);
values!(&[u8], vec![&[][..], &[0, 255, 1, 128][..]]);
values!((), vec![(), ()]);
}''']
    return '\n'.join(lines)


def f03_composite_source():
    lines = [r'''fn composites() {
values!(Option<u64>, vec![None, Some(0), Some(u64::MAX)]);
values!(Option<&str>, vec![None, Some(""), Some("nested水")]);
values!([i32; 0], vec![[]]);
values!([i32; 3], vec![[91, -27, 0], [-2, 9000, 1]]);
values!(Vec<i64>, vec![vec![], vec![9], vec![-400, 7, 0, 99], (0..521).map(|i| i * 997 - 100003).collect()]);
values!(Vec<&str>, vec![vec![], vec!["", "water水", "a\0b"]]);
values!(Option<Vec<[Option<&str>; 2]>>, vec![None, Some(vec![]), Some(vec![[None, Some("")], [Some("水"), Some("tail")]])]);
values!((Vec<u16>, Option<(i32, &str)>, [bool; 2]), vec![(vec![257, 0, 65535], Some((-431, "tuple")), [true, false]), (vec![], None, [false, true])]);
''']
    # Each tuple arity is a promised member, not another parameterized case.
    for n in range(1, 13):
        ty = '(' + ', '.join(['i32'] * n) + ',)'
        a = '(' + ', '.join(str((-1)**i * (1000+i*271)) for i in range(n)) + ',)'
        b = '(' + ', '.join(str(i*13) for i in range(n)) + ',)'
        lines.append(f'values!({ty}, vec![{a}, {b}]);')
    lines.append('}')
    return '\n'.join(lines)


def f03_order_source():
    lines = ['fn keys() {']
    for prefix in ('i', 'u'):
        for bits in (8, 16, 32, 64, 128):
            ty = f'{prefix}{bits}'
            nums = f'vec![{ty}::MIN, -1, 0, 1, {ty}::MAX]' if prefix == 'i' else (f'vec![0, 1, 128, {ty}::MAX]' if bits == 8 else f'vec![0, 1, 255, 256, {ty}::MAX]')
            lines.append(f'ordered!({ty}, {nums});')
            nz = f'NonZero{prefix.upper()}{bits}'
            nums = f'vec![{ty}::MIN, -1, 1, {ty}::MAX]' if prefix == 'i' else (f'vec![1, 128, {ty}::MAX]' if bits == 8 else f'vec![1, 255, 256, {ty}::MAX]')
            lines.append(f'ordered!({nz}, {nums}.into_iter().map(|v| {nz}::new(v).unwrap()).collect());')
    lines += [r'''ordered!(bool, vec![false, true]);
ordered!(char, vec!['\0', 'A', 'z', 'é', '水', '🦀']);
ordered!(&str, vec!["", "a", "a\0", "aa", "b", "é", "水"]);
ordered!(String, vec!["".into(), "a".into(), "aa".into(), "b".into(), "水".into()]);
ordered!(&[u8], vec![&[][..], &[0][..], &[0,255][..], &[1][..], &[128][..], &[255][..]]);
ordered!((), vec![()]);
ordered!(Option<i32>, vec![None, Some(-1000), Some(-1), Some(0), Some(256)]);
ordered!([i16; 2], vec![[-2, 900], [-1, -30], [-1, 0], [0, -500]]);
ordered!((i32, &str), vec![(-10, "z"), (-1, ""), (-1, "aa"), (-1, "b"), (0, "")]);
ordered!(Option<([i16; 2], &str)>, vec![None, Some(([-2, 9], "z")), Some(([-1, -4], "a")), Some(([-1, -4], "b"))]);
''']
    for n in range(1, 13):
        ty = '(' + ', '.join(['i16'] * n) + ',)'
        semantic = [[-1]*n, [0]*n] + [[0]*j + [1] + [0]*(n-j-1) for j in range(n-1, -1, -1)]
        tuples = ['(' + ', '.join(map(str, a)) + ',)' for a in semantic]
        lines.append(f'ordered!({ty}, vec![{", ".join(tuples)}]);')
    lines.append('}')
    return '\n'.join(lines)


F03_CUSTOM = r'''
#[derive(Debug)]
struct Folded;
impl Value for Folded {
    type SelfType<'a> = String;
    type AsBytes<'a> = Vec<u8>;
    fn fixed_width() -> Option<usize> { None }
    fn from_bytes<'a>(b: &'a [u8]) -> String where Self: 'a { String::from_utf8(b.iter().map(|x| x ^ 0xa5).collect()).unwrap() }
    fn as_bytes<'a, 'b: 'a>(v: &'a String) -> Vec<u8> where Self: 'b { v.bytes().map(|x| x ^ 0xa5).collect() }
    fn type_name() -> TypeName { TypeName::new("acceptance.casefold.descending") }
}
impl Key for Folded {
    fn compare(a: &[u8], b: &[u8]) -> Ordering {
        Self::from_bytes(b).to_ascii_lowercase().cmp(&Self::from_bytes(a).to_ascii_lowercase())
    }
}
fn custom() {
    values!(Folded, vec!["Reversible水\0payload".into(), "".into(), "Other".into()]);
    let db = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
    let def: TableDefinition<Folded, Folded> = TableDefinition::new("custom");
    let tx = db.begin_write().unwrap();
    {
        let mut t = tx.open_table(def).unwrap();
        for (k,v) in [("Beta","one"),("alpha","two"),("ZULU","three")] { t.insert(k.to_owned(), v.to_owned()).unwrap(); }
        assert_eq!(t.insert("bETA".to_owned(), "replacement水".to_owned()).unwrap().unwrap().value(), "one");
    }
    tx.commit().unwrap();
    let tx = db.begin_read().unwrap(); let t = tx.open_table(def).unwrap();
    assert_eq!(t.get("BETA".to_owned()).unwrap().unwrap().value(), "replacement水");
    let rows: Vec<_> = t.iter().unwrap().map(|r| { let (k,v)=r.unwrap(); (k.value().to_ascii_lowercase(),v.value()) }).collect();
    assert_eq!(rows, vec![("zulu".into(),"three".into()),("beta".into(),"replacement水".into()),("alpha".into(),"two".into())]);
    let rows: Vec<_> = t.range("zulu".to_owned().."ALPHA".to_owned()).unwrap().map(|r| r.unwrap().1.value()).collect();
    assert_eq!(rows, vec!["three", "replacement水"]);
}
'''

F03_OPTIONAL = r'''
use chrono_v0_4::{NaiveDate, NaiveTime, NaiveDateTime, DateTime, FixedOffset, TimeZone};
use uuid::Uuid;
fn integrations() {
    let d0 = NaiveDate::from_ymd_opt(-20, 12, 31).unwrap();
    let d1 = NaiveDate::from_ymd_opt(2024, 2, 29).unwrap();
    let d2 = NaiveDate::from_ymd_opt(2025, 1, 1).unwrap();
    let t0 = NaiveTime::from_hms_nano_opt(0, 0, 0, 7).unwrap();
    let t1 = NaiveTime::from_hms_nano_opt(1, 30, 45, 123456789).unwrap();
    let t2 = NaiveTime::from_hms_nano_opt(23, 59, 59, 999999999).unwrap();
    let west = FixedOffset::west_opt(18000).unwrap();
    let east = FixedOffset::east_opt(19800).unwrap();
    let zero = FixedOffset::east_opt(0).unwrap();
    let dt = d1.and_time(t1);
    let a = east.from_local_datetime(&dt).unwrap();
    let b = west.from_local_datetime(&dt).unwrap();
    values!(NaiveDate, vec![d0, d1, d2]); ordered!(NaiveDate, vec![d0, d1, d2]);
    values!(NaiveTime, vec![t0, t1, t2]); ordered!(NaiveTime, vec![t0, t1, t2]);
    values!(NaiveDateTime, vec![d0.and_time(t2), dt, d2.and_time(t0)]);
    ordered!(NaiveDateTime, vec![d0.and_time(t2), dt, d2.and_time(t0)]);
    values!(FixedOffset, vec![west, zero, east]); ordered!(FixedOffset, vec![west, zero, east]);
    values!(DateTime<FixedOffset>, vec![a, b]); ordered!(DateTime<FixedOffset>, vec![a, b]);
    let u = vec![Uuid::from_u128(0), Uuid::from_u128(255), Uuid::from_u128(256), Uuid::from_u128(1 << 127), Uuid::from_u128(u128::MAX)];
    values!(Uuid, u.clone()); ordered!(Uuid, u);
    let db = Database::builder().create_with_backend(InMemoryBackend::new()).unwrap();
    let def: TableDefinition<u8, DateTime<FixedOffset>> = TableDefinition::new("offset_value");
    let tx = db.begin_write().unwrap();
    { let mut table = tx.open_table(def).unwrap();
      for (i, want) in [a, b].into_iter().enumerate() { table.insert(i as u8, want).unwrap(); }
    }
    tx.commit().unwrap();
    let tx = db.begin_read().unwrap(); let table = tx.open_table(def).unwrap();
    for (i, want) in [a, b].into_iter().enumerate() {
        let got = table.get(i as u8).unwrap().unwrap().value();
        assert_eq!(got.naive_local(), want.naive_local());
        assert_eq!(got.offset().local_minus_utc(), want.offset().local_minus_utc());
    }
    let def: TableDefinition<DateTime<FixedOffset>, u8> = TableDefinition::new("instant");
    let tx = db.begin_write().unwrap();
    { let mut t = tx.open_table(def).unwrap();
      t.insert(a, 17).unwrap();
      assert_eq!(t.get(a.with_timezone(&west)).unwrap().unwrap().value(), 17);
      assert_eq!(t.insert(a.with_timezone(&west), 29).unwrap().unwrap().value(), 17);
    }
    tx.commit().unwrap();
    let tx = db.begin_read().unwrap(); let t = tx.open_table(def).unwrap();
    assert_eq!(t.iter().unwrap().map(|r| r.unwrap()).count(), 1); assert_eq!(t.get(a).unwrap().unwrap().value(), 29);
}
'''


@contextmanager
def f03_caller():
    source = (F03_PREAMBLE + f03_scalar_source() + f03_composite_source() +
              f03_order_source() + F03_CUSTOM + F03_OPTIONAL + F03_SIZES + r'''
fn main() {
    let args: Vec<String> = std::env::args().collect();
    match args[1].as_str() {
        "scalars" => scalars(), "composites" => composites(), "keys" => keys(),
        "custom" => custom(), "integrations" => integrations(),
        "accepted" => accepted(&args[2]), "oversized" => oversized(&args[2]),
        "accepted-case" => accepted_case(&args[2], &args[3], args[4].parse().unwrap(), args[5].parse().unwrap()),
        _ => panic!("Unknown caller operation"),
    }
}
''')
    source = source.replace("fn main()", "fn checked_main()", 1) + '\nfn main() { checked_main(); println!("F03 caller completed:{}", std::env::args().nth(1).unwrap()); }\n'
    with f02_project({"src/main.rs": source}, features=("chrono_v0_4", "uuid")) as (project, cargo):
        manifest = project / "Cargo.toml"
        manifest.write_text(manifest.read_text().replace('[profile.dev]',
            'chrono_v0_4 = { package = "chrono", version = "0.4" }\nuuid = "1"\nlibc = "0.2"\n[profile.dev]'))
        build = f02_build(project, cargo, args=("--release",))
        assert build.process.returncode == 0, (
            build.process.stderr.decode() + "\n" + "\n".join(
                m["message"]["rendered"] or m["message"]["message"]
                for m in build.messages if m["reason"] == "compiler-message"))
        yield build.executable("f02_storage_caller")


def f03_run(caller, operation, path):
    # Leave the overall deadline to the harness; this only bounds a stuck child.
    result = run_command([caller, operation, path], timeout=21600)
    assert result.returncode == 0, (result, result.stderr.decode())
    assert ("F03 caller completed:" + operation).encode() in result.stdout.splitlines(), result

F03_SIZES = r'''
const GIB: usize = 1_073_741_824;
const INDIVIDUAL: usize = 3 * GIB;
const PAIR: usize = 15 * GIB / 4;
const BYTES: TableDefinition<LeadingKey, LeadingKey> = TableDefinition::new("bytes");
const MULTI: MultimapTableDefinition<LeadingKey, LeadingKey> = MultimapTableDefinition::new("multi");
struct LargeInput { address: *mut libc::c_void, len: usize }
impl LargeInput {
    fn new(path: &str, n: usize, tag: u8, marked: bool) -> Self {
        use std::io::{Seek, SeekFrom, Write};
        use std::os::fd::AsRawFd;
        let mut file = std::fs::OpenOptions::new().read(true).write(true)
            .create_new(true).open(path).unwrap();
        let block = vec![tag; 1024 * 1024];
        let mut remaining = n;
        while remaining > 0 {
            let count = remaining.min(block.len());
            file.write_all(&block[..count]).unwrap();
            remaining -= count;
        }
        if marked && n > 0 {
            for (position, value) in [(0, tag ^ 0x19), (n / 2, tag ^ 0x2b), (n - 1, tag ^ 0x73)] {
                file.seek(SeekFrom::Start(position as u64)).unwrap();
                file.write_all(&[value]).unwrap();
            }
        }
        let address = if n == 0 { std::ptr::null_mut() } else {
            // The file is fully initialized and never changed while mapped.
            let address = unsafe { libc::mmap(std::ptr::null_mut(), n, libc::PROT_READ,
                libc::MAP_PRIVATE, file.as_raw_fd(), 0) };
            assert_ne!(address, libc::MAP_FAILED, "Input mapping failed: {}", std::io::Error::last_os_error());
            address
        };
        std::fs::remove_file(path).unwrap();
        Self { address, len: n }
    }
    fn as_slice(&self) -> &[u8] {
        if self.len == 0 { &[] } else {
            // This owner keeps the initialized, immutable mapping alive.
            unsafe { std::slice::from_raw_parts(self.address.cast(), self.len) }
        }
    }
}
impl Drop for LargeInput {
    fn drop(&mut self) {
        if self.len != 0 {
            assert_eq!(unsafe { libc::munmap(self.address, self.len) }, 0,
                "Input unmapping failed: {}", std::io::Error::last_os_error());
        }
    }
}
fn check_reserved(v: &[u8], n: usize) {
    assert_eq!(v.len(), n);
    let block = vec![0x6d; 1024 * 1024];
    for part in v.chunks(block.len()) { assert_eq!(part, &block[..part.len()]); }
}
fn check_sized_data(v: &[u8], n: usize, tag: u8) {
    assert_eq!(v.len(), n);
    let mut block = vec![tag; 1024 * 1024];
    for (i, part) in v.chunks(block.len()).enumerate() {
        block.fill(tag);
        let start = i * block.len();
        for (position, value) in [(0, tag ^ 0x19), (n / 2, tag ^ 0x2b), (n - 1, tag ^ 0x73)] {
            if position >= start && position - start < part.len() {
                block[position - start] = value;
            }
        }
        assert_eq!(part, &block[..part.len()]);
    }
}
fn accepted(path: &str) {
    // Process lifetimes isolate allocator retention between large scenarios.
    for (i, (kind, klen, vlen)) in [
        ("insert", INDIVIDUAL, 0), ("insert", 0, INDIVIDUAL),
        ("insert", PAIR - INDIVIDUAL, INDIVIDUAL),
        ("reserve", INDIVIDUAL, 0), ("reserve", 0, INDIVIDUAL),
        ("reserve", PAIR - INDIVIDUAL, INDIVIDUAL),
        ("multi", INDIVIDUAL, 0), ("multi", 0, INDIVIDUAL),
        ("multi", PAIR - INDIVIDUAL, INDIVIDUAL),
    ].into_iter().enumerate() {
        let file = format!("{path}-{i}");
        let output = std::process::Command::new(std::env::current_exe().unwrap())
            .args(["accepted-case", &file, kind, &klen.to_string(), &vlen.to_string()])
            .output().unwrap();
        assert!(output.status.success(), "Boundary scenario {kind} ({klen}, {vlen}) failed: {output:?}");
        assert!(output.stdout.split(|b| *b == b'\n').any(|line| line == b"F03 caller completed:accepted-case"),
                "Boundary scenario {kind} ({klen}, {vlen}) did not complete its assertions: {output:?}");
    }
}
fn accepted_case(file: &str, kind: &str, klen: usize, vlen: usize) {
        eprintln!("Starting {kind}: key={klen}, value={vlen}");
        let db = Database::builder().set_cache_size(16 * 1024 * 1024).create(&file).unwrap();
        let key = LargeInput::new(&format!("{file}-key"), klen, 0x42, true);
        let tx = db.begin_write().unwrap();
        if kind == "reserve" {
            { let mut t = tx.open_table(BYTES).unwrap();
              let mut g = t.insert_reserve(key.as_slice(), vlen.try_into().unwrap()).unwrap();
              g.as_mut().fill(0x6d);
            }
        } else {
            let value = LargeInput::new(&format!("{file}-value"), vlen, 0xb3, true);
            if kind == "multi" {
                let mut t = tx.open_multimap_table(MULTI).unwrap();
                t.insert(key.as_slice(), value.as_slice()).unwrap();
            } else {
                let mut t = tx.open_table(BYTES).unwrap();
                // Replacement, as well as insertion, accepts the boundary.
                t.insert(key.as_slice(), &b""[..]).unwrap();
                t.insert(key.as_slice(), value.as_slice()).unwrap();
            }
        }
        tx.commit().unwrap();
        let tx = db.begin_read().unwrap();
        if kind == "multi" {
            let t = tx.open_multimap_table(MULTI).unwrap();
            {
                let mut rows = t.get(key.as_slice()).unwrap();
                let got = rows.next().unwrap().unwrap();
                check_sized_data(got.value(), vlen, 0xb3);
                assert!(rows.next().is_none());
            }
            let (k, mut vs) = t.iter().unwrap().next().unwrap().unwrap();
            assert_eq!(k.value(), key.as_slice());
            check_sized_data(vs.next().unwrap().unwrap().value(), vlen, 0xb3);
        } else {
            let t = tx.open_table(BYTES).unwrap();
            {
                let got = t.get(key.as_slice()).unwrap().unwrap();
                if kind == "reserve" { check_reserved(got.value(), vlen); }
                else { check_sized_data(got.value(), vlen, 0xb3); }
            }
            let (k, _) = t.iter().unwrap().next().unwrap().unwrap();
            assert_eq!(k.value(), key.as_slice());
        }
        drop(tx); drop(db); std::fs::remove_file(file).unwrap();
        eprintln!("Accepted {kind}: key={klen}, value={vlen}");
}
// Reversible byte values with caller-defined key equality by the leading byte.
// This lets an oversized replacement target the same logical record while
// every supplied slice still has its real, fully initialized representation.
#[derive(Debug)]
struct LeadingKey;
impl Value for LeadingKey {
    type SelfType<'a> = &'a [u8]; type AsBytes<'a> = &'a [u8];
    fn fixed_width() -> Option<usize> { None }
    fn from_bytes<'a>(b: &'a [u8]) -> &'a [u8] where Self: 'a { b }
    fn as_bytes<'a, 'b: 'a>(v: &'a &'b [u8]) -> &'a [u8] where Self: 'b { v }
    fn type_name() -> TypeName { TypeName::new("acceptance.leading-byte") }
}
impl MutInPlaceValue for LeadingKey {
    type BaseRefType = [u8];
    fn initialize(_data: &mut [u8]) {}
    fn from_bytes_mut(data: &mut [u8]) -> &mut [u8] { data }
}
impl Key for LeadingKey {
    fn compare(a: &[u8], b: &[u8]) -> Ordering { a.first().cmp(&b.first()) }
}
const LEADING: TableDefinition<LeadingKey, LeadingKey> = TableDefinition::new("leading");
const LEADING_MULTI: MultimapTableDefinition<LeadingKey, LeadingKey> = MultimapTableDefinition::new("leading_multi");
fn too_large<T>(r: Result<T, StorageError>) {
    match r {
        Err(StorageError::ValueTooLarge(_)) => (),
        Err(e) => panic!("Expected oversized-data error, got {e:?}"),
        Ok(_) => panic!("Oversized operation unexpectedly succeeded"),
    }
}
fn oversized(path: &str) {
    let db = Database::builder().set_cache_size(16 * 1024 * 1024).create(path).unwrap();
    let tx = db.begin_write().unwrap();
    {
        let mut t = tx.open_table(LEADING).unwrap();
        t.insert(&b"k"[..], &b"original-content"[..]).unwrap();
        // Individual key and value overflow, then combined-only overflow.
        for (klen, vlen) in [(1, INDIVIDUAL+1), (INDIVIDUAL+1, 1), (PAIR-INDIVIDUAL+1, INDIVIDUAL)] {
            let key = LargeInput::new(&format!("{path}-key"), klen, b'k', false);
            let value = LargeInput::new(&format!("{path}-value"), vlen, 0x57, true);
            too_large(t.insert(key.as_slice(), value.as_slice()));
            assert_eq!(t.get(&b"k"[..]).unwrap().unwrap().value(), b"original-content");
            if klen > INDIVIDUAL { too_large(t.entry(key.as_slice())); }
            if klen <= INDIVIDUAL {
                // Guards use the stored key's actual representation length.
                t.remove(&b"k"[..]).unwrap();
                t.insert(key.as_slice(), &b"original-content"[..]).unwrap();
                { let mut g = t.get_mut(key.as_slice()).unwrap().unwrap(); too_large(g.insert(value.as_slice())); }
                assert_eq!(t.get(&b"k"[..]).unwrap().unwrap().value(), b"original-content");
                too_large(t.entry(key.as_slice()).and_then(|e| e.and_modify(|g| g.insert(value.as_slice()))));
            }
            assert_eq!(t.get(&b"k"[..]).unwrap().unwrap().value(), b"original-content");
            too_large(t.insert_reserve(key.as_slice(), vlen.try_into().unwrap()));
            assert_eq!(t.get(&b"k"[..]).unwrap().unwrap().value(), b"original-content");
            let mut m = tx.open_multimap_table(LEADING_MULTI).unwrap();
            m.insert(&b"k"[..], &b"original-association"[..]).unwrap();
            too_large(m.insert(key.as_slice(), value.as_slice()));
            let rows: Vec<_> = m.get(&b"k"[..]).unwrap().map(|v| v.unwrap().value().to_vec()).collect();
            assert_eq!(rows, vec![b"original-association".to_vec()]);
        }
    }
    tx.commit().unwrap();
    let tx = db.begin_read().unwrap();
    assert_eq!(tx.open_table(LEADING).unwrap().get(&b"k"[..]).unwrap().unwrap().value(), b"original-content");
}
'''
