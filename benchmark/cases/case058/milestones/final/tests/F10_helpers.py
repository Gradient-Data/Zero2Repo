# feature: F10
"""Strict parser and complete search consumer; shared indexing comes from F01."""
from _helpers import ProbeBuilder
from F01_helpers import SOURCE as SCHEMA_SOURCE

QUERY_LANGUAGE_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
use product::query::{QueryParser,QueryParserError};
fn parser_error(e:QueryParserError)->J {
 use QueryParserError::*;
 let name=match e {
 SyntaxError(_)=>"SyntaxError",UnsupportedQuery(_)=>"UnsupportedQuery",
 FieldDoesNotExist(_)=>"FieldDoesNotExist",ExpectedInt(_)=>"ExpectedInt",
 ExpectedBase64(_)=>"ExpectedBase64",ExpectedFloat(_)=>"ExpectedFloat",
 ExpectedBool(_)=>"ExpectedBool",AllButQueryForbidden=>"AllButQueryForbidden",
 NoDefaultFieldDeclared=>"NoDefaultFieldDeclared",FieldNotIndexed(_)=>"FieldNotIndexed",
 FieldDoesNotHavePositionsIndexed(_)=>"FieldDoesNotHavePositionsIndexed",
 RangeMustNotHavePhrase=>"RangeMustNotHavePhrase",DateFormatError(_)=>"DateFormatError",
 FacetFormatError(_)=>"FacetFormatError",IpFormatError(_)=>"IpFormatError",
 other=>panic!("unexpected parser error {other:?}")};json!({"error":name})
}
fn f10_run(p:&J)->J {
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);
 for name in ["a","b"] {b.add_text_field(name,TEXT|FAST);}
 b.add_text_field("raw",STRING|FAST);
 b.add_text_field("text",TEXT);
 b.add_text_field("hidden",STORED);
 b.add_text_field("no_positions",TextOptions::default().set_indexing_options(TextFieldIndexing::default().set_tokenizer("default").set_index_option(IndexRecordOption::WithFreqs)));
 b.add_i64_field("i",INDEXED|FAST);b.add_u64_field("u",INDEXED|FAST);
 b.add_f64_field("f",INDEXED|FAST);b.add_bool_field("flag",INDEXED|FAST);
 let date=b.add_date_field("date",DateOptions::default().set_indexed().set_fast().set_precision(DateTimePrecision::Nanoseconds));
 b.add_ip_addr_field("ip",INDEXED|FAST);b.add_bytes_field("bytes",INDEXED);
 b.add_facet_field("facet",FacetOptions::default());
 for name in ["j","k"] {b.add_json_field(name,TEXT|FAST);}
 let schema=b.build();
 let docs=p["docs"].as_array().unwrap().iter().enumerate().map(|(n,row)|{
 let mut row=row.clone();row["id"]=json!(n);
 let nanos=row.as_object_mut().unwrap().remove("nanos");
 let mut d=VelnoraDocument::parse_json(&schema,&row.to_string()).unwrap();
 if let Some(ns)=nanos {d.add_date(date,DateTime::from_timestamp_nanos(ns.as_i64().unwrap()));}d
 }).collect();
 let (index,s)=indexed(schema.clone(),docs);
 json!(p["queries"].as_array().unwrap().iter().map(|spec|{
 let defaults=spec["defaults"].as_array().map(|a|a.iter().map(|n|schema.get_field(n.as_str().unwrap()).unwrap()).collect()).unwrap_or(vec![schema.get_field("a").unwrap()]);
 let mut parser=QueryParser::for_index(&index,defaults);
 if spec["conjunction"]==true {parser.set_conjunction_by_default();}
 match parser.parse_query(spec["q"].as_str().unwrap()) {
 Err(e)=>parser_error(e),Ok(q)=>{
 let result=(||->product::Result<Vec<(u64,f32)>> {
 let mut hits=vec![];
 for (score,addr) in s.search(q.as_ref(),&TopDocs::with_limit(100).order_by_score())? {
 hits.push((s.doc::<VelnoraDocument>(addr)?.get_first(id).unwrap().as_u64().unwrap(),score));
 }hits.sort_by_key(|h|h.0);Ok(hits)})();
 match result {Ok(hits)=>json!({"hits":hits}),Err(e)=>panic!("unexpected search failure: {e:?}")}
 }
 }
 }).collect::<Vec<_>>())
}
fn main(){let mut text=String::new();std::io::stdin().read_to_string(&mut text).unwrap();let r:J=serde_json::from_str(&text).unwrap();println!("{}",f10_run(&r["payload"]));}
'''


def language_results(probe, docs, queries):
    """Return complete parser/search observations; never map probe failures to absence."""
    return probe.run_json(operation="query", payload={"docs": docs, "queries": [
        {"q": q} if isinstance(q, str) else q for q in queries]})


def language_ids(result):
    return [identity for identity, score in result["hits"]]
