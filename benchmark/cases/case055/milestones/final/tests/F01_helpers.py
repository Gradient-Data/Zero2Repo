# feature: F01
"""Public configuration probes; reusable by later configuration consumers."""
from pathlib import Path
import pytest
from _helpers import build_sdk, run_probe, isolated_environment


@pytest.fixture(scope="module")
def config_sdk(tmp_path_factory):
    return build_sdk(Path.cwd(), tmp_path_factory.mktemp("F01-sdk") / "sdk")


def configuration_environment(root, files=None):
    env = isolated_environment(root)
    for name, content in (files or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return env


_CONFIG_SUPPORT = r'''
#include <stdint.h>
#include <inttypes.h>
static const char *root;
static int first = 1;
static const char *path(const char *name) {
    static char buf[8192]; snprintf(buf, sizeof(buf), "%s/%s", root, name); return buf;
}
static void start(const char *label) {
    if (!first) putchar(','); first = 0;
    fputs("{\"label\":", stdout); helper_json_string(label);
}
static void status(const char *label, int rc) {
    start(label); fputs(",\"status\":", stdout); helper_capture_status(rc); putchar('}');
}
#define CALL(label, expr) status(label, (expr))
static void string_value(const char *label, git_config *cfg, const char *key) {
    git_buf b = GIT_BUF_INIT; int rc = git_config_get_string_buf(&b, cfg, key);
    start(label); fputs(",\"status\":", stdout); helper_capture_status(rc);
    fputs(",\"value\":", stdout); if (!rc) helper_json_string(b.ptr); else fputs("null", stdout);
    putchar('}'); git_buf_dispose(&b);
}
static void number_value(const char *label, git_config *cfg, const char *key, int width) {
    int32_t a = 0; int64_t b = 0; int boolean = 0, rc;
    if (width == 32) rc = git_config_get_int32(&a, cfg, key);
    else if (width == 64) rc = git_config_get_int64(&b, cfg, key);
    else rc = git_config_get_bool(&boolean, cfg, key);
    start(label); fputs(",\"status\":", stdout); helper_capture_status(rc);
    printf(",\"value\":%" PRId64 "}", width == 32 ? (int64_t)a : width == 64 ? b : (int64_t)boolean);
}
static void path_value(const char *label, git_config *cfg, const char *key) {
    git_buf b = GIT_BUF_INIT; int rc = git_config_get_path(&b, cfg, key);
    start(label); fputs(",\"status\":", stdout); helper_capture_status(rc);
    fputs(",\"value\":", stdout); if (!rc) helper_json_string(b.ptr); else fputs("null", stdout);
    putchar('}'); git_buf_dispose(&b);
}
static int entry_callback(const git_config_entry *e, void *payload) {
    int *sep = payload; if ((*sep)++) putchar(',');
    fputs("[", stdout); helper_json_string(e->name); putchar(','); helper_json_string(e->value); putchar(']');
    return 0;
}
static void entries(const char *label, git_config *cfg, const char *key, const char *pattern) {
    int sep = 0, rc; start(label); fputs(",\"entries\":[", stdout);
    if (key) rc = git_config_get_multivar_foreach(cfg, key, pattern, entry_callback, &sep);
    else if (pattern) rc = git_config_foreach_match(cfg, pattern, entry_callback, &sep);
    else rc = git_config_foreach(cfg, entry_callback, &sep);
    fputs("],\"status\":", stdout); helper_capture_status(rc); putchar('}');
}

static void iterator_values(const char *label, git_config *cfg, const char *key) {
    git_config_iterator *it = NULL; git_config_entry *e = NULL; int rc, sep = 0, count = 0;
    rc = git_config_multivar_iterator_new(&it, cfg, key, NULL);
    status("iterator_new", rc);
    start(label); fputs(",\"entries\":[", stdout);
    if (!rc) {
        while ((rc = git_config_next(&e, it)) == 0) {
            if (++count > 100) { fputs("unbounded configuration iterator", stderr); exit(124); }
            entry_callback(e, &sep);
        }
    }
    fputs("],\"status\":", stdout); helper_capture_status(rc); putchar('}');
    git_config_iterator_free(it);
}
'''


def config_probe(sdk, root, body, files=None):
    env = configuration_environment(root, files)
    source = _CONFIG_SUPPORT + r'''
int probe_main(int argc, char **argv) {
    git_config *cfg = NULL, *other = NULL, *snap = NULL;
    git_transaction *tx = NULL;
    root = argv[1]; putchar('[');
''' + body + r'''
    git_transaction_free(tx); git_config_free(snap); git_config_free(other); git_config_free(cfg);
    putchar(']'); return 0;
}
'''
    rows = run_probe(sdk, source, [str(root)], env=env).data
    assert len({r["label"] for r in rows}) == len(rows), rows
    return {r["label"]: r for r in rows}


def check_config(rows, values=None, failures=None, entry_sets=None):
    """Check every operation's carrier; never classify an unknown error as absence."""
    failures = failures or {}
    for label, row in rows.items():
        if label in failures:
            code, klass = failures[label]
            if code is None:
                assert row["status"]["return_code"] < 0, row
            else:
                assert row["status"]["return_code"] == code, row
            if klass is not None:
                assert row["status"]["error"] is not None, row
                assert row["status"]["error"]["klass"] == klass, row
        else:
            assert row["status"]["return_code"] == 0, row
    for label, value in (values or {}).items():
        assert rows[label]["value"] == value, rows[label]
    for label, expected in (entry_sets or {}).items():
        # Sorting retains duplicate multiplicity, but imposes no callback order.
        assert sorted(rows[label]["entries"]) == sorted([list(e) for e in expected]), rows[label]
