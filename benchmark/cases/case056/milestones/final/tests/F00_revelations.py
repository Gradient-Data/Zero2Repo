# feature: F00
"""Read the published revelation carrier and identify its source operand."""
import ast
import io
from pathlib import Path
import re
import tokenize
from _helpers import position_offset


def revelation(diagnostic):
    match = re.fullmatch(r'Type of "(.*)" is "(.*)"', diagnostic['message'])
    if not match:
        return None
    path = Path(diagnostic['file'])
    assert path.is_absolute(), diagnostic
    source = path.read_text()
    start = position_offset(source, diagnostic['range']['start'])
    end = position_offset(source, diagnostic['range']['end'])
    assert end > start, diagnostic
    line_number = diagnostic['range']['start']['line']
    line = source.split('\n')[line_number]
    tokens = list(tokenize.generate_tokens(io.StringIO(line).readline))
    candidates = []
    for index, token in enumerate(tokens[:-1]):
        if token.type != tokenize.NAME or token.string != 'reveal_type' or tokens[index + 1].string != '(':
            continue
        depth = 1
        for following in tokens[index + 2:]:
            if following.string in ('(', '[', '{'):
                depth += 1
            elif following.string in (')', ']', '}'):
                depth -= 1
            if depth == 0:
                operand = line[tokens[index + 1].end[1]:following.start[1]].strip()
                prefix = sum(len(part) + 1 for part in source.split('\n')[:line_number])
                if start < prefix + following.end[1] and end > prefix + token.start[1]:
                    candidates.append(operand)
                break
    assert len(candidates) == 1, (diagnostic, candidates)
    class DisplayNumbers(ast.NodeTransformer):
        def visit_Constant(self, node):
            # Expression labels render numeric values; integral float spelling
            # can lose its decimal point. The independent type oracle is exact.
            if type(node.value) is float and node.value.is_integer():
                return ast.copy_location(ast.Constant(value=int(node.value)), node)
            return node
    def syntax(text):
        tree = DisplayNumbers().visit(ast.parse(text.strip(), mode='eval'))
        return ast.dump(tree, include_attributes=False)
    assert syntax(match[1]) == syntax(candidates[0]), (diagnostic, candidates[0])
    return match[1], match[2]
