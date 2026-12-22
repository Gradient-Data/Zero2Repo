# feature: F04
"""Public query consumer, reusing schema/index/search support from F01."""
from _helpers import ProbeBuilder
from F01_helpers import SOURCE as SCHEMA_SOURCE

SEARCH_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
use product::query::{AllQuery, EmptyQuery};
use product::collector::Count;
fn search_fixture()->(Index,Searcher,Field,Field,Field,Field) {
 let mut b=Schema::builder();let id=b.add_u64_field("id",INDEXED|STORED);
 let tags=b.add_text_field("tags",STRING);let other=b.add_text_field("other",STRING);
 let number=b.add_i64_field("number",INDEXED);let schema=b.build();
 let rows=[(11,vec!["a"],"b",-7),(23,vec!["b"],"a",4),
 (37,vec!["a","b"],"c",-7),(41,vec!["a","c"],"b",9),
 (59,vec!["a","b","c"],"a",4),(67,vec!["c"],"a",9),
 (73,vec![],"a",0),(89,vec!["aa"],"b",-70)];
 let docs=rows.into_iter().map(|(key,ts,o,n)|{
 let mut d=VelnoraDocument::new();d.add_u64(id,key);for t in ts {d.add_text(tags,t);}
 d.add_text(other,o);d.add_i64(number,n);d}).collect();
 let (i,s)=indexed(schema,docs);(i,s,id,tags,other,number)
}
fn selection(s:&Searcher,id:Field,q:&dyn Query)->J {
 json!({"ids":identities(s,id,q),"count":s.search(q,&Count).unwrap()})
}
fn clauses(f:Field,spec:&[(Occur,&str)])->Vec<(Occur,Box<dyn Query>)> {
 spec.iter().map(|(o,t)|(*o,Box::new(tq(Term::from_field_text(f,t))) as Box<dyn Query>)).collect()
}
fn term_results()->J {
 let (_,s,id,t,o,n)=search_fixture();
 json!({"tag":selection(&s,id,&tq(Term::from_field_text(t,"a"))),
 "other":selection(&s,id,&tq(Term::from_field_text(o,"a"))),
 "number":selection(&s,id,&tq(Term::from_field_i64(n,-7))),
 "missing":selection(&s,id,&tq(Term::from_field_text(t,"absent"))),
 "all":selection(&s,id,&AllQuery),"empty":selection(&s,id,&EmptyQuery)})
}
fn boolean_results()->J {
 let (_,s,id,t,_,_)=search_fixture();use Occur::*;
 let specs:Vec<Vec<(Occur,&str)>>=vec![
 vec![(Should,"a"),(Should,"b")],vec![(Must,"a"),(Must,"b")],
 vec![(Must,"a"),(Should,"b")],vec![(Must,"a"),(MustNot,"c")],
 vec![(Should,"a"),(Should,"b"),(MustNot,"c")],
 vec![],vec![(MustNot,"a")],
 vec![(Must,"a"),(Must,"b"),(Should,"c"),(MustNot,"c")]];
 let mut out:Vec<J>=specs.iter().map(|spec|selection(&s,id,&BooleanQuery::new(clauses(t,spec)))).collect();
 let inner=BooleanQuery::new(clauses(t,&[(Should,"b"),(Should,"c")]));
 let nested_clauses:Vec<(Occur,Box<dyn Query>)>=vec![(Must,Box::new(tq(Term::from_field_text(t,"a")))),(Must,Box::new(inner))];
 let nested=BooleanQuery::new(nested_clauses);
 out.push(selection(&s,id,&nested));json!(out)
}
fn deleted_results()->J {
 let (i,s,id,t,_,_)=search_fixture();let before=selection(&s,id,&tq(Term::from_field_text(t,"a")));
 let mut w:IndexWriter=i.writer(50_000_000).unwrap();w.delete_term(Term::from_field_u64(id,37));
 w.delete_term(Term::from_field_u64(id,23));w.commit().unwrap();
 let r=i.reader().unwrap();r.reload().unwrap();let live=r.searcher();
 let page=live.search(&AllQuery,&TopDocs::with_limit(2).order_by_score()).unwrap();
 let bq=BooleanQuery::new(clauses(t,&[(Occur::Should,"a"),(Occur::Should,"b")]));
 json!({"before":before,"term":selection(&live,id,&tq(Term::from_field_text(t,"a"))),
 "boolean":selection(&live,id,&bq),"all":selection(&live,id,&AllQuery),
 "empty":selection(&live,id,&EmptyQuery),"page_len":page.len()})
}
fn minimum_results()->J {
 let (_,s,id,t,_,_)=search_fixture();use Occur::*;
 let specs:Vec<Vec<(Occur,&str)>>=vec![
 vec![(Should,"a"),(Should,"b"),(Should,"c")],
 vec![(Must,"a"),(Should,"b"),(Should,"c")],
 vec![(Should,"a"),(Should,"b"),(Should,"c"),(MustNot,"c")],
 vec![(Must,"a")],vec![],vec![(MustNot,"a")]];
 json!(specs.iter().map(|spec| (0..=4).map(|min| {
 let q=BooleanQuery::with_minimum_required_clauses(clauses(t,spec),min);
 selection(&s,id,&q)}).collect::<Vec<_>>()).collect::<Vec<_>>())
}

fn supplied_results(p:&J)->J {
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);
 let tags=b.add_text_field("tags",STRING);
 let rows=p["docs"].as_array().unwrap();
 let docs=rows.iter().enumerate().map(|(n,ts)|{
 let mut d=VelnoraDocument::new();d.add_u64(id,n as u64);
 for t in ts.as_array().unwrap(){d.add_text(tags,t.as_str().unwrap());}d}).collect();
 let (_,s)=indexed(b.build(),docs);
 json!(p["queries"].as_array().unwrap().iter().map(|spec|{
 let q:Box<dyn Query>=match spec["kind"].as_str().unwrap_or("boolean") {
 "all"=>Box::new(AllQuery),"empty"=>Box::new(EmptyQuery),
 "term"=>Box::new(tq(Term::from_field_text(tags,spec["term"].as_str().unwrap()))),
 _=>{let cs=spec["clauses"].as_array().unwrap().iter().map(|c|{
 let o=match c[0].as_str().unwrap(){"must"=>Occur::Must,"not"=>Occur::MustNot,_=>Occur::Should};
 (o,Box::new(tq(Term::from_field_text(tags,c[1].as_str().unwrap()))) as Box<dyn Query>)}).collect();
 Box::new(if let Some(m)=spec["minimum"].as_u64(){BooleanQuery::with_minimum_required_clauses(cs,m as usize)}else{BooleanQuery::new(cs)})}};
 // The caller knows the full corpus size: do not silently truncate observations.
 let hits=s.search(q.as_ref(),&TopDocs::with_limit(rows.len().max(1)).order_by_score()).unwrap();
 let mut ids:Vec<_>=hits.into_iter().map(|(_,a)|s.doc::<VelnoraDocument>(a).unwrap().get_first(id).unwrap().as_u64().unwrap()).collect();ids.sort();
 json!({"ids":ids,"count":s.search(q.as_ref(),&Count).unwrap()})
 }).collect::<Vec<_>>())
}
fn main(){let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();
 let req:J=serde_json::from_str(&input).unwrap();let result=match req["operation"].as_str().unwrap(){
 "supplied"=>supplied_results(&req["payload"]),"term"=>term_results(),"boolean"=>boolean_results(),"deleted"=>deleted_results(),"minimum"=>minimum_results(),_=>panic!("unknown operation")};println!("{result}");}
'''


def selected(ids):
    """Expected membership and total for an independently specified live set."""
    return {"ids": ids, "count": len(ids)}


def supplied_fixture():
    """Every subset supplies an independent Boolean truth table, in mixed order."""
    import random
    import secrets
    terms = [secrets.token_hex(6) for _ in range(7)]
    masks = list(range(1 << len(terms)))
    random.Random(8137).shuffle(masks)
    docs = [[term for bit, term in enumerate(terms) if mask & (1 << bit)]
            for mask in masks]
    return terms, docs


def assert_supplied(probe, docs, queries):
    expected = []
    for q in queries:
        ids = []
        for n, values in enumerate(docs):
            values = set(values)
            if q.get("kind") == "all":
                matches = True
            elif q.get("kind") == "empty":
                matches = False
            elif q.get("kind") == "term":
                matches = q["term"] in values
            else:
                must = [t in values for o, t in q["clauses"] if o == "must"]
                should = [t in values for o, t in q["clauses"] if o == "should"]
                excluded = [t in values for o, t in q["clauses"] if o == "not"]
                matches = (bool(must or should) and all(must) and not any(excluded)
                           and (bool(must) or any(should))
                           and sum(should) >= q.get("minimum", 0))
            if matches:
                ids.append(n)
        expected.append(selected(ids))
    got = probe.run_json(operation="supplied", payload={"docs": docs, "queries": queries})
    assert got == expected, (queries, got, expected)
