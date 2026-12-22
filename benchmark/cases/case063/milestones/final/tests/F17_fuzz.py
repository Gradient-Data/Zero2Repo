# feature: F17
import re
import json

from F03_selection import invoke
from F16_corpus import case, setup_project

PREFIX = 'alpha - corpus - cases - '

# This fixture has one whole-document external token and no extras. Every
# changed document reaches its scanner. A run-scoped marker retains mutation
# state across runtime lifetimes. Repeated baseline parses do not poison restoration. The ordinary
# corpus below independently exercises selection and continuation across cases.
MUTATION_SCANNER = r'''#include "quorvex/parser.h"
#include <stdio.h>
#include <stdlib.h>
static const char marker[] = MARKER_PATH;
static const char original[] = "%" "payloadpayloadpayloadpayloadpayload"
  "payloadpayloadpayloadpayloadpayload"
  "payloadpayloadpayloadpayloadpayload"
  "payloadpayloadpayloadpayloadpayload";
void *quorvex_alpha_external_scanner_create(void) { return NULL; }
void quorvex_alpha_external_scanner_destroy(void *p) {}
unsigned quorvex_alpha_external_scanner_serialize(void *p, char *b) { return 0; }
void quorvex_alpha_external_scanner_deserialize(void *p, const char *b, unsigned n) {}
bool quorvex_alpha_external_scanner_scan(void *p, TSLexer *l, const bool *valid) {
  if (!valid[0]) return false;
  unsigned index = 0;
  bool unchanged = true;
  while (l->lookahead) {
    if (index >= sizeof(original) - 1 || l->lookahead != original[index]) unchanged = false;
    ++index;
    l->advance(l, false);
  }
  unchanged = unchanged && index == sizeof(original) - 1;
  if (!unchanged) {
    FILE *f = fopen(marker, "wb");
    if (!f) abort();
    fputs("changed", f); fclose(f);
  } else {
    FILE *f = fopen(marker, "rb");
    if (f) { fclose(f); POISON_RESTORATION }
  }
  l->result_symbol = 0; return true;
}
'''


def mutation_project(tmp_path, *, poison=True):
    tmp_path.mkdir()
    repo, corpus, env = setup_project(tmp_path)
    (repo / 'grammar.js').write_text(
        "module.exports = grammar({name: 'alpha', extras: $ => [], externals: $ => [$.percent], "
        "rules: {document: $ => $.percent}});\n")
    generated = invoke(['generate'], repo, env)
    assert generated.returncode == 0, generated.stderr.decode(errors='replace')
    scanner = MUTATION_SCANNER.replace('MARKER_PATH', json.dumps(str(repo / 'mutation.marker'))).replace(
        'POISON_RESTORATION', 'return false;' if poison else '')
    (repo / 'src/scanner.c').write_text(scanner)
    (corpus / 'cases.txt').write_text(
        case('flaky', source='%' + 'payload' * 20, expected='(document (percent))'))
    return repo, env


def mutation_run(repo, env, *options, changed):
    # The supplied whole-document token observes source content, independently
    # of the implementation's parser, scanner-library or subprocess lifetime.
    marker = repo / 'mutation.marker'
    marker.unlink(missing_ok=True)
    result = invoke(['fuzz', *options], repo, env)
    assert marker.exists() is changed, (options, result.stdout, result.stderr)
    return report(result)


def report(result):
    """Read the case, initial-mismatch and trial-failure records of a fuzz run."""
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    cases, initial, trials = {}, [], []
    for line in re.sub(r'\x1b\[[0-9;]*m', '', result.stdout.decode()).splitlines():
        record = re.fullmatch(r'\s*\d+\. (' + re.escape(PREFIX) + r'.+?)( - SKIPPED)?', line)
        if record:
            assert record.group(1) not in cases, line
            cases[record.group(1)] = bool(record.group(2))
        elif record := re.fullmatch(r'Incorrect initial parse for (.+)', line):
            initial.append(record.group(1))
        elif record := re.fullmatch(r'Incorrect parse for (.+) - seed (\d+)', line):
            trials.append((record.group(1), int(record.group(2))))
    return cases, initial, trials


def test_f17_t01(tmp_path):
    repo, corpus, env = setup_project(tmp_path)
    (corpus / 'cases.txt').write_text(case('valid') + case('invalid', expected='(document (other))'))
    cases, initial, trials = report(invoke(['fuzz', '--iterations', '1'], repo, env))
    assert cases == {PREFIX + 'valid': False, PREFIX + 'invalid': False}
    assert initial == [PREFIX + 'invalid']
    assert trials == []

    # FP-17.01: a restored tree agreeing with its expectation is not a failure.
    # This scanner recognizes the whole document without mutation poisoning.
    stable_repo, stable_env = mutation_project(tmp_path / 'stable', poison=False)
    cases, initial, trials = mutation_run(stable_repo, dict(stable_env, QUORVEX_SEED='1234'), '--iterations', '3', changed=True)
    assert cases == {PREFIX + 'flaky': False}
    assert initial == [] and trials == []

    # A trial whose undone document does not restore the expected tree is a
    # failed fuzz case identifying the case and its seed.
    repo, env = mutation_project(tmp_path / 'mutation')
    runs = {}
    for seed in ('1234', '1234', '98765'):
        cases, initial, trials = mutation_run(repo, dict(env, QUORVEX_SEED=seed), '--iterations', '3', changed=True)
        assert cases == {PREFIX + 'flaky': False}
        assert initial == []
        assert [name for name, _ in trials] == [PREFIX + 'flaky']
        runs.setdefault(seed, []).append(trials[0][1])
    # The same supplied seed reproduces the same trial; another seed does not.
    assert runs['1234'][0] == runs['1234'][1]
    assert runs['1234'][0] != runs['98765'][0]

    # Continue across examples after a trial failure. Both examples have the
    # same baseline, so preparing either one first cannot poison the scanner.
    # After mutation, a later initial check or a later restoration can fail;
    # either schedule must exercise and report both examples exactly once.
    names = ('first', 'second')
    (repo / 'test/corpus/cases.txt').write_text(''.join(
        case(name, source='%' + 'payload' * 20, expected='(document (percent))')
        for name in names))
    cases, initial, trials = mutation_run(repo, dict(env, QUORVEX_SEED='1234'), '--iterations', '3', changed=True)
    assert cases == {PREFIX + name: False for name in names}
    assert trials
    failures = initial + [name for name, _ in trials]
    assert len(failures) == len(set(failures))
    assert set(failures) == set(cases)


def test_f17_t02(tmp_path):
    repo, corpus, env = setup_project(tmp_path)
    (corpus / 'cases.txt').write_text(
        case('good') + case('bad', expected='(document (other))')
        + case('omitted', expected='(document (other))', attrs=('skip',))
    )
    cases, initial, _ = report(invoke(['fuzz', '--iterations', '1'], repo, env))
    assert cases == {PREFIX + 'good': False, PREFIX + 'bad': False, PREFIX + 'omitted': True}
    assert initial == [PREFIX + 'bad']

    cases, initial, _ = report(invoke(['fuzz', '--iterations', '1', '--include', 'bad|omitted', '--exclude', 'bad'], repo, env))
    assert cases.pop(PREFIX + 'good', True) is True
    assert cases == {PREFIX + 'bad': False, PREFIX + 'omitted': True}
    assert initial == [PREFIX + 'bad']

    cases, initial, _ = report(invoke(['fuzz', '--iterations', '1', '--skip', PREFIX + 'bad'], repo, env))
    assert cases == {PREFIX + 'good': False, PREFIX + 'bad': True, PREFIX + 'omitted': True}
    assert initial == []

    # Trials follow the requested count: none for zero; once one fails, no
    # further trial of that example runs, whatever the count and the default.
    repo, env = mutation_project(tmp_path / 'mutation')
    env = dict(env, QUORVEX_SEED='1234')
    for options, failures in ([['--iterations', '0'], 0], [['--iterations', '2'], 1],
                              [['--iterations', '5'], 1], [[], 1]):
        cases, initial, trials = mutation_run(repo, env, *options, changed=bool(failures))
        assert cases == {PREFIX + 'flaky': False}
        assert initial == []
        assert [name for name, _ in trials] == [PREFIX + 'flaky'] * failures, options
    cases, initial, trials = mutation_run(repo, env, '--iterations', '3', '--skip', PREFIX + 'flaky', changed=False)
    assert cases == {PREFIX + 'flaky': True}
    assert initial == [] and trials == []
    # Filtering must suppress actual trials, including ones that would fail.
    cases, initial, trials = mutation_run(repo, env, '--iterations', '3', '--include', '^absent$', changed=False)
    assert cases.pop(PREFIX + 'flaky', True) is True
    assert cases == {} and initial == [] and trials == []

    cases, initial, trials = mutation_run(repo, env, '--iterations', '3', '--exclude', 'flaky', changed=False)
    assert cases.pop(PREFIX + 'flaky', True) is True
    assert cases == {} and initial == [] and trials == []
