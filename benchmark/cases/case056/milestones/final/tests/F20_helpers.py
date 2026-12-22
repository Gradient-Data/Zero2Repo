# feature: F20
"""Observations of redirected declarations and their dependent imports."""
from F18_helpers import class_payload, direct_type


def redirect_types(client, real_uri, module_source, consumer_uri, consumer_source, expected, *, literals=None):
    """Check each declaration and imported dependent using public computed types."""
    for name, type_name in expected.items():
        value = class_payload(direct_type(client, real_uri, module_source, name), type_name)
        if literals is not None and name in literals:
            assert value['flags'] & 8, value
            literal = literals[name]
            assert type(value.get('literalValue')) is type(literal), value
            assert value['literalValue'] == literal, value
        class_payload(direct_type(client, consumer_uri, consumer_source, 'result_' + name), type_name)
