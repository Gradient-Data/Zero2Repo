# feature: F01
"""Acceptance observations for the standalone Swift tokenizer.

Literal classifications follow Swift 5.9, The Swift Programming Language,
Language Reference / Lexical Structure (Identifiers and Literals). These are
hand-labelled syntax vectors, not answers computed by the product's scanner.
"""

from F01_helpers import f01_assert_tokens, f01_lexer, f01_observe_lexer


def test_source_order_spans_locations_and_empty_input(f01_lexer):
    """F01.T01 / FP-01.01: every category, original positions and EOF."""
    source = (
        'let count = 27\nvar rate: Double = 6.25;\n'
        'func label(_ value: Int) -> String { return "item" }\n'
        'let items = [count, 8]\ncount += 3\n'
    )
    expected = [
        ("KEYWORD", "let"), ("IDENTIFIER", "count"), ("OPERATOR", "="),
        ("INTEGER_LIT", "27"), ("KEYWORD", "var"), ("IDENTIFIER", "rate"),
        ("PUNCT", ":"), ("IDENTIFIER", "Double"), ("OPERATOR", "="),
        ("FLOAT_LIT", "6.25"), ("PUNCT", ";"), ("KEYWORD", "func"),
        ("IDENTIFIER", "label"), ("PUNCT", "("), ({"IDENTIFIER", "KEYWORD", "PUNCT"}, "_"),
        ("IDENTIFIER", "value"), ("PUNCT", ":"), ("IDENTIFIER", "Int"),
        ("PUNCT", ")"), ("OPERATOR", "->"), ("IDENTIFIER", "String"),
        ("PUNCT", "{"), ("KEYWORD", "return"), ("STRING_LIT", '"item"'),
        ("PUNCT", "}"), ("KEYWORD", "let"), ("IDENTIFIER", "items"),
        ("OPERATOR", "="), ("PUNCT", "["), ("IDENTIFIER", "count"),
        ("PUNCT", ","), ("INTEGER_LIT", "8"), ("PUNCT", "]"),
        ("IDENTIFIER", "count"), ("OPERATOR", "+="), ("INTEGER_LIT", "3"),
    ]
    f01_assert_tokens(f01_lexer(source), source, expected)
    operators = ["+", "-", "*", "/", "==", "!=", "<=", ">=", "&&", "||", "??", "..<", "...", "%", "^", "~", "|", "<+>", "<*>"]
    source = " ".join(operators)
    f01_assert_tokens(f01_lexer(source), source, [("OPERATOR", op) for op in operators])
    f01_assert_tokens(f01_lexer(""), "", [])


def test_identifier_and_numeric_spellings(f01_lexer):
    """F01.T02 / FP-01.02: identifiers and each promised numeric family."""
    identifiers = ["identifierBeyondEightBytes", "$0", "$total", "_cache2", "classy", "café", "变量", "🚲", "cafe\u0301"]
    # Escaped keyword spans refer to the logical identifier inside backticks.
    source = "\n".join(identifiers + ["`class`", "`return`"])
    expected = [("IDENTIFIER", word) for word in identifiers + ["class", "return"]]
    f01_assert_tokens(f01_lexer(source), source, expected, locations=False)

    escaped = "`class` `return`"
    f01_assert_tokens(f01_lexer(escaped), escaped,
                      [("IDENTIFIER", "class"), ("IDENTIFIER", "return")])
    # Context-sensitive words can be classified before or during parsing.
    # The boundary between those two phases is not a product requirement.
    keywords = "struct class enum protocol extension typealias switch case default guard defer do catch throw try public private fileprivate internal static".split()
    contextual = "actor await async open final override lazy mutating".split()
    source = " ".join(keywords)
    f01_assert_tokens(f01_lexer(source), source, [("KEYWORD", word) for word in keywords])
    source = " ".join(contextual)
    f01_assert_tokens(f01_lexer(source), source,
                      [({"IDENTIFIER", "KEYWORD"}, word) for word in contextual])
    # Non-identifier Unicode scalars must not merge with adjacent identifiers.
    operator_source = "café×变量÷otherName"
    f01_assert_tokens(f01_lexer(operator_source), operator_source,
                      [("IDENTIFIER", "café"), ("OPERATOR", "×"),
                       ("IDENTIFIER", "变量"), ("OPERATOR", "÷"),
                       ("IDENTIFIER", "otherName")], locations=False)
    for scalar in ("\u0301",):
        source = scalar + " marker"
        observed = f01_lexer(source)
        assert not any(token["type"] == "TOK_IDENTIFIER" and token["pos"] == 0
                       for token in observed), observed
        assert any(token["type"] == "TOK_IDENTIFIER" and
                   token["pos"] == len((scalar + " ").encode()) for token in observed), observed

    # Octal digits and exponent digits use separator-free spelling.
    integers = ["0", "781", "9_876", "0b101101", "0b10_01", "0o735", "0o71", "0xAb3F", "0xF_F"]
    floats = ["12.375", "6.02e23", "7.5e-3", "1_024.5", "0x1.Ap3", "0xF.8p-2", "9e4", "3E-2", "0x2p4", "4.5e+6", "0xA.Bp+3",
              "3.141_592", "0x1P3", "0xA.BP-2"]
    source = " ".join(integers + floats)
    expected = [("INTEGER_LIT", number) for number in integers]
    expected += [("FLOAT_LIT", number) for number in floats]
    f01_assert_tokens(f01_lexer(source), source, expected)


def test_string_forms_and_balanced_interpolation(f01_lexer):
    """F01.T03 / FP-01.02: strings retain complete, unsplit source spans."""
    strings = [
        '""',
        r'"a \"quote\" and \\ slash\n"',
        '"""\nfirst "quoted" line\nsecond line\n"""',
        r'#"a "quote" and \n text"#',
        r'##"a "# inside and a backslash \ end"##',
        '##"""\nraw \\n and """# inside\nlast line\n"""##',
        r'"answer: \(choose("inner", (1 + (2 * 3)))) done"',
        r'"value: \(")") tail"',
        r'"escaped: \(f("a\"b)")) tail"',
        '"""\n' + r'escaped \""" stays inside' + '\n"""',
    ]
    source = ";\n".join(strings) + "; after"
    expected = []
    for spelling in strings:
        expected.extend([("STRING_LIT", spelling), ("PUNCT", ";")])
    expected.append(("IDENTIFIER", "after"))
    f01_assert_tokens(f01_lexer(source), source, expected)


def test_trivia_filtering_nested_comments_and_newline_provenance(f01_lexer):
    """F01.T04 / FP-01.03: only the trivia-selection condition changes."""
    parts = [
        ("NEWLINE", "\n"), ("WHITESPACE", " "), ("IDENTIFIER", "alpha"),
        ("WHITESPACE", " "), ("COMMENT", "/* outer\n/* middle /* inner */ middle */ tail */"),
        ("NEWLINE", "\n"), ("WHITESPACE", " "), ("IDENTIFIER", "beta"),
        ("WHITESPACE", " "), ("COMMENT", "// decoy let z = 99"),
        ("NEWLINE", "\n"), ("WHITESPACE", "  "), ("IDENTIFIER", "gamma"),
        ("WHITESPACE", " "), ("IDENTIFIER", "delta"), ("WHITESPACE", " "),
        ("COMMENT", "/* inline */"), ("WHITESPACE", " "),
        ("IDENTIFIER", "epsilon"), ("NEWLINE", "\n"),
    ]
    crlf = "pine\r\nbirch"
    for skip, expected in [(False, [("IDENTIFIER", "pine"), ("NEWLINE", "\r\n"), ("IDENTIFIER", "birch")]),
                           (True, [("IDENTIFIER", "pine"), ("IDENTIFIER", "birch")])]:
        f01_assert_tokens(f01_lexer(crlf, skip_trivia=skip), crlf, expected)
    # A lone carriage return also ends a line: the next token starts line 2
    # in both arms, and is marked as following a newline when it is omitted.
    lone_cr = "pine\rbirch"
    for skip in (False, True):
        observed = f01_lexer(lone_cr, skip_trivia=skip)
        birch = [t for t in observed if t["type"] == "TOK_IDENTIFIER" and t["pos"] == 5]
        assert len(birch) == 1, observed
        assert (birch[0]["line"], birch[0]["col"], birch[0]["len"]) == (2, 1, 5), observed
        newlines = [t for t in observed if t["type"] == "TOK_NEWLINE"]
        if skip:
            assert newlines == [], observed
            assert birch[0]["has_leading_newline"] == 1, observed
        else:
            assert len(newlines) == 1, observed
            assert (newlines[0]["pos"], newlines[0]["len"], newlines[0]["line"], newlines[0]["col"]) == (4, 1, 1, 5), observed
    source = "".join(text for _, text in parts)
    retained = f01_lexer(source, skip_trivia=False)
    omitted = f01_lexer(source, skip_trivia=7)
    # Adjacent whitespace may be returned as one token or several. Preserve
    # every byte and each token's location, then compare the covered span.
    grouped = []
    for token in retained:
        if token['type'] == 'TOK_WHITESPACE':
            start = token['pos']
            assert token['len'] > 0
            assert token['line'] == source[:start].count('\n') + 1
            assert token['col'] == start - source.rfind('\n', 0, start)
            if grouped and grouped[-1]['type'] == 'TOK_WHITESPACE':
                previous = grouped[-1]
                assert start == previous['pos'] + previous['len']
                previous['len'] += token['len']
                continue
        grouped.append(dict(token))
    f01_assert_tokens(grouped, source, parts)
    substantive = [(kind, text) for kind, text in parts if kind == "IDENTIFIER"]
    f01_assert_tokens(omitted, source, substantive)
    # Both arms have independent content/location checks above: an empty or
    # unchanged stream cannot satisfy the contrast. EOF also follows a newline.
    assert [token["has_leading_newline"] for token in omitted] == [1, 1, 1, 0, 0, 1]
    kept_content = [token for token in retained if token["type"] in {"TOK_IDENTIFIER", "TOK_EOF"}]
    for before, after in zip(kept_content, omitted):
        for field in ("type", "pos", "len", "line", "col"):
            assert before[field] == after[field], (before, after)


def test_unterminated_construct_diagnostics_and_prefix_recovery(f01_observe_lexer):
    """F01.T05 / FP-01.04: located diagnostics, retained prefix and EOF.

    The baseline exposes message text and position, not the planned D record.
    The ledger explicitly retains that unimplemented classification obligation;
    these assertions do not infer an error code from prose or claim to test D.
    """
    expected_prefix = [
        ("KEYWORD", "let"), ("IDENTIFIER", "retained"), ("OPERATOR", "="),
        ("INTEGER_LIT", "17"), ("PUNCT", ";"),
    ]
    constructs = [
        ('"unfinished', '"unfinished"\n', '"unfinished"'),
        (r'"unfinished \(f("inner"', r'"unfinished \(f("inner"))"' + '\n', r'"unfinished \(f("inner"))"'),
        ('"""\nunfinished', '"""\nunfinished\n"""\n', '"""\nunfinished\n"""'),
        ('/* outer /* inner */ unfinished', '/* outer /* inner */ unfinished */\n', None),
    ]
    for index, (unclosed, closed, string_token) in enumerate(constructs):
        prefix = "let retained = 17;\n" + "\n" * index + " " * (index + 1)
        complete_source = prefix + closed
        incomplete_source = prefix + unclosed
        complete = f01_observe_lexer(complete_source, diagnostics=True)
        incomplete = f01_observe_lexer(incomplete_source, diagnostics=True)

        # Independently anchor the positive arm, so a missing product, an
        # always-empty stream or an always-rejecting lexer cannot pass.
        complete_expected = list(expected_prefix)
        if string_token is not None:
            complete_expected.append(("STRING_LIT", string_token))
        f01_assert_tokens(complete["tokens"], complete_source, complete_expected)
        assert complete["diagnostics"] == [], complete

        # The public position identifies this incomplete construct.
        # Additional diagnostics are allowed; exact prose and error codes are
        # deliberately not invented for the baseline's free-text interface.
        # Every position within the incomplete construct, including its EOF
        # insertion boundary, identifies this missing-delimiter problem.
        positions = {(incomplete_source[:i].count("\n") + 1,
                      i - incomplete_source.rfind("\n", 0, i))
                     for i in range(len(prefix), len(incomplete_source) + 1)}
        located = [diagnostic for diagnostic in incomplete["diagnostics"]
                   if (diagnostic["line"], diagnostic["col"]) in positions]
        assert located, incomplete
        assert any(
            isinstance(diagnostic["message"], str) and diagnostic["message"].strip()
            for diagnostic in located
        ), located

        tokens = incomplete["tokens"]
        assert len(tokens) >= len(expected_prefix) + 1, incomplete
        for before, after in zip(complete["tokens"][:len(expected_prefix)], tokens):
            for field in ("type", "pos", "len", "line", "col"):
                assert before[field] == after[field], (before, after)
        eof = tokens[-1]
        assert (eof["type"], eof["pos"], eof["len"]) == (
            "TOK_EOF", len(incomplete_source.encode("utf-8")), 0,
        ), eof

    # The located diagnostic identifies the incomplete source construct.
    # Human-readable wording may be shared by different delimiter errors.
