// feature: F10
use streaming_iterator::StreamingIterator;
use quorvex::{Language, Parser, Query, QueryCursor, QueryPredicateArg};
use quorvex_language::LanguageFn;

unsafe extern "C" { fn quorvex_traversal() -> *const (); }

fn main() {
    let language = Language::new(unsafe { LanguageFn::from_raw(quorvex_traversal) });
    let source = b"let alpha = alpha; let beta = gamma;";
    let mut parser = Parser::new();
    parser.set_language(&language).unwrap();
    let tree = parser.parse(source, None).unwrap();
    let scenario = std::env::args().nth(1).unwrap();
    if scenario == "whole-text" {
        for (literal, expected) in [("let alpha = alpha;", 1), ("let alpha=alpha;", 0), ("Let alpha = alpha;", 0)] {
            let text = format!("((statement) @item (#eq? @item \"{literal}\") (#match? @item \"alpha\"))");
            let q = Query::new(&language, &text).unwrap();
            let mut cursor = QueryCursor::new();
            let mut matches = cursor.matches(&q, tree.root_node(), |node: quorvex::Node| source[node.start_byte()..node.end_byte()].chunks(3));
            let mut count = 0;
            while matches.next().is_some() { count += 1; assert!(count <= 2, "Predicate cursor did not exhaust"); }
            assert_eq!(count, expected);
        }
        return;
    }
    if scenario == "invalid" {
        assert!(Query::new(&language, "((binding) @name (#eq? @name alpha))").is_ok());
        for condition in ["#eq? @name", "#eq? @name alpha extra", "#not-eq? alpha @name", "#match? @name", "#match? @name alpha extra", "#match? alpha alpha", "#not-match? @name @name", "#any-of?", "#any-of? alpha", "#any-of? @name @name", "#not-any-of? @name @name", "#match? @name \"[\""] {
            let text = format!("((binding) @name ({condition}))");
            assert!(Query::new(&language, &text).is_err(), "{condition}");
        }
        return;
    }
    if scenario == "metadata" {
        let q = Query::new(&language, "((binding) @name (#set! role definition) (#is? local) (#is-not? external) (#custom? @name value))").unwrap();
        let settings = q.property_settings(0);
        assert_eq!(settings.len(), 1);
        assert_eq!((&*settings[0].key, settings[0].value.as_deref()), ("role", Some("definition")));
        let properties = q.property_predicates(0);
        assert_eq!(properties.len(), 2);
        let mut observed: Vec<_> = properties.iter().map(|(p, positive)| (&*p.key, *positive)).collect();
        observed.sort();
        assert_eq!(observed, vec![("external", false), ("local", true)]);
        let predicates = q.general_predicates(0);
        assert_eq!(predicates.len(), 1);
        assert_eq!(&*predicates[0].operator, "custom?");
        assert_eq!(predicates[0].args.len(), 2);
        let QueryPredicateArg::Capture(id) = predicates[0].args[0] else { panic!("expected capture argument") };
        assert_eq!(q.capture_names()[id as usize], "name");
        assert!(matches!(&predicates[0].args[1], QueryPredicateArg::String(s) if &**s == "value"));
        let mut cursor = QueryCursor::new();
        let mut matches = cursor.matches(&q, tree.root_node(), source.as_slice());
        let mut count = 0;
        while matches.next().is_some() { count += 1; assert!(count <= 2, "Predicate cursor did not exhaust"); }
        assert_eq!(count, 2);
        return;
    }
    if scenario == "equality" {
        for (condition, expected) in [("#eq? @a @b", vec!["alpha"]), ("#not-eq? @a @b", vec!["beta"])] {
            let text = format!("((statement item: (binding) @a value: (identifier) @b) ({condition}))");
            let q = Query::new(&language, &text).unwrap();
            let mut cursor = QueryCursor::new();
            let mut matches = cursor.matches(&q, tree.root_node(), source.as_slice());
            let mut values = Vec::new();
            while let Some(m) = matches.next() {
                assert!(values.len() < 2, "Predicate cursor did not exhaust");
                let capture = m.captures().iter().find(|c| q.capture_names()[c.index as usize] == "a").unwrap();
                values.push(capture.node.utf8_text(source).unwrap().to_owned());
            }
            assert_eq!(values, expected);
        }
        for (condition, expected) in [("#eq? @name alpha", 0), ("#not-eq? @name zeta", 1)] {
            let text = format!("((document (statement item: (binding) @name)+) ({condition}))");
            let q = Query::new(&language, &text).unwrap();
            let mut cursor = QueryCursor::new();
            let mut matches = cursor.matches(&q, tree.root_node(), source.as_slice());
            let mut count = 0;
            while matches.next().is_some() { count += 1; assert!(count <= 2, "Predicate cursor did not exhaust"); }
            assert_eq!(count, expected);
        }
        return;
    }
    let pattern = "((binding) @name (%s))";
    let cases: &[(&str, &[&str])] = match scenario.as_str() {
        "membership" => &[("#any-of? @name alpha gamma", &["alpha"]),
                          ("#not-any-of? @name alpha gamma", &["beta"]),
                          ("#any-of? @name delta", &[])],
        "regex" => &[("#match? @name \"^a\"", &["alpha"]),
                     ("#not-match? @name \"^a\"", &["beta"])],
        _ => panic!("unknown scenario"),
    };
    for (condition, expected) in cases {
        let q = Query::new(&language, &pattern.replace("%s", condition)).unwrap();
        let mut cursor = QueryCursor::new();
        let mut matches = cursor.matches(&q, tree.root_node(), source.as_slice());
        let mut values = Vec::new();
        while let Some(m) = matches.next() {
            assert!(values.len() < 2, "Predicate cursor did not exhaust");
            values.push(m.captures()[0].node.utf8_text(source).unwrap().to_owned());
        }
        assert_eq!(values, *expected);
    }
    if scenario == "regex" {
        for (condition, expected) in [("#match? @name \"^a\"", 0), ("#not-match? @name \"^z\"", 1)] {
            let text = format!("((document (statement item: (binding) @name)+) ({condition}))");
            let q = Query::new(&language, &text).unwrap();
            let mut cursor = QueryCursor::new();
            let mut matches = cursor.matches(&q, tree.root_node(), source.as_slice());
            let mut count = 0;
            while matches.next().is_some() { count += 1; assert!(count <= 2, "Predicate cursor did not exhaust"); }
            assert_eq!(count, expected);
        }
    }
}
