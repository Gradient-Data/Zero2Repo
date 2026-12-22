# feature: F16
"""Legal-comment observations using independent language tokenizers."""

import json

from F02_helpers import f02_node
from F05_helpers import _F05_LEX


def f16_comments(code, loader):
    """Read comment bodies and spans, excluding strings and executable tokens."""
    if loader == 'css':
        return [
            {'body': match.group()[2:-2], 'start': match.start(), 'end': match.end()}
            for match in _F05_LEX.finditer(code) if match.lastgroup == 'comment'
        ]
    assert loader == 'js'
    return f02_node('const code=' + json.dumps(code) + r''';
const comments=[];
acorn.parse(code,{ecmaVersion:'latest',sourceType:'script',
  onComment:(block,body,start,end)=>comments.push({body,start,end})});
console.log(JSON.stringify(comments));
''')


def f16_bodies(code, loader):
    return [comment['body'].strip() for comment in f16_comments(code, loader)]


def f16_assert_placement(code, loader, bodies, placement):
    """Require retained content and its requested position without fixing layout."""
    comments = f16_comments(code, loader)
    selected = [comment for comment in comments if comment['body'].strip() in bodies]
    if placement == 'eof':
        assert sorted(comment['body'].strip() for comment in selected) == sorted(bodies)
        first = min(comment['start'] for comment in selected)
        # Once collection begins, only comments and whitespace may follow.
        remaining = code[first:]
        for comment in reversed(comments):
            if comment['start'] >= first:
                start, end = comment['start'] - first, comment['end'] - first
                remaining = remaining[:start] + remaining[end:]
        assert not remaining.strip(), remaining
    else:
        assert placement == 'inline'
        # Inline duplicate multiplicity is not promised; CSS optimization can
        # remove identical comment rules even when retention is in place.
        assert {comment['body'].strip() for comment in selected} == set(bodies)
        # All fixtures put a statement/rule between successive legal comments.
        for left, right in zip(selected, selected[1:]):
            assert code[left['end']:right['start']].strip()
        assert code[selected[-1]['end']:].strip()
