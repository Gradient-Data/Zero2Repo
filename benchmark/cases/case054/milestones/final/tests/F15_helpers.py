# feature: F15
"""Export readers for explicitly reached native and Lisp record grammars."""
import re
from _helpers import independent_quantity, read_csv
from F01_helpers import f01_run, f01_success

F15_HEADER = 'commodity USD\n    format 1.00 USD\ncommodity EUR\n    format 1.00 EUR\n'
F15_JOURNAL = F15_HEADER + '''2024-01-02 * (A1) Market
    Expenses:Food  12 USD
    Expenses:Tax  3 USD
    Assets:Cash

2024-01-04 ! (B2) Travel
    Expenses:Fare  7 EUR
    Assets:Cash

2024-01-06 (C3) Market
    Expenses:Food  4 USD
    Assets:Cash
'''


def f15_csv(ws, journal, options=(), selection=None):
    return read_csv(f01_success(f01_run(ws, ['csv', *([] if selection is None else [selection]),
        '--date-format', '%Y-%m-%d', *options], journal)),
        columns=['date', 'code', 'payee', 'account', 'commodity', 'quantity', 'state', 'note'],
        converters={'quantity': independent_quantity})


def f15_native(text):
    """Parse simple explicit native exports; reject every unclassified line."""
    transactions = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith(';'):
            continue
        header = re.fullmatch(r'(\d{4}/\d{2}/\d{2})(?: [*!])?(?: \([^)]*\))? (.+)', line)
        if header:
            transactions.append((header[1], header[2], []))
            continue
        post = re.fullmatch(r'    (.+?) {2,}([+-]?\d+(?:\.\d+)?) ([A-Z]+)', line)
        assert post and transactions, (line, text)
        transactions[-1][2].append((post[1], post[3], independent_quantity(post[2])))
    assert transactions, text
    return transactions


def f15_lisp(text):
    """Read a complete S-expression, including strings, numbers and symbols."""
    tokens = re.findall(r'\s+|[()]|"(?:\\.|[^"\\])*"|[^\s()"]+', text)
    assert ''.join(tokens) == text, text
    tokens = [x for x in tokens if not x.isspace()]
    index = 0
    def read():
        nonlocal index
        assert index < len(tokens), text
        token = tokens[index]
        index += 1
        if token == '(':
            result = []
            while index < len(tokens) and tokens[index] != ')':
                result.append(read())
            assert index < len(tokens), text
            index += 1
            return result
        assert token != ')', text
        if token.startswith('"'):
            return ('string', re.sub(r'\\(.)', r'\1', token[1:-1]))
        return int(token) if re.fullmatch(r'-?\d+', token) else ('symbol', token)
    result = read()
    assert index == len(tokens), text
    return result


def f15_blocks(text):
    """Native transactions are separated by blank lines, not a fixed count."""
    return re.split(r'\n(?:[ \t]*\n)+', text.strip())


def f15_report_records(text):
    from _helpers import quantity_records
    from F01_helpers import f01_fields
    return [tuple(row) for row in quantity_records(f01_fields(text, 2), (1,))]


def f15_wait_report(path, expected):
    """Wait boundedly for the caller's pager to publish after stdin EOF."""
    import time
    deadline = time.monotonic() + 30
    while not path.exists():
        assert time.monotonic() < deadline, str(path)
        time.sleep(0.02)
    assert f15_report_records(path.read_text()) == expected


def f15_wait_file(path, expected):
    """Allow report publication after process exit, without pinning write timing."""
    import time
    from _helpers import HelperError
    deadline = time.monotonic() + 30
    last = None
    while True:
        try:
            last = path.read_text()
            if f15_report_records(last) == expected:
                return
        except (FileNotFoundError, HelperError, ValueError) as exc:
            last = repr(exc)
        assert time.monotonic() < deadline, (str(path), last, expected)
        time.sleep(0.02)
