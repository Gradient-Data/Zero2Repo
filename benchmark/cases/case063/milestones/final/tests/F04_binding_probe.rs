// feature: F04
use quorvex::{Language, Parser};
use quorvex_language::LanguageFn;

unsafe extern "C" { fn quorvex_source_probe() -> *const (); }

fn main() {
    let language = Language::new(unsafe { LanguageFn::from_raw(quorvex_source_probe) });
    let mut parser = Parser::new();
    assert!(parser.parse("a=x;", None).is_none());
    parser.set_language(&language).unwrap();
    let source = "a=é😀;\nb=ok;";
    let mut reader = |offset: usize, _: quorvex::Point| {
        let bytes = source.as_bytes();
        &bytes[offset.min(bytes.len())..(offset + 3).min(bytes.len())]
    };
    let tree = parser.parse_with_options(&mut reader, None, None).unwrap();
    let root = tree.root_node();
    assert!(!root.has_error());
    println!("{}", root.to_sexp());
    let first = root.named_child(0).unwrap().named_child(1).unwrap();
    let second = root.named_child(1).unwrap().named_child(1).unwrap();
    assert_eq!((first.start_byte(), first.end_byte()), (2, 8));
    assert_eq!((first.start_position().row, first.start_position().column, first.end_position().column), (0, 2, 8));
    assert_eq!((second.start_byte(), second.end_byte()), (12, 14));
    assert_eq!((second.start_position().row, second.start_position().column, second.end_position().column), (1, 2, 4));
}
