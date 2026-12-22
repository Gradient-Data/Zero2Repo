// feature: F09
use streaming_iterator::StreamingIterator;
use std::{cell::Cell, ops::ControlFlow};
use quorvex::{CaptureQuantifier, Language, Node, Parser, Query, QueryCursor, QueryCursorOptions, QueryErrorKind};
use quorvex_language::LanguageFn;

unsafe extern "C" { fn quorvex_traversal() -> *const (); }

fn collect(query: &Query, cursor: &mut QueryCursor, root: Node, source: &[u8]) -> Vec<(usize, Vec<(String, String)>)> {
    let mut iter = cursor.matches(query, root, source);
    let mut result: Vec<(usize, Vec<(String, String)>)> = Vec::new();
    while let Some(m) = iter.next() {
        // Largest fixture result is t14's 2000 matches; reject a
        // nonexhausting iterator before it can grow without bound.
        assert!(result.len() < 2000, "Query iterator did not exhaust");
        assert!(m.captures().len() <= 3);
        result.push((m.pattern_index, m.captures().iter().map(|c| (
            query.capture_names()[c.index as usize].to_owned(),
            c.node.utf8_text(source).unwrap().to_owned(),
        )).collect()));
    }
    for (_, captures) in &mut result { captures.sort(); }
    result.sort();
    result
}

fn main() {
    let language = Language::new(unsafe { LanguageFn::from_raw(quorvex_traversal) });
    let source = b"let alpha = (42);\nlet beta = 7;\nlet gamma = 9;";
    let mut parser = Parser::new();
    parser.set_language(&language).unwrap();
    let tree = parser.parse(source, None).unwrap();
    let mut cursor = QueryCursor::new();
    let root = tree.root_node();
    match std::env::args().nth(1).as_deref() {
        Some("t01") => {
            for (bad, kind, prefix, suffix) in [
                ("(unknown)", QueryErrorKind::NodeType, "(number) @ok ", "\n(number) @after"),
                ("(statement bogus: (_))", QueryErrorKind::Field, "(number) @ok\n\n   ", "\n(number) @after"),
                ("(group (binding))", QueryErrorKind::Structure, "(number) @ok\n ", "\n(number) @after"),
                ("(statement", QueryErrorKind::Syntax, "(number) @ok\n\n\n ", ""),
                ("((binding) (#eq? @undeclared \"x\"))", QueryErrorKind::Capture, "(number) @ok   ", "\n(number) @after"),
                // Paired translation observes that the same problem moves.
                ("(unknown)", QueryErrorKind::NodeType, "(number) @ok\n\n     ", "\n(number) @after"),
            ] {
                // FP-09.01 locates the offending construct. Its precise
                // position within that construct is not fixed by the shell.
                let text = format!("{prefix}{bad}{suffix}");
                let error = Query::new(&language, &text).unwrap_err();
                assert_eq!(error.kind, kind);
                assert!((prefix.len()..=prefix.len() + bad.len()).contains(&error.offset));
                let before = &text[..error.offset];
                assert_eq!(error.row, before.bytes().filter(|b| *b == b'\n').count());
                assert_eq!(error.column, before.rsplit('\n').next().unwrap().len());
            }
            assert!(Query::new(&language, "(statement item: (binding))").is_ok());
        }
        Some("t02") => {
            let q = Query::new(&language, "(statement \"let\" item: (binding) @name value: (group inner: (number) @num))").unwrap();
            assert_eq!(collect(&q, &mut cursor, root, source), vec![(0, vec![("name".into(), "alpha".into()), ("num".into(), "42".into())])]);
            let q = Query::new(&language, "(document (statement) @first (statement) @last)").unwrap();
            let m = collect(&q, &mut cursor, root, source);
            assert!(m.iter().any(|(_, c)| c[0].1.contains("alpha") && c[1].1.contains("gamma")));
            let q = Query::new(&language, "(statement !value) @missing").unwrap();
            assert!(collect(&q, &mut cursor, root, source).is_empty());
            // A negated field the node lacks must not block the match.
            let q = Query::new(&language, "(statement !inner) @present").unwrap();
            assert_eq!(collect(&q, &mut cursor, root, source).len(), 3);
        }
        Some("t03") => {
            let all = Query::new(&language, "_ @node").unwrap();
            let named = Query::new(&language, "(_) @node").unwrap();
            let a = collect(&all, &mut cursor, root, source);
            let n = collect(&named, &mut cursor, root, source);
            assert!(a.len() > n.len());
            assert!(a.iter().any(|(_, c)| c[0].1 == "let"));
            assert!(!n.iter().any(|(_, c)| c[0].1 == "let"));
            let q = Query::new(&language, "(_value) @v\n(_value/number) @n").unwrap();
            let results = collect(&q, &mut cursor, root, source);
            assert!(results.iter().any(|(p, c)| *p == 0 && c[0].1 == "(42)"));
            assert!(results.iter().any(|(p, c)| *p == 1 && c[0].1 == "7"));
            assert!(!results.iter().any(|(p, c)| *p == 1 && c[0].1 == "(42)"));
            let bad = b"let alpha = 42";
            let tree = parser.parse(bad, None).unwrap();
            let q = Query::new(&language, "(ERROR) @error\n(MISSING) @missing\n(MISSING \";\") @close").unwrap();
            let results = collect(&q, &mut cursor, tree.root_node(), bad);
            assert!(results.iter().any(|(p, _)| *p == 1), "{}", tree.root_node().to_sexp());
            assert!(results.iter().any(|(p, _)| *p == 2));
            let bad = b"@";
            let tree = parser.parse(bad, None).unwrap();
            assert!(collect(&q, &mut cursor, tree.root_node(), bad).iter().any(|(p, _)| *p == 0));
        }
        Some("t06") => {
            assert!(Query::new(&language, "((_) . (_))").is_ok());
            assert!(Query::new(&language, "(document (_) .)").is_ok());
            for text in ["((_) .)", "(. (_))", "[(_) .]", "[. (_)]"] {
                let err = Query::new(&language, text).unwrap_err();
                assert!(matches!(err.kind, QueryErrorKind::Syntax | QueryErrorKind::Structure));
                assert!(err.offset < text.len());
                assert_eq!(err.row, 0);
                assert_eq!(err.column, err.offset);
            }
        }
        Some("t04") => {
            let q = Query::new(&language, "(document (statement)+ @s)").unwrap();
            let m = collect(&q, &mut cursor, root, source);
            assert!(m.iter().any(|(_, c)| c.len() == 3 && c.iter().all(|(name, _)| name == "s")));
            let q = Query::new(&language, "[(group) (number)] @value").unwrap();
            let values: Vec<_> = collect(&q, &mut cursor, root, source).into_iter().flat_map(|(_, c)| c.into_iter().map(|(_, v)| v)).collect();
            assert!(values.contains(&"(42)".to_owned()) && values.contains(&"7".to_owned()));
            let empty = parser.parse("", None).unwrap();
            for pattern in ["(document (statement)* @s)", "(document (statement)? @s)"] {
                let q = Query::new(&language, pattern).unwrap();
                let m = collect(&q, &mut cursor, empty.root_node(), b"");
                assert_eq!(m.len(), 1);
                assert!(m[0].1.is_empty());
            }
            let q = Query::new(&language, "((statement) @a (statement) @b)").unwrap();
            let m = collect(&q, &mut cursor, root, source);
            assert!(m.iter().any(|(_, c)| c[0].1.contains("alpha") && c[1].1.contains("beta")));
        }
        Some("t05") => {
            let q = Query::new(&language, "(document . (statement) @first (statement) @second .)").unwrap();
            let m = collect(&q, &mut cursor, root, source);
            assert!(m.iter().any(|(_, c)| c[0].1.contains("alpha") && c[1].1.contains("gamma")));
            let q = Query::new(&language, "(document . (statement) @first . (statement) @second)").unwrap();
            let m = collect(&q, &mut cursor, root, source);
            assert_eq!(m.len(), 1);
            assert!(m[0].1[0].1.contains("alpha") && m[0].1[1].1.contains("beta"));
            let q = Query::new(&language, "(document (statement) @a . (comment)? . (statement) @b)").unwrap();
            assert_eq!(collect(&q, &mut cursor, root, source).len(), 2);
            for quantifier in ["?", "*"] {
                for pattern in [
                    format!("(document . (statement) @only . (comment){quantifier} .)"),
                    format!("(document . (comment){quantifier} . (statement) @only .)"),
                ] {
                    let q = Query::new(&language, &pattern).unwrap();
                    for (text, expected) in [("let alpha = 1;", 1), ("let alpha = 1; let beta = 2;", 0)] {
                        let tree = parser.parse(text, None).unwrap();
                        let found = collect(&q, &mut cursor, tree.root_node(), text.as_bytes());
                        assert_eq!(found.len(), expected, "{pattern}: {text}");
                        if expected == 1 { assert_eq!(found[0].1, vec![("only".into(), text.into())]); }
                    }
                }
            }
        }
        Some("t07") => {
            let q = Query::new(&language, "(binding) @name\n(number) @number").unwrap();
            let m = collect(&q, &mut cursor, root, source);
            assert_eq!(m.iter().filter(|(p, _)| *p == 0).count(), 3);
            assert_eq!(m.iter().filter(|(p, _)| *p == 1).count(), 3);
            let mut iter = cursor.captures(&q, root, source.as_slice());
            let mut spans = Vec::new();
            while let Some((m, i)) = iter.next() { assert!(spans.len() < 6); spans.push(m.captures()[*i].node.start_byte()); }
            assert_eq!(spans.len(), 6);
            assert!(spans.windows(2).all(|p| p[0] <= p[1]));
            assert!(iter.next().is_none());
            drop(iter);
            assert_eq!(collect(&q, &mut cursor, root.named_child(0).unwrap(), source).len(), 2);
        }
        Some("t10") => {
            let q = Query::new(&language, "(document (statement (group (number) @n))) @root").unwrap();
            cursor.set_max_start_depth(Some(0));
            assert_eq!(collect(&q, &mut cursor, root, source).len(), 1);
            let q = Query::new(&language, "(statement) @s").unwrap();
            assert!(collect(&q, &mut cursor, root, source).is_empty());
            cursor.set_max_start_depth(Some(1));
            assert_eq!(collect(&q, &mut cursor, root, source).len(), 3);
        }
        Some("t13") => {
            // Without a limit, every pairing of sibling statements is delivered,
            // however many partial matches are pending at once.
            let count = 30;
            let statements: Vec<_> = (0..count).map(|index| format!("let item{}{} = 1;",
                char::from(b'a' + (index / 26) as u8), char::from(b'a' + (index % 26) as u8))).collect();
            let many = statements.join("\n");
            let many_tree = parser.parse(&many, None).unwrap();
            let pairs = Query::new(&language, "(document (statement) @a (statement) @b)").unwrap();
            let mut fresh = QueryCursor::new();
            let all = collect(&pairs, &mut fresh, many_tree.root_node(), many.as_bytes());
            let mut expected = Vec::new();
            for first in 0..count {
                for second in first + 1..count {
                    expected.push((0, vec![("a".into(), statements[first].clone()), ("b".into(), statements[second].clone())]));
                }
            }
            expected.sort();
            assert_eq!(all, expected);
            assert!(!fresh.did_exceed_match_limit());
            let q = Query::new(&language, "(binding) @name").unwrap();
            let baseline = collect(&q, &mut cursor, root, source);
            assert_eq!(baseline.len(), 3);
            assert!(!cursor.did_exceed_match_limit());
            cursor.set_match_limit(1);
            assert_eq!(cursor.match_limit(), 1);
            let limited = collect(&q, &mut cursor, root, source);
            assert!(limited.iter().all(|item| baseline.contains(item)));
            assert!(limited.windows(2).all(|pair| pair[0] != pair[1]));
            assert!(limited.len() == baseline.len() || cursor.did_exceed_match_limit());
            // A budget may reduce the result set. Any omitted result must be
            // accompanied by the public incompleteness indicator.
            let mut limited_cursor = QueryCursor::new();
            limited_cursor.set_match_limit(1);
            assert_eq!(limited_cursor.match_limit(), 1);
            let capped = collect(&pairs, &mut limited_cursor, many_tree.root_node(), many.as_bytes());
            assert!(capped.len() == all.len() || limited_cursor.did_exceed_match_limit());
            assert!(capped.iter().all(|item| all.contains(item)));
            assert!(capped.windows(2).all(|pair| pair[0] != pair[1]));
            // A new execution under the default cursor resets the indicator.
            let mut unlimited = QueryCursor::new();
            assert_eq!(collect(&pairs, &mut unlimited, many_tree.root_node(), many.as_bytes()).len(), all.len());
            assert!(!unlimited.did_exceed_match_limit());
        }
        Some("t11") => {
            let text = "(statement item: (binding) @name value: (_) @value)\n(number) @number";
            let mut q = Query::new(&language, text).unwrap();
            let before = collect(&q, &mut cursor, root, source);
            assert_eq!(before.iter().filter(|(p, _)| *p == 0).count(), 3);
            assert_eq!(before.iter().filter(|(p, _)| *p == 1).count(), 3);
            q.disable_pattern(1);
            q.disable_capture("name");
            let after = collect(&q, &mut cursor, root, source);
            assert_eq!(after.len(), 3);
            assert!(after.iter().all(|(p, c)| *p == 0 && c.len() == 1 && c[0].0 == "value"));
            let q = Query::new(&language, "(statement item: (binding) @name value: (_) @value)").unwrap();
            let mut iter = cursor.captures(&q, root, source.as_slice());
            let (m, _) = iter.next().unwrap();
            m.remove();
            let mut remaining = Vec::new();
            while let Some((m, i)) = iter.next() { assert!(remaining.len() < 4); remaining.push(m.captures()[*i].node.utf8_text(source).unwrap().to_owned()); }
            assert_eq!(remaining.len(), 4);
            assert!(!remaining.contains(&"(42)".to_owned()));
        }
        Some("t12") => {
            let text = "(binding) @name\n(number)+ @nums";
            let mut q = Query::new(&language, text).unwrap();
            assert_eq!(q.pattern_count(), 2);
            assert_eq!(q.start_byte_for_pattern(0), 0);
            assert_eq!(q.start_byte_for_pattern(1), text.find("(number)").unwrap());
            assert!(q.end_byte_for_pattern(0) <= q.start_byte_for_pattern(1));
            assert_eq!(q.capture_names(), &["name", "nums"]);
            assert_eq!(q.capture_quantifiers(0), &[CaptureQuantifier::One, CaptureQuantifier::Zero]);
            assert_eq!(q.capture_quantifiers(1), &[CaptureQuantifier::Zero, CaptureQuantifier::OneOrMore]);
            assert!(q.is_pattern_rooted(0));
            let copy = q.deep_clone();
            q.disable_pattern(0);
            assert_eq!(collect(&q, &mut cursor, root, source).len(), 3);
            assert_eq!(collect(&copy, &mut cursor, root, source).len(), 6);
        }
        Some("t14") => {
            let long_source = "let alpha = 42;\n".repeat(2000);
            let tree = parser.parse(&long_source, None).unwrap();
            let q = Query::new(&language, "(statement item: (binding) @name value: (number) @value)").unwrap();
            assert_eq!(collect(&q, &mut cursor, tree.root_node(), long_source.as_bytes()).len(), 2000);
            for captures_mode in [false, true] {
                let stop = Cell::new(true);
                let called = Cell::new(false);
                let mut callback = |_: &quorvex::QueryCursorState| {
                    called.set(true);
                    if stop.get() { ControlFlow::Break(()) } else { ControlFlow::Continue(()) }
                };
                if captures_mode {
                    let mut it = cursor.captures_with_options(&q, tree.root_node(), long_source.as_bytes(), QueryCursorOptions::new().progress_callback(&mut callback));
                    let mut count = 0;
                    while let Some((m, _)) = it.next() { assert_eq!(m.captures().len(), 2); count += 1; assert!(count <= if captures_mode {4000} else {2000}); }
                    assert!(called.get() && count < 4000);
                    stop.set(false);
                    assert!(it.next().is_none());
                } else {
                    let mut it = cursor.matches_with_options(&q, tree.root_node(), long_source.as_bytes(), QueryCursorOptions::new().progress_callback(&mut callback));
                    let mut count = 0;
                    while let Some(m) = it.next() { assert_eq!(m.captures().len(), 2); count += 1; assert!(count <= if captures_mode {4000} else {2000}); }
                    assert!(called.get() && count < 2000);
                    stop.set(false);
                    assert!(it.next().is_none());
                }
                assert_eq!(collect(&q, &mut cursor, tree.root_node(), long_source.as_bytes()).len(), 2000);
            }
            // A match that starts at the first statement and can only finish at the
            // last one is still pending when execution is cancelled: it is discarded.
            let pending_source = format!("{}let omega = (5);", long_source);
            let pending_tree = parser.parse(&pending_source, None).unwrap();
            let q = Query::new(&language, "(document . (statement) @first (statement value: (group)) @last)").unwrap();
            let complete = collect(&q, &mut cursor, pending_tree.root_node(), pending_source.as_bytes());
            assert_eq!(complete.len(), 1);
            assert_eq!(complete[0].1.len(), 2);
            let mut callback = |_: &quorvex::QueryCursorState| ControlFlow::<()>::Break(());
            let mut it = cursor.matches_with_options(&q, pending_tree.root_node(), pending_source.as_bytes(), QueryCursorOptions::new().progress_callback(&mut callback));
            assert!(it.next().is_none());
        }
        _ => panic!("unknown scenario"),
    }
}
