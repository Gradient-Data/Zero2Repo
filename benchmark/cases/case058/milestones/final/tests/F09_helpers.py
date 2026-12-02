# feature: F09
"""Facet consumer using the earlier public indexing and identity helpers."""
from _helpers import ProbeBuilder
from F01_helpers import SOURCE as SCHEMA_SOURCE

FACET_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
use product::collector::FacetCollector;
use product::query::AllQuery;
fn facet_input(v:&J)->Facet {
 if let Some(s)=v.as_str() { Facet::from_text(&s).unwrap() }
 else { Facet::from_path(v.as_array().unwrap().iter().map(|s|s.as_str().unwrap())) }
}
fn main() {
 let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();
 let req:J=serde_json::from_str(&input).unwrap();let p=&req["payload"];
 if req["operation"]=="parse" {
   let parsed:Vec<J>=p.as_array().unwrap().iter().map(|v| {
     if v.is_array() {let f=facet_input(v);return json!({"path":f.to_path(),"root":f.is_root()});}
     match Facet::from_text(&v.as_str().unwrap()) {
       Ok(f)=>json!({"path":f.to_path(),"root":f.is_root()}),
       Err(FacetParseError::FacetParseError(_))=>json!({"error":"FacetParseError"}),
       Err(_)=>panic!("unexpected facet parse error")
     }
   }).collect();
   println!("{}",json!({"parsed":parsed,"root":Facet::root().is_root()}));return;
 }
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);
 let f=b.add_facet_field("category",FacetOptions::default());
 let group=b.add_text_field("group",STRING);let schema=b.build();
 let docs=p["docs"].as_array().unwrap().iter().enumerate().map(|(i,row)|{
   let mut d=VelnoraDocument::new();d.add_u64(id,i as u64);
   d.add_text(group,row["group"].as_str().unwrap_or("selected"));
   for v in row["facets"].as_array().unwrap() {d.add_facet(f,facet_input(v));}d
 }).collect();
 let (_index,s)=indexed(schema,docs);
 let searches:Vec<J>=p["search"].as_array().unwrap().iter().map(|v|{
   let facet=if v.is_null(){Facet::root()}else{facet_input(v)};
   json!(identities(&s,id,&tq(Term::from_facet(f,&facet))))
 }).collect();
 let counts:Vec<J>=p["collect"].as_array().unwrap().iter().map(|v|{
   let parents:Vec<Facet>=if let Some(ps)=v["parents"].as_array(){ps.iter().map(facet_input).collect()}else{vec![facet_input(&v["parent"])]};
   let mut c=FacetCollector::for_field("category");
   for parent in &parents {c.add_facet(parent.clone());}
   let q:Box<dyn Query>=if v["group"].is_string(){Box::new(tq(Term::from_field_text(group,v["group"].as_str().unwrap())))}else{Box::new(AllQuery)};
   let result=s.search(&*q,&c).unwrap();
   let groups:Vec<J>=parents.into_iter().map(|parent|json!(result.get(parent).map(|(child,n)|json!({"path":child.to_path(),"count":n})).collect::<Vec<_>>())).collect();
   if v["parents"].is_array(){json!(groups)}else{groups.into_iter().next().unwrap()}
 }).collect();println!("{}",json!({"search":searches,"counts":counts}));
}
'''


def facet_run(probe, docs, *, search=(), collect=()):
    return probe.run_json(operation="index", payload={"docs": docs, "search": search, "collect": collect})


def child_counts(rows):
    """Read full component paths, rejecting duplicate child output entries."""
    result = {tuple(row["path"]): row["count"] for row in rows}
    assert len(result) == len(rows), "duplicate child paths"
    return result
