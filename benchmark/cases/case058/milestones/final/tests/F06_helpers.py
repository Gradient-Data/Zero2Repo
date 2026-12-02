# feature: F06
"""Public ranked-search consumer; the transport and index fixture are reused."""
from _helpers import ProbeBuilder
from F01_helpers import SOURCE as SCHEMA_SOURCE

RANK_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
use product::query::{AllQuery, BoostQuery};
use product::Order;
fn scored_term(f:Field, text:&str)->Box<dyn Query> {
 Box::new(TermQuery::new(Term::from_field_text(f,text),IndexRecordOption::WithFreqs))
}
fn ranked(s:&Searcher,id:Field,q:&dyn Query,limit:usize,offset:usize)->J {
 json!(s.search(q,&TopDocs::with_limit(limit).and_offset(offset).order_by_score()).unwrap()
 .into_iter().map(|(v,a)|{let d=s.doc::<VelnoraDocument>(a).unwrap();
 json!({"id":d.get_first(id).unwrap().as_u64().unwrap(),"score":v})}).collect::<Vec<_>>())
}
fn scores(p:&J)->J {
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);let text=b.add_text_field("text",TEXT);
 let docs=p["docs"].as_array().unwrap().iter().enumerate().map(|(n,t)|{
 let mut d=VelnoraDocument::new();d.add_u64(id,n as u64);d.add_text(text,t.as_str().unwrap());d}).collect();
 let (_,s)=indexed(b.build(),docs);
 if let Some(terms)=p["terms"].as_array(){
 let mut out=serde_json::Map::new();for t in terms {let name=t.as_str().unwrap();out.insert(name.into(),ranked(&s,id,&*scored_term(text,name),100,0));}return J::Object(out);}
 let q:Box<dyn Query>=match p["kind"].as_str().unwrap_or("term") {
 "boolean"=>Box::new(BooleanQuery::new(p["clauses"].as_array().unwrap().iter().map(|c|{
 let occur=if c["occur"]=="must" {Occur::Must}else{Occur::Should};
 let q=scored_term(text,c["term"].as_str().unwrap());
 (occur,Box::new(BoostQuery::new(q,c["boost"].as_f64().unwrap_or(1.0) as f32)) as Box<dyn Query>)}).collect())),
 _=>scored_term(text,p["term"].as_str().unwrap())};
 let q:Box<dyn Query>=if let Some(boost)=p["boost"].as_f64(){Box::new(BoostQuery::new(q,boost as f32))}else{q};
 let hits=ranked(&s,id,&*q,p["limit"].as_u64().unwrap_or(100) as usize,p["offset"].as_u64().unwrap_or(0) as usize);
 if let Some(terms)=p["with_terms"].as_array(){let mut out=serde_json::Map::new();for t in terms {let name=t.as_str().unwrap();out.insert(name.into(),ranked(&s,id,&*scored_term(text,name),100,0));}json!({"hits":hits,"terms":out})}else{hits}
}
fn numeric(p:&J)->J {
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);let note=b.add_text_field("note",STORED);
 let u=b.add_u64_field("u",FAST|STORED);let i=b.add_i64_field("i",FAST|STORED);let f=b.add_f64_field("f",FAST|STORED);
 let plain=b.add_u64_field("plain",STORED);
 let docs=p["docs"].as_array().unwrap().iter().enumerate().map(|(n,row)|{
 let mut d=VelnoraDocument::new();d.add_u64(id,n as u64);d.add_text(note,row["note"].as_str().unwrap());d.add_u64(plain,n as u64);
 for v in row["u"].as_array().unwrap(){d.add_u64(u,v.as_u64().unwrap());}
 for v in row["i"].as_array().unwrap(){d.add_i64(i,v.as_i64().unwrap());}
 for v in row["f"].as_array().unwrap(){d.add_f64(f,v.as_f64().unwrap());}d}).collect();
 let (_,s)=indexed(b.build(),docs);
 let field=p["field"].as_str().unwrap();let order=if p["asc"]==true {Order::Asc}else{Order::Desc};
 let top=TopDocs::with_limit(p["limit"].as_u64().unwrap_or(100) as usize).and_offset(p["offset"].as_u64().unwrap_or(0) as usize);
 macro_rules! run {($typ:ty)=>{{
 s.search(&AllQuery,&top.order_by_fast_field::<$typ>(field,order)).map(|hits|hits.into_iter().map(|(v,a)|{
 let d=s.doc::<VelnoraDocument>(a).unwrap();json!({"id":d.get_first(id).unwrap().as_u64().unwrap(),"sort":v,
 "note":d.get_first(note).unwrap().as_str().unwrap(),
 "stored":d.get_all(s.schema().get_field(field).unwrap()).map(|v|v.as_value().into()).collect::<Vec<OwnedValue>>()})}).collect::<Vec<_>>())
 }}}
 let result=match p["type"].as_str().unwrap(){"u64"=>run!(u64),"i64"=>run!(i64),"f64"=>run!(f64),_=>panic!("type")};
 match result {Ok(rows)=>json!({"ok":rows}),Err(product::VelnoraError::SchemaError(_))=>json!({"error":"SchemaError"}),
 Err(product::VelnoraError::FieldNotFound(_))=>json!({"error":"FieldNotFound"}),Err(product::VelnoraError::InvalidArgument(_))=>json!({"error":"InvalidArgument"}),Err(e)=>panic!("unexpected error: {e:?}")}
}
fn main(){let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();let r:J=serde_json::from_str(&input).unwrap();
 let out=match r["operation"].as_str().unwrap(){"scores"=>scores(&r["payload"]),"numeric"=>numeric(&r["payload"]),
 "zero"=>{
 let mut b=Schema::builder();let f=b.add_text_field("text",TEXT);let mut d=VelnoraDocument::new();d.add_text(f,"working");
 let (_,s)=indexed(b.build(),vec![d]);
 // FP-06.01 / TopDocs: capture both eager and deferred refusal, not setup.
 json!({"panicked":std::panic::catch_unwind(std::panic::AssertUnwindSafe(||s.search(&AllQuery,&TopDocs::with_limit(0).order_by_score()))).is_err()})
 },_=>panic!("operation")};println!("{out}");}
'''
