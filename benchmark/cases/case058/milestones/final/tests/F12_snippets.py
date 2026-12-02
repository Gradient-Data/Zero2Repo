# feature: F12
"""Query-aware source-preserving snippets and Unicode length limits."""
import pytest
from F12_helpers import (ProbeBuilder, SNIPPET_SOURCE, snippet_result,
                         assert_snippet, assert_empty_snippet)


@pytest.fixture(scope='module')
def snippet_probe():
    with ProbeBuilder() as builder:
        yield builder.build(SNIPPET_SOURCE)


def test_F12_T01(snippet_probe):
    text = 'Start <i>CAFÉ</i> &copy; &amp; &#65; & "Alpha" alpha ALPHA shadow phantom beta end'
    result = snippet_result(snippet_probe, text=text,
                            query='alpha café phantom other:shadow')
    assert_snippet(result, text, {'Alpha', 'alpha', 'ALPHA', 'CAFÉ'}, full_context=True)
    # Lowercasing plus stemming must still display the original source spans.
    text = 'Start SKIES sky and DYING end'
    result = snippet_result(snippet_probe, text=text, query='sky die',
                            corpus='skies dying', analyzer='en_stem')
    assert_snippet(result, text, {'SKIES', 'sky', 'DYING'}, full_context=True)
    # FP-12.01 and FP-02.07: retain each eligible overlapping source span.
    text = 'aBc'
    result = snippet_result(snippet_probe, text=text, query='ab OR bc',
                            corpus='abc', analyzer='bigrams')
    assert_snippet(result, text, set(), full_context=True, occurrences=[(0, 2), (1, 3)])


def test_F12_T02(snippet_probe):
    values = ['  Opening CAFÉ', 'Alpha & beta', 'last alpha tail  ']
    source = ' '.join(values).strip()
    result = snippet_result(snippet_probe, values=values, query='alpha café')
    assert_snippet(result, source, {'CAFÉ', 'Alpha', 'alpha'}, full_context=True)


def test_F12_T03(snippet_probe):
    assert_snippet(snippet_result(snippet_probe, text='alpha beta'),
                   'alpha beta', {'alpha'}, full_context=True)
    assert_snippet(snippet_result(snippet_probe, values=['alpha beta']),
                   'alpha beta', {'alpha'}, full_context=True)
    for args in [dict(values=[]), dict(values=['', '  ']),
                 dict(text=''), dict(text='beta only'),
                 dict(text='alpha', query='*'),
                 dict(text='alpha', query='number:7'),
                 dict(text='shadow', query='other:shadow'),
                 dict(text='phantom', query='phantom')]:
        source = ' '.join(args['values']).strip() if 'values' in args else args['text']
        assert_empty_snippet(snippet_result(snippet_probe, **args), source)


def test_F12_T04(snippet_probe):
    # Both sources have short multibyte tokens; their byte count exceeds the limit.
    boundary = ' '.join(['éé'] * 47 + ['ééé', 'alpha'])
    assert len(boundary) == 150
    assert_snippet(snippet_result(snippet_probe, text=boundary),
                   boundary, {'alpha'}, full_context=True)
    longer = boundary + ' café alpha tail'
    assert len(longer) > 150
    for limit in [None, 24, 200]:
        result = snippet_result(snippet_probe, text=longer, limit=limit)
        assert_snippet(result, longer, {'alpha'}, limit=150 if limit is None else limit,
                       full_context=limit == 200)
