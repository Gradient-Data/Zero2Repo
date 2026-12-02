# feature: F02
"""Text analysis consumer, reusing F01's public indexing/search support."""
from _helpers import ProbeBuilder
from F01_helpers import SOURCE as SCHEMA_SOURCE

# Reuse the earlier consumer's support definitions, excluding its test bodies.
ANALYSIS_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
use product::tokenizer::*;
use product::query::{QueryParser,QueryParserError};
fn stream(mut a:TextAnalyzer,s:&str)->Vec<Token>{let mut ts=a.token_stream(s);let mut out=vec![];
 // FP-02.01/02/06/07: finite fixture streams fit even the all-subspans bound.
 let n=s.chars().count();let cap=((n+1)*(n+2)/2).max(1);
 while ts.advance(){assert!(out.len()<cap,"analyzer stream exceeds finite fixture bound");out.push(ts.token().clone());}out}
fn named(n:&str,s:&str)->Vec<Token>{stream(TokenizerManager::default().get(n).unwrap(),s)}
fn check(ts:&[Token],want:&[(&str,usize,usize,usize)]){
 assert_eq!(ts.len(),want.len()); if want.is_empty(){return;}
 for (t,(text,pos,from,to)) in ts.iter().zip(want){assert_eq!(&t.text,text);assert_eq!(t.position-ts[0].position,*pos);assert_eq!((t.offset_from,t.offset_to),(*from,*to));}
}
fn opts(n:&str)->TextOptions {TextOptions::default().set_indexing_options(TextFieldIndexing::default().set_tokenizer(n).set_index_option(IndexRecordOption::WithFreqsAndPositions)).set_stored()}
fn bound(n:&str,a:Option<TextAnalyzer>,texts:&[&str])->(Index,Searcher,Field,Field){
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);let f=b.add_text_field("body",opts(n));let idx=Index::create_in_ram(b.build());if let Some(a)=a{idx.tokenizers().register(n,a);}
 let mut w:IndexWriter=idx.writer(50_000_000).unwrap();for (i,t) in texts.iter().enumerate(){let mut d=VelnoraDocument::new();d.add_u64(id,i as u64);d.add_text(f,*t);w.add_document(d).unwrap();}w.commit().unwrap();let s=idx.reader().unwrap().searcher();(idx,s,id,f)
}
fn parsed(idx:&Index,s:&Searcher,id:Field,f:Field,q:&str)->Vec<u64>{let q=QueryParser::for_index(idx,vec![f]).parse_query(q).unwrap();identities(s,id,q.as_ref())}
fn f02_t01(){
 let s="Café-RED fox!";
 check(&named("default",s),&[("café",0,0,5),("red",1,6,9),("fox",2,10,13)]);
 check(&named("raw",s),&[(s,0,0,14)]);
 check(&named("whitespace",s),&[("Café-RED",0,0,9),("fox!",1,10,14)]);
 for (n,q,expected) in [("default","RED",vec![0,1]),("raw","\"Red-Fox\"",vec![0]),("whitespace","\"Red-Fox\"",vec![0])]{
 let (idx,s,id,f)=bound(n,None,&["Red-Fox","red fox","other"]);assert_eq!(parsed(&idx,&s,id,f,q),expected);
 assert_eq!(identities(&s,id,&tq(Term::from_field_text(f,if n=="default"{"fox"}else{"Red-Fox"}))),vec![0].into_iter().chain(if n=="default"{vec![1]}else{vec![]}).collect::<Vec<_>>());}
}
fn f02_t02(){
 let a="A".repeat(39);let b="B".repeat(40);let c="é".repeat(20);let d="İ".repeat(19);let e="Ⱥ".repeat(19);
 let s=format!("{a} {b} {c} {d} {e} tail");let t=named("default",&s);
 let dlow="i\u{307}".repeat(19);let elow="ⱥ".repeat(19);
 let dstart=39+1+40+1+40+1;let estart=dstart+d.len()+1;let tail=estart+e.len()+1;
 check(&t,&[(&a.to_lowercase(),0,0,39),(&dlow,3,dstart,dstart+d.len()),(&elow,4,estart,estart+e.len()),("tail",5,tail,tail+4)]);
}
#[derive(Clone)]
struct PipeTokenizer;
impl Tokenizer for PipeTokenizer {
 type TokenStream<'a> = PreTokenizedStream;
 fn token_stream<'a>(&'a mut self,text:&'a str)->PreTokenizedStream {
  let mut offset=0;let tokens=text.split('|').enumerate().map(|(i,s)|{let from=offset;offset+=s.len()+1;Token{text:s.into(),position:10+i*2,offset_from:from,offset_to:from+s.len(),position_length:1}}).collect();
  PreTokenizedString{text:text.into(),tokens}.into()
 }
}
fn pipeline(stop_first:bool)->TextAnalyzer{
 let b=TextAnalyzer::builder(WhitespaceTokenizer::default()).dynamic();
 if stop_first {b.filter(StopWordFilter::remove(vec!["skip".into()])).filter(LowerCaser).filter(RemoveLongFilter::limit(8)).build()}
 else {b.filter(LowerCaser).filter(StopWordFilter::remove(vec!["skip".into()])).filter(RemoveLongFilter::limit(8)).build()}
}
fn f02_t03(){
 // Caller-selected limits and stop lists must not be silently replaced by defaults.
 let text="Keep DROP LongerWord ééé tail abcdefghijk";
 for limit in [6,11] {
  let analyzer=TextAnalyzer::builder(WhitespaceTokenizer::default()).filter(LowerCaser)
   .filter(StopWordFilter::remove(vec!["drop".into(),"tail".into()]))
   .filter(RemoveLongFilter::limit(limit)).build();
  let tokens=stream(analyzer,text);
  let mut expected=vec![("keep",0,0,4)];
  if limit==11 {expected.extend([("longerword",2,10,20),("ééé",3,21,27)]);}
  check(&tokens,&expected);
  let original=named("whitespace",text);
  for token in tokens {assert_eq!(token.position,original.iter().find(|t|t.offset_from==token.offset_from).unwrap().position);}
 }
 let s="SKIP Keep! éééé end";
 let original=named("whitespace",s);
 for order in [false,true]{for t in stream(pipeline(order),s){let before=original.iter().find(|b|b.offset_from==t.offset_from && b.offset_to==t.offset_to).unwrap();assert_eq!(t.position,before.position);}}

 check(&stream(pipeline(false),s),&[("keep!",0,5,10),("end",2,20,23)]);
 check(&stream(pipeline(true),s),&[("skip",0,0,4),("keep!",1,5,10),("end",3,20,23)]);
 for order in [false,true]{let (idx,s,id,f)=bound("custom",Some(pipeline(order)),&["SKIP Keep! éééé end","skip other","unrelated"]);
 assert_eq!(identities(&s,id,&tq(Term::from_field_text(f,"skip"))),if order{vec![0]}else{vec![]});
 assert_eq!(parsed(&idx,&s,id,f,"KEEP!"),vec![0]);assert_eq!(identities(&s,id,&tq(Term::from_field_text(f,"éééé"))),Vec::<u64>::new());}
 let supplied=TextAnalyzer::builder(PipeTokenizer).filter(LowerCaser).build();
 let supplied_tokens=stream(supplied.clone(),"RED BLUE|GREEN");
 check(&supplied_tokens,&[("red blue",0,0,8),("green",2,9,14)]);
 assert_eq!(supplied_tokens.iter().map(|t|t.position).collect::<Vec<_>>(),vec![10,12]);
 let (idx,s,id,f)=bound("supplied",Some(supplied),&["RED BLUE|GREEN","RED|BLUE","other"]);
 assert_eq!(parsed(&idx,&s,id,f,"\"RED BLUE\""),vec![0]);
 assert_eq!(identities(&s,id,&PhraseQuery::new_with_offset(vec![(0,Term::from_field_text(f,"red blue")),(2,Term::from_field_text(f,"green"))])),vec![0]);
 // Raw tokenization is also caller-selectable; composition must not force splitting.
 check(&stream(TextAnalyzer::builder(RawTokenizer::default()).filter(LowerCaser).build(),"One TWO"),&[("one two",0,0,7)]);
}
fn f02_t04(){
 let words="SKIES DYING lying news generously relational";
 let t=named("en_stem",words);
 check(&t,&[("sky",0,0,5),("die",1,6,11),("lie",2,12,17),("news",3,18,22),("generous",4,23,33),("relat",5,34,44)]);
 let (idx,s,id,f)=bound("en_stem",None,&["The skies are blue","A dying ember","Relational tables","unrelated"]);
 for (q,w) in [("sky",vec![0]),("die",vec![1]),("relation",vec![2])]{assert_eq!(parsed(&idx,&s,id,f,q),w);}
 let long="Z".repeat(40);assert!(named("en_stem",&long).is_empty());
}
fn f02_t05(v:&J){
 for (name,lang) in [("arabic",Language::Arabic),("danish",Language::Danish),("dutch",Language::Dutch),("english",Language::English),("finnish",Language::Finnish),("french",Language::French),("german",Language::German),("greek",Language::Greek),("hungarian",Language::Hungarian),("italian",Language::Italian),("norwegian",Language::Norwegian),("portuguese",Language::Portuguese),("romanian",Language::Romanian),("russian",Language::Russian),("spanish",Language::Spanish),("swedish",Language::Swedish),("tamil",Language::Tamil),("turkish",Language::Turkish)]{
 let pairs=v[name].as_array().unwrap();let words:Vec<_>=pairs.iter().map(|p|p[0].as_str().unwrap()).collect();let text=words.join(" ");
 let before=stream(TextAnalyzer::from(WhitespaceTokenizer::default()),&text);
 let out=stream(TextAnalyzer::builder(WhitespaceTokenizer::default()).filter(LowerCaser).filter(Stemmer::new(lang)).build(),&text);
 assert_eq!(out.len(),pairs.len());let mut start=0;for (i,(t,p)) in out.iter().zip(pairs).enumerate(){assert_eq!(t.text,p[1].as_str().unwrap(),"{name}");assert_eq!(t.position-out[0].position,i);assert_eq!(t.position,before[i].position);let end=start+words[i].len();assert_eq!((t.offset_from,t.offset_to),(start,end));start=end+1;}
 }
}
fn f02_t06(){
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);let f=b.add_text_field("body",TEXT|STORED);let schema=b.build();
 let mut d=VelnoraDocument::new();d.add_u64(id,8);d.add_pre_tokenized_text(f,PreTokenizedString{text:"Display words only".into(),tokens:vec![Token{text:"Alpha".into(),position:4,offset_from:0,offset_to:7,position_length:1},Token{text:"Beta".into(),position:7,offset_from:8,offset_to:13,position_length:1}]});
 let (_,s)=indexed(schema,vec![d]);
 for (term,w) in [("Alpha",vec![8]),("Beta",vec![8]),("alpha",vec![]),("display",vec![])]{assert_eq!(identities(&s,id,&tq(Term::from_field_text(f,term))),w);}
 let a=Term::from_field_text(f,"Alpha");let b=Term::from_field_text(f,"Beta");
 assert_eq!(identities(&s,id,&PhraseQuery::new_with_offset(vec![(0,a.clone()),(3,b.clone())])),vec![8]);
 assert_eq!(identities(&s,id,&PhraseQuery::new(vec![a,b])),Vec::<u64>::new());
 let hits=s.search(&product::query::AllQuery,&TopDocs::with_limit(5).order_by_score()).unwrap();assert_eq!(hits.len(),1);let d=s.doc::<VelnoraDocument>(hits.into_iter().next().unwrap().1).unwrap();assert_eq!(d.get_first(f).unwrap().as_str(),Some("Display words only"));
}
fn f02_t07(){
 let mut b=Schema::builder();let f=b.add_text_field("body",opts("unavailable"));let schema=b.build();
 for registered in [false,true]{
  let idx=Index::create_in_ram(schema.clone());
  if registered{idx.tokenizers().register("unavailable",TextAnalyzer::from(SimpleTokenizer::default()));}
  let indexing=(||->product::Result<()>{let mut w:IndexWriter=idx.writer(50_000_000)?;let mut d=VelnoraDocument::new();d.add_text(f,"needle");w.add_document(d)?;w.commit()?;Ok(())})();
  let query=QueryParser::for_index(&idx,vec![f]).parse_query("needle");
  if registered{
   indexing.unwrap();let q=query.unwrap();let searcher=idx.reader().unwrap().searcher();
   assert_eq!(searcher.search(q.as_ref(),&product::collector::Count).unwrap(),1);
  }else{
   assert!(matches!(indexing,Err(product::VelnoraError::SchemaError(_))),"{indexing:?}");
   assert!(matches!(query,Err(QueryParserError::UnknownTokenizer{..})));
  }
 }
}
fn f02_t08(){
 let mut b=Schema::builder();let id=b.add_u64_field("id",STORED);let raw=b.add_text_field("rawfast",opts("default")|FAST);let lower=b.add_text_field("lowerfast",opts("raw").set_fast("fold"));let idx=Index::create_in_ram(b.build());
 idx.fast_field_tokenizer().register("fold",TextAnalyzer::builder(WhitespaceTokenizer::default()).filter(LowerCaser).build());
 let mut d=VelnoraDocument::new();d.add_u64(id,9);for f in [raw,lower]{d.add_text(f,"MiXeD Words");d.add_text(f,"Second");}
 let mut w:IndexWriter=idx.writer(50_000_000).unwrap();w.add_document(d).unwrap();w.commit().unwrap();let s=idx.reader().unwrap().searcher();
 assert_eq!(parsed(&idx,&s,id,raw,"MIXED"),vec![9]);assert_eq!(parsed(&idx,&s,id,lower,"\"MiXeD Words\""),vec![9]);
 for seg in s.segment_readers(){for (name,expected) in [("rawfast",vec!["MiXeD Words","Second"]),("lowerfast",vec!["mixed","second","words"])]{let c=seg.fast_fields().str(name).unwrap().unwrap();for doc in 0..seg.max_doc(){let mut got=vec![];for ord in c.term_ords(doc){let mut text=String::new();assert!(c.ord_to_str(ord,&mut text).unwrap());got.push(text);}got.sort();assert_eq!(got,expected);}}}
}
fn f02_t09(){
 for (min,max) in [(0,2),(3,2)]{assert!(matches!(NgramTokenizer::new(min,max,false),Err(product::VelnoraError::InvalidArgument(_))));}
 for prefix in [false,true]{let a=TextAnalyzer::from(NgramTokenizer::new(2,3,prefix).unwrap());let ts=stream(a.clone(),"aé中z");let mut got=vec![];for t in &ts{assert_eq!(t.position,ts[0].position);got.push((t.text.as_str(),t.offset_from,t.offset_to));}got.sort();let mut expected=if prefix{vec![("aé",0,3),("aé中",0,6)]}else{vec![("aé",0,3),("aé中",0,6),("é中",1,6),("é中z",1,7),("中z",3,7)]};expected.sort();assert_eq!(got,expected);assert!(stream(a,"é").is_empty());}
 check(&stream(TextAnalyzer::from(NgramTokenizer::new(1,1,false).unwrap()),"é"),&[("é",0,0,2)]);
}
fn main(){let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();let r:J=serde_json::from_str(&input).unwrap();match r["operation"].as_str().unwrap(){"T01"=>f02_t01(),"T02"=>f02_t02(),"T03"=>f02_t03(),"T04"=>f02_t04(),"T05"=>f02_t05(&r["payload"]),"T06"=>f02_t06(),"T07"=>f02_t07(),"T08"=>f02_t08(),"T09"=>f02_t09(),_=>panic!("operation")};println!("{}",json!({"checked":true}));}

'''

# Independent Snowball corpus, frozen at revision dated no later than 2026-10-14.
# https://github.com/snowballstem/snowball-data/tree/a0ec0d0a2839ec885878868de20fcb63209d92b0
# Pairs are copied from each language's aligned voc.txt/output.txt (or .gz).
SNOWBALL_VECTORS = {
  "arabic": [
    [
      "سينغصونك",
      "ينغص"
    ],
    [
      "فلأجدبهما",
      "لاجدب"
    ],
    [
      "لسيناريوك",
      "لسيناري"
    ],
    [
      "وسيتوقاهم",
      "يتوق"
    ]
  ],
  "danish": [
    [
      "flyde",
      "flyd"
    ],
    [
      "indsættelsesdage",
      "indsættelsesdag"
    ],
    [
      "opbygger",
      "opbyg"
    ],
    [
      "stunder",
      "stund"
    ]
  ],
  "dutch": [
    [
      "droomde",
      "droom"
    ],
    [
      "instijgen",
      "instijg"
    ],
    [
      "opeenstapelingen",
      "opeenstapel"
    ],
    [
      "tijdrovend",
      "tijdroof"
    ]
  ],
  "english": [
    [
      "countries",
      "countri"
    ],
    [
      "grained",
      "grain"
    ],
    [
      "obliterating",
      "obliter"
    ],
    [
      "shrows",
      "shrow"
    ]
  ],
  "finnish": [
    [
      "buffetti",
      "buffet"
    ],
    [
      "hallintomenettelylaki",
      "hallintomenettelylak"
    ],
    [
      "iloisin",
      "ilois"
    ],
    [
      "paikkaan",
      "paik"
    ]
  ],
  "french": [
    [
      "congrégation",
      "congreg"
    ],
    [
      "fortifications",
      "fortif"
    ],
    [
      "notablement",
      "notabl"
    ],
    [
      "réaliser",
      "réalis"
    ]
  ],
  "german": [
    [
      "einbildung",
      "einbild"
    ],
    [
      "heftiger",
      "heftig"
    ],
    [
      "objekte",
      "objekt"
    ],
    [
      "unerhörtes",
      "unerhort"
    ]
  ],
  "greek": [
    [
      "βροχοπτώσεις",
      "βροχοπτωσ"
    ],
    [
      "ευκαιρίες",
      "ευκαιρι"
    ],
    [
      "μουσικά",
      "μουσ"
    ],
    [
      "σιδηροκυανιούχου",
      "σιδηροκυανιουχ"
    ]
  ],
  "hungarian": [
    [
      "bombázások",
      "bombázás"
    ],
    [
      "kirándulni",
      "kiránduln"
    ],
    [
      "kötődik",
      "kötőd"
    ],
    [
      "megjelöléssel",
      "megjelölés"
    ]
  ],
  "italian": [
    [
      "compiacque",
      "compiacqu"
    ],
    [
      "gomitolo",
      "gomitol"
    ],
    [
      "pagate",
      "pag"
    ],
    [
      "scapitare",
      "scapit"
    ]
  ],
  "norwegian": [
    [
      "fiender",
      "fiend"
    ],
    [
      "jernbanetransportens",
      "jernbanetransport"
    ],
    [
      "oppskåret",
      "oppskår"
    ],
    [
      "statsautorisert",
      "statsautoriser"
    ]
  ],
  "portuguese": [
    [
      "colírio",
      "colíri"
    ],
    [
      "específico",
      "específ"
    ],
    [
      "listas",
      "list"
    ],
    [
      "quisemos",
      "quis"
    ]
  ],
  "romanian": [
    [
      "contrabandişti",
      "contrabandist"
    ],
    [
      "guvernamentale",
      "guvernamental"
    ],
    [
      "negaţiilor",
      "neg"
    ],
    [
      "scandalos",
      "scandal"
    ]
  ],
  "russian": [
    [
      "женился",
      "жен"
    ],
    [
      "наркотических",
      "наркотическ"
    ],
    [
      "полкомнаты",
      "полкомнат"
    ],
    [
      "скрыто",
      "скрыт"
    ]
  ],
  "spanish": [
    [
      "comienza",
      "comienz"
    ],
    [
      "estambre",
      "estambr"
    ],
    [
      "manejen",
      "manej"
    ],
    [
      "reclamen",
      "reclam"
    ]
  ],
  "swedish": [
    [
      "fransar",
      "frans"
    ],
    [
      "kapriser",
      "kapris"
    ],
    [
      "oåterkalleliga",
      "oåterkalle"
    ],
    [
      "svänga",
      "sväng"
    ]
  ],
  "tamil": [
    [
      "அரபசன",
      "அரபச"
    ],
    [
      "உலகமய",
      "உலகம"
    ],
    [
      "ஞணநமன",
      "ஞணநம"
    ],
    [
      "பரசமய",
      "பரசம"
    ]
  ],
  "turkish": [
    [
      "dilimi",
      "dil"
    ],
    [
      "ilgilileri",
      "ilgili"
    ],
    [
      "niyetim",
      "niyet"
    ],
    [
      "tutulmalıdır",
      "tutulmal"
    ]
  ]
}
