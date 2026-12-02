// feature: F11
use std::sync::atomic::{AtomicUsize, Ordering};
use quorvex::Language;
use quorvex_highlight::{Error, HighlightConfiguration, HighlightEvent, Highlighter};
use quorvex_language::LanguageFn;

unsafe extern "C" { fn quorvex_traversal() -> *const (); fn quorvex_embedded_probe() -> *const (); fn quorvex_scope_probe() -> *const (); fn relabeled_language(abi: u32) -> *const (); }

unsafe extern "C" fn incompatible_language() -> *const () { unsafe { relabeled_language(16) } }

fn config(language: Language, query: &str, names: &[&str]) -> HighlightConfiguration {
    let mut config = HighlightConfiguration::new(language, "test", query, "", "").unwrap();
    config.configure(names);
    config
}

fn regions(config: &HighlightConfiguration, source: &[u8]) -> Vec<Option<usize>> {
    injected_regions(config, source, |_| None)
}

fn injected_regions<'a>(config: &HighlightConfiguration, source: &[u8], mut callback: impl FnMut(&str) -> Option<&'a HighlightConfiguration>) -> Vec<Option<usize>> {
    let mut result = vec![None; source.len()];
    let mut stack = Vec::new();
    let mut next = 0;
    let mut highlighter = Highlighter::new();
    for event in highlighter.highlight(config, source, None, None, |name| callback(name)).unwrap() {
        match event.unwrap() {
            HighlightEvent::HighlightStart(h) => stack.push(h.0),
            HighlightEvent::HighlightEnd => { stack.pop().unwrap(); },
            HighlightEvent::Source { start, end } => {
                assert_eq!(start, next);
                assert!(end >= start && end <= source.len());
                result[start..end].fill(stack.last().copied());
                next = end;
            }
        }
    }
    assert_eq!(next, source.len());
    assert!(stack.is_empty());
    result
}

fn with_queries(language: Language, name: &str, highlights: &str, injections: &str, locals: &str) -> HighlightConfiguration {
    let mut cfg = HighlightConfiguration::new(language, name, highlights, injections, locals).unwrap();
    cfg.configure(&["outer", "inner", "definition", "reference", "pair"]);
    cfg
}

fn main() {
    let language = Language::new(unsafe { LanguageFn::from_raw(quorvex_traversal) });
    let embedded = Language::new(unsafe { LanguageFn::from_raw(quorvex_embedded_probe) });
    let source = b"let alpha = 42;\nlet beta = 7;";
    match std::env::args().nth(1).as_deref() {
        Some("t01") => {
            assert!(HighlightConfiguration::new(language.clone(), "test", "(binding", "", "").is_err());
            assert!(HighlightConfiguration::new(language.clone(), "test", "(not_a_node) @x", "", "").is_err());
            let incompatible = Language::new(unsafe { LanguageFn::from_raw(incompatible_language) });
            assert!(HighlightConfiguration::new(incompatible, "test", "(binding) @variable", "", "").is_err());
            let cfg = config(language, "(binding) @variable\n(number) @number", &["variable", "number"]);
            let observed = regions(&cfg, source);
            assert_eq!(&observed[4..9], &[Some(0); 5]);
            assert_eq!(&observed[12..14], &[Some(1); 2]);
            assert_eq!(observed[0], None);
            assert_eq!(&observed[20..24], &[Some(0); 4]);
        }
        Some("t02") => {
            let cfg = config(language, "(binding) @function.method.builtin\n(number) @unknown", &["function", "function.builtin", "method.function"]);
            let observed = regions(&cfg, source);
            assert_eq!(&observed[4..9], &[Some(1); 5]);
            assert_eq!(&observed[12..14], &[None; 2]);
        }
        Some("t03") => {
            let text = b"let alpha = alpha; let beta = alpha;";
            let cfg = with_queries(language.clone(), "outer", "(binding) @definition\n(identifier) @reference", "", "(statement item: (binding) @local.definition value: (identifier) @local.definition-value)\n(identifier) @local.reference");
            let observed = regions(&cfg, text);
            assert_eq!(&observed[4..9], &[Some(2); 5]);
            assert_eq!(&observed[12..17], &[Some(3); 5]);
            assert_eq!(&observed[30..35], &[Some(2); 5]);
            let text = "let alpha = alpha; let alpha = beta; let beta = alpha;";
            let highlights = "((statement item: (binding) @outer value: (identifier) @v) (#eq? @v \"alpha\"))\n((statement item: (binding) @definition value: (identifier) @v) (#eq? @v \"beta\"))\n(identifier) @reference";
            let cfg = with_queries(language, "outer", highlights, "", "(statement item: (binding) @local.definition value: (identifier) @local.definition-value)\n(identifier) @local.reference");
            let observed = regions(&cfg, text.as_bytes());
            let start = text.rfind("alpha").unwrap();
            assert_eq!(&observed[start..start + 5], &[Some(2); 5]);
            let scoped = Language::new(unsafe { LanguageFn::from_raw(quorvex_scope_probe) });
            let text = "let x = red; { use x; let x = blue; use x; } use x; sealed { use x; }";
            let highlights = "((definition name: (name) @outer value: (name) @v) (#eq? @v \"red\"))\n((definition name: (name) @definition value: (name) @v) (#eq? @v \"blue\"))\n(reference name: (name) @reference)\n((reference name: (name) @pair) (#is-not? local))";
            let locals = "(block) @local.scope\n((sealed_block) @local.scope (#set! local.scope-inherits false))\n(definition name: (name) @local.definition value: (name) @local.definition-value)\n(reference name: (name) @local.reference)";
            let cfg = with_queries(scoped, "scope", highlights, "", locals);
            let observed = regions(&cfg, text.as_bytes());
            let positions: Vec<_> = text.match_indices('x').map(|(position, _)| position).collect();
            assert_eq!(positions.len(), 6);
            let actual: Vec<_> = positions.iter().map(|&position| observed[position]).collect();
            assert_eq!(actual, vec![Some(0), Some(0), Some(2), Some(2), Some(0), Some(4)]);
        }
        Some("t04") => {
            let inner = with_queries(embedded, "inner", "(number) @inner", "", "");
            let query = "((statement item: (binding) @injection.language value: (number) @injection.content) (#set! injection.language \"missing\"))";
            let outer = with_queries(language.clone(), "outer", "", query, "");
            let observed = injected_regions(&outer, source, |name| if name == "alpha" { Some(&inner) } else { None });
            assert_eq!(&observed[12..14], &[Some(1); 2]);
            let explicit = with_queries(language, "outer", "", "((number) @injection.content (#set! injection.language \"inner\"))", "");
            let observed = injected_regions(&explicit, source, |name| if name == "inner" { Some(&inner) } else { None });
            assert_eq!(&observed[12..14], &[Some(1); 2]);
            let ordered = with_queries(explicit.language.clone(), "outer", "", "((number) @injection.content (#set! injection.language \"inner\") (#set! injection.language \"missing\"))", "");
            let observed = injected_regions(&ordered, source, |name| if name == "inner" { Some(&inner) } else { None });
            assert_eq!(&observed[12..14], &[Some(1); 2]);
            let scope = Language::new(unsafe { LanguageFn::from_raw(quorvex_scope_probe) });
            let nested = b"{ { use x; } }";
            let self_cfg = with_queries(scope.clone(), "selfscope", "(document (block (reference name: (name) @inner)))", "((block (block) @injection.content) (#set! injection.self) (#set! injection.include-children))", "");
            let observed = injected_regions(&self_cfg, nested, |name| if name == "selfscope" { Some(&self_cfg) } else { None });
            assert_eq!(observed[8], Some(1));
            let parent = with_queries(scope.clone(), "parent", "(document (reference name: (name) @inner))", "((block (block) @injection.content) (#set! injection.language \"middle\") (#set! injection.include-children))", "");
            let middle = with_queries(scope, "middle", "", "((block (reference) @injection.content) (#set! injection.parent) (#set! injection.include-children))", "");
            let observed = injected_regions(&parent, nested, |name| match name { "middle" => Some(&middle), "parent" => Some(&parent), _ => None });
            assert_eq!(observed[8], Some(1));
        }
        Some("t05") => {
            let inner = with_queries(embedded, "inner", "(number) @inner", "", "");
            let middle = with_queries(language.clone(), "middle", "", "((number) @injection.content (#set! injection.language \"inner\"))", "");
            let outer = with_queries(language, "outer", "", "((statement) @injection.content (#set! injection.language \"middle\") (#set! injection.include-children))", "");
            let observed = injected_regions(&outer, source, |name| match name { "middle" => Some(&middle), "inner" => Some(&inner), _ => None });
            assert_eq!(&observed[12..14], &[Some(1); 2]);
            assert_eq!(observed[0], None);
        }
        Some("t06") => {
            let inner = with_queries(language.clone(), "inner", "(number) @inner", "", "");
            let base = "((statement) @injection.content (#set! injection.language \"inner\")";
            let excluded = with_queries(language.clone(), "outer", "", &format!("{base})"), "");
            let included = with_queries(language, "outer", "", &format!("{base} (#set! injection.include-children))"), "");
            let a = injected_regions(&excluded, source, |_| Some(&inner));
            let b = injected_regions(&included, source, |_| Some(&inner));
            assert_eq!(&a[12..14], &[None; 2]);
            assert_eq!(&b[12..14], &[Some(1); 2]);
        }
        Some("t07") => {
            let text = b"let alpha = 42;";
            let inner = with_queries(embedded, "inner", "(pair) @pair", "", "");
            let query = "([(binding) (number)] @injection.content (#set! injection.language \"inner\") (#set! injection.combined))";
            let outer = with_queries(language, "outer", "", query, "");
            let observed = injected_regions(&outer, text, |_| Some(&inner));
            assert_eq!(&observed[4..9], &[Some(4); 5]);
            assert_eq!(&observed[12..14], &[Some(4); 2]);
        }
        Some("t08") => {
            let inner = with_queries(embedded, "inner", "(number) @inner", "", "");
            let outer = with_queries(language, "outer", "(number) @outer", "((number) @injection.content (#set! injection.language \"inner\"))", "");
            let resolved = injected_regions(&outer, source, |_| Some(&inner));
            let unresolved = injected_regions(&outer, source, |_| None);
            assert_eq!(&resolved[12..14], &[Some(1); 2]);
            assert_eq!(&unresolved[12..14], &[Some(0); 2]);
        }
        Some("t11") => {
            let cfg = config(language.clone(), "(binding) @variable", &["variable"]);
            assert_eq!(&regions(&cfg, source)[4..9], &[Some(0); 5]);
            let flag = AtomicUsize::new(1);
            let long_source = "let alpha = 42;\n".repeat(5000);
            let mut highlighter = Highlighter::new();
            let result = highlighter.highlight(&cfg, long_source.as_bytes(), None, Some(&flag), |_| None);
            let cancelled = match result {
                Err(Error::Cancelled) => true,
                Err(e) => panic!("unexpected error: {e:?}"),
                Ok(events) => {
                    let mut cancelled = false;
                    for event in events {
                        match event { Err(Error::Cancelled) => { cancelled = true; break; }, Err(e) => panic!("unexpected error: {e:?}"), Ok(_) => {} }
                    }
                    cancelled
                }
            };
            assert!(cancelled);
            // Request cancellation from inside ongoing work, before the
            // injected document is processed. Both eager and lazy APIs can
            // observe this request; the returned iterator may be precomputed.
            let outer = with_queries(language, "outer", "", "((document) @injection.content (#set! injection.language \"inner\") (#set! injection.include-children))", "");
            let flag = AtomicUsize::new(0);
            let called = std::cell::Cell::new(false);
            let mut highlighter = Highlighter::new();
            let result = highlighter.highlight(&outer, long_source.as_bytes(), None, Some(&flag), |_| {
                called.set(true);
                flag.store(1, Ordering::SeqCst);
                Some(&cfg)
            });
            let cancelled = match result {
                Err(Error::Cancelled) => true,
                Err(e) => panic!("unexpected error: {e:?}"),
                Ok(events) => events.into_iter().any(|event| match event {
                    Err(Error::Cancelled) => true,
                    Err(e) => panic!("unexpected error: {e:?}"),
                    Ok(_) => false,
                }),
            };
            assert!(called.get() && cancelled);
        }
        Some("t12") => {
            let cfg = config(language, "(binding) @first\n(binding) @second", &["first", "second"]);
            let observed = regions(&cfg, source);
            assert_eq!(&observed[4..9], &[Some(1); 5]);
            assert_eq!(&observed[20..24], &[Some(1); 4]);
            let inner = with_queries(embedded, "inner", "(number) @inner", "", "");
            let outer = with_queries(cfg.language.clone(), "outer", "(number) @outer", "((number) @injection.content (#set! injection.language \"inner\"))", "");
            let injected = injected_regions(&outer, source, |_| Some(&inner));
            assert_eq!(&injected[12..14], &[Some(1); 2]);
        }
        _ => panic!("unknown scenario"),
    }
}
