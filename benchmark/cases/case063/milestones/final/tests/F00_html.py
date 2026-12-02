# feature: F00
"""Independent HTML/CSS readers, with pinned offline dependencies."""
from pathlib import Path
import sys

for wheel in sorted((Path(__file__).parent / 'F00_tools').glob('F00_*.whl')):
    sys.path.insert(0, str(wheel))

import cssselect2
import html5lib
import tinycss2
from coloraide import Color
from html5lib._tokenizer import HTMLTokenizer
from html5lib.constants import tokenTypes


def declarations(source):
    result = {}
    for item in tinycss2.parse_declaration_list(source, skip_whitespace=True, skip_comments=True):
        assert item.type == 'declaration', item
        previous = result.get(item.lower_name)
        if previous is None or item.important or not previous[1]:
            result[item.lower_name] = (tinycss2.serialize(item.value).strip(), item.important)
    return result


def html_source(output, layout, *, without_categories=False):
    """Return source text and per-character span carriers/computed declarations."""
    fragment = layout == 'fragment'
    root = (html5lib.parseFragment(output, treebuilder='etree') if fragment
            else html5lib.parse(output, treebuilder='etree'))
    if without_categories:
        # Compare the same DOM context with category presentation removed.
        # General document styling remains observable in both arms.
        for element in root.iter():
            if element.tag.rsplit('}', 1)[-1] == 'span':
                element.attrib.pop('class', None)
                element.attrib.pop('style', None)
    matcher = cssselect2.Matcher()
    # Fragment parsing discards document-only tags such as body. Observe the
    # actual markup tokens so those shell violations cannot disappear here.
    tags = {token['name'] for token in HTMLTokenizer(output)
            if token['type'] in (tokenTypes['StartTag'], tokenTypes['EmptyTag'])}
    styles = []
    for element in root.iter():
        if element.tag.rsplit('}', 1)[-1] == 'style':
            styles.append(''.join(element.itertext()))
    for sheet in styles:
        for rule in tinycss2.parse_stylesheet(sheet, skip_whitespace=True, skip_comments=True):
            assert rule.type == 'qualified-rule', rule
            for selector in cssselect2.compile_selector_list(rule.prelude):
                matcher.add_selector(selector, declarations(rule.content))
    if layout == 'document':
        assert any(element.tag.rsplit('}', 1)[-1] == 'code' for element in root.iter()), 'Document source has no code carrier'
    if layout == 'line-numbers':
        parents = {child: parent for parent in root.iter() for child in parent}
        cells = [element for element in root.iter() if element.tag.rsplit('}', 1)[-1] == 'td'
                 and 'line' in element.attrib.get('class', '').split()]
        assert cells, 'Numbered source has no source cells'
        for cell in cells:
            ancestor = parents.get(cell)
            while ancestor is not None and ancestor.tag.rsplit('}', 1)[-1] != 'table':
                ancestor = parents.get(ancestor)
            assert ancestor is not None, 'Numbered source cell is outside table' 
    wrapped = cssselect2.ElementWrapper.from_html_root(root)
    characters, observations = [], []

    def walk(element, inherited, carriers, in_source=False):
        tag = element.local_name
        attrs = element.etree_element.attrib
        chosen = {}
        matched_rules = []
        for specificity, order, pseudo, values in matcher.match(element):
            if values:
                matched_rules.append((order, pseudo))
            if pseudo is not None:
                continue
            for name, (value, important) in values.items():
                priority = (important, 0, specificity, order)
                if name not in chosen or priority >= chosen[name][0]:
                    chosen[name] = (priority, value)
        for name, (value, important) in declarations(attrs.get('style', '')).items():
            priority = (important, 1, (0, 0, 0), 0)
            if name not in chosen or priority >= chosen[name][0]:
                chosen[name] = (priority, value)
        computed = dict(inherited)
        # Track matched declarations as well as final values: a redundant or
        # overridden category rule is still generated category CSS. Pseudo
        # element rules count too, without inventing their text as source.
        computed['_rules'] = inherited.get('_rules', ()) + tuple(matched_rules)
        for name, (_, value) in chosen.items():
            if value.lower() in ('inherit', 'unset'):
                continue
            if name == 'font-weight':
                value = value.lower()
                if value not in ('normal', 'bold', 'bolder', 'lighter'):
                    tokens = [token for token in tinycss2.parse_component_value_list(value, skip_comments=True)
                              if token.type != 'whitespace']
                    assert (len(tokens) == 1 and tokens[0].type == 'number'
                            and 1 <= tokens[0].value <= 1000), value
                # Resolve relative CSS weights against the inherited computed
                # weight (the initial normal weight is 400).
                base = inherited.get('font-weight', '400')
                base = 700 if base == 'bold' else 400 if base == 'normal' else float(base)
                if value == 'bolder':
                    value = str(400 if base < 350 else 700 if base < 550 else 900)
                elif value == 'lighter':
                    value = str(100 if base < 550 else 400 if base < 750 else 700)
            computed[name] = value
        if tag == 'span' and ('class' in attrs or 'style' in attrs):
            carriers = carriers + [attrs]
        in_source = in_source or fragment or (layout == 'document' and tag == 'code') or (layout == 'line-numbers' and tag == 'td' and 'line' in attrs.get('class', '').split())

        def append(text):
            if text and tag != 'style' and in_source:
                characters.extend(text)
                observations.extend((tuple(carriers), dict(computed)) for _ in text)
        append(element.etree_element.text)
        for child in element.iter_children():
            before_child = len(characters)
            walk(child, computed, carriers, in_source)
            tail = child.etree_element.tail
            # FP-11.06 / HTML shell: a real LF can separate source rows
            # outside td.line. Observe it, but never infer one from structure.
            if (not in_source and child.local_name == 'tr'
                    and any(e.tag.rsplit('}', 1)[-1] == 'td'
                            and 'line' in e.attrib.get('class', '').split()
                            for e in child.etree_element.iter())
                    and tail and '\n' in tail
                    and (len(characters) == before_child or characters[-1] != '\n')):
                characters.append('\n')
                observations.append(((), {}))
            append(tail)
    walk(wrapped, {}, [])
    return ''.join(characters), observations, tags, styles


def same_color(value, requested):
    actual = Color(value).convert('srgb')
    expected = Color(requested).convert('srgb')
    return (all(abs(a - b) < 1e-6 for a, b in zip(actual.coords(), expected.coords()))
            and abs(actual.alpha() - expected.alpha()) < 1e-6)


def is_bold(value):
    tokens = [token for token in tinycss2.parse_component_value_list(value, skip_comments=True)
              if token.type != 'whitespace']
    if len(tokens) != 1:
        return False
    token = tokens[0]
    if token.type == 'ident':
        return token.value.lower() == 'bold'
    return token.type == 'number' and 700 <= token.value <= 1000


_render_dependencies = None


def rendered_line_labels(output):
    """Read visible labels associated with source rows, including CSS content.

    The HTML shell fixes td.line as the source carrier, but does not fix the
    number's carrier. Use rendered text rather than a reference-specific class.
    External resource access is disabled: this observation is entirely local.
    """
    global _render_dependencies
    if _render_dependencies is None:
        import tempfile
        import zipfile
        _render_dependencies = tempfile.TemporaryDirectory(prefix='html-render-')
        for wheel in (Path(__file__).parent / 'F00_tools').glob('F00_*.whl'):
            with zipfile.ZipFile(wheel) as archive:
                archive.extractall(_render_dependencies.name)
        sys.path.insert(0, _render_dependencies.name)
    from weasyprint import HTML

    def offline(url):
        raise ValueError('External HTML resources are outside the output document')

    html = HTML(string=output, url_fetcher=offline)
    parents = {child: parent for parent in html.etree_element.iter() for child in parent}
    source = {element for element in html.etree_element.iter()
              if element.tag == 'td' and 'line' in element.attrib.get('class', '').split()}
    source_rows = set()
    for cell in source:
        parent = parents.get(cell)
        while parent is not None and parent.tag != 'tr':
            parent = parents.get(parent)
        if parent is not None:
            source_rows.add(parent)
    rows = [element for element in html.etree_element.iter() if element in source_rows]
    labels = {row: [] for row in rows}

    def walk(box, opaque=True):
        opaque = opaque and box.style.get('opacity', 1) > 0
        element = getattr(box, 'element', None)
        if (hasattr(box, 'text') and element is not None and opaque
                and box.style.get('visibility', 'visible') == 'visible'
                and box.style.get('font_size', 1) > 0
                and getattr(box.style.get('color'), 'alpha', 1) > 0):
            ancestry = []
            cursor = element
            while cursor is not None:
                ancestry.append(cursor)
                cursor = parents.get(cursor)
            row = next((item for item in ancestry if item in labels), None)
            pseudo = '::' in (getattr(box, 'element_tag', '') or '')
            if row is not None and (pseudo or not any(item in source for item in ancestry)):
                labels[row].append(box.text)
        for child in getattr(box, 'children', ()):
            walk(child, opaque)
    for page in html.render().pages:
        walk(page._page_box)
    return [''.join(labels[row]) for row in rows]
