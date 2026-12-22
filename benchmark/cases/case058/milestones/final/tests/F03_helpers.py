# feature: F03
"""Lifecycle consumer; reuse F01's schema and identity observation support."""
from _helpers import ProbeBuilder, temporary_directory
from F01_helpers import SOURCE as SCHEMA_SOURCE

LIFECYCLE_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
use product::{IndexReader, ReloadPolicy, VelnoraError};
use product::query::AllQuery;
use std::io::{BufRead, Write};
fn lifecycle_schema()->Schema {
 let mut b=Schema::builder();
 b.add_u64_field("key",INDEXED|STORED);
 b.add_text_field("category",STRING|STORED);
 b.add_i64_field("priority",FAST|STORED);
 b.build()
}
fn fields(i:&Index)->(Field,Field){let s=i.schema();(s.get_field("key").unwrap(),s.get_field("category").unwrap())}
fn manual(i:&Index)->IndexReader {i.reader_builder().reload_policy(ReloadPolicy::Manual).try_into().unwrap()}
fn add(w:&IndexWriter,id:Field,f:Field,n:u64,text:&str){let mut d=VelnoraDocument::new();d.add_u64(id,n);d.add_text(f,text);w.add_document(d).unwrap();}
fn all(s:&Searcher,id:Field)->Vec<u64>{identities(s,id,&AllQuery)}
fn category(s:&Searcher,id:Field,f:Field,text:&str)->Vec<u64>{identities(s,id,&tq(Term::from_field_text(f,text)))}
fn seed(i:&Index){let (id,f)=fields(i);let mut w:IndexWriter=i.writer(50_000_000).unwrap();add(&w,id,f,11,"cedar");add(&w,id,f,29,"birch");add(&w,id,f,37,"cedar");w.commit().unwrap();}
fn opened(path:&str,text:&str)->J {
 let i=Index::open_in_dir(path).unwrap();let (id,f)=fields(&i);let r=manual(&i);
 json!({"schema":i.schema(),"all":all(&r.searcher(),id),"matching":category(&r.searcher(),id,f,text)})
}
fn persisted_values(path:&str)->J {
 let i=Index::open_in_dir(path).unwrap();let (id,category_field)=fields(&i);
 let priority=i.schema().get_field("priority").unwrap();let r=manual(&i);let s=r.searcher();
 // FP-03.06: the reopened key remains an indexed unsigned field.
 assert_eq!(identities(&s,id,&tq(Term::from_field_u64(id,97))),vec![97]);
 let c=TopDocs::with_limit(100).order_by_fast_field::<i64>("priority",product::Order::Asc);
 let mut out:Vec<_>=s.search(&AllQuery,&c).unwrap().into_iter().map(|(v,a)|{
 let d=s.doc::<VelnoraDocument>(a).unwrap();
 let key=d.get_first(id).unwrap().as_u64().unwrap();
 let categories:Vec<String>=d.get_all(category_field).map(|v|v.as_str().unwrap().to_owned()).collect();
 (key,v,values(&d,priority),categories)
 }).collect();out.sort_by_key(|row|row.0);json!(out)
}
fn lifecycle_snapshots(){
 let i=Index::create_in_ram(lifecycle_schema());let (id,f)=fields(&i);let r=manual(&i);let empty=r.searcher();
 let mut w:IndexWriter=i.writer(50_000_000).unwrap();add(&w,id,f,8,"old");w.commit().unwrap();r.reload().unwrap();let first=r.searcher();assert_eq!(all(&first,id),vec![8]);
 w.delete_term(Term::from_field_text(f,"old"));add(&w,id,f,21,"new");w.commit().unwrap();r.reload().unwrap();let second=r.searcher();
 assert_eq!(all(&second,id),vec![21]);assert_eq!(category(&second,id,f,"new"),vec![21]);
 assert_eq!(all(&first,id),vec![8]);assert_eq!(category(&first,id,f,"old"),vec![8]);assert_eq!(all(&empty,id),Vec::<u64>::new());
 add(&w,id,f,34,"third");w.commit().unwrap();r.reload().unwrap();assert_eq!(all(&r.searcher(),id),vec![21,34]);assert_eq!(all(&second,id),vec![21]);assert_eq!(all(&first,id),vec![8]);
}
fn lifecycle_delete(){
 let i=Index::create_in_ram(lifecycle_schema());seed(&i);let (id,f)=fields(&i);let r=manual(&i);assert_eq!(category(&r.searcher(),id,f,"cedar"),vec![11,37]);
 let mut w:IndexWriter=i.writer(50_000_000).unwrap();
 // Matches in earlier commits and the current batch must all be deleted.
 add(&w,id,f,41,"cedar");w.delete_term(Term::from_field_text(f,"cedar"));add(&w,id,f,53,"cedar");w.commit().unwrap();r.reload().unwrap();
 assert_eq!(all(&r.searcher(),id),vec![29,53]);assert_eq!(category(&r.searcher(),id,f,"cedar"),vec![53]);assert_eq!(category(&r.searcher(),id,f,"birch"),vec![29]);
 w.delete_term(Term::from_field_text(f,"cedar"));w.commit().unwrap();r.reload().unwrap();assert_eq!(all(&r.searcher(),id),vec![29]);
}
fn lifecycle_rollback(){
 let i=Index::create_in_ram(lifecycle_schema());seed(&i);let (id,f)=fields(&i);let r=manual(&i);let mut w:IndexWriter=i.writer(50_000_000).unwrap();
 w.delete_term(Term::from_field_text(f,"cedar"));add(&w,id,f,61,"pending");
 // FP-03.02: a newly captured state still contains only committed documents.
 let pending_reader=manual(&i);let pending_snapshot=pending_reader.searcher();
 assert_eq!(all(&pending_snapshot,id),vec![11,29,37]);
 assert_eq!(category(&pending_snapshot,id,f,"cedar"),vec![11,37]);
 assert_eq!(category(&pending_snapshot,id,f,"pending"),Vec::<u64>::new());
 w.rollback().unwrap();r.reload().unwrap();assert_eq!(all(&r.searcher(),id),vec![11,29,37]);
 add(&w,id,f,72,"fresh");w.commit().unwrap();r.reload().unwrap();assert_eq!(all(&r.searcher(),id),vec![11,29,37,72]);assert_eq!(category(&r.searcher(),id,f,"pending"),Vec::<u64>::new());assert_eq!(category(&r.searcher(),id,f,"fresh"),vec![72]);assert_eq!(category(&r.searcher(),id,f,"cedar"),vec![11,37]);
}
fn lifecycle_writer_result(i:&Index)->J {
 let (id,f)=fields(i);
 match i.writer::<VelnoraDocument>(50_000_000){
 Err(VelnoraError::LockFailure(product::directory::error::LockError::LockBusy,_))=>json!({"writer":"busy"}),
 Err(e)=>panic!("unexpected writer error: {e:?}"),
 Ok(mut w)=>{add(&w,id,f,83,"acquired");w.commit().unwrap();let r=manual(&i);json!({"writer":"acquired","all":all(&r.searcher(),id),"matching":category(&r.searcher(),id,f,"acquired")})}
 }
}
fn emit(v:J){println!("{v}");std::io::stdout().flush().unwrap();}
fn main(){
 let stdin=std::io::stdin();let mut lines=stdin.lock().lines();
 let req:J=serde_json::from_str(&lines.next().unwrap().unwrap()).unwrap();let p=&req["payload"];
 let op=req["operation"].as_str().unwrap();
 let result=match op {
 "ram"=>{let i=Index::create_in_ram(lifecycle_schema());seed(&i);let(id,f)=fields(&i);let r=manual(&i);json!({"all":all(&r.searcher(),id),"matching":category(&r.searcher(),id,f,"cedar")})},
 "create"=>{let i=Index::create_in_dir(p["path"].as_str().unwrap(),lifecycle_schema()).unwrap();seed(&i);json!({"schema":i.schema()})},
 "open"=>opened(p["path"].as_str().unwrap(),p["term"].as_str().unwrap()),
 "schema_write"=>{let i=Index::open_in_dir(p["path"].as_str().unwrap()).unwrap();
 let d=VelnoraDocument::parse_json(&i.schema(),&p["document"].to_string()).unwrap();
 let mut w:IndexWriter=i.writer(50_000_000).unwrap();w.add_document(d).unwrap();w.commit().unwrap();json!({"written":true})},
 "schema_values"=>persisted_values(p["path"].as_str().unwrap()),
 "snapshots"=>{lifecycle_snapshots();json!({"checked":true})},
 "delete"=>{lifecycle_delete();json!({"checked":true})},
 "rollback"=>{lifecycle_rollback();json!({"checked":true})},
 "compete"=>{let i=Index::open_in_dir(p["path"].as_str().unwrap()).unwrap();emit(lifecycle_writer_result(&i));let retry:J=serde_json::from_str(&lines.next().unwrap().unwrap()).unwrap();assert_eq!(retry["operation"],"retry");emit(lifecycle_writer_result(&i));return;},
 "hold"=>{let i=Index::open_in_dir(p["path"].as_str().unwrap()).unwrap();let w:IndexWriter=i.writer(50_000_000).unwrap();emit(json!({"ready":true}));let release:J=serde_json::from_str(&lines.next().unwrap().unwrap()).unwrap();assert_eq!(release["operation"],"release");drop(w);emit(json!({"released":true}));return;},
 "missing"=>{match Index::open_in_dir(p["path"].as_str().unwrap()){
 Err(VelnoraError::OpenReadError(product::directory::error::OpenReadError::FileDoesNotExist(_)))=>json!({"open":"missing"}),
 Err(e)=>panic!("unexpected open error: {e:?}"),Ok(_)=>json!({"open":"success"})}},
 _=>panic!("unknown operation")};emit(result);
}
'''
