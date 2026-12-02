# feature: F08
"""Range, set and existence consumers sharing the earlier index fixture."""
from _helpers import ProbeBuilder
from F01_helpers import SOURCE as SCHEMA_SOURCE

RANGE_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
use product::query::{RangeQuery,TermSetQuery,ExistsQuery};
use std::ops::Bound;
fn term(f:Field,k:&str,v:&J,path:Option<&str>)->Term {
 if let Some(p)=path {
  let mut t=Term::from_field_json_path(f,p,false);
  match k {"i"=>t.append_type_and_fast_value(v.as_i64().unwrap()),
   "u"=>t.append_type_and_fast_value(v.as_u64().unwrap()),
   "f"=>t.append_type_and_fast_value(v.as_f64().unwrap()),
   "bool"=>t.append_type_and_fast_value(v.as_bool().unwrap()),
   "text"=>t.append_type_and_str(v.as_str().unwrap()),
   "date"=>t.append_type_and_fast_value(DateTime::from_timestamp_secs(v.as_i64().unwrap())),_=>panic!("kind")};return t;
 }
 match k {"i"=>Term::from_field_i64(f,v.as_i64().unwrap()),"u"=>Term::from_field_u64(f,v.as_u64().unwrap()),
 "f"=>Term::from_field_f64(f,v.as_f64().unwrap()),"bool"=>Term::from_field_bool(f,v.as_bool().unwrap()),
 "text"=>Term::from_field_text(f,v.as_str().unwrap()),"date"=>Term::from_field_date(f,DateTime::from_timestamp_secs(v.as_i64().unwrap())),
 "ip"=>{let s=v.as_str().unwrap();let ip=s.parse::<Ipv6Addr>().unwrap_or_else(|_|s.parse::<Ipv4Addr>().unwrap().to_ipv6_mapped());Term::from_field_ip_addr(f,ip)},
 "bytes"=>Term::from_field_bytes(f,&v.as_array().unwrap().iter().map(|x|x.as_u64().unwrap() as u8).collect::<Vec<_>>()),_=>panic!("kind")}
}
fn observe(s:&Searcher,id:Field,q:&dyn Query)->J {
 // Search and full result consumption share one Result; unexpected errors fail.
 let result:product::Result<Vec<u64>>=(||{
  let hits=s.search(q,&TopDocs::with_limit(100).order_by_score())?;
  let mut ids=vec![];for (_,a) in hits {ids.push(s.doc::<VelnoraDocument>(a)?.get_first(id).unwrap().as_u64().unwrap());}ids.sort();Ok(ids)
 })();
 match result {Ok(ids)=>json!({"ids":ids}),Err(product::VelnoraError::InvalidArgument(_))=>json!({"error":"InvalidArgument"}),
 Err(product::VelnoraError::FieldNotFound(_))=>json!({"error":"FieldNotFound"}),Err(product::VelnoraError::SchemaError(_))=>json!({"error":"SchemaError"}),Err(e)=>panic!("unexpected {e:?}")}
}
fn run(p:&J)->J {
 let k=p["kind"].as_str().unwrap();let mode=p["mode"].as_str().unwrap();let fast=p["fast"].as_bool().unwrap_or(false);
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);
 let n=if fast {NumericOptions::default().set_fast()}else{NumericOptions::default().set_indexed()};
 let f=match k {"i"=>b.add_i64_field("v",n),"u"=>b.add_u64_field("v",n),"f"=>b.add_f64_field("v",n),"bool"=>b.add_bool_field("v",n),
 "text"=>b.add_text_field("v",if fast {TextOptions::default().set_fast("raw")}else{TextOptions::from(STRING)}),
 "date"=>b.add_date_field("v",if fast {DateOptions::default().set_fast()}else{DateOptions::default().set_indexed()}),
 "ip"=>b.add_ip_addr_field("v",if fast {IpAddrOptions::default().set_fast()}else{IpAddrOptions::default().set_indexed()}),
 "bytes"=>b.add_bytes_field("v",if fast {BytesOptions::default().set_fast()}else{BytesOptions::default().set_indexed()}),
 "json"=>b.add_json_field("v",if fast {JsonObjectOptions::from(STRING).set_fast("raw")}else{JsonObjectOptions::from(STRING)}),_=>panic!("kind")};
 let schema=b.build();let docs=p["docs"].as_array().unwrap().iter().enumerate().map(|(i,v)| {
  let mut row=json!({"id":i});if !v.is_null(){row["v"]=v.clone();}
  VelnoraDocument::parse_json(&schema,&row.to_string()).unwrap()
 }).collect();let (_,s)=indexed(schema,docs);
 json!(p["queries"].as_array().unwrap().iter().map(|spec|{
  if mode=="exists" {return observe(&s,id,&ExistsQuery::new(spec["field"].as_str().unwrap().into(),spec["desc"].as_bool().unwrap()));}
  let typ=spec["type"].as_str().unwrap_or(k);let path=spec["path"].as_str();
  if mode=="set" {let terms=spec["members"].as_array().unwrap().iter().map(|v|term(f,typ,v,path));return observe(&s,id,&TermSetQuery::new(terms));}
  let bound=|name:&str| {let x=&spec[name];if x.is_null(){Bound::Unbounded}else{let t=term(f,typ,&x[0],path);if x[1].as_bool().unwrap(){Bound::Included(t)}else{Bound::Excluded(t)}}};
  observe(&s,id,&RangeQuery::new(bound("lo"),bound("hi")))
 }).collect::<Vec<_>>())
}
fn main(){let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();let r:J=serde_json::from_str(&input).unwrap();println!("{}",run(&r["payload"]));}
'''


import base64
from datetime import datetime, timezone

def run_selection(probe, kind, docs, queries, *, fast=False, mode="range"):
    return probe.run_json(operation="selection", payload={
        "kind": kind, "fast": fast, "mode": mode, "docs": docs, "queries": queries})


def check_ordered_ranges(probe, kind, values, fast):
    # Ordered distinct values, with a multi-value document crossing the lower end.
    a, b, c, d = values
    docs = [a, b, c, d, [a, c], None]
    if kind == "date":
        def date(v):
            return datetime.fromtimestamp(v, timezone.utc).isoformat().replace("+00:00", "Z")
        docs = [date(a), date(b), date(c), date(d), [date(a), date(c)], None]
    if kind == "bytes":
        def encoded(v):
            return base64.b64encode(bytes(v)).decode("ascii")
        docs = [encoded(a), encoded(b), encoded(c), encoded(d), [encoded(a), encoded(c)], None]
    queries = [
        {"lo": [b, True], "hi": [c, True]},
        {"lo": [b, False], "hi": [c, True]},
        {"lo": [b, True], "hi": [c, False]},
        {"lo": [b, False], "hi": [c, False]},
        {"hi": [b, True]}, {"lo": [c, False]},
        {"lo": [c, True], "hi": [c, True]}]
    assert run_selection(probe, kind, docs, queries, fast=fast) == [
        {"ids": ids} for ids in [[1, 2, 4], [2, 4], [1], [], [0, 1, 4], [3], [2, 4]]]


