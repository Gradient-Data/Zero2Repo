# feature: F19
"""Draft invocation and observation through earlier native/XML readers."""
from collections import Counter
from _helpers import write_input
from F03_helpers import f03_run
from F06_helpers import f06_xml, f06_postings


def f19_draft(ws, history, arguments, command='xact'):
    source = write_input(ws.root / 'history.virela', history)
    return f03_run(ws, ['--now', '2024-05-15', '-f', source,
                        command, *arguments])


def f19_accounting(ws, output, expected):
    root = f06_xml(ws, output)
    transactions = root.findall('transactions/transaction')
    assert len(transactions) == 1, output
    assert Counter(f06_postings(root)) == Counter(
        (account, unit, quantity, False) for account, unit, quantity in expected)
    return transactions[0]
