# feature: F01
"""Public token-stream transport; expected tokens are supplied by each test."""

from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory


F01_LEXER_BRIDGE = r'''
#include "aro.h"
#include <stdlib.h>

static void emit_type(TokenType type) {
    switch (type) {
#define EMIT(t) case t: printf("\"" #t "\""); break
        EMIT(TOK_IDENTIFIER); EMIT(TOK_KEYWORD); EMIT(TOK_INTEGER_LIT);
        EMIT(TOK_FLOAT_LIT); EMIT(TOK_STRING_LIT); EMIT(TOK_OPERATOR);
        EMIT(TOK_PUNCT); EMIT(TOK_COMMENT); EMIT(TOK_WHITESPACE);
        EMIT(TOK_NEWLINE); EMIT(TOK_EOF);
#undef EMIT
        default: printf("%d", (int)type); break;
    }
}

int main(int argc, char **argv) {
    if (argc != 3) { fputs("Expected trivia and diagnostic modes\n", stderr); return 2; }
    size_t size = 0, capacity = 4096;
    char *data = malloc(capacity);
    if (!data) { fputs("Cannot allocate input\n", stderr); return 2; }
    int ch;
    while ((ch = getchar()) != EOF) {
        if (size + 1 == capacity) {
            capacity *= 2;
            char *next = realloc(data, capacity);
            if (!next) { free(data); fputs("Cannot grow input\n", stderr); return 2; }
            data = next;
        }
        data[size++] = (char)ch;
    }
    if (ferror(stdin)) { free(data); fputs("Cannot read input\n", stderr); return 2; }
    data[size] = '\0';
    Source source = {.data = data, .len = size, .filename = "input.swift"};
    TokenStream stream = {0};
    token_stream_init(&stream, 16);
    LexerDiagnostics *diagnostics = NULL;
    if (atoi(argv[2])) {
        diagnostics = lexer_diagnostics_new();
        if (!diagnostics) {
            token_stream_free(&stream);
            free(data);
            fputs("Cannot allocate diagnostics\n", stderr);
            return 2;
        }
    }
    int status = lexer_tokenize(&source, &stream, atoi(argv[1]), diagnostics);
    printf("{\"status\":%d,\"tokens\":[", status);
    for (size_t i = 0; i < stream.count; ++i) {
        const Token *t = &stream.tokens[i];
        if (i) putchar(',');
        printf("{\"type\":");
        emit_type(t->type);
        printf(",\"pos\":%u,\"len\":%u,\"line\":%u,\"col\":%u,"
               "\"has_leading_newline\":%u}",
               t->pos, t->len, t->line, t->col, t->has_leading_newline);
    }
    printf("],\"diagnostics\":[");
    if (diagnostics) {
        for (size_t i = 0; i < lexer_diagnostic_count(diagnostics); ++i) {
            if (i) putchar(',');
            printf("{\"line\":%u,\"col\":%u,\"message_hex\":",
                   lexer_diagnostic_line(diagnostics, i),
                   lexer_diagnostic_col(diagnostics, i));
            const unsigned char *message = (const unsigned char *)
                lexer_diagnostic_message(diagnostics, i);
            if (message) {
                putchar('"');
                for (; *message; ++message) printf("%02x", *message);
                putchar('"');
            } else {
                printf("null");
            }
            putchar('}');
        }
    }
    puts("]}");
    lexer_diagnostics_free(diagnostics);
    token_stream_free(&stream);
    free(data);
    return 0;
}
'''


@pytest.fixture(scope="session")
def f01_observe_lexer():
    """Use the harness's product cwd and its Make entry, never a source copy."""
    product = Path.cwd()
    library = build_library(
        ["make", "-j2", "CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0", "debug"],
        library="build/native/libAroFrontend.a", cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(
            F01_LEXER_BRIDGE, directory, compiler=["cc"],
            include_dirs=[product / "include"], libraries=[library],
            ldflags=[str(product / "tests" / "stubs.c")],
        )

        def tokenize(source, *, skip_trivia=True, diagnostics=False):
            result = run_bridge(
                bridge, [str(int(skip_trivia)), str(int(diagnostics))], input=source,
            ).json("stdout")
            assert result["status"] == 0, result
            for diagnostic in result["diagnostics"]:
                raw = diagnostic.pop("message_hex")
                diagnostic["message"] = None if raw is None else bytes.fromhex(raw).decode("utf-8")
            return result

        yield tokenize


@pytest.fixture(scope="session")
def f01_lexer(f01_observe_lexer):
    """Token-only reader preserving the original no-diagnostic calling path."""
    def tokenize(source, *, skip_trivia=True):
        return f01_observe_lexer(source, skip_trivia=skip_trivia)["tokens"]

    return tokenize


def f01_assert_tokens(tokens, source, expected, *, locations=True):
    """Compare a hand-labelled token sequence and its original source spans.

    Looking up the supplied lexemes only locates known fixture spans; it does
    not tokenize the source or derive categories from product observations.
    Location checks use LF fixtures; Unicode spelling tests check byte spans
    separately, without imposing a column convention on those spellings.
    """
    assert len(tokens) == len(expected) + 1, tokens
    cursor = 0
    escaped_column_offsets = {0, 1}
    for token, (kind, lexeme) in zip(tokens, expected):
        start = source.index(lexeme, cursor)
        # A caller may leave incidental category boundaries open while still
        # checking the exact token spelling, span, order and location.
        kinds = (kind,) if isinstance(kind, str) else kind
        assert kinds, "Expected at least one token category"
        assert token["type"] in {"TOK_" + item for item in kinds}, (lexeme, token)
        assert token["pos"] == len(source[:start].encode("utf-8")), (lexeme, token)
        assert token["len"] == len(lexeme.encode("utf-8")), (lexeme, token)
        if locations:
            assert token["line"] == source[:start].count("\n") + 1, (lexeme, token)
            column = start - source.rfind("\n", 0, start)
            escaped = (start > 0 and source[start - 1] == "`"
                       and source[start + len(lexeme):start + len(lexeme) + 1] == "`")
            if escaped:
                escaped_column_offsets &= {column - token["col"]}
                assert escaped_column_offsets, (lexeme, token)
            else:
                assert token["col"] == column, (lexeme, token)
        cursor = start + len(lexeme)
    eof = tokens[-1]
    assert (eof["type"], eof["pos"], eof["len"]) == (
        "TOK_EOF", len(source.encode("utf-8")), 0,
    ), eof
    if locations:
        assert eof["line"] == source.count("\n") + 1, eof
        assert eof["col"] == len(source) - source.rfind("\n"), eof
