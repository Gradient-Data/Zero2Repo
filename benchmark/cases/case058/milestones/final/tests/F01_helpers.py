# feature: F01
"""Public Rust consumer for schema/document acceptance checks."""
from _helpers import ProbeBuilder

SOURCE = r'''
use product::{Index, VelnoraDocument, Term, DateTime, Searcher, IndexWriter, DocSet};
use product::schema::*;
use product::postings::Postings;
use product::query::{Query, TermQuery, BooleanQuery, Occur, PhraseQuery};
use product::collector::TopDocs;
use serde_json::{json, Value as J};
use std::io::Read;
use std::net::{Ipv4Addr, Ipv6Addr};

fn values(d: &VelnoraDocument, f: Field) -> Vec<OwnedValue> {
    d.get_all(f).map(|v| v.as_value().into()).collect()
}
fn same_values(mut got: Vec<OwnedValue>, expected: Vec<OwnedValue>) {
    assert_eq!(got.len(),expected.len(),"value multiplicity");
    for v in expected {
        let pos=got.iter().position(|x| x==&v).unwrap_or_else(||panic!("missing stored value"));
        got.remove(pos);
    }
}
fn indexed(schema: Schema, docs: Vec<VelnoraDocument>) -> (Index, Searcher) {
    let index = Index::create_in_ram(schema);
    let mut w: IndexWriter = index.writer(50_000_000).unwrap();
    for d in docs { w.add_document(d).unwrap(); }
    w.commit().unwrap();
    let r = index.reader().unwrap();
    let s = r.searcher();
    (index,s)
}
fn identities(s: &Searcher, id: Field, q: &dyn Query) -> Vec<u64> {
    let mut out: Vec<u64> = s.search(q, &TopDocs::with_limit(100).order_by_score()).unwrap().into_iter()
        .map(|(_,a)| s.doc::<VelnoraDocument>(a).unwrap().get_first(id).unwrap().as_u64().unwrap()).collect();
    out.sort(); out
}
fn tq(t: Term) -> TermQuery { TermQuery::new(t, IndexRecordOption::Basic) }
fn jt(f: Field, path: &str, v: J, expand: bool) -> Term {
    let mut t=Term::from_field_json_path(f,path,expand);
    match v {
        J::String(s)=>t.append_type_and_str(&s),
        J::Bool(b)=>t.append_type_and_fast_value(b),
        J::Number(n)=> {return product::json_utils::convert_to_fast_value_and_append_to_json_term(&t,&n.to_string(),true).unwrap();},
        _=>panic!("invalid probe term")
    }; t
}
fn json_index(payloads: Vec<J>, expand: bool) -> (Index,Searcher,Field,Field) {
    let mut b=Schema::builder();
    let id=b.add_u64_field("id",STORED);
    let mut opts=JsonObjectOptions::from(TEXT);
    if expand {opts=opts.set_expand_dots_enabled();}
    let f=b.add_json_field("j",opts);
    let schema=b.build();
    let docs=payloads.into_iter().enumerate().map(|(i,j)|
        VelnoraDocument::parse_json(&schema,&json!({"id":i,"j":j}).to_string()).unwrap()).collect();
    let (idx,s)=indexed(schema,docs); (idx,s,id,f)
}
fn t01() {
    let mut b=Schema::builder();
    let id=b.add_u64_field("id",STORED);
    let text=b.add_text_field("text",TEXT|STORED);
    let i=b.add_i64_field("signed",INDEXED|STORED);
    let u=b.add_u64_field("unsigned",INDEXED|STORED);
    let n=b.add_f64_field("float",INDEXED|STORED);
    let date=b.add_date_field("date",INDEXED|STORED);
    let ip=b.add_ip_addr_field("ip",INDEXED|STORED);
    let bo=b.add_bool_field("bool",INDEXED|STORED);
    let by=b.add_bytes_field("bytes",STORED);
    let fa=b.add_facet_field("facet",STORED);
    let j=b.add_json_field("json",TEXT|STORED);
    let hidden=b.add_text_field("hidden",TEXT);
    let hidden_i=b.add_i64_field("hidden_i",INDEXED);
    let hidden_u=b.add_u64_field("hidden_u",INDEXED);
    let hidden_f=b.add_f64_field("hidden_f",INDEXED);
    let hidden_d=b.add_date_field("hidden_d",INDEXED);
    let hidden_ip=b.add_ip_addr_field("hidden_ip",INDEXED);
    let hidden_b=b.add_bool_field("hidden_b",INDEXED);
    let hidden_bytes=b.add_bytes_field("hidden_bytes",BytesOptions::default());
    let hidden_facet=b.add_facet_field("hidden_facet",FacetOptions::default());
    let hidden_json=b.add_json_field("hidden_json",TEXT);
    let fields=[text,i,u,n,date,ip,bo,by,fa,j];
    let mut d=VelnoraDocument::new(); d.add_u64(id,17);
    for k in 0..2 {
        d.add_text(text,if k==0 {"First value"} else {"Second value"});
        d.add_i64(i,if k==0 {i64::MIN} else {i64::MAX});
        d.add_u64(u,if k==0 {0} else {u64::MAX});
        d.add_f64(n,if k==0 {-2.25} else {7.5});
        d.add_date(date,DateTime::from_timestamp_nanos(123456789+k));
        d.add_ip_addr(ip,if k==0 {Ipv4Addr::new(192,0,2,4).to_ipv6_mapped()} else {"2001:db8::3".parse().unwrap()});
        d.add_bool(bo,k==1); d.add_bytes(by,if k==0 {b"\0\xff"} else {b""});
        d.add_facet(fa,if k==0 {"/plants/trees"} else {"/plants/flowers"});
        d.add_object(j,[("leaf".to_string(),OwnedValue::I64(8+k))].into_iter().collect());
    }
    d.add_text(hidden,"hidden token");
    d.add_i64(hidden_i,-3); d.add_u64(hidden_u,7); d.add_f64(hidden_f,2.5);
    d.add_date(hidden_d,DateTime::from_timestamp_secs(4));
    d.add_ip_addr(hidden_ip,Ipv6Addr::LOCALHOST); d.add_bool(hidden_b,false);
    d.add_bytes(hidden_bytes,b"hidden"); d.add_facet(hidden_facet,"/hidden");
    d.add_object(hidden_json,[("leaf".into(),OwnedValue::I64(8))].into_iter().collect());
    let expected = vec![
        vec![OwnedValue::Str("First value".into()),OwnedValue::Str("Second value".into())],
        vec![OwnedValue::I64(i64::MIN),OwnedValue::I64(i64::MAX)],
        vec![OwnedValue::U64(0),OwnedValue::U64(u64::MAX)],
        vec![OwnedValue::F64(-2.25),OwnedValue::F64(7.5)],
        vec![OwnedValue::Date(DateTime::from_timestamp_nanos(123456789)),OwnedValue::Date(DateTime::from_timestamp_nanos(123456790))],
        vec![OwnedValue::IpAddr(Ipv4Addr::new(192,0,2,4).to_ipv6_mapped()),OwnedValue::IpAddr("2001:db8::3".parse().unwrap())],
        vec![OwnedValue::Bool(false),OwnedValue::Bool(true)],
        vec![OwnedValue::Bytes(vec![0,255]),OwnedValue::Bytes(vec![])],
        vec![OwnedValue::Facet(Facet::from("/plants/trees")),OwnedValue::Facet(Facet::from("/plants/flowers"))],
        vec![OwnedValue::Object(vec![("leaf".into(),OwnedValue::I64(8))]),OwnedValue::Object(vec![("leaf".into(),OwnedValue::I64(9))])],
    ];
    let mut empty=VelnoraDocument::new();empty.add_u64(id,18);
    let (_,s)=indexed(b.build(),vec![d,empty]);
    for (key, populated) in [(17,true),(18,false)] {
        // IDs are stored-only, so resolve through match-all rather than relying on addresses.
        let hits=s.search(&product::query::AllQuery,&TopDocs::with_limit(10).order_by_score()).unwrap();
        let got=hits.into_iter().map(|(_,a)|s.doc::<VelnoraDocument>(a).unwrap())
            .find(|d|d.get_first(id).unwrap().as_u64()==Some(key)).unwrap();
        for (pos,&f) in fields.iter().enumerate() {
            same_values(values(&got,f),if populated {expected[pos].clone()} else {vec![]});
        }
        // FP-01.02: every unstored field is absent, irrespective of type.
        for hidden_field in [hidden,hidden_i,hidden_u,hidden_f,hidden_d,hidden_ip,hidden_b,hidden_bytes,hidden_facet,hidden_json] {assert!(values(&got,hidden_field).is_empty());}
    }
}
fn t02() {
    for tag in 0..3 {
        let level=||match tag {0=>IndexRecordOption::Basic,1=>IndexRecordOption::WithFreqs,_=>IndexRecordOption::WithFreqsAndPositions};
        let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);
        let f=b.add_text_field("body",TextOptions::default().set_indexing_options(
            TextFieldIndexing::default().set_tokenizer("default").set_index_option(level())));
        let schema=b.build();
        let docs=["red blue red red","green blue green"].iter().enumerate().map(|(i,t)|{
            let mut d=VelnoraDocument::new();d.add_u64(id,i as u64);d.add_text(f,t);d}).collect();
        let (_,s)=indexed(schema,docs);
        let red=Term::from_field_text(f,"red");
        assert_eq!(identities(&s,id,&tq(red.clone())),vec![0]);
        assert_eq!(identities(&s,id,&tq(Term::from_field_text(f,"absent"))),Vec::<u64>::new());
        let invs: Vec<_>=s.segment_readers().iter().map(|seg|seg.inverted_index(f).unwrap()).collect();
        // FP-01.01: independently verify different occurrence data per term.
        for (text,count,deltas) in [("red",3,vec![2,1]),("green",2,vec![2])] {
            let term=Term::from_field_text(f,text);
            let mut p=invs.iter().filter_map(|inv|inv.read_postings(&term,level()).unwrap())
                .find(|p|p.doc()!=product::TERMINATED).expect("nonempty postings");
            if tag!=0 {assert_eq!(p.term_freq(),count);}
            if tag==2 {
                let mut positions=vec![];p.positions(&mut positions);
                assert_eq!(positions.len(),count as usize);
                assert_eq!(positions.windows(2).map(|p|p[1]-p[0]).collect::<Vec<_>>(),deltas);
            }
        }
        let phrase=PhraseQuery::new(vec![red,Term::from_field_text(f,"blue")]);
        if tag==2 {assert_eq!(identities(&s,id,&phrase),vec![0]);}
        else { assert!(matches!(s.search(&phrase,&TopDocs::with_limit(10).order_by_score()),Err(product::VelnoraError::SchemaError(_)))); }
    }
}
fn t03() {
    let (_,s,id,f)=json_index(vec![
        json!({"a":{"leaf":"amber"},"items":[{"x":"left"},{"y":"right"}],"tags":["oak","elm"]}),
        json!({"b":{"leaf":"amber"},"items":[{"x":"other","y":"right"}],"tags":["pine"]}),
        json!({"a":"amber","items":[{"x":"left","y":"other"}]}),
    ],false);
    for (path,v,expected) in [("a.leaf","amber",vec![0]),("b.leaf","amber",vec![1]),
        ("a","amber",vec![2]),("leaf","amber",vec![]),("tags","elm",vec![0]),
        ("tags.0","oak",vec![]),("items.x","left",vec![0,2])] {
        assert_eq!(identities(&s,id,&tq(jt(f,path,json!(v),false))),expected);
    }
    let q=BooleanQuery::new(vec![(Occur::Must,Box::new(tq(jt(f,"items.x",json!("left"),false)))),
        (Occur::Must,Box::new(tq(jt(f,"items.y",json!("right"),false))))]);
    assert_eq!(identities(&s,id,&q),vec![0]);
}
fn t04() {
    let (_,s,id,f)=json_index(vec![json!({"n":7,"b":true,"s":"MiXeD Cedar","d":"2020-01-02T03:04:05Z","nil":null,"e":[],"o":{}}),
        json!({"n":7.0,"b":false,"s":"different","d":"2020-01-02T04:04:05+01:00"}),
        json!({"n":"7","b":"true","nil":"null","e":"empty","o":"object","d":"not-a-date"}),json!({"n":8.5})],false);
    for v in [json!(7),json!(7.0)] {assert_eq!(identities(&s,id,&tq(jt(f,"n",v,false))),vec![0,1]);}
    assert_eq!(identities(&s,id,&tq(jt(f,"n",json!(8.5),false))),vec![3]);
    assert_eq!(identities(&s,id,&tq(jt(f,"n",json!(8),false))),Vec::<u64>::new());
    for (p,v,expected) in [("b",json!(true),vec![0]),("b",json!(false),vec![1]),
        ("s",json!("mixed"),vec![0]),("s",json!("cedar"),vec![0]),("n",json!("7"),vec![2]),
        ("b",json!("true"),vec![2]),("nil",json!("null"),vec![2]),("e",json!("empty"),vec![2]),("o",json!("object"),vec![2]),
        ("d",json!("not"),vec![2])] {
        assert_eq!(identities(&s,id,&tq(jt(f,p,v,false))),expected);
    }
    let mut t=Term::from_field_json_path(f,"d",false);
    t.append_type_and_fast_value(DateTime::from_timestamp_secs(1577934245));
    assert_eq!(identities(&s,id,&tq(t)),vec![0,1]);
    assert_eq!(identities(&s,id,&tq(jt(f,"d",json!("2020"),false))),Vec::<u64>::new());
}
fn parse_schema() -> Schema {
    let mut b=Schema::builder(); b.add_text_field("t",TEXT|STORED);
    b.add_i64_field("i",STORED);b.add_u64_field("u",STORED);b.add_f64_field("f",STORED);
    b.add_bool_field("b",STORED);b.add_json_field("j",STORED);
    b.add_date_field("d",INDEXED|STORED);b.add_ip_addr_field("ip",INDEXED|STORED);
    b.add_bytes_field("bytes",STORED); b.build()
}
fn bad_value(s:&Schema, field:&str, text:&str) {
    match VelnoraDocument::parse_json(s,text) {
        Err(DocParsingError::ValueError(name,_))=>assert_eq!(name,field),
        _=>panic!("expected located field rejection for {field}")
    }
}
fn t05() {
    let s=parse_schema(); let f=s.get_field("t").unwrap();
    for (text,want) in [(r#"{"t":"birch","unknown":null}"#,vec!["birch"]),
        (r#"{"t":["birch","ash","birch"],"unknown":{"a":1}}"#,vec!["birch","ash","birch"]),
        (r#"{"t":[]}"#,vec![]),(r#"{}"#,vec![])] {
        let d=VelnoraDocument::parse_json(&s,text).unwrap();
        same_values(values(&d,f),want.into_iter().map(|x|OwnedValue::Str(x.into())).collect::<Vec<_>>());
    }
    for text in ["{", "[]", "null", "7", "\"string\""] {
        assert!(matches!(VelnoraDocument::parse_json(&s,text),Err(DocParsingError::InvalidJson(_))));
    }
}
fn t06() {
    let s=parse_schema();
    let pre=product::tokenizer::PreTokenizedString {text:"Visible".into(), tokens:vec![product::tokenizer::Token {
        offset_from:0,offset_to:7,position:3,text:"visible".into(),position_length:1
    }]};
    let parsed=VelnoraDocument::parse_json(&s,&json!({"t":&pre}).to_string()).unwrap();
    same_values(values(&parsed,s.get_field("t").unwrap()),vec![OwnedValue::PreTokStr(pre)]);
    let d=VelnoraDocument::parse_json(&s,r#"{"t":"hello","i":[-9223372036854775808,9223372036854775807],"u":[0,18446744073709551615],"f":[-3.5,2],"b":[true,false],"j":{"x":1}}"#).unwrap();
    for (name,want) in [("i",vec![OwnedValue::I64(i64::MIN),OwnedValue::I64(i64::MAX)]),
        ("u",vec![OwnedValue::U64(0),OwnedValue::U64(u64::MAX)]),
        ("f",vec![OwnedValue::F64(-3.5),OwnedValue::F64(2.0)]),
        ("b",vec![OwnedValue::Bool(true),OwnedValue::Bool(false)])] {same_values(values(&d,s.get_field(name).unwrap()),want);}
    for (field,raws) in [("t",vec!["3","true","{}"]),("i",vec!["1.0","9223372036854775808","-9223372036854775809","\"2\"","true"]),
        ("u",vec!["1.0","-1","18446744073709551616","\"2\""]),
        ("f",vec!["\"2.0\"","true","{}"]),("b",vec!["1","\"true\""]),
        ("j",vec!["1","\"object\"","false"])] {
        for raw in raws {bad_value(&s,field,&format!("{{\"{field}\":{raw}}}"));}
    }
    for field in ["t","i","u","f","b","j","d","ip","bytes"] {bad_value(&s,field,&format!("{{\"{field}\":null}}"));}
    // Parsers may reject exponent overflow before or after field conversion.
    match VelnoraDocument::parse_json(&s,r#"{"f":1e400}"#) {
        Err(DocParsingError::InvalidJson(_))=>(),
        Err(DocParsingError::ValueError(field,_))=>assert_eq!(field,"f"),
        _=>panic!("expected overflow rejection")
    }
}
fn t07() {
    let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);
    let d=b.add_date_field("d",INDEXED|STORED);let ip=b.add_ip_addr_field("ip",INDEXED|STORED);let schema=b.build();
    let inputs=[("1970-01-01T00:00:00.700000001Z","192.0.2.7",700000001i64),
        ("1969-12-31T23:59:59.300000001Z","::ffff:192.0.2.7",-699999999),
        ("1970-01-01T01:00:01.900000007+01:00","2001:db8::9",1900000007),
        ("1969-12-31T23:59:58.100000003Z","2001:0db8:0:0:0:0:0:9",-1899999997)];
    let docs=inputs.iter().enumerate().map(|(i,(date,ip,_))|VelnoraDocument::parse_json(&schema,&json!({"id":i,"d":date,"ip":ip}).to_string()).unwrap()).collect();
    let (_,s)=indexed(schema,docs);
    for (_,a) in s.search(&product::query::AllQuery,&TopDocs::with_limit(10).order_by_score()).unwrap() {
        let got=s.doc::<VelnoraDocument>(a).unwrap();let i=got.get_first(id).unwrap().as_u64().unwrap() as usize;
        assert_eq!(got.get_first(d).unwrap().as_datetime().unwrap().into_timestamp_nanos(),inputs[i].2);
        let expected: Ipv6Addr=if i<2 {Ipv4Addr::new(192,0,2,7).to_ipv6_mapped()} else {"2001:db8::9".parse().unwrap()};
        assert_eq!(got.get_first(ip).unwrap().as_ip_addr(),Some(expected));
    }
    for (sec,want) in [(0,vec![0,1]),(1,vec![2]),(-1,vec![3])] {
        assert_eq!(identities(&s,id,&tq(Term::from_field_date(d,DateTime::from_timestamp_secs(sec)))),want);
    }
    for (addr,want) in [(Ipv4Addr::new(192,0,2,7).to_ipv6_mapped(),vec![0,1]),("2001:db8::9".parse().unwrap(),vec![2,3])] {
        assert_eq!(identities(&s,id,&tq(Term::from_field_ip_addr(ip,addr))),want);
    }
}
fn t08() {
    let s=parse_schema();
    let good=VelnoraDocument::parse_json(&s,r#"{"d":"2024-02-29T12:00:00Z","ip":"192.0.2.8","bytes":"AP9h"}"#).unwrap();
    assert_eq!(good.get_first(s.get_field("bytes").unwrap()).unwrap().as_bytes(),Some(&[0u8,255,97][..]));
    assert_eq!(good.get_first(s.get_field("d").unwrap()).unwrap().as_datetime().unwrap().into_timestamp_secs(),1709208000);
    assert_eq!(good.get_first(s.get_field("ip").unwrap()).unwrap().as_ip_addr(),Some(Ipv4Addr::new(192,0,2,8).to_ipv6_mapped()));
    for (f,raws) in [("d",vec!["not-a-date","2023-02-29T12:00:00Z","9999-01-01T00:00:00Z","1000-01-01T00:00:00Z"]),
        ("ip",vec!["999.2.3.4","2001:::9","hostname"]),("bytes",vec!["%%%","a"])] {
        for raw in raws {bad_value(&s,f,&json!({f:raw}).to_string());}
    }
}
fn t09() {
    for expand in [false,true] {
        let (_,s,id,f)=json_index(vec![json!({"a.b":"quartz"}),json!({"a":{"b":"quartz"}}),json!({"a":{"c":"quartz"}})],expand);
        let expected=if expand {vec![0,1]} else {vec![1]};
        assert_eq!(identities(&s,id,&tq(jt(f,"a.b",json!("quartz"),expand))),expected);
        let expected=if expand {vec![0,1]} else {vec![0]};
        assert_eq!(identities(&s,id,&tq(jt(f,r"a\.b",json!("quartz"),expand))),expected);
        assert_eq!(identities(&s,id,&tq(jt(f,"a.c",json!("quartz"),expand))),vec![2]);
    }
}
fn main() {
    let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();
    let req:J=serde_json::from_str(&input).unwrap();
    match req["operation"].as_str().unwrap() {"T01"=>t01(),"T02"=>t02(),"T03"=>t03(),"T04"=>t04(),"T05"=>t05(),"T06"=>t06(),"T07"=>t07(),"T08"=>t08(),"T09"=>t09(),_=>panic!("unknown operation")};
    println!("{}",json!({"checked":true}));
}
'''
