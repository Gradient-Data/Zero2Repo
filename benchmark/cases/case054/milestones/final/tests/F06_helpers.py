# feature: F06
"""Balancing observations through public XML accounting fields."""
from collections import Counter
from _helpers import read_xml, independent_quantity
from F01_helpers import f01_run, f01_success
from F02_helpers import f02_refusal


def f06_xml(ws, journal, options=()):
    root = read_xml(f01_success(f01_run(ws, [*options, 'xml'], journal)))
    assert root.tag == 'virela'
    return root


def f06_amount(element):
    assert element is not None, 'Missing XML amount'
    quantity = element.findtext('quantity')
    assert quantity is not None, 'Missing XML quantity'
    return (element.findtext('commodity/symbol') or '', independent_quantity(quantity))


def f06_postings(root, payee=None):
    return [(p.findtext('account/name'), *f06_amount(p.find('post-amount/amount')),
             p.get('virtual') == 'true')
            for tx in root.findall('transactions/transaction')
            if payee is None or tx.findtext('payee') == payee
            for p in tx.findall('postings/posting')]


def f06_expect(ws, journal, expected, options=()):
    root = f06_xml(ws, journal, options)
    assert Counter(f06_postings(root)) == Counter(expected), f06_postings(root)
    return root


def f06_reject(ws, journal, options=()):
    result = f01_run(ws, [*options, 'xml'], journal)
    f02_refusal(result)
    return result
