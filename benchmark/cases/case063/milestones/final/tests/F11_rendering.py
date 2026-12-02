# feature: F11
import json
import re
from F00_html import html_source, is_bold, same_color, rendered_line_labels
from _helpers import terminal_runs, terminal_color_matches

from F03_selection import config, environment, invoke, project



def render_setup(tmp_path, color='red'):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-render', [
        {'name': 'sample', 'path': '.', 'scope': 'source.sample', 'file-types': ['sample']},
    ])
    # Words are highlighted; markup characters are unhighlighted punctuation.
    (repo / 'grammar.js').write_text("module.exports = grammar({name:'sample', rules:{document: $ => repeat(choice($.sample, $.mark)), sample: $ => /[a-z]+/, mark: $ => /[<>\\/&;]/}});\n")
    generated = invoke(['generate'], repo, env)
    assert generated.returncode == 0, generated.stderr.decode(errors='replace')
    queries = repo / 'queries'
    queries.mkdir()
    (queries / 'highlights.scm').write_text('(sample) @keyword\n')
    cfg = config(tmp_path, repo.parent)
    cfg.write_text(json.dumps({'parser-directories': [str(repo.parent)], 'theme': {'keyword': {'color': color, 'bold': True}}}))
    source = tmp_path / 'source.sample'
    # Markup-like source text must survive as text, not as elements.
    source.write_text('alpha <i>x</i> &amp;\nbeta')
    return repo, env, cfg, source


def render(repo, env, cfg, source, *options):
    result = invoke(['highlight', '--config-path', str(cfg), *options, str(source)], repo, env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    return result.stdout.decode()


def test_f11_t09(tmp_path):
    repo, env, cfg, source = render_setup(tmp_path)
    output = render(repo, env, cfg, source)
    runs = terminal_runs(output)
    text = ''.join(text for text, _, _ in runs)
    styled = ''.join(text for text, foreground, bold in runs
                     if bold and terminal_color_matches(foreground, 1, (255, 0, 0)))
    assert text == source.read_text()
    assert styled == ''.join(WORDS)


WORDS = ['alpha', 'i', 'x', 'i', 'amp', 'beta']

def test_f11_t10(tmp_path):
    repo, env, cfg, source = render_setup(tmp_path, 'blue')
    for layout in ('document', 'line-numbers', 'fragment'):
        for style in ('classes', 'inline', 'minimal'):
            output = render(repo, env, cfg, source, '--html', '--layout', layout, '--style', style)
            content, observations, tags, styles = html_source(output, layout)
            neutral = (html_source(output, layout, without_categories=True)[1]
                       if style == 'minimal' else None)
            expected = source.read_text()
            if layout == 'fragment':
                # Fragment wrappers can add presentation LF outside the source.
                prefix = len(content) - len(content.lstrip('\r\n'))
                content = content.strip('\r\n')
                observations = observations[prefix:prefix + len(content)]
                if neutral is not None: neutral = neutral[prefix:prefix + len(content)]
            assert content.splitlines() == expected.splitlines()
            # Rendering may append a presentation newline after the last source line.
            assert content in (expected, expected + '\n')
            observations = observations[:len(expected)]
            selected = set()
            for match in re.finditer(r'[a-z]+', expected):
                selected.update(range(match.start(), match.end()))
            for offset, (carriers, computed) in enumerate(observations):
                assert bool(carriers) == (offset in selected), (offset, carriers)
                if offset not in selected:
                    continue
                if style == 'inline':
                    assert any('style' in attributes for attributes in carriers)
                else:
                    assert any(attributes.get('class', '').split() for attributes in carriers)
                if style == 'inline' or (style == 'classes' and layout != 'fragment'):
                    assert same_color(computed['color'], 'blue'), computed
                    assert is_bold(computed['font-weight']), computed
                if style == 'minimal':
                    assert not any(attributes.get('style', '').strip() for attributes in carriers)
                    assert computed == neutral[offset][1], (computed, neutral[offset][1])
            assert 'i' not in tags
            if layout == 'line-numbers':
                assert 'table' in tags
                # FP-11.06 requires actual line labels associated with rows.
                # The shell fixes neither a number-cell class nor CSS vs text.
                labels = rendered_line_labels(output)
                assert len(labels) == len(expected.splitlines())
                numbers = [re.findall(r'[+-]?\d+', label) for label in labels]
                assert all(len(values) == 1 for values in numbers), labels
                numbers = [int(values[0]) for values in numbers]
                assert all(second == first + 1 for first, second in zip(numbers, numbers[1:])), labels
            if layout == 'fragment':
                assert 'body' not in tags
