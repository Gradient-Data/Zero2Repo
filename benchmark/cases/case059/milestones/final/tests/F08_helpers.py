# feature: F08
"""Output customization probes extend earlier runtime and independent parser fixtures."""
import json

from _helpers import support_file
from F07_helpers import format_probe


def rendering_probe(body):
    return format_probe('const acorn = oracleRequire(' +
                 json.dumps(str(support_file('F01_acorn.cjs'))) + ');\n' + body)
