# feature: F12
"""Snippet consumer and source-coordinate/HTML observations."""
import re
from html.parser import HTMLParser
from _helpers import ProbeBuilder
from F02_helpers import ANALYSIS_SOURCE

SNIPPET_SOURCE = ANALYSIS_SOURCE.split('fn f02_t01()', 1)[0] + r'''
use product::snippet::SnippetGenerator;
fn main() {
 let mut input=String::new();std::io::stdin().read_to_string(&mut input).unwrap();
 let req:J=serde_json::from_str(&input).unwrap();let p=&req["payload"];
 let mut b=Schema::builder();
 let body=b.add_text_field("body",opts(p["analyzer"].as_str().unwrap_or("default")));
 let other=b.add_text_field("other",TEXT);let number=b.add_i64_field("number",INDEXED);
 let mut d=VelnoraDocument::new();d.add_text(body,p["corpus"].as_str().unwrap());
 d.add_text(other,"shadow");d.add_i64(number,7);
 let idx=Index::create_in_ram(b.build());
 if p["analyzer"]=="bigrams" {
  idx.tokenizers().register("bigrams",TextAnalyzer::builder(NgramTokenizer::new(2,2,false).unwrap()).filter(LowerCaser).build());
 }
 let mut writer:IndexWriter=idx.writer(50_000_000).unwrap();writer.add_document(d).unwrap();writer.commit().unwrap();
 let s=idx.reader().unwrap().searcher();
 let q=QueryParser::for_index(&idx,vec![body]).parse_query(p["query"].as_str().unwrap()).unwrap();
 let mut g=SnippetGenerator::create(&s,q.as_ref(),body).unwrap();
 if let Some(n)=p["limit"].as_u64(){g.set_max_num_chars(n as usize);}
 let snippet=if let Some(v)=p["values"].as_array(){
  let mut doc=VelnoraDocument::new();doc.add_text(other,"ignored field alpha");
  for value in v {doc.add_text(body,value.as_str().expect("text-field input must be text"));}
  g.snippet_from_doc(&doc)
 } else {g.snippet(p["text"].as_str().unwrap())};
 let r=snippet.fragment_range();
 println!("{}",json!({"fragment":snippet.fragment(),"range":[r.start,r.end],
 "highlights":snippet.highlighted().iter().map(|r|vec![r.start,r.end]).collect::<Vec<_>>(),
 "empty":snippet.is_empty(),"html":snippet.to_html()}));
}
'''


def snippet_result(probe, *, text=None, values=None, query='alpha',
                   corpus='alpha beta café shadow русский текст', analyzer='default', limit=None):
    return probe.run_json(operation='snippet', payload=dict(
        text=text, values=values, query=query, corpus=corpus, analyzer=analyzer, limit=limit))


def source_occurrences(source, spellings):
    """Explicit fixture words, independently located in original UTF-8 text."""
    return [(len(source[:m.start()].encode()), len(source[:m.end()].encode()))
            for m in re.finditer(r'[^\W_]+', source)
            if m.group() in spellings]


class SnippetHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = ''
        self.spans = []
        self.start = None
        self.stack = []

    def handle_starttag(self, tag, attrs):
        assert tag == 'b' and not attrs
        self.stack.append(len(self.text.encode()))
        self.start = self.stack[0]

    def handle_endtag(self, tag):
        assert tag == 'b' and self.stack
        self.spans.append((self.stack.pop(), len(self.text.encode())))
        self.start = self.stack[0] if self.stack else None

    def handle_data(self, data):
        self.text += data

    def handle_comment(self, data):
        raise AssertionError('document content became an HTML comment')

    def handle_decl(self, decl):
        raise AssertionError('document content became an HTML declaration')


def assert_snippet(result, source, spellings, *, limit=150, full_context=False, occurrences=None):
    """Accept every bounded contiguous choice with complete eligible highlights."""
    fragment = result['fragment']
    start, end = result['range']
    raw = source.encode()
    assert 0 <= start < end <= len(raw)
    assert raw[start:end].decode() == fragment
    assert len(fragment) <= limit
    occurrences = source_occurrences(source, spellings) if occurrences is None else occurrences
    expected = []
    for left, right in occurrences:
        if left < end and right > start:
            assert start <= left < right <= end, 'highlighted token was split'
            expected.append((left-start, right-start))
    assert expected and result['empty'] is False
    assert sorted(map(tuple, result['highlights'])) == sorted(expected)
    if full_context:
        tokens = list(re.finditer(r'[^\W_]+', source))
        first = len(source[:tokens[0].start()].encode())
        last = len(source[:tokens[-1].end()].encode())
        assert start <= first and end >= last
    html = SnippetHTML()
    html.feed(result['html'])
    html.close()
    assert html.start is None
    assert html.text == fragment
    # FP-12.01: mark exactly the eligible text; overlapping occurrences can
    # share a bold run or use nested tags, and a run may be split across tags.
    coverage = lambda spans: {i for left, right in spans for i in range(left, right)}
    assert coverage(html.spans) == coverage(expected)


def assert_empty_snippet(result, source):
    # Snippet.fragment_range is a usable UTF-8 source slice, including empties.
    start, end = result['range']
    assert start == end
    assert start in {len(source[:n].encode()) for n in range(len(source)+1)}
    assert result['empty'] is True
    assert result['fragment'] == ''
    assert result['highlights'] == []
    # FP-12.01–02: the empty fragment's HTML carries no document text or spans.
    html = SnippetHTML()
    html.feed(result['html'])
    html.close()
    assert html.start is None
    assert html.text == ''
    # Tag grouping carries no source coverage when every bold run is empty.
    assert all(left == right for left, right in html.spans)
