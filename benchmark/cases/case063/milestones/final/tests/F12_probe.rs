// feature: F12
use std::sync::atomic::AtomicUsize;
use quorvex::Language;
use quorvex_language::LanguageFn;
use quorvex_tags::{Error, Tag, TagsConfiguration, TagsContext};

extern "C" { fn quorvex_traversal() -> *const (); fn quorvex_scope_probe() -> *const (); }
fn language(scope: bool) -> Language {
    unsafe { LanguageFn::from_raw(if scope { quorvex_scope_probe } else { quorvex_traversal }).into() }
}
fn config(scope: bool, query: &str, locals: &str) -> TagsConfiguration {
    TagsConfiguration::new(language(scope), query, locals).unwrap()
}
fn tags(c: &TagsConfiguration, source: &str) -> (Vec<Tag>, bool) {
    let mut ctx = TagsContext::new();
    let (iter, error) = ctx.generate_tags(c, source.as_bytes(), None).unwrap();
    // All name captures in these fixtures are nonempty and unique by span.
    let collected = iter.take(source.len() + 1).collect::<Result<Vec<_>, _>>().unwrap();
    assert!(collected.len() <= source.len(), "Tag iterator did not exhaust");
    (collected, error)
}
fn names(c: &TagsConfiguration, source: &str, tags: &[Tag]) -> Vec<(String, String)> {
    let mut result: Vec<_> = tags.iter().map(|t| (source[t.name_range.clone()].into(), c.syntax_type_name(t.syntax_type_id).into())).collect();
    result.sort(); result
}
fn main() {
    match std::env::args().nth(1).unwrap().as_str() {
        "t01" => {
            let s = "let alpha = beta; let gamma = 3;\nlet delta = 4;";
            let c = config(false, "(statement item: (binding) @name) @definition.widget\n(statement value: (identifier) @name) @reference.gadget", "");
            let (ts, bad) = tags(&c, s); assert!(!bad);
            assert_eq!(names(&c, s, &ts), vec![("alpha".into(), "widget".into()), ("beta".into(), "gadget".into()), ("delta".into(), "widget".into()), ("gamma".into(), "widget".into())]);
            // FP-12.01: entity, name, and line are distinct input intervals.
            for (name, entity, kind, definition) in [
                ("alpha", "let alpha = beta;", "widget", true),
                ("beta", "let alpha = beta;", "gadget", false),
                ("gamma", "let gamma = 3;", "widget", true),
                ("delta", "let delta = 4;", "widget", true),
            ] {
                let tag = ts.iter().find(|t| &s[t.name_range.clone()] == name).unwrap();
                let start = s.find(name).unwrap();
                let end = start + name.len();
                let entity_start = s.find(entity).unwrap();
                let line_start = s[..start].rfind('\n').map_or(0, |i| i + 1);
                let line_end = s[end..].find('\n').map_or(s.len(), |i| end + i);
                assert_eq!(tag.name_range, start..end);
                assert_eq!(tag.range, entity_start..entity_start + entity.len());
                assert_eq!(tag.line_range, line_start..line_end);
                assert_eq!(tag.is_definition, definition);
                assert_eq!(c.syntax_type_name(tag.syntax_type_id), kind);
                let point = |offset| {
                    let text = &s[..offset];
                    (text.bytes().filter(|b| *b == b'\n').count(), text.rsplit('\n').next().unwrap().len())
                };
                assert_eq!((tag.span.start.row, tag.span.start.column), point(start));
                assert_eq!((tag.span.end.row, tag.span.end.column), point(end));
            }
        }
        "t02" => {
            let s = "#old\n\n#one!x!\n#two!y!\nlet alpha = 1;";
            let q = r#"((comment)* @doc . (statement item: (binding) @name) @definition.item (#strip! @doc "[# !]") (#select-adjacent! @doc @definition.item))"#;
            let c = config(false, q, ""); let (ts, _) = tags(&c, s);
            assert_eq!(names(&c, s, &ts), vec![("alpha".into(), "item".into())]);
            assert_eq!(ts[0].docs.as_deref(), Some("onex\ntwoy"));
        }
        "t03" => {
            let s = "let alpha = init; use alpha; use alphabet; { use alpha; use other; } sealed { use alpha; } use later; let later = init;";
            let locals = "(definition name: (name) @local.definition)\n(block) @local.scope\n((sealed_block) @local.scope (#set! local.scope-inherits false))\n";
            let q = "((reference name: (name) @name) @reference.call (#is-not? local))";
            let c = config(true, q, locals); let (ts, _) = tags(&c, s);
            assert_eq!(names(&c, s, &ts), vec![("alpha".into(), "call".into()), ("alphabet".into(), "call".into()), ("later".into(), "call".into()), ("other".into(), "call".into())]);
        }
        "t04" => {
            let s = "use alpha;";
            for (q, expected) in [
                ("(reference name: (name) @name) @reference.first\n(reference name: (name) @name) @reference.last", vec![("alpha".into(), "first".into())]),
                ("(reference name: (name) @name @ignore) @reference.both\n(reference name: (name) @name) @reference.last", vec![("alpha".into(), "both".into())]),
            ] {
                let c = config(true, q, ""); let (ts, _) = tags(&c, s);
                assert_eq!(names(&c, s, &ts), expected);
            }
        }
        "t05" => {
            assert!(matches!(TagsConfiguration::new(language(false), "(binding) @wrong", ""), Err(Error::InvalidCapture(_))));
            assert!(matches!(TagsConfiguration::new(language(false), "(binding", ""), Err(Error::Query(_))));
            assert!(matches!(TagsConfiguration::new(language(false), "((comment) @doc (#strip! @doc \"[\"))", ""), Err(Error::Regex(_))));
        }
        "t06" => {
            let c = config(false, "(statement item: (binding) @name) @definition.item", "");
            let s = "let alpha = 1;\nlet broken = ;\nlet gamma = 2;";
            let (ts, bad) = tags(&c, s); assert!(bad);
            let found = names(&c, s, &ts); assert!(found.contains(&("alpha".into(), "item".into()))); assert!(found.contains(&("gamma".into(), "item".into())));
            let source = "let alpha = 1;\n".repeat(1000); let flag = AtomicUsize::new(1); let mut ctx = TagsContext::new();
            let cancelled = match ctx.generate_tags(&c, source.as_bytes(), Some(&flag)) { Err(Error::Cancelled) => true, Err(e) => panic!("{e:?}"), Ok((iter, _)) => matches!(iter.take(source.len() + 1).collect::<Result<Vec<_>, _>>(), Err(Error::Cancelled)) };
            assert!(cancelled);
        }
        _ => panic!("unknown scenario"),
    }
}
