# feature: F05
"""Fast-field consumer built on the earlier public index fixture."""
from _helpers import ProbeBuilder
from F01_helpers import SOURCE as SCHEMA_SOURCE

FAST_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
fn fast_values()->J {
 let mut b=Schema::builder();
 let key=b.add_u64_field("key",FAST);
 let u=b.add_u64_field("u",FAST);let i=b.add_i64_field("i",FAST);let f=b.add_f64_field("f",FAST);
 let flag=b.add_bool_field("flag",FAST);let text=b.add_text_field("text",FAST);
 let bytes=b.add_bytes_field("bytes",FAST);let date=b.add_date_field("date",FAST);let ip=b.add_ip_addr_field("ip",FAST);
 let mut docs=vec![];
 for n in 0..4 {
  let mut d=VelnoraDocument::new();d.add_u64(key,n);
  if n==1 {d.add_u64(u,0);d.add_i64(i,0);d.add_f64(f,0.0);d.add_bool(flag,false);d.add_text(text,"");d.add_bytes(bytes,&[]);d.add_date(date,DateTime::from_timestamp_secs(0));d.add_ip_addr(ip,Ipv6Addr::UNSPECIFIED);}
  if n==2 {
   for x in [7,9007199254740993,7]{d.add_u64(u,x);}
   for x in [-23,19,-23]{d.add_i64(i,x);}
   for x in [-2.5,8.125,-2.5]{d.add_f64(f,x);}
   for x in [true,false,true]{d.add_bool(flag,x);}
   for x in ["MiXeD Words","éclair","MiXeD Words"]{d.add_text(text,x);}
   for x in [vec![0,255,17],vec![42],vec![0,255,17]]{d.add_bytes(bytes,&x);}
   for x in [-8,13,-8]{d.add_date(date,DateTime::from_timestamp_secs(x));}
   for x in ["2001:db8::7","::ffff:192.0.2.9","2001:db8::7"]{d.add_ip_addr(ip,x.parse().unwrap());}
  }
  if n==3 {d.add_u64(u,41);d.add_i64(i,-61);d.add_f64(f,3.75);d.add_bool(flag,true);d.add_text(text,"Last Value");d.add_bytes(bytes,&[128,0]);d.add_date(date,DateTime::from_timestamp_secs(77));d.add_ip_addr(ip,"2001:db8::abcd".parse().unwrap());}
  docs.push(d);
 }
 let (_,s)=indexed(b.build(),docs);let mut rows=vec![];
 for seg in s.segment_readers(){let ff=seg.fast_fields();
  let keys=ff.u64("key").unwrap();let us=ff.u64("u").unwrap();let is=ff.i64("i").unwrap();let fs=ff.f64("f").unwrap();let bs=ff.bool("flag").unwrap();let ds=ff.date("date").unwrap();let ips=ff.ip_addr("ip").unwrap();
  let ts=ff.str("text").unwrap();let bin=ff.bytes("bytes").unwrap();
  for doc in 0..seg.max_doc(){
   // FP-05.01: an absent column contributes no values, just like an empty
   // per-document iterator; segment layout is not a product requirement.
   let mut texts=vec![];if let Some(ts)=&ts {for ord in ts.term_ords(doc){let mut v=String::new();assert!(ts.ord_to_str(ord,&mut v).unwrap());texts.push(v);}}
   let mut bins=vec![];if let Some(bin)=&bin {for ord in bin.term_ords(doc){let mut v=vec![];assert!(bin.ord_to_bytes(ord,&mut v).unwrap());bins.push(v);}}
   rows.push(json!({"key":keys.values_for_doc(doc).collect::<Vec<_>>(),"u":us.values_for_doc(doc).collect::<Vec<_>>(),"i":is.values_for_doc(doc).collect::<Vec<_>>(),"f":fs.values_for_doc(doc).collect::<Vec<_>>(),"flag":bs.values_for_doc(doc).collect::<Vec<_>>(),"text":texts,"bytes":bins,"date":ds.values_for_doc(doc).map(|v|v.into_timestamp_secs()).collect::<Vec<_>>(),"ip":ips.values_for_doc(doc).map(|v|v.to_string()).collect::<Vec<_>>() }));
  }
 }
 json!(rows)
}
fn date_precision()->J {
 let mut b=Schema::builder();let key=b.add_u64_field("key",FAST);
 let mut fields=vec![("default",b.add_date_field("default",FAST))];
 for (name,p) in [("seconds",DateTimePrecision::Seconds),("millis",DateTimePrecision::Milliseconds),("micros",DateTimePrecision::Microseconds),("nanos",DateTimePrecision::Nanoseconds)]{fields.push((name,b.add_date_field(name,DateOptions::default().set_fast().set_precision(p))));}
 let inputs=[1_987_654_321,-1_987_654_321,999_999_999,-999_999_999,1_000_001,-1_000_001,999,-999,0];
 let docs=inputs.iter().enumerate().map(|(n,&v)|{let mut d=VelnoraDocument::new();d.add_u64(key,n as u64);for (_,f) in &fields{d.add_date(*f,DateTime::from_timestamp_nanos(v));}d}).collect();
 let (_,s)=indexed(b.build(),docs);let mut rows=vec![];
 for seg in s.segment_readers(){let ff=seg.fast_fields();let keys=ff.u64("key").unwrap();for doc in 0..seg.max_doc(){let mut row=json!({"key":keys.values_for_doc(doc).collect::<Vec<_>>()});for (name,_) in &fields{let c=ff.date(name).unwrap();
 // DateTime accessors consume their receiver; Copy is not contracted.
 let secs=c.values_for_doc(doc).map(|v|v.into_timestamp_secs()).collect::<Vec<_>>();
 let millis=c.values_for_doc(doc).map(|v|v.into_timestamp_millis()).collect::<Vec<_>>();
 let micros=c.values_for_doc(doc).map(|v|v.into_timestamp_micros()).collect::<Vec<_>>();
 let nanos=c.values_for_doc(doc).map(|v|v.into_timestamp_nanos()).collect::<Vec<_>>();
 assert_eq!(secs.len(),millis.len());assert_eq!(secs.len(),micros.len());assert_eq!(secs.len(),nanos.len());
 row[*name]=json!((0..secs.len()).map(|i|[secs[i],millis[i],micros[i],nanos[i]]).collect::<Vec<_>>());}rows.push(row);}}
 json!(rows)
}
fn main(){let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();let r:J=serde_json::from_str(&input).unwrap();let out=match r["operation"].as_str().unwrap(){"values"=>fast_values(),"dates"=>date_precision(),_=>panic!("operation")};println!("{out}");}
'''
