# feature: F07
"""Public phrase, fuzzy and regex consumer; transport/indexing reused from F01."""
from _helpers import ProbeBuilder
from F01_helpers import SOURCE as SCHEMA_SOURCE

TEXT_SEARCH_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
use product::query::{FuzzyTermQuery,RegexQuery};
fn f07_run(p:&J)->J {
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);
 let mode=p["mode"].as_str().unwrap();
 let opts=if mode=="phrase" {TEXT} else {STRING};
 let f=b.add_text_field("body",opts);
 let no=b.add_text_field("no_positions",TextOptions::default().set_indexing_options(TextFieldIndexing::default().set_tokenizer("default").set_index_option(IndexRecordOption::WithFreqs)));
 let n=b.add_u64_field("number",INDEXED);
 let docs=p["docs"].as_array().unwrap().iter().enumerate().map(|(i,t)|{
  let mut d=VelnoraDocument::new();d.add_u64(id,i as u64);d.add_text(f,t.as_str().unwrap());d.add_text(no,t.as_str().unwrap());d.add_u64(n,42);d
 }).collect();
 let (_,s)=indexed(b.build(),docs);
 json!(p["queries"].as_array().unwrap().iter().map(|spec| {
  // Capture construction, search and complete stored-identity retrieval together.
  let result=(||->product::Result<Vec<u64>> {
   let q:Box<dyn Query>=match mode {
    "phrase"=>{let field=if spec["no_positions"]==true{no}else{f};
     let terms=spec["terms"].as_array().unwrap().iter().map(|v|(v[0].as_u64().unwrap() as usize,Term::from_field_text(field,v[1].as_str().unwrap()))).collect();
     let mut q=PhraseQuery::new_with_offset(terms);q.set_slop(spec["slop"].as_u64().unwrap_or(0) as u32);Box::new(q)},
    "fuzzy"=>{let term=if spec["numeric"]==true{Term::from_field_u64(n,42)}else{Term::from_field_text(f,spec["text"].as_str().unwrap())};Box::new(FuzzyTermQuery::new(term,spec["distance"].as_u64().unwrap() as u8,spec["transpose"].as_bool().unwrap()))},
    "regex"=>Box::new(RegexQuery::from_pattern(spec["pattern"].as_str().unwrap(),f)?),
    _=>panic!("mode")};
   // Fixture is bounded below the shared helper's complete-result limit.
   let mut out=vec![];
   for (_,a) in s.search(q.as_ref(),&TopDocs::with_limit(100).order_by_score())? {
    out.push(s.doc::<VelnoraDocument>(a)?.get_first(id).unwrap().as_u64().unwrap());
   }out.sort();Ok(out)
  })();
  match result {Ok(ids)=>json!({"ids":ids}),Err(product::VelnoraError::InvalidArgument(_))=>json!({"error":"InvalidArgument"}),Err(product::VelnoraError::SchemaError(_))=>json!({"error":"SchemaError"}),Err(e)=>panic!("unexpected product error: {e:?}")}
 }).collect::<Vec<_>>())
}
fn main(){let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();let r:J=serde_json::from_str(&input).unwrap();println!("{}",f07_run(&r["payload"]));}
'''
