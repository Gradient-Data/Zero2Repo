# feature: F15
"""Observe builder call identity and contribution trees through public fields."""
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F02_helpers import F02_BRIDGE, f02_assert_tree, f02_child, f02_node


def f15_bridge_source():
    """Extend the public AST reader with declaration-reference identity only."""
    marker = r'printf("{\"kind\":");'
    assert F02_BRIDGE.count(marker) == 1, "AST observation insertion point changed"
    fields = r'''
    printf("{\"reference_token\":%u,\"declaration_token\":", n->tok_idx);
    if (n->kind == AST_FUNC_DECL) printf("%u", n->data.func.name_tok);
    else printf("null");
    printf(",\"callee_token\":");
    if (n->kind == AST_CALL_EXPR && n->data.call.resolved_callee_decl) {
        const ASTNode *decl = n->data.call.resolved_callee_decl;
        if (decl->kind != AST_FUNC_DECL) fail("Builder callee is not a function declaration");
        printf("%u", decl->data.func.name_tok);
    } else printf("null");
    printf(",\"kind\":");
    '''
    return F02_BRIDGE.replace(marker, fields)


@pytest.fixture(scope="session")
def f15_probe():
    product = Path.cwd()
    library = build_library(
        ["make", "-j2", "CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0", "debug"],
        library="build/native/libAroFrontend.a", cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(f15_bridge_source(), directory, compiler=["cc"],
                                include_dirs=[product / "include"], libraries=[library],
                                ldflags=[str(product / "tests" / "stubs.c")])
        def observe(source):
            return run_bridge(bridge, ["text"], input=source).json("stdout")
        yield observe


def f15_builder_call(builder, operation, *arguments):
    """Describe the operation's owner and ordered contribution expressions."""
    return f02_node(
        'CALL_EXPR',
        f02_node('MEMBER_EXPR', f02_node('IDENT_EXPR', token=builder), name=operation),
        *arguments,
    )


def f15_assert_composition(actual, expected, root):
    """Compare call meaning through qualification, declaration or source identity."""
    from copy import deepcopy
    normalized = deepcopy(actual)

    def declaration(builder, operation):
        owners = [node for node in root['children']
                  if node['kind'] in ('AST_STRUCT_DECL', 'AST_CLASS_DECL', 'AST_ENUM_DECL')
                  and node.get('name') == builder]
        assert len(owners) == 1, (builder, owners)
        body = f02_child(owners[0], 'AST_BLOCK')
        return f02_child(body, 'AST_FUNC_DECL', operation)

    def visit(node, wanted):
        if wanted['kind'] == 'AST_EXPR_STMT' and node['kind'] == 'AST_RETURN_STMT':
            node['kind'] = 'AST_EXPR_STMT'
        if (wanted['kind'] == 'AST_CALL_EXPR' and wanted['children'] and
                wanted['children'][0]['kind'] == 'AST_MEMBER_EXPR'):
            assert node['kind'] == 'AST_CALL_EXPR' and node['children'], node
            target = wanted['children'][0]
            builder, operation = target['children'][0]['token'], target['name']
            callee = node['children'][0]
            # A bare spelling alone does not identify its builder. Either the
            # optional declaration reference or the callee's source token can
            # identify the owning declaration; qualification is another form.
            if callee['kind'] == 'AST_IDENT_EXPR':
                f02_assert_tree(callee, f02_node('IDENT_EXPR', token=operation))
                declared = declaration(builder, operation)['declaration_token']
                if node['callee_token'] is None:
                    assert callee['reference_token'] == declared, node
                else:
                    assert node['callee_token'] == declared, node
                node['children'][0] = deepcopy(target)
            elif node['callee_token'] is not None:
                assert node['callee_token'] == declaration(builder, operation)['declaration_token'], node
        for child, target in zip(node['children'], wanted['children']):
            visit(child, target)

    visit(normalized, expected)
    f02_assert_tree(normalized, expected)
