type Composite<'a> = Vec<Option<&'a str>>;
fn payload(k: u64) -> (Vec<Option<String>>, [String; 2]) {
    (vec![None, Some(String::new()), Some(format!("row-{k}-{}", "x".repeat(250 + k as usize % 17)))],
     [format!("left-{k}"), "y".repeat(k as usize % 11)])
}
fn check_composites(db: &velnora2_6::Database) {
    use velnora2_6::{ReadableTable, ReadableTableMetadata};
    let tx = db.begin_read().unwrap();
    let table = tx.open_table(velnora2_6::TableDefinition::<u64, Composite>::new("composites")).unwrap();
    let actual: Vec<_> = table.iter().unwrap().map(|r| {
        let (k,v) = r.unwrap(); let v = v.value();
        (k.value(), v.into_iter().map(|v| v.map(str::to_owned)).collect::<Vec<_>>())
    }).collect();
    let expected: Vec<_> = (0..192u64).map(|k| (k,payload(k).0)).collect();
    assert_eq!(actual, expected);
    let arrays = tx.open_table(velnora2_6::TableDefinition::<u64,[&str;2]>::new("text arrays")).unwrap();
    let actual: Vec<_> = arrays.iter().unwrap().map(|r| { let (k,v)=r.unwrap(); (k.value(),v.value().map(str::to_owned)) }).collect();
    assert_eq!(actual,(0..192u64).map(|k|(k,payload(k).1)).collect::<Vec<_>>());
    assert!(table.stats().unwrap().branch_pages() > 0, "historical writer did not produce branch pages");
}
fn main() {
    let directory = std::env::args().nth(1).unwrap();
    let path = std::path::Path::new(&directory).join("F18_historical-v3.velnora");
    let old = velnora2_6::Database::builder().create_with_file_format_v3(true).create(&path).unwrap();
    let def = velnora2_6::TableDefinition::<u64, &str>::new("records");
    let tx = old.begin_write().unwrap();
    { let mut t = tx.open_table(def).unwrap(); t.insert(1, "before").unwrap(); }
    macro_rules! write_old { ($ty:ty, $name:expr, $value:expr) => {{
        let mut t = tx.open_table(velnora2_6::TableDefinition::<u64, $ty>::new($name)).unwrap();
        t.insert(1, $value).unwrap();
    }} }
    write_old!(i64, "integer", -37);
    write_old!(f64, "float", 2.5);
    write_old!(&[u8], "bytes", &[0u8, 7, 255][..]);
    write_old!((), "empty", ());
    write_old!(Option<u32>, "optional", Some(42));
    write_old!([u8; 3], "array", [3, 5, 7]);
    write_old!((u32, bool), "tuple", (19, true));
    write_old!(Vec<u32>, "sequence", vec![2, 4, 8]);
    {
        let mut t = tx.open_table(velnora2_6::TableDefinition::<u64, Composite>::new("composites")).unwrap();
        for k in 0..192u64 {
            let value = payload(k);
            let borrowed = value.0.iter().map(|v| v.as_deref()).collect::<Vec<_>>();
            t.insert(k, borrowed).unwrap();
            tx.open_table(velnora2_6::TableDefinition::<u64, [&str;2]>::new("text arrays")).unwrap()
                .insert(k, [value.1[0].as_str(), value.1[1].as_str()]).unwrap();
        }
    }
    tx.commit().unwrap(); check_composites(&old);
    let tx = old.begin_write().unwrap(); let id = tx.persistent_savepoint().unwrap(); tx.commit().unwrap();
    let tx = old.begin_write().unwrap();
    { let mut t = tx.open_table(def).unwrap(); t.insert(1, "after").unwrap(); }
    tx.commit().unwrap(); drop(old);
    let old = velnora2_6::Database::open(&path).unwrap(); check_composites(&old); drop(old);
    println!("persistent savepoint id: {id}");
    for v3 in [false, true] {
        let path = std::path::Path::new(&directory).join(if v3 { "F18_control-v3.velnora" } else { "F18_version-two.velnora" });
        let old = velnora2_6::Database::builder().create_with_file_format_v3(v3).create(path).unwrap();
        let tx = old.begin_write().unwrap();
        { let mut t = tx.open_table(velnora2_6::TableDefinition::<u64, u64>::new("records")).unwrap();
          t.insert(5, 91).unwrap(); }
        tx.commit().unwrap(); drop(old);
    }
    println!("historical fixture generation and independent checks complete");
}
