# feature: F06
"""Observe public diagnostics and reuse F02's public tree transport."""
from contextlib import contextmanager
from pathlib import Path

import pytest

from _helpers import build_library, compile_bridge, run_bridge, temporary_directory
from F02_helpers import F02_BRIDGE

# Reuse the earlier tree reader unchanged. Its original main is not invoked.
F06_BRIDGE = '#define main f06_unused_f02_main\n' + F02_BRIDGE + r'''
#undef main
int main(int argc, char **argv) {
    (void)argv;
    size_t len=0, cap=4096;
    char *buf=malloc(cap);
    if(!buf) fail("Cannot allocate source");
    int ch;
    while((ch=getchar())!=EOF) {
        if(len+1==cap) {
            cap*=2;
            char *p=realloc(buf,cap);
            if(!p) fail("Cannot grow source");
            buf=p;
        }
        buf[len++]=(char)ch;
    }
    if(ferror(stdin)) fail("Cannot read source");
    buf[len]=0;
    AROResult *r=aro_analyze(buf,"diagnostics.swift");
    if(!r) fail("Analysis returned no result");
    printf("{\"root\":");
    if(argc==1) {
        visits=0;
        tree(aro_root(r),aro_source(r),aro_tokens(r),aro_token_count(r),0);
    } else printf("null");
    printf(",\"errors\":[");
    uint32_t count=aro_error_count(r);
    if(count>200000) fail("Diagnostic observation bound exceeded");
    for(uint32_t i=0;i<count;i++) {
        if(i) putchar(',');
        const char *message=aro_error_message(r,i);
        printf("{\"message\":"); string(message,message ? strlen(message) : 0);
        printf(",\"line\":%u,\"col\":%u,\"start\":%u,\"end\":%u}",
               aro_error_line(r,i),aro_error_col(r,i),
               aro_error_start_offset(r,i),aro_error_end_offset(r,i));
    }
    puts("]}");
    aro_result_free(r); free(buf); return 0;
}
'''


@contextmanager
def f06_open_probe():
    product = Path.cwd()
    library = build_library(
        ['make', '-j2', 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0', 'debug'],
        library='build/native/libAroFrontend.a', cwd=product,
    )
    with temporary_directory() as directory:
        bridge = compile_bridge(F06_BRIDGE, directory, compiler=['cc'],
                                include_dirs=[product / 'include'], libraries=[library],
                                ldflags=[str(product / 'tests' / 'stubs.c')])
        def observe(source, *, read_tree=True):
            return run_bridge(bridge, [] if read_tree else ['diagnostics-only'],
                              input=source, timeout=180).json('stdout')
        yield observe


@pytest.fixture(scope='session')
def f06_probe():
    with f06_open_probe() as observe:
        yield observe


def f06_location(error):
    return error['line'], error['col'], error['start'], error['end']


def f06_annotation_source(names, *, scoped=False, contexts=None):
    """Construct source and an independent source-position ledger, not answers."""
    lines, sites = [], {}
    offset, line_number = 0, 1
    for index, name in enumerate(names):
        # Independent blocks keep the capacity workload's source scopes small.
        if scoped and index % 100 == 0:
            lines.append('do {\n')
            offset += 5
            line_number += 1
        prefix, suffix = (contexts[index] if contexts is not None else (f'var item{index}: ', ''))
        line = prefix + name + suffix + '\n'
        start = offset + len(prefix)
        sites[(line_number, len(prefix) + 1, start, start + len(name))] = name
        lines.append(line)
        offset += len(line)
        line_number += 1
        if scoped and (index % 100 == 99 or index == len(names) - 1):
            lines.append('}\n')
            offset += 2
            line_number += 1
    return ''.join(lines), sites


def f06_assert_annotation_sites(errors, sites):
    # Each input site must have its own diagnostic; order is not constrained.
    assert len(errors) == len(sites), (len(errors), len(sites))
    by_line = {site[0]: site for site in sites}
    assert len(by_line) == len(sites)
    assert {error['line'] for error in errors} == set(by_line)
    for error in errors:
        line, col, start, end = by_line[error['line']]
        line_start = start - col + 1
        assert line_start <= error['start'] < error['end'] <= end, error
        assert error['start'] < end and error['end'] > start, error
        assert error['col'] == error['start'] - line_start + 1, error
    for error in errors:
        assert isinstance(error['message'], str) and error['message'], error
