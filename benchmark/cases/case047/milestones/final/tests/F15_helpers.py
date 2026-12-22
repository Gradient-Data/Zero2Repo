# feature: F15
"""Storage-report callers using the existing caller-owned raw representation."""

from contextlib import contextmanager
from F02_helpers import f02_project, f02_build
from F05_helpers import F05_CATALOG
from _helpers import run_command

# Reuse the earlier caller's Value/Key implementation, without its scenarios.
F15_RAW = F05_CATALOG[F05_CATALOG.index("#[derive(Debug)]\nstruct F05RawBytes;"):].split("fn inspection(", 1)[0]
F15_SOURCE = r'''
use velnora::{Database, ReadableDatabase, ReadableTable, ReadableMultimapTable,
    ReadableTableMetadata, TableDefinition, MultimapTableDefinition, Value, Key, TypeName};
use std::cmp::Ordering;
use std::collections::BTreeMap;
''' + F15_RAW + r'''
type Model = BTreeMap<Vec<u8>, Vec<u8>>;
const A: TableDefinition<F05RawBytes, F05RawBytes> = TableDefinition::new("first");
const B: TableDefinition<F05RawBytes, F05RawBytes> = TableDefinition::new("second");
const C: TableDefinition<F05RawBytes, F05RawBytes> = TableDefinition::new("third");
const M: MultimapTableDefinition<F05RawBytes, F05RawBytes> = MultimapTableDefinition::new("multi");
fn bytes(model: &Model) -> u64 {
    model.iter().map(|(k,v)| (k.len()+v.len()) as u64).sum()
}
fn check(t: &(impl ReadableTable<F05RawBytes, F05RawBytes> + ReadableTableMetadata), model: &Model) {
    let rows: Model = t.iter().unwrap().map(|row| {
        let (k,v)=row.unwrap(); (k.value().to_vec(),v.value().to_vec())
    }).collect();
    assert_eq!(&rows, model);
    let stats=t.stats().unwrap();
    assert_eq!(stats.stored_bytes(), bytes(model), "table user bytes");
}
fn put(t: &mut velnora::Table<F05RawBytes,F05RawBytes>, model: &mut Model, k: Vec<u8>, v: Vec<u8>) {
    t.insert(k.as_slice(),v.as_slice()).unwrap(); model.insert(k,v);
}
fn table_view(db: &Database) {
    let tx=db.begin_write().unwrap(); let mut model=Model::new();
    { let mut t=tx.open_table(A).unwrap(); check(&t,&model);
      for i in 0..96u16 {
          put(&mut t,&mut model,i.to_be_bytes().to_vec(),vec![(i%251) as u8; 123+i as usize*7]);
      }
      check(&t,&model);
    } tx.commit().unwrap();
    let old=db.begin_read().unwrap(); let old_table=old.open_table(A).unwrap();
    let old_model=model.clone(); check(&old_table,&old_model);
    let tx=db.begin_write().unwrap();
    { let mut t=tx.open_table(A).unwrap(); check(&t,&model);
      put(&mut t,&mut model,12u16.to_be_bytes().to_vec(),vec![0,255]); check(&t,&model);
      put(&mut t,&mut model,45u16.to_be_bytes().to_vec(),vec![71; 8193]); check(&t,&model);
      put(&mut t,&mut model,b"new variable key".to_vec(),b"new payload".to_vec()); check(&t,&model);
      for i in 0..23u16 { let key=i.to_be_bytes(); t.remove(key.as_slice()).unwrap(); model.remove(key.as_slice()); }
      check(&t,&model); check(&old_table,&old_model);
    } tx.commit().unwrap();
    check(&old_table,&old_model);
    let current=db.begin_read().unwrap(); check(&current.open_table(A).unwrap(),&model);
    let tx=db.begin_write().unwrap();
    { let mut t=tx.open_table(A).unwrap();
      for key in model.keys() { t.remove(key.as_slice()).unwrap(); }
      check(&t,&Model::new());
    } tx.abort().unwrap();
    check(&db.begin_read().unwrap().open_table(A).unwrap(),&model);
}
fn database_bytes(tx: &velnora::WriteTransaction, expected: u64) {
    let stats=tx.stats().unwrap(); assert_eq!(stats.stored_bytes(),expected,"database user bytes");
}
fn database_view(db: &Database) {
    let mut a=Model::new(); let mut b=Model::new(); let mut c=Model::new();
    let tx=db.begin_write().unwrap(); database_bytes(&tx,0);
    { let mut t=tx.open_table(A).unwrap(); put(&mut t,&mut a,b"alpha".to_vec(),vec![1; 501]); }
    database_bytes(&tx,bytes(&a));
    { let mut t=tx.open_table(B).unwrap(); put(&mut t,&mut b,b"b".to_vec(),vec![2; 10003]); }
    { let mut t=tx.open_table(C).unwrap(); put(&mut t,&mut c,b"third key".to_vec(),b"third value".to_vec()); }
    tx.open_table(TableDefinition::<F05RawBytes,F05RawBytes>::new("empty")).unwrap();
    database_bytes(&tx,bytes(&a)+bytes(&b)+bytes(&c)); tx.commit().unwrap();
    let mut tx=db.begin_write().unwrap(); database_bytes(&tx,bytes(&a)+bytes(&b)+bytes(&c));
    { let mut t=tx.open_table(A).unwrap(); put(&mut t,&mut a,b"alpha".to_vec(),vec![3; 7]);
      put(&mut t,&mut a,b"additional".to_vec(),vec![4; 197]); }
    { let mut t=tx.open_table(B).unwrap(); t.remove(&b"b"[..]).unwrap(); b.clear(); }
    database_bytes(&tx,bytes(&a)+bytes(&b)+bytes(&c));
    assert!(tx.delete_table(C).unwrap()); c.clear();
    database_bytes(&tx,bytes(&a)+bytes(&b)+bytes(&c)); tx.commit().unwrap();
    let read=db.begin_read().unwrap(); check(&read.open_table(A).unwrap(),&a); check(&read.open_table(B).unwrap(),&b);
    let tx=db.begin_write().unwrap(); database_bytes(&tx,bytes(&a)+bytes(&b)); tx.abort().unwrap();
}
fn multi_view(db: &Database) {
    let tx=db.begin_write().unwrap();
    { tx.open_table(A).unwrap().insert(&b"ordinary"[..],&b"kept bytes"[..]).unwrap(); }
    tx.open_multimap_table(M).unwrap(); tx.commit().unwrap();
    let tx=db.begin_write().unwrap();
    let mut table_before=tx.open_multimap_table(M).unwrap().stats().unwrap().stored_bytes();
    assert_eq!(table_before,0);
    let mut db_before=tx.stats().unwrap().stored_bytes();
    assert_eq!(db_before,(b"ordinary".len()+b"kept bytes".len()) as u64);
    let mut expected=Vec::new();
    for value in [vec![11; 31],vec![22; 257],vec![33; 4097]] {
        expected.push(value.clone()); expected.sort();
        let table_after;
        { let mut t=tx.open_multimap_table(M).unwrap();
          t.insert(&b"fixed key"[..],value.as_slice()).unwrap();
          let got=t.get(&b"fixed key"[..]).unwrap().map(|v|v.unwrap().value().to_vec()).collect::<Vec<_>>();
          assert_eq!(got,expected);
          table_after=t.stats().unwrap().stored_bytes(); assert!(table_after>table_before,"distinct values grow table user bytes");
        }
        let db_after=tx.stats().unwrap().stored_bytes(); assert!(db_after>db_before,"distinct values grow database user bytes");
        { let mut t=tx.open_multimap_table(M).unwrap();
          t.insert(&b"fixed key"[..],value.as_slice()).unwrap();
          assert_eq!(t.get(&b"fixed key"[..]).unwrap().map(|v|v.unwrap().value().to_vec()).collect::<Vec<_>>(),expected);
          table_before=t.stats().unwrap().stored_bytes();
        }
        db_before=tx.stats().unwrap().stored_bytes();
    }
    tx.commit().unwrap();
    let read=db.begin_read().unwrap(); let t=read.open_multimap_table(M).unwrap();
    assert_eq!(t.get(&b"fixed key"[..]).unwrap().map(|v|v.unwrap().value().to_vec()).collect::<Vec<_>>(),expected);
}
fn main() {
    let a:Vec<_>=std::env::args().collect(); let db=Database::create(&a[2]).unwrap();
    match a[1].as_str() { "table"=>table_view(&db),"database"=>database_view(&db),"multi"=>multi_view(&db),_=>panic!("unknown scenario") }
    println!("F15 caller completed");
}
'''


@contextmanager
def f15_caller():
    with f02_project({"src/main.rs": F15_SOURCE}) as (project, cargo):
        build = f02_build(project, cargo)
        diagnostics = "\n".join(m["message"]["rendered"] or m["message"]["message"]
                                for m in build.messages if m["reason"] == "compiler-message")
        assert build.process.returncode == 0, (build.process, diagnostics)
        yield build.executable("f02_storage_caller")


def f15_run(caller, scenario, path):
    result = run_command([caller, scenario, path])
    assert result.returncode == 0, result
    assert b"F15 caller completed" in result.stdout.splitlines(), result
