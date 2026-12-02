# feature: F10
"""Acceptance checks for configuration and schema-bound data validation."""
from F06_helpers import run_package_cli, write_package_files
from F10_helpers import assert_vet_category, assert_vet_diagnostic, assert_vet_success


def test_schema_validation_across_formats(tmp_path):
    write_package_files(tmp_path, {
        "schema.velnora": 'nested: {count!: int & >=2, label!: string}\n',
        "valid.velnora": 'nested: {count: 7, label: "ready"}\n',
        "wrong.velnora": 'nested: {count: "seven", label: "ready"}\n',
        "missing.velnora": 'nested: {label: "ready"}\n',
        "valid.json": '{"nested":{"count":7,"label":"ready"}}',
        "wrong.json": '{"nested":{"count":"seven","label":"ready"}}',
        "missing.json": '{"nested":{"label":"ready"}}',
        "valid.jsonl": '{"nested":{"count":7,"label":"ready"}}\n',
        "wrong.jsonl": '{"nested":{"count":1,"label":"ready"}}\n',
        "missing.jsonl": '{"nested":{"label":"ready"}}\n',
        "valid.yaml": 'nested:\n  count: 7\n  label: ready\n',
        "wrong.yaml": 'nested:\n  count: seven\n  label: ready\n',
        "missing.yaml": 'nested:\n  label: ready\n',
        "valid.toml": '[nested]\ncount=7\nlabel="ready"\n',
        "wrong.toml": '[nested]\ncount=1\nlabel="ready"\n',
        "missing.toml": '[nested]\nlabel="ready"\n',
        "text.velnora": '=~"^ready"\n',
        "valid.txt": 'ready for validation\n',
        "wrong.txt": 'waiting\n',
    })
    # Each format must reach schema validation, rather than just its parser.
    for extension in ("velnora", "json", "jsonl", "yaml", "toml"):
        options = ("-c",) if extension == "velnora" else ()
        assert_vet_success(run_package_cli(tmp_path, "vet", *options, "schema.velnora", "valid." + extension))
        for stem, sources in (("wrong", ("schema.velnora", "wrong." + extension)),
                              ("missing", ("schema.velnora",))):
            name = stem + "." + extension
            assert_vet_diagnostic(
                run_package_cli(tmp_path, "vet", *options, "schema.velnora", name),
                field="nested.count", sources=sources,
            )
    assert_vet_success(run_package_cli(tmp_path, "vet", "text.velnora", "valid.txt"))
    # Plain text is a scalar string; it has no required object fields.
    assert_vet_diagnostic(run_package_cli(tmp_path, "vet", "text.velnora", "wrong.txt"), sources=("text.velnora",))


def test_nested_and_multiple_schema_selection(tmp_path):
    write_package_files(tmp_path, {
        "schemas.velnora": 'catalog: {#Lower: {count: int & >=3}, #Upper: {count: int & <=12}}\nunused: string\n',
        "value.json": '{"count":6}',
    })
    both = ("-d", "catalog.#Lower", "-d", "catalog.#Upper")
    assert_vet_success(run_package_cli(tmp_path, "vet", *both, "schemas.velnora", "value.json"))
    # Each schema contributes an independent constraint; neither may be ignored.
    for count, single in ((2, "catalog.#Upper"), (13, "catalog.#Lower")):
        (tmp_path / "value.json").write_text('{"count":' + str(count) + '}')
        assert_vet_success(run_package_cli(tmp_path, "vet", "-d", single, "schemas.velnora", "value.json"))
        assert_vet_diagnostic(run_package_cli(tmp_path, "vet", *both, "schemas.velnora", "value.json"),
                              field="count", sources=("schemas.velnora", "value.json"))
    (tmp_path / "value.json").write_text('{"count":6}')
    assert_vet_diagnostic(run_package_cli(tmp_path, "vet", "-d", "catalog.#Absent", "schemas.velnora", "value.json"))
    assert_vet_diagnostic(run_package_cli(tmp_path, "vet", "value.json"))


def test_individual_documents_and_combined_list(tmp_path):
    write_package_files(tmp_path, {
        "schema.velnora": 'name!: string\ncount!: int & >=1\n',
        "first.json": '{"name":"first","count":3}',
        "second.json": '{"name":"second","count":5}',
        "bad.json": '{"name":"second","count":0}',
        "valid.jsonl": '{"name":"first","count":3}\n{"name":"second","count":5}\n',
        "bad.jsonl": '{"name":"first","count":3}\n{"name":"second","count":0}\n',
        "bad-first.jsonl": '{"name":"first","count":0}\n{"name":"second","count":5}\n',
        "valid.yaml": 'name: first\ncount: 3\n---\nname: second\ncount: 5\n',
        "bad.yaml": 'name: first\ncount: 3\n---\nname: second\ncount: 0\n',
        "bad-first.yaml": 'name: first\ncount: 0\n---\nname: second\ncount: 5\n',
        "list.velnora": '[{name!: "first", count!: int & >=1}, {name!: "second", count!: int & >=1}]\n',
        "short.jsonl": '{"name":"first","count":3}\n',
        "reversed.jsonl": '{"name":"second","count":5}\n{"name":"first","count":3}\n',
    })
    # Distinct concrete values must not be merged into a conflicting object.
    for good, failures in (
        (("first.json", "second.json"), ((("first.json", "bad.json"), "bad.json"),
                                          (("bad.json", "second.json"), "bad.json"))),
        (("valid.jsonl",), ((("bad.jsonl",), "bad.jsonl"),
                             (("bad-first.jsonl",), "bad-first.jsonl"))),
        (("valid.yaml",), ((("bad.yaml",), "bad.yaml"),
                            (("bad-first.yaml",), "bad-first.yaml"))),
    ):
        assert_vet_success(run_package_cli(tmp_path, "vet", "schema.velnora", *good))
        # Invalid early and late documents exclude first-only and last-only checks.
        for bad, source in failures:
            assert_vet_diagnostic(run_package_cli(tmp_path, "vet", "schema.velnora", *bad),
                                  field="count", sources=("schema.velnora", source))
    for inputs in (("valid.jsonl",), ("valid.yaml",)):
        assert_vet_success(run_package_cli(tmp_path, "vet", "--list", "list.velnora", *inputs))
    assert_vet_diagnostic(run_package_cli(tmp_path, "vet", "--list", "list.velnora", "bad.jsonl"),
                          field="1.count", sources=("list.velnora", "bad.jsonl"))
    # Both list length and positional constraints must be enforced.
    assert_vet_diagnostic(run_package_cli(tmp_path, "vet", "--list", "list.velnora", "short.jsonl"))
    assert_vet_diagnostic(run_package_cli(tmp_path, "vet", "--list", "list.velnora", "reversed.jsonl"),
                          field="0.name")


def test_consistency_and_concreteness_modes(tmp_path):
    write_package_files(tmp_path, {
        "complete.velnora": 'nested: {count: 9, label: *"ready" | string}\n',
        "partial.velnora": 'nested: {count: int}\n',
        "choice.velnora": 'nested: {count: 4 | 9}\n',
        "required.velnora": 'nested: {count!: int}\n',
        "conflict.velnora": 'nested: {count: int & "nine"}\n',
        "schema.velnora": 'nested: {count: int, label: *"ready" | string}\n',
        "full.json": '{"nested":{"count":9}}',
        "empty.json": '{"nested":{}}',
    })
    for options in ((), ("-c",), ("-c=false",)):
        assert_vet_success(run_package_cli(tmp_path, "vet", *options, "complete.velnora"))
        assert_vet_diagnostic(run_package_cli(tmp_path, "vet", *options, "conflict.velnora"),
                              field="nested.count", sources=("conflict.velnora",))
    for name in ("partial.velnora", "choice.velnora", "required.velnora"):
        # The default's summary is intentionally not treated as field diagnostics.
        assert_vet_diagnostic(run_package_cli(tmp_path, "vet", name))
        assert_vet_diagnostic(run_package_cli(tmp_path, "vet", "-c", name),
                              field="nested.count", sources=(name,))
        assert_vet_success(run_package_cli(tmp_path, "vet", "-c=false", name))
    # Disabling configuration concreteness does not disable data concreteness.
    for options in ((), ("-c=false",)):
        assert_vet_success(run_package_cli(tmp_path, "vet", *options, "schema.velnora", "full.json"))
        assert_vet_diagnostic(run_package_cli(tmp_path, "vet", *options, "schema.velnora", "empty.json"),
                              field="nested.count", sources=("schema.velnora",))


def test_validation_diagnostic_categories_and_locations(tmp_path):
    # Reuse the same nested path and filenames across categories, so reporting
    # the input name or path alone cannot stand in for the error category.
    for schema, invalid, markers, sources in (
        ('record: {\n    value!: int & >=2\n}', '{\n  "record": {\n    "value": "wrong"\n  }\n}',
         ("conflicting values", "invalid value"), ("diagnostic.velnora", "document.json")),
        ('record: {\n    value!: int & >=2\n}', '{\n  "record": {\n    "value": 1\n  }\n}',
         ("conflicting values", "invalid value"), ("diagnostic.velnora", "document.json")),
        ('record: {\n    value!: int & >=2\n}', '{"record":{}}',
         ("field is required",), ("diagnostic.velnora",)),
        ('record: {\n    value: int & >=2\n}', '{"record":{}}',
         ("incomplete value",), ("diagnostic.velnora",)),
    ):
        write_package_files(tmp_path, {
            "diagnostic.velnora": schema + "\n",
            "document.json": '{"record":{"value":5}}',
        })
        # All categories use the normal data-binding path, whose default
        # concreteness already requests detailed diagnostics without -c.
        assert_vet_success(run_package_cli(tmp_path, "vet", "diagnostic.velnora", "document.json"))
        (tmp_path / "document.json").write_text(invalid)
        assert_vet_category(
            run_package_cli(tmp_path, "vet", "diagnostic.velnora", "document.json"),
            field="record.value", markers=markers, sources=sources,
            # FP-10.05: actual contributing declaration/token positions,
            # accepting the whole field span rather than a parser's offset.
            spans={name: [(2 if name.endswith(".velnora") else 3, 1,
                           len((schema if name.endswith(".velnora") else invalid).splitlines()[1 if name.endswith(".velnora") else 2]) + 1)]
                   for name in sources},
        )
