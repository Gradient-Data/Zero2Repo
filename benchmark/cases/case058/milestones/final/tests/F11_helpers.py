# feature: F11
"""Structured aggregation consumer using the earlier schema/index support."""
import pytest
from _helpers import ProbeBuilder
from F01_helpers import SOURCE as SCHEMA_SOURCE

AGGREGATION_SOURCE = SCHEMA_SOURCE.split("fn t01()", 1)[0] + r'''
use product::aggregation::{AggregationCollector,AggContextParams,AggregationLimitsGuard,AggregationError as AggError};
use product::aggregation::agg_req::Aggregations;
use product::query::{AllQuery,QueryParser};
fn agg_error(e:product::VelnoraError)->J {
 use product::VelnoraError::*;
 let name=match e {
 InvalidArgument(_)=>"InvalidArgument",
 SchemaError(_)=>"SchemaError",
 AggregationError(AggError::InvalidRequest(_))=>"InvalidRequest",
 AggregationError(AggError::DateHistogramParseError(_))=>"DateHistogramParseError",
 AggregationError(AggError::BucketLimitExceeded{..})=>"BucketLimitExceeded",
 other=>panic!("unexpected aggregation failure: {other:?}")};json!({"error":name})
}
fn aggregation_index(schema:Schema,docs:Vec<VelnoraDocument>,chunk:Option<usize>)->(Index,Searcher) {
 let Some(chunk)=chunk else {return indexed(schema,docs)};
 let index=Index::create_in_ram(schema);
 let mut writer:IndexWriter=index.writer_with_num_threads(1,50_000_000).unwrap();
 for (n,doc) in docs.into_iter().enumerate(){
 writer.add_document(doc).unwrap();if (n+1)%chunk==0 {writer.commit().unwrap();}}
 writer.commit().unwrap();
 let reader=index.reader().unwrap();let searcher=reader.searcher();(index,searcher)
}
fn run(p:&J)->J {
 let mut b=Schema::builder();
 b.add_u64_field("id",INDEXED|STORED);
 b.add_i64_field("i",INDEXED|FAST);b.add_u64_field("u",INDEXED|FAST);
 b.add_f64_field("f",INDEXED|FAST);b.add_bool_field("flag",INDEXED|FAST);
 b.add_text_field("text",STRING|FAST);b.add_text_field("slow",STRING);
 b.add_ip_addr_field("ip",INDEXED|FAST);b.add_json_field("j",STRING|FAST);
 let date=b.add_date_field("date",DateOptions::default().set_indexed().set_fast().set_precision(DateTimePrecision::Nanoseconds));
 let schema=b.build();
 let docs=p["docs"].as_array().unwrap().iter().enumerate().map(|(n,row)|{
 let mut row=row.clone();row["id"]=json!(n);
 let nanos=row.as_object_mut().unwrap().remove("nanos");
 let mut d=VelnoraDocument::parse_json(&schema,&row.to_string()).unwrap();
 if let Some(ns)=nanos {let a=if ns.is_array(){ns.as_array().unwrap().clone()}else{vec![ns]};
 for v in a {d.add_date(date,DateTime::from_timestamp_nanos(v.as_i64().unwrap()));}}d
 }).collect();
 let (index,s)=aggregation_index(schema,docs,p["commit_every"].as_u64().map(|n|n as usize));
 let q:Box<dyn Query>=if let Some(q)=p["query"].as_str(){QueryParser::for_index(&index,vec![]).parse_query(q).unwrap()}else{Box::new(AllQuery)};
 json!(p["requests"].as_array().unwrap().iter().map(|req|{
 let aggs:Aggregations=match serde_json::from_value(req.clone()){Ok(a)=>a,Err(_)=>return json!({"error":"RequestParse"})};
 let limits=AggregationLimitsGuard::new(None,p["limit"].as_u64().map(|v|v as u32));
 let c=AggregationCollector::from_aggs(aggs,AggContextParams::new(limits,index.tokenizers().clone()));
 match s.search(q.as_ref(),&c){Ok(r)=>json!({"result":serde_json::to_value(r).unwrap()}),Err(e)=>agg_error(e)}
 }).collect::<Vec<_>>())
}
fn main(){let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();let r:J=serde_json::from_str(&input).unwrap();println!("{}",run(&r["payload"]));}
'''


def aggregate(probe, docs, requests, *, query=None, limit=None, commit_every=None):
    observations = probe.run_json(operation="aggregate", payload={"docs": docs, "requests": requests,
                          "query": query, "limit": limit, "commit_every": commit_every}, timeout=120)
    assert isinstance(observations, list) and len(observations) == len(requests)
    for observation, request in zip(observations, requests):
        if "result" in observation:
            validate_result(observation["result"], request)
    return observations


def agg_result(observation):
    assert "result" in observation, observation
    return observation["result"]


def metric_request(field, missing=None):
    return {op: {op: dict(field=field, **({} if missing is None else {"missing": missing}))}
            for op in ("value_count", "sum", "min", "max", "avg", "stats")}


def mean_value(expected, inputs):
    return pytest.approx(expected, rel=0, abs=2e-15 * max(1, *(abs(v) for v in inputs)))


def assert_metrics(result, values):
    expected = {"count": len(values), "sum": sum(values),
                "min": min(values) if values else None,
                "max": max(values) if values else None,
                "avg": sum(values) / len(values) if values else None}
    for name, value in expected.items():
        # Judge the documented error at the input scale; online and sum/count
        # means can differ by a few rounding steps.
        expected_value = value
        if name == "avg" and value is not None:
            expected_value = mean_value(value, values)
        actual = result["stats"][name]
        assert actual is None if value is None else actual == expected_value
        actual = result["value_count" if name == "count" else name]["value"]
        assert actual is None if value is None else actual == expected_value


def bucket_pairs(result):
    return [(b["key"], b["doc_count"]) for b in result["buckets"]]


def bucket_request(kind, field, children=None, **options):
    result = {kind: {"field": field, **options}}
    if children is not None:
        result["aggs"] = children
    return {"group": result}


def aggregation_key(field, key):
    """Compare IP identities semantically, accepting equivalent address spelling."""
    if field == "ip":
        import ipaddress
        address = ipaddress.ip_address(key)
        if address.version == 4:
            address = ipaddress.IPv6Address("::ffff:" + str(address))
        return int(address)
    return key


def validate_result(result, request):
    """AggregationResults.md: validate public JSON carriers before value equality.

    Reads only serialized public results in the context of caller-owned requests;
    no collection route, segment layout, extra fields or bound tightness assumed.
    """
    assert isinstance(result, dict)
    def number(value):
        assert type(value) in (int, float), value
    def count(value):
        assert type(value) is int, value
    for name, definition in request.items():
        output = result[name]
        assert isinstance(output, dict)
        operation = next(k for k in definition if k != "aggs")
        options = definition[operation]
        children = definition.get("aggs", {})
        if operation in {"sum", "min", "max", "avg", "value_count"}:
            value = output["value"]
            if value is not None:
                number(value)
        elif operation == "stats":
            count(output["count"])
            for key in ("sum", "min", "max", "avg"):
                if output[key] is not None:
                    number(output[key])
        elif operation == "filter":
            count(output["doc_count"])
            validate_result(output, children)
        else:
            assert isinstance(output["buckets"], list)
            if operation == "terms":
                if options.get("show_term_doc_count_error") is True or (
                        "order" not in options and "show_term_doc_count_error" not in options):
                    count(output["doc_count_error_upper_bound"])
                if "doc_count_error_upper_bound" in output:
                    count(output["doc_count_error_upper_bound"])
            for bucket in output["buckets"]:
                assert isinstance(bucket, dict)
                count(bucket["doc_count"])
                if operation == "range":
                    for endpoint in ("from", "to"):
                        if endpoint in bucket:
                            number(bucket[endpoint])
                elif operation in {"histogram", "date_histogram"}:
                    number(bucket["key"])
                elif operation == "terms":
                    key = bucket["key"]
                    field = options["field"]
                    assert type(key) in (int, float, str), key
                    if field == "ip":
                        assert isinstance(key, str), key
                    elif field == "flag":
                        if isinstance(key, str):
                            assert key == options.get("missing")
                        else:
                            number(key)
                            assert key in (0, 1), key
                    elif field in {"i", "u", "f", "date"}:
                        if isinstance(key, str):
                            assert key == options.get("missing")
                        else:
                            number(key)
                    elif field == "text" and not isinstance(key, str):
                        number(key)
                        assert key == options.get("missing")
                validate_result(bucket, children)
