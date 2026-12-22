# feature: F08
import datetime
import hashlib
import hmac
import ipaddress
import json
from decimal import Decimal, ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_HALF_UP

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from F02_helpers import build_constraint_driver, inspect_constraints
from F03_helpers import build_structure_driver, inspect_structure
from F04_helpers import build_reference_driver, inspect_reference
from F08_helpers import builtin_bytes, builtin_failure, builtin_source, builtin_value, duration_nanoseconds, velnora_bytes


@pytest.fixture(scope="module")
def f08_values(tmp_path_factory):
    return build_constraint_driver(tmp_path_factory.mktemp("f08-values") / "driver")


@pytest.fixture(scope="module")
def f08_bytes(tmp_path_factory):
    return build_reference_driver(tmp_path_factory.mktemp("f08-bytes") / "driver")


def test_string_transformations_and_slice_units(f08_values, f08_bytes):
    cases = [
        ('strings.Join(["red", "green", "blue"], "::")', "red::green::blue"),
        ('strings.Split("red::green::blue", "::")', ["red", "green", "blue"]),
        ('strings.Replace("ab-ab-ab", "ab", "X", 2)', "X-X-ab"),
        ('strings.Replace("ab-ab", "ab", "X", 0)', "ab-ab"),
        ('strings.Repeat("é!", 3)', "é!é!é!"),
        ('strings.Repeat("x", 0)', ""),
        ('strings.ToUpper("café")', "CAFÉ"),
        ('strings.ToLower("ÉCOLE")', "école"),
        ('strings.Trim("xyyxmiddleyxx", "xy")', "middle"),
        ('strings.SliceRunes("Aé猫🙂Z", 1, 4)', "é猫🙂"),
        ('strings.SliceRunes("Aé猫🙂Z", 5, 5)', ""),
    ]
    for expression, expected in cases:
        builtin_value(f08_values, ["strings"], expression, expected)
    observed = inspect_reference(f08_bytes, builtin_source(["strings"], 'strings.SliceRunes("Aé猫🙂Z", 1, 4)'), path="result", kind="string")
    assert observed["failed"] is False and observed["read_failed"] is False, observed
    assert observed["value"] == "é猫🙂", observed
    for supplied in ('"Aé猫🙂Z"', velnora_bytes("Aé猫🙂Z".encode())):
        builtin_bytes(f08_bytes, ["strings"], f'strings.ByteSlice({supplied}, 1, 6)', "é猫".encode())
    for function in ("SliceRunes", "ByteSlice"):
        for start, end in ((-1, 1), (2, 1), (0, 20)):
            builtin_failure(f08_values, ["strings"], f'strings.{function}("abc", {start}, {end})')


def test_regexp_and_unicode_length_validation(f08_values):
    cases = [
        ('regexp.Match("^猫[0-9]+$", "猫42")', True),
        ('regexp.Match("^猫[0-9]+$", "x猫42")', False),
        ('regexp.Find("[0-9]+", "a17b23")', "17"),
        ('regexp.FindAll("[0-9]+", "a17b23c5", 2)', ["17", "23"]),
        ('regexp.FindSubmatch("([a-z]+)=([0-9]+)", "x=27")', ["x=27", "x", "27"]),
        ('regexp.ReplaceAll("(?P<key>[a-z]+)=([0-9]+)", "x=27 y=8", "$2:${key}:${1}:$key")', "27:x:x:x 8:y:y:y"),
        ('"猫42" & =~"^猫[0-9]+$"', "猫42"),
        ('"dog" & !~"^猫"', "dog"),
        ('"é猫🙂" & strings.MinRunes(3) & strings.MaxRunes(3)', "é猫🙂"),
        ('"é猫🙂Z" & strings.MinRunes(3)', "é猫🙂Z"),
        ('"é猫" & strings.MaxRunes(3)', "é猫"),
    ]
    for expression, expected in cases:
        builtin_value(f08_values, [name for name in ("regexp", "strings") if name + "." in expression], expression, expected)
    for imports, expression in [
        (["regexp"], 'regexp.Match("[", "x")'),
        (["regexp"], 'regexp.ReplaceAll("(", "x", "y")'),
        ([], '"dog" & =~"^猫"'), ([], '"猫42" & !~"^猫"'),
        (["strings"], '"é猫" & strings.MinRunes(3)'),
        (["strings"], '"é猫🙂Z" & strings.MaxRunes(3)'),
    ]:
        builtin_failure(f08_values, imports, expression)


def test_list_transformations_and_depth(f08_values, tmp_path):
    cases = [
        ('list.Concat([[1, 2], [], [3]])', [1, 2, 3]),
        ('list.Repeat([1, "x"], 2)', [1, "x", 1, "x"]),
        ('list.Repeat([1], 0)', []),
        ('list.Reverse([1, 2, 3])', [3, 2, 1]),
        ('list.Take([1, 2, 3], 2)', [1, 2]),
        ('list.Drop([1, 2, 3], 1)', [2, 3]),
        ('list.Take([1, 2], 5)', [1, 2]),
        ('list.Drop([1, 2], 5)', []),
        ('list.Slice([1, 2, 3, 4], 1, 3)', [2, 3]),
        ('list.Slice([1, 2], 2, 2)', []),
        ('list.FlattenN([1, [2, [3]], []], 0)', [1, [2, [3]], []]),
        ('list.FlattenN([1, [2, [3]], []], 1)', [1, 2, [3]]),
        ('list.FlattenN([1, [2, [3]], []], -1)', [1, 2, 3]),
        ('list.FlattenN([1, [2, [3, [4]]]], 2)', [1, 2, 3, [4]]),
        ('list.Take([1, 2, 3], 0)', []),
        ('list.Drop([1, 2, 3], 0)', [1, 2, 3]),
    ]
    driver = build_structure_driver(tmp_path / "lists")
    for expression, expected in cases:
        builtin_value(f08_values, ["list"], expression, expected)
        observed = inspect_structure(driver, 'import "list"\n' + expression, mode="list")
        assert observed["items"] == expected, observed
    for start, end in ((-1, 1), (2, 1), (0, 4)):
        builtin_failure(f08_values, ["list"], f'list.Slice([1, 2, 3], {start}, {end})')


def test_list_sort_reductions_and_validators(f08_values):
    cases = [
        ('list.Sort([3, -1, 2, 2], list.Descending)', [3, 2, 2, -1]),
        # The caller's comparator decides the order, and equal elements keep theirs.
        ('list.Sort(["b", "c", "a"], {x: _, y: _, less: x > y})', ["c", "b", "a"]),
        ('list.Sort([{k:2,id:"a"},{k:1,id:"b"},{k:2,id:"c"},{k:1,id:"d"}], {x:_,y:_,less:x.k<y.k})',
         [{"k": 1, "id": "b"}, {"k": 1, "id": "d"}, {"k": 2, "id": "a"}, {"k": 2, "id": "c"}]),
        ('list.Sort([{k:1,id:"a"},{k:2,id:"b"},{k:1,id:"c"}], {x:_,y:_,less:x.k>y.k})',
         [{"k": 2, "id": "b"}, {"k": 1, "id": "a"}, {"k": 1, "id": "c"}]),
        ('list.SortStrings(["z", "aa", "a", "aa"])', ["a", "aa", "aa", "z"]),
        ('list.SortStable([{k:2,id:"a"},{k:1,id:"b"},{k:2,id:"c"},{k:1,id:"d"}], {x:_,y:_,less:x.k<y.k})',
         [{"k": 1, "id": "b"}, {"k": 1, "id": "d"}, {"k": 2, "id": "a"}, {"k": 2, "id": "c"}]),
        ('[list.Sum([2,-3,0.5]), list.Product([2,-3,0.5]), list.Min([2,-3,0.5]), list.Max([2,-3,0.5])]', [-0.5, -3, -3, 2]),
        ('[1,2,3,4] & list.MinItems(3)', [1, 2, 3, 4]),
        ('[1,2] & list.MaxItems(3)', [1, 2]),
        ('[1,2,3] & list.MinItems(3) & list.MaxItems(3) & list.UniqueItems', [1, 2, 3]),
        ('[1,"x",2,3] & list.MatchN(2, int & >1)', [1, "x", 2, 3]),
        ('[1,"x",2,3] & list.MatchN(>=2 & <=3, int)', [1, "x", 2, 3]),
    ]
    for expression, expected in cases:
        builtin_value(f08_values, ["list"], expression, expected)
    for expression in ('[1,2] & list.MinItems(3)', '[1,2,3,4] & list.MaxItems(3)',
                       '[{a:1},{a:1}] & list.UniqueItems', '[1,2,1] & list.UniqueItems', '[1,"x",2,3] & list.MatchN(3, int & >1)',
                       '[1,2,3,4] & list.MatchN(2, int)'):
        builtin_failure(f08_values, ["list"], expression)


def test_numeric_rounding_and_multiple_of(f08_values):
    rounding = {"Floor": ROUND_FLOOR, "Ceil": ROUND_CEILING, "Trunc": ROUND_DOWN,
                "Round": ROUND_HALF_UP, "RoundToEven": ROUND_HALF_EVEN}
    for literal in ("2.5", "3.5", "-2.5", "-3.5", "1.2", "-1.2"):
        expected = [int(Decimal(literal).to_integral_value(rounding=mode)) for mode in rounding.values()]
        expression = '[' + ','.join(f'math.{name}({literal})' for name in rounding) + ']'
        builtin_value(f08_values, ["math"], expression, expected)
    for literal, divisor in (("1.5", "0.25"), ("-1.5", "0.25"), ("1.5", "-0.25"), ("0", "3")):
        builtin_value(f08_values, ["math"], f'{literal} & math.MultipleOf({divisor})', float(literal))
    for expression in ('1.4 & math.MultipleOf(0.25)', '1 & math.MultipleOf(0)', '0 & math.MultipleOf(0)'):
        builtin_failure(f08_values, ["math"], expression)


def test_struct_field_count_excludes_constraints(f08_values, tmp_path):
    data = '{a:1,b:2,_hidden:3,#Definition:4,optional?:5}'
    builtin_value(f08_values, ["struct"], f'{data} & struct.MinFields(2) & struct.MaxFields(2)', {"a": 1, "b": 2})
    builtin_value(f08_values, ["struct"], f'{data} & struct.MinFields(1) & struct.MaxFields(3)', {"a": 1, "b": 2})
    builtin_failure(f08_values, ["struct"], f'close({data}) & struct.MinFields(3)')
    builtin_failure(f08_values, ["struct"], f'{data} & struct.MaxFields(1)')
    driver = build_structure_driver(tmp_path / "fields")
    observed = inspect_structure(driver, data, mode="fields")
    assert set(observed["labels"]) == {"a", "b"}, observed


def test_time_parse_format_compare_and_arithmetic(f08_values):
    timestamp = "2024-02-29T23:15:20.125+05:30"
    instant = datetime.datetime.fromisoformat(timestamp)
    epoch = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
    delta = instant - epoch
    nanos = (delta.days * 86400 + delta.seconds) * 10**9 + delta.microseconds * 1000
    builtin_value(f08_values, ["time"], f'time.ToUnixNano({json.dumps(timestamp)})', nanos)
    observed = inspect_constraints(f08_values, builtin_source(["time"], f'time.Parse(time.RFC3339Nano, {json.dumps(timestamp)})'), path="result")
    assert observed["concrete"] is None and observed["marshal_error"] is None, observed
    assert datetime.datetime.fromisoformat(observed["value"]) == instant, observed
    formatted = inspect_constraints(f08_values, builtin_source(["time"], f'time.FormatString(time.RFC3339Nano, {json.dumps(timestamp)})'), path="result")
    assert formatted["concrete"] is None and formatted["marshal_error"] is None, formatted
    formatted_time = datetime.datetime.fromisoformat(formatted["value"])
    assert formatted_time == instant and formatted_time.utcoffset() == instant.utcoffset(), formatted
    builtin_value(f08_values, ["time"], 'time.ParseDuration("1h2m3.25s")', 3723250000000)
    # FP-08.07 caller-input forms need not be emitted by the formatter.
    builtin_value(f08_values, ["time"], 'time.ParseDuration("+1ms2us3µs4μs5ns")', 1009005)
    builtin_value(f08_values, ["time"], 'time.ParseDuration("0")', 0)
    for duration in (3723250000000, -250000000):
        formatted_duration = inspect_constraints(
            f08_values, builtin_source(["time"], f'time.FormatDuration({duration})'), path="result")
        assert formatted_duration["marshal_error"] is None, formatted_duration
        assert duration_nanoseconds(formatted_duration["value"]) == duration
        builtin_value(f08_values, ["time"], f'time.ParseDuration(time.FormatDuration({duration}))', duration)
    builtin_value(f08_values, ["time"], f'time.ToUnixNano({json.dumps(timestamp)}) == time.ToUnixNano("2024-02-29T17:45:20.125Z")', True)
    builtin_value(f08_values, ["time"], f'time.ToUnixNano({json.dumps(timestamp)}) < time.ToUnixNano("2024-02-29T17:45:21Z")', True)
    for sign in (1, -1):
        expression = f'time.Unix(time.ToUnix({json.dumps(timestamp)}), 125000000 + {sign} * time.ParseDuration("1h2m3.25s"))'
        expected = instant + sign * datetime.timedelta(seconds=3723.25)
        observed = inspect_constraints(f08_values, builtin_source(["time"], expression), path="result")
        assert observed["concrete"] is None and observed["marshal_error"] is None, observed
        assert datetime.datetime.fromisoformat(observed["value"]) == expected, observed
    for expression in ('time.Parse(time.RFC3339, "2023-02-29T00:00:00Z")',
                       '"2024-04-31T00:00:00Z" & time.Time', 'time.ParseDuration("12 elephants")'):
        builtin_failure(f08_values, ["time"], expression)


def test_network_address_validation_and_conversion(f08_values):
    for text in ("192.0.2.73", "2001:db8:12::ab"):
        address = ipaddress.ip_address(text)
        packed = list(address.packed)
        family = "IPv4" if address.version == 4 else "IPv6"
        other = "IPv6" if address.version == 4 else "IPv4"
        for representation in (json.dumps(text), json.dumps(packed)):
            builtin_value(f08_values, ["net"], f'net.IP({representation})', True)
            builtin_value(f08_values, ["net"], f'net.{family}({representation})', True)
            builtin_value(f08_values, ["net"], f'net.{other}({representation})', False)
            builtin_value(f08_values, ["net"], f'net.ToIP{4 if address.version == 4 else 16}({representation})', packed)
        # FP-08.08 fixes address meaning, not ParseIP's storage width.
        observed = inspect_constraints(f08_values, builtin_source(["net"], f'net.ParseIP({json.dumps(text)})'),
                                       path="result", parse_float=Decimal)
        assert all(observed[key] is None for key in ("validation", "concrete", "marshal_error")), observed
        octets = observed["value"]
        assert isinstance(octets, list), observed
        assert all(type(octet) in (int, Decimal) and 0 <= octet <= 255 and octet == int(octet)
                   for octet in octets), observed
        decoded = ipaddress.ip_address(bytes(int(octet) for octet in octets))
        if address.version == 4 and decoded.version == 6:
            decoded = decoded.ipv4_mapped
        assert decoded == address, observed
        # Compare addresses rather than selecting a particular equivalent IPv6 spelling.
        observed = inspect_constraints(f08_values, builtin_source(["net"], f'net.IPString({json.dumps(packed)})'), path="result")
        assert observed["validation"] is None and observed["marshal_error"] is None, observed
        assert ipaddress.ip_address(observed["value"]) == address, observed
    for text in ("192.0.2.0/24", "2001:db8::/48"):
        builtin_value(f08_values, ["net"], f'net.IPCIDR({json.dumps(text)})', True)
    for invalid in ('"300.2.3.4"', '"2001:::1"', '[1,2,3]', '[1,2,3,256]'):
        for expression in (f'{invalid} & net.IP', f'net.IPString({invalid})', f'net.ToIP16({invalid})'):
            builtin_failure(f08_values, ["net"], expression)
    builtin_failure(f08_values, ["net"], 'net.ParseIP("bad address")')
    for invalid in ("192.0.2.0/33", "2001:db8::/129"):
        builtin_failure(f08_values, ["net"], f'{json.dumps(invalid)} & net.IPCIDR')


def test_all_standard_digests_and_utf8(f08_bytes):
    algorithms = [("md5", "Sum", "md5"), ("sha1", "Sum", "sha1"),
                  ("sha256", "Sum224", "sha224"), ("sha256", "Sum256", "sha256"),
                  ("sha512", "Sum384", "sha384"), ("sha512", "Sum512", "sha512"),
                  ("sha512", "Sum512_224", "sha512_224"), ("sha512", "Sum512_256", "sha512_256")]
    # Separate empty, arbitrary binary and Unicode messages expose fixed placeholders
    # and string-to-byte mistakes without multiplying unrelated options.
    for package, function, algorithm in algorithms:
        for supplied, message in [("''", b""), (velnora_bytes(b"\x00\xffpayload"), b"\x00\xffpayload"),
                                  (json.dumps("café猫"), "café猫".encode())]:
            builtin_bytes(f08_bytes, [f"crypto/{package}"], f'{package}.{function}({supplied})', hashlib.new(algorithm, message).digest())


def test_all_hmac_algorithms_and_inputs(f08_values, f08_bytes):
    algorithms = [("MD5", "md5"), ("SHA1", "sha1"), ("SHA224", "sha224"), ("SHA256", "sha256"),
                  ("SHA384", "sha384"), ("SHA512", "sha512"), ("SHA512_224", "sha512_224"), ("SHA512_256", "sha512_256")]
    for name, algorithm in algorithms:
        for key, message, as_text in [(b"key-one", b"payload", False), (b"key-two", b"payload", False),
                                      (b"key-one", b"changed", False), ("clé".encode(), "猫 café".encode(), True)]:
            supplied_key = json.dumps(key.decode()) if as_text else velnora_bytes(key)
            supplied_message = json.dumps(message.decode()) if as_text else velnora_bytes(message)
            expression = f'hmac.Sign(hmac.{name}, {supplied_key}, {supplied_message})'
            builtin_bytes(f08_bytes, ["crypto/hmac"], expression, hmac.new(key, message, algorithm).digest())
    builtin_failure(f08_values, ["crypto/hmac"], 'hmac.Sign("unknown digest", "key", "message")')


def test_ed25519_authentication_and_public_key_length(f08_values):
    # Independent RFC 8032 implementation supplies genuine signatures, including
    # non-ASCII text; verification never uses a product-generated signature.
    private = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    for message, supplied in [(b"", "''"), (b"\x00\xffsigned", velnora_bytes(b"\x00\xffsigned")),
                              ("café猫".encode(), json.dumps("café猫"))]:
        signature = private.sign(message)
        expression = f'ed25519.Valid({velnora_bytes(public)}, {supplied}, {velnora_bytes(signature)})'
        builtin_value(f08_values, ["crypto/ed25519"], expression, True)
        bad_signature = bytes([signature[0] ^ 1]) + signature[1:]
        builtin_value(f08_values, ["crypto/ed25519"], f'ed25519.Valid({velnora_bytes(public)}, {supplied}, {velnora_bytes(bad_signature)})', False)
        builtin_value(f08_values, ["crypto/ed25519"], f'ed25519.Valid({velnora_bytes(public)}, {velnora_bytes(message + b"!")}, {velnora_bytes(signature)})', False)
    other = Ed25519PrivateKey.from_private_bytes(bytes(reversed(range(32)))).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    signature = private.sign(b"payload")
    builtin_value(f08_values, ["crypto/ed25519"], f'ed25519.Valid({velnora_bytes(other)}, "payload", {velnora_bytes(signature)})', False)
    for invalid in (b"", signature[:-1], signature + b"\0"):
        builtin_value(f08_values, ["crypto/ed25519"],
                      f'ed25519.Valid({velnora_bytes(public)}, "payload", {velnora_bytes(invalid)})', False)
    for length in (0, 31, 33):
        builtin_failure(f08_values, ["crypto/ed25519"], f'ed25519.Valid({velnora_bytes(bytes(length))}, "payload", {velnora_bytes(signature)})')
