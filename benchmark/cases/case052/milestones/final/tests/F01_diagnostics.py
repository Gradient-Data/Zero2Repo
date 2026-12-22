# feature: F01
"""Acceptance tests for diagnostics and configuration validation."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from _helpers import run_cli, run_command, temporary_project


PRODUCT = Path(os.environ.get("VELNORA_BINARY", "/app/velnora"))
PRODUCT_ROOT = PRODUCT.parent

# A valid rule the output must retain, then a faulty rule on line 2.
WARNING_CSS = "a { color: red }\n. {}\n"
SUMMARY = rb"^([0-9]+) of ([0-9]+) warnings shown(?:[ \t].*)?$"


def _node(script: str) -> dict:
    result = run_command(["node", "-e", script], cwd=PRODUCT_ROOT)
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)


def _node_channels(script: str) -> tuple[dict, bytes]:
    """Run a script and return its JSON stdout together with what it printed to stderr."""
    result = run_command(["node", "-e", script], cwd=PRODUCT_ROOT)
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout), result.stderr


def _labels(stderr: bytes) -> set[str]:
    """Return the declared severity labels present in printed diagnostics."""
    return {label for label in ("ERROR", "WARNING", "DEBUG") if f"[{label}]".encode() in stderr}


def _option_named(stderr: bytes, flag: str) -> bool:
    normalize = lambda value: re.sub(rb"[^a-z0-9]", b"", value.lower())
    return normalize(flag.encode()) in normalize(stderr)


def test_f01_t01_configuration_errors_are_distinct_from_source_errors() -> None:
    valid = run_cli([PRODUCT], cwd=PRODUCT_ROOT, stdin="console.log(6 * 7);")
    assert valid.returncode == 0, valid.stderr.decode()
    executed = run_command(["node", "-e", valid.stdout.decode()], cwd=PRODUCT_ROOT)
    assert executed.returncode == 0, executed.stderr.decode()
    assert executed.stdout.strip() == b"42"

    bad_option = run_cli([PRODUCT, "--not-a-real-option"], cwd=PRODUCT_ROOT, stdin="const x = 1;")
    source_error = run_cli([PRODUCT], cwd=PRODUCT_ROOT, stdin="let x = ;")
    assert bad_option.returncode == source_error.returncode == 1
    assert bad_option.stdout == source_error.stdout == b""
    assert b"[ERROR]" in bad_option.stderr
    assert _option_named(bad_option.stderr, "--not-a-real-option")
    assert re.search(rb"<stdin>:[0-9]+:", bad_option.stderr) is None
    assert b"[ERROR]" in source_error.stderr
    assert b"<stdin>:1:" in source_error.stderr

    # Unrecognized choices and malformed values of known options are configuration
    # failures too: valid source, no source position, and the option or choice named.
    for flag, choice in [("--log-level", "loud"), ("--format", "umd"), ("--target", "es2014"),
                         ("--log-limit", "abc"), ("--log-limit", "-1")]:
        option = f"{flag}={choice}"
        refused = run_cli([PRODUCT, option], cwd=PRODUCT_ROOT, stdin="console.log(1);")
        assert refused.returncode == 1, option
        assert refused.stdout == b"", option
        assert b"[ERROR]" in refused.stderr, option
        assert _option_named(refused.stderr, flag) or choice.encode() in refused.stderr, option
        assert re.search(rb"<stdin>:[0-9]+:", refused.stderr) is None, option

    # The JavaScript API refuses the same classes of configuration, including values
    # of an inappropriate type, instead of ignoring them.
    refusals = _node(
        """
        const velnora = require('./npm/velnora');
        const cases = [[{notARealOption:true}, ['notARealOption']], [{minify:'yes'}, ['minify']],
          [{logLimit:'many'}, ['logLimit','many']], [{format:'umd'}, ['format','umd']],
          [{target:'es2014'}, ['target','es2014']]];
        (async () => {
          const out = [];
          for (const [options, names] of cases) {
            for (const method of ['transform', 'transformSync']) {
              let row = [names[0], method, false, false];
              try { await velnora[method]('console.log(1)', {logLevel:'silent', ...options}); }
              catch (e) {
                const text = String(e && e.message) + ' ' +
                  JSON.stringify(((e && e.errors) || []).map(m => m.text));
                row = [names[0], method, e instanceof Error, names.some(n => text.includes(n))];
              }
              out.push(row);
            }
          }
          console.log(JSON.stringify(out));
        })();
        """
    )
    assert len(refusals) == 10
    for name, method, failed, named in refusals:
        assert failed, (name, method)
        assert named, (name, method)


def test_f01_t02_warnings_errors_and_unresolved_imports_have_attribution() -> None:
    files = {
        "style.css": WARNING_CSS,
        "src/main.js": "void 0;\n  import value from './missing-dependency.js';\nconsole.log(value);\n",
        "broken.js": "let fine = 1;\nlet x = ;\n",
    }
    with temporary_project(files) as project:
        result = _node(
            """
            const velnora = require('./npm/velnora');
            const base = {absWorkingDir: PROJECT, write:false, logLevel:'silent'};
            const fail = e => ({errors: e.errors});
            (async () => {
              const warned = await velnora.build({...base, entryPoints:['style.css']});
              const transformed = await velnora.transform('a { color: red }\\n. {}',
                {loader:'css', sourcefile:'inline.css'});
              const source = await velnora.transform('let fine = 1;\\nlet x = ;',
                {sourcefile:'inline.js'}).then(() => null, fail);
              const unresolved = await velnora.build({...base, entryPoints:['src/main.js'],
                bundle:true}).then(() => null, fail);
              const mixed = await velnora.build({...base, entryPoints:['style.css','broken.js'],
                outdir:'out'}).then(() => null, fail);
              const puppeteer = require('puppeteer');
              const browser = await puppeteer.launch({executablePath:'/opt/browser-runtime/chrome-linux64/chrome',
                headless:true, args:['--no-sandbox','--disable-dev-shm-usage']});
              let colors;
              try {
                const page = await browser.newPage();
                colors = [];
                for (const css of [warned.outputFiles[0].text, transformed.code]) {
                  colors.push(await page.evaluate(css => {
                    document.head.innerHTML = '';
                    document.body.innerHTML = '';
                    const style = document.createElement('style');
                    style.textContent = css;
                    document.head.appendChild(style);
                    const element = document.createElement('a');
                    document.body.appendChild(element);
                    const canvas = document.createElement('canvas');
                    canvas.width = canvas.height = 1;
                    const context = canvas.getContext('2d');
                    context.fillStyle = getComputedStyle(element).color;
                    context.fillRect(0, 0, 1, 1);
                    return Array.from(context.getImageData(0, 0, 1, 1).data);
                  }, css));
                }
              } finally { await browser.close(); }
              console.log(JSON.stringify({
                warned: {errors: warned.errors, warnings: warned.warnings,
                         outputs: warned.outputFiles.map(f => f.text)},
                transformed: {code: transformed.code, warnings: transformed.warnings},
                source, unresolved, mixed, colors}));
            })().catch(e => { console.error(e); process.exit(1) });
            """.replace("PROJECT", json.dumps(str(project)))
        )
    # Warnings alone permit output and carry the offending source and position.
    warned = result["warned"]
    assert warned["errors"] == []
    assert len(warned["outputs"]) == 1
    assert result["colors"] == [[255, 0, 0, 255], [255, 0, 0, 255]]
    assert warned["warnings"]
    assert {(w["location"]["file"], w["location"]["line"]) for w in warned["warnings"]} == {("style.css", 2)}
    transformed = result["transformed"]
    assert transformed["warnings"]
    assert {(w["location"]["file"], w["location"]["line"]) for w in transformed["warnings"]} == {("inline.css", 2)}

    # Errors reject the operation and identify the offending source and position.
    assert result["source"] is not None, "malformed source must fail"
    assert {(e["location"]["file"], e["location"]["line"]) for e in result["source"]["errors"]} == {("inline.js", 2)}

    # An unresolved import names the requested dependency and is located at its importer.
    assert result["unresolved"] is not None, "unresolved import must fail"
    unresolved = result["unresolved"]["errors"][0]
    described = unresolved["text"] + " " + " ".join(note["text"] for note in unresolved.get("notes") or [])
    assert "./missing-dependency.js" in described
    location = unresolved["location"]
    assert location["file"] == "src/main.js"
    assert location["line"] == 2
    assert location["lineText"] == "  import value from './missing-dependency.js';"
    # The position lies on the import statement's text, past its indentation.
    assert 2 <= location["column"] < len(location["lineText"])

    # One error fails the whole operation even though the other entry only warns.
    assert result["mixed"] is not None, "a build with an error must fail"
    assert {(e["location"]["file"], e["location"]["line"]) for e in result["mixed"]["errors"]} == {("broken.js", 2)}


def test_f01_t03_visibility_levels_filter_printing_without_changing_failure() -> None:
    files = {
        "broken.js": "let x = ;\n",
        "style.css": WARNING_CSS,
        # A missing local input map is only distinguishable in debug diagnostics.
        "linked.js": "globalThis.value = 1;\n//# sourceMappingURL=absent-input.map\n",
        "clean.js": "globalThis.value = 1;\n",
    }
    # Severities printed for a successful build containing a warning and a debug diagnostic.
    expected = {None: {"WARNING"}, "verbose": {"WARNING", "DEBUG"}, "debug": {"WARNING", "DEBUG"},
                "info": {"WARNING"}, "warning": {"WARNING"}, "error": set(), "silent": set()}
    with temporary_project(files) as project:
        clean = {}
        for level, labels in expected.items():
            selected = [] if level is None else [f"--log-level={level}"]
            warned = run_cli([PRODUCT, "style.css", "linked.js", "--sourcemap", "--outdir=out", *selected],
                             cwd=project)
            assert warned.returncode == 0, (level, warned.stderr.decode())
            assert _labels(warned.stderr) == labels, (level, warned.stderr.decode())

            failed = run_cli([PRODUCT, "broken.js", "--outfile=failed.js", *selected], cwd=project)
            assert failed.returncode == 1, level
            assert not (project / "failed.js").exists(), level
            assert (b"[ERROR]" in failed.stderr) == (level != "silent"), level

            if level == "silent":
                assert warned.stderr == failed.stderr == b""
            clean[level] = run_cli([PRODUCT, "clean.js", "--outfile=out/clean.js", *selected], cwd=project)
            assert clean[level].returncode == 0, level
        # Whatever informational output a clean build has, the command-line default
        # (informational) shows it exactly when "info" does; stricter levels show none.
        assert bool(clean[None].stderr) == bool(clean["info"].stderr)
        assert clean["warning"].stderr == clean["error"].stderr == clean["silent"].stderr == b""

        # JavaScript defaults: builds print warnings; transformations print nothing.
        # Printing never changes the programmatic records or the failure.
        script = """
        const velnora = require('./npm/velnora');
        const absWorkingDir = PROJECT;
        const count = operation => operation.then(r => ({warnings: r.warnings.length}),
                                                  e => ({errors: e.errors.length}));
        (async () => {
          if (MODE === 'build' || MODE === 'build-silent') {
            const options = {absWorkingDir, write:false,
                             ...(MODE === 'build' ? {} : {logLevel:'silent'})};
            console.log(JSON.stringify([
              await count(velnora.build({...options, entryPoints:['style.css']})),
              await count(velnora.build({...options, entryPoints:['broken.js']}))]));
          } else if (MODE === 'build-clean') {
            console.log(JSON.stringify([await count(velnora.build({absWorkingDir, write:false,
              entryPoints:['clean.js']}))]));
          } else {
            const options = MODE === 'transform' ? {} : {logLevel: MODE};
            console.log(JSON.stringify([
              await count(velnora.transform('a { color: red }\\n. {}', {loader:'css', ...options})),
              await count(velnora.transform('let x = ;', options))]));
          }
        })().catch(e => { console.error(e); process.exit(1) });
        """.replace("PROJECT", json.dumps(str(project)))
        runs = {mode: _node_channels(script.replace("MODE", json.dumps(mode)))
                for mode in ("build", "build-silent", "build-clean", "transform", "warning", "error", "silent")}
    for mode, printed in (("build", {"WARNING", "ERROR"}), ("build-silent", set()),
                          ("transform", set()), ("silent", set()),
                          ("error", {"ERROR"}), ("warning", {"WARNING", "ERROR"})):
        records, stderr = runs[mode]
        assert records[0].get("warnings", 0) >= 1, mode
        assert records[1].get("errors", 0) >= 1, mode
        assert _labels(stderr) == printed, (mode, stderr.decode())
        if not printed:
            assert stderr == b"", mode
    # A build's default is warning, which omits informational output of a clean build.
    assert runs["build-clean"][0] == [{"warnings": 0}]
    assert runs["build-clean"][1] == b""

    # Go operations default to silent printing while still returning their diagnostics.
    go_source = r"""
package main
import (
  "encoding/json"
  "os"
  "github.com/velnora-maintainers/velnora/pkg/api"
)
func main() {
  bad := api.Transform("let x = ;", api.TransformOptions{})
  warned := api.Transform("a { color: red }\n. {}", api.TransformOptions{Loader: api.LoaderCSS})
  built := api.Build(api.BuildOptions{AbsWorkingDir: os.Args[1], EntryPoints: []string{"broken.js"}})
  json.NewEncoder(os.Stdout).Encode([]int{len(bad.Errors), len(warned.Warnings), len(built.Errors)})
}
"""
    with temporary_project({"main.go": go_source, "broken.js": "let x = ;\n"}) as project:
        result = run_command(["go", "run", str(project / "main.go"), str(project)], cwd=PRODUCT_ROOT)
    assert result.returncode == 0, result.stderr.decode()
    assert all(count >= 1 for count in json.loads(result.stdout))
    assert _labels(result.stderr) == set()


def test_f01_t04_warning_category_can_be_promoted_or_suppressed() -> None:
    promoted = _node(
        """
        const velnora = require('./npm/velnora');
        velnora.transform('a { color: red }\\n. {}', {loader:'css', sourcefile:'inline.css',
            logOverride:{'css-syntax-error':'error'}})
          .then(() => process.exit(2)).catch(e => console.log(JSON.stringify(e.errors)));
        """
    )
    assert {(e["id"], e["location"]["file"], e["location"]["line"]) for e in promoted} == {
        ("css-syntax-error", "inline.css", 2)}

    # Two warning categories in one build show that an override touches only its category.
    files = {"style.css": WARNING_CSS, "src/present.js": "globalThis.value = 1;\n"}
    with temporary_project(files) as project:
        overridden = _node(
            """
            const velnora = require('./npm/velnora');
            const overrides = [{}, {'css-syntax-error':'silent'}, {'empty-glob':'silent'},
                               {'css-syntax-error':'error'}, {'empty-glob':'error'},
                               {'css-syntax-error':'warning'}];
            const ids = records => [...new Set(records.map(w => w.id))].sort();
            (async () => {
              const out = [];
              for (const logOverride of overrides) {
                out.push(await velnora.build({absWorkingDir: PROJECT,
                    entryPoints:['style.css','src/*.absent'], outdir:'out', write:false,
                    logLevel:'silent', logOverride})
                  .then(r => ({ok:true, warnings:ids(r.warnings), outputs:r.outputFiles.length}),
                        e => ({ok:false, errors:ids(e.errors)})));
              }
              console.log(JSON.stringify(out));
            })().catch(e => { console.error(e); process.exit(1) });
            """.replace("PROJECT", json.dumps(str(project)))
        )
    plain, css_silent, glob_silent, css_error, glob_error, css_warning = overridden
    both = {"ok": True, "warnings": ["css-syntax-error", "empty-glob"], "outputs": 1}
    assert plain == both
    assert css_warning == both
    assert css_silent == {"ok": True, "warnings": ["empty-glob"], "outputs": 1}
    assert glob_silent == {"ok": True, "warnings": ["css-syntax-error"], "outputs": 1}
    assert css_error == {"ok": False, "errors": ["css-syntax-error"]}
    assert glob_error == {"ok": False, "errors": ["empty-glob"]}


def test_f01_t05_message_limits_report_omissions_and_api_keeps_records() -> None:
    lines = 8
    entries = ["a.js", "b.js", "c.js", "d.js"]
    files = {"many.css": ". {}\n" * lines, **{entry: "let x = ;\n" for entry in entries}}
    with temporary_project(files) as project:
        def cli(*options: str) -> bytes:
            result = run_cli([PRODUCT, "many.css", "--outdir=out", *options], cwd=project)
            assert result.returncode == 0, result.stderr.decode()
            return result.stderr

        complete = cli("--log-limit=0")
        total = complete.count(b"[WARNING]")
        assert total >= lines
        assert re.findall(SUMMARY, complete, re.MULTILINE) == []

        # A finite limit prints exactly that many and reports both counts; the default is six.
        for options, shown in ((["--log-limit=1"], 1), (["--log-limit=2"], 2),
                               ([f"--log-limit={total - 1}"], total - 1), ([], 6)):
            stderr = cli(*options)
            assert stderr.count(b"[WARNING]") == shown, options
            assert [tuple(map(int, row)) for row in re.findall(SUMMARY, stderr, re.MULTILINE)] == [
                (shown, total)], options
        # A limit the report does not exceed omits nothing.
        for options in ([f"--log-limit={total}"], [f"--log-limit={total + 1}"]):
            stderr = cli(*options)
            assert stderr.count(b"[WARNING]") == total, options
            assert re.findall(SUMMARY, stderr, re.MULTILINE) == [], options

        # The command-line default of six also applies to source supplied on stdin.
        def piped(*options: str) -> bytes:
            result = run_cli([PRODUCT, "--loader=css", *options], cwd=project, stdin=". {}\n" * lines)
            assert result.returncode == 0, result.stderr.decode()
            return result.stderr
        piped_total = piped("--log-limit=0").count(b"[WARNING]")
        assert piped_total >= lines
        default_piped = piped()
        assert default_piped.count(b"[WARNING]") == 6
        assert [tuple(map(int, row)) for row in re.findall(SUMMARY, default_piped, re.MULTILINE)] == [
            (6, piped_total)]

        # Errors are limited as well, without changing the failure.
        errors = run_cli([PRODUCT, *entries, "--outdir=out3", "--log-limit=0"], cwd=project)
        assert errors.returncode == 1
        assert errors.stderr.count(b"[ERROR]") >= 1
        limited = run_cli([PRODUCT, *entries, "--outdir=out3", "--log-limit=1"], cwd=project)
        assert limited.returncode == 1
        assert limited.stderr.count(b"[ERROR]") == 1

        # Programmatic operations print without a limit by default, and a printed
        # limit never discards records.
        build = """
        const velnora = require('./npm/velnora');
        velnora.build({absWorkingDir: PROJECT, entryPoints:['many.css'], write:false, ...OPTIONS})
          .then(r => console.log(JSON.stringify(
            [...new Set(r.warnings.map(w => w.location.line))].sort((a, b) => a - b))))
          .catch(e => { console.error(e); process.exit(1) });
        """.replace("PROJECT", json.dumps(str(project)))
        default_lines, default_print = _node_channels(build.replace("OPTIONS", "{}"))
        limited_lines, limited_print = _node_channels(
            build.replace("OPTIONS", "{logLevel:'warning', logLimit:2}"))
        failed = _node(
            """
            const velnora = require('./npm/velnora');
            const build = logLimit => velnora.build({absWorkingDir: PROJECT, write:false, outdir:'out',
                entryPoints:ENTRIES, logLevel:'silent', logLimit})
              .then(() => null, e => e.errors.length);
            (async () => console.log(JSON.stringify([await build(0), await build(1)])))();
            """.replace("PROJECT", json.dumps(str(project))).replace("ENTRIES", json.dumps(entries))
        )
    assert default_lines == limited_lines == list(range(1, lines + 1))
    assert default_print.count(b"[WARNING]") == total
    assert limited_print.count(b"[WARNING]") == 2
    assert failed[0] is not None and failed[0] == failed[1] and failed[0] >= 1

    unlimited = _node(
        """
        const velnora = require('./npm/velnora');
        Promise.all([{loader:'css'}, {loader:'css', logLevel:'silent', logLimit:1}]
          .map(options => velnora.transform('. {}\\n. {}\\n. {}', options)))
          .then(results => console.log(JSON.stringify(results.map(r => r.warnings))))
          .catch(e => { console.error(e); process.exit(1) });
        """
    )
    assert len(unlimited[0]) == len(unlimited[1]) >= 3
    for warnings in unlimited:
        assert {1, 2, 3} <= {warning["location"]["line"] for warning in warnings
                             if warning["location"] is not None}

    # A printing transformation without an explicit limit prints every warning record.
    printed, printed_stderr = _node_channels(
        """
        const velnora = require('./npm/velnora');
        velnora.transform(SOURCE, {loader:'css', logLevel:'warning'})
          .then(r => console.log(JSON.stringify(r.warnings.length)))
          .catch(e => { console.error(e); process.exit(1) });
        """.replace("SOURCE", json.dumps(". {}\n" * 8))
    )
    assert printed >= 8
    assert printed_stderr.count(b"[WARNING]") == printed


def test_f01_t06_format_messages_preserves_context_severity_and_notes() -> None:
    source = r'''
package main
import (
  "encoding/json"
  "os"
  "github.com/velnora-maintainers/velnora/pkg/api"
)
func main() {
  loc := &api.Location{File:"input.ts", Line:3, Column:2, Length:4, LineText:"let x = ;"}
  other := &api.Location{File:"related.ts", Line:1, Column:0, Length:3, LineText:"var related;"}
  note := api.Note{Text:"check the initializer", Location:other}
  noted := api.Message{Text:"invalid initializer", Location:loc, Notes:[]api.Note{note}}
  bare := api.Message{Text:"invalid initializer", Location:loc}
  second := api.Message{Text:"second problem", Location:&api.Location{File:"second.ts", Line:9, LineText:"second();"}}
  errors := api.FormatMessages([]api.Message{noted, bare, second}, api.FormatMessagesOptions{Kind:api.ErrorMessage, Color:false})
  warnings := api.FormatMessages([]api.Message{noted}, api.FormatMessagesOptions{Kind:api.WarningMessage, Color:false})
  json.NewEncoder(os.Stdout).Encode(map[string][]string{"errors":errors, "warnings":warnings})
}
'''
    # Keep the tiny program in the product module so it uses the public Go API.
    with temporary_project({"main.go": source}) as project:
        result = run_command(["go", "run", str(project / "main.go")], cwd=PRODUCT_ROOT)
    assert result.returncode == 0, result.stderr.decode()
    output = json.loads(result.stdout)
    assert len(output["errors"]) == 3
    noted, bare, second = output["errors"]
    for formatted in (noted, bare):
        assert "ERROR" in formatted and "WARNING" not in formatted
        assert "invalid initializer" in formatted
        assert "input.ts" in formatted
        assert "let x = ;" in formatted
    # The note distinguishes the two otherwise identical messages.
    assert "related.ts" in noted and "var related;" in noted
    assert "related.ts" not in bare and "var related;" not in bare
    assert "check the initializer" in noted
    assert "check the initializer" not in bare
    assert noted != bare
    # Every supplied message is formatted from its own content.
    assert "second problem" in second and "second.ts" in second and "second();" in second
    assert "invalid initializer" not in second

    # The supplied severity is preserved: the same message formatted as a warning.
    assert len(output["warnings"]) == 1
    warning = output["warnings"][0]
    assert "WARNING" in warning and "ERROR" not in warning
    assert "input.ts" in warning and "let x = ;" in warning and "check the initializer" in warning
    # FP-01.06 and api.FormatMessages: located notes retain their context for either severity.
    assert "related.ts" in warning and "var related;" in warning
