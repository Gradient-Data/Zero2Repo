# feature: F03
import random
from collections import defaultdict

from F03_helpers import (
    execute_transfers, transfer_case, balance_row, posting_row, send_source,
    assert_transfer, assert_transfer_failure,
)


MID = ['experimental-mid-script-function-call']
CHOICE = ['experimental-oneof']
COLOR = ['experimental-asset-colors', 'experimental-scoped-function', *MID]
SCALE = ['experimental-asset-scaling', *MID]


def test_transfer_execution_and_atomic_proposal(tmp_path):
    balances = [balance_row('a', 19)]
    source = (send_source('@a', '7', '@b') + send_source('@b', '3', '@c')
              + send_source('@a', '0') + send_source('@b', '2', '@b')
              + 'set_tx_meta("left", balance(@b, USD))')
    rows = execute_transfers(tmp_path, [
        transfer_case(source, balances, MID, Meta=[{'account': 'a', 'key': 'existing', 'value': 'keep'}]),
        transfer_case(send_source('@a', '-1'), balances),
        transfer_case(send_source('@a', '7', '@b') + send_source('@b', '8'), balances),
        transfer_case(send_source('@a', '20'), balances),
    ])
    assert_transfer(rows[0], [posting_row('a', 'b', 7), posting_row('b', 'c', 3), posting_row('b', 'b', 2)], {'left': 'USD 4'})
    assert rows[0]['before']['Balances'] == balances
    for row, error in zip(rows[1:], ['NegativeAmountErr', 'MissingFundsErr', 'MissingFundsErr']):
        assert_transfer_failure(row, error)


def test_source_order_caps_overdraft_and_all(tmp_path):
    cases = [
        transfer_case(send_source('{ max [USD 3] from @a @b allowing overdraft up to [USD 2] @world }'), [balance_row('a', 9), balance_row('b', 5)]),
        transfer_case(send_source('@a allowing overdraft up to [USD 8]', '*'), [balance_row('a', -3)]),
        transfer_case(send_source('@a allowing overdraft up to [USD 8]', '*'), [balance_row('a', -10)]),
        transfer_case(send_source('@a allowing overdraft up to [USD 0] - [USD 8]', '*'), [balance_row('a', 6)]),
        transfer_case(send_source('@a allowing unbounded overdraft', '17'), [balance_row('a', -100)]),
        transfer_case(send_source('max [USD 7] from @world', '*')),
        transfer_case(send_source('{ max [USD 0] - [USD 4] from @a @b }', '*'), [balance_row('a', 9), balance_row('b', 6)]),
        transfer_case(send_source('max [USD 7] from { 1/2 from @a remaining from @b }', '*'), [balance_row('a', 10), balance_row('b', 10)]),
        transfer_case(send_source('@world', '*')),
        transfer_case(send_source('@a allowing unbounded overdraft', '*')),
        transfer_case(send_source('{ 1/2 from @a remaining from @b }', '*'), [balance_row('a', 10), balance_row('b', 10)]),
    ]
    # Asset checks apply even to negative caps and allowances.
    for clause in ('max [EUR 2] from @a', 'max [EUR 0] - [EUR 2] from @a',
                   '@a allowing overdraft up to [EUR 2]', '@a allowing overdraft up to [EUR 0] - [EUR 2]'):
        cases.append(transfer_case(send_source(clause), [balance_row('a', 30)]))
    cases.append(transfer_case(send_source('@a', '*'), [balance_row('a', 4)]))
    rows = execute_transfers(tmp_path, cases)
    expected = [
        [posting_row('a', 'sink', 3), posting_row('b', 'sink', 7), posting_row('world', 'sink', 1)],
        [posting_row('a', 'sink', 5)], [], [posting_row('a', 'sink', 6)],
        [posting_row('a', 'sink', 17)], [posting_row('world', 'sink', 7)],
        [posting_row('b', 'sink', 6)], [posting_row('a', 'sink', 4), posting_row('b', 'sink', 3)],
    ]
    for row, postings in zip(rows, expected):
        assert_transfer(row, postings)
    for row, error in zip(rows[8:15], ['InvalidUnboundedInSendAll'] * 2 + ['InvalidAllotmentInSendAll'] + ['MismatchedCurrencyError'] * 4):
        assert_transfer_failure(row, error)
    assert_transfer(rows[15], [posting_row('a', 'sink', 4)])


def test_allotment_rounding_and_failures(tmp_path):
    balances = [balance_row('a', 20), balance_row('b', 20), balance_row('c', 20)]
    cases = [
        transfer_case(send_source('{ 0% from @a 1/2 from @b 1/2 from @c }', '3'), balances),
        transfer_case(send_source('@world', '3', '{ 0% to @a 1/2 to @b 1/2 to @c }')),
        transfer_case(send_source('{ 1/3 from @a remaining from @b }', '8'), balances),
        transfer_case(send_source('@world', '8', '{ 1/3 to @a remaining to @b }')),
        transfer_case(send_source('{ 1/2 from @a remaining from @b }', '8'), [balance_row('a', 3), balance_row('b', 100)]),
    ]
    invalid = [('{ -1/2 from @a remaining from @b }', 'NegativePortion'),
               ('{ 1/4 from @a 1/4 from @b }', 'InvalidAllotmentSum'),
               ('{ 3/4 from @a 3/4 from @b }', 'InvalidAllotmentSum'),
               ('{ 3/4 from @a 3/4 from @b remaining from @c }', 'InvalidAllotmentSum'),
               ('{ remaining from @a remaining from @b }', 'InvalidRemainingAllotment')]
    for source, _ in invalid:
        cases.append(transfer_case(send_source(source), balances))
        cases.append(transfer_case(send_source('@world', destination=source.replace('from', 'to'))))
    rows = execute_transfers(tmp_path, cases)
    for row, postings in zip(rows, [
        [posting_row('a', 'sink', 1), posting_row('b', 'sink', 1), posting_row('c', 'sink', 1)],
        [posting_row('world', 'a', 1), posting_row('world', 'b', 1), posting_row('world', 'c', 1)],
        [posting_row('a', 'sink', 3), posting_row('b', 'sink', 5)],
        [posting_row('world', 'a', 3), posting_row('world', 'b', 5)],
    ]):
        assert_transfer(row, postings)
    # An independent integer oracle varies the number and sizes of shares,
    # including zero shares, remaining clauses and nondivisible totals.
    rng = random.SystemRandom()
    generated, outcomes = [], []
    count = 7
    weights = [rng.randrange(0, 11) for _ in range(count)]
    weights[0] += 1  # Every generated input has a nonzero denominator.
    total_weight = sum(weights)
    amount = rng.randrange(41, 90)
    shares = [amount * weight // total_weight for weight in weights]
    for i in range(amount - sum(shares)):
        shares[i] += 1
    names = [f'participant{count}:{i}' for i in range(count)]
    portions = [f'{weight}/{total_weight}' for weight in weights]
    portions[-1] = 'remaining'
    source_portions = [f'{weight}/{total_weight}' for weight in weights]
    src = '{ ' + ' '.join(f'{portion} from @{name}' for portion, name in zip(source_portions, names)) + ' }'
    dest = '{ ' + ' '.join(f'{portion} to @{name}' for portion, name in zip(portions, names)) + ' }'
    generated.extend([transfer_case(send_source(src, str(amount)), [balance_row(name, amount) for name in names]),
                      transfer_case(send_source('@world', str(amount), dest))])
    outcomes.extend([[posting_row(name, 'sink', share) for name, share in zip(names, shares) if share],
                     [posting_row('world', name, share) for name, share in zip(names, shares) if share]])
    for row, expected_posts in zip(execute_transfers(tmp_path, generated), outcomes):
        assert_transfer(row, expected_posts)
    assert_transfer_failure(rows[4], 'MissingFundsErr')
    for row, error in zip(rows[5:], [error for _, error in invalid for _ in range(2)]):
        assert_transfer_failure(row, error)


def test_destination_caps_retention_and_posting_order(tmp_path):
    source = (send_source('{ @a @b }', '12', '{ max [USD 4] to @x max [USD 3] to @y remaining kept }')
              + send_source('@a', '*', '@lefta') + send_source('@b', '*', '@leftb'))
    cases = [transfer_case(source, [balance_row('a', 5), balance_row('b', 10)]),
             transfer_case(send_source('@a', '9', '{ max [USD 0] - [USD 3] to @x remaining to @y }'), [balance_row('a', 10)]),
             transfer_case(send_source('@a', '9', '{ 1/3 kept remaining to @y }') + send_source('@a', '*', '@z'), [balance_row('a', 10)])]
    for cap in ('[EUR 3]', '[EUR 0] - [EUR 3]'):
        cases.append(transfer_case(send_source('@world', destination='{ max ' + cap + ' to @x remaining kept }')))
    rows = execute_transfers(tmp_path, cases)
    assert_transfer(rows[0], [posting_row('a', 'x', 4), posting_row('a', 'y', 1), posting_row('b', 'y', 2), posting_row('b', 'leftb', 8)])
    assert_transfer(rows[1], [posting_row('a', 'y', 9)])
    assert_transfer(rows[2], [posting_row('a', 'y', 6), posting_row('a', 'z', 4)])
    for row in rows[3:]:
        assert_transfer_failure(row, 'MismatchedCurrencyError')


def test_source_and_destination_choices(tmp_path):
    balances = [balance_row('a', 4), balance_row('b', 13), balance_row('c', 20)]
    cases = [
        transfer_case(send_source('oneof { @a @b @c }') + send_source('@a', '*', '@recovered'), balances, CHOICE),
        transfer_case(send_source('oneof { @b @c }'), balances, CHOICE),
        transfer_case(send_source('{ oneof { @a @b } @c }', '20'), balances, CHOICE),
        transfer_case(send_source('oneof { @a @b }', '*'), balances, CHOICE),
        transfer_case(send_source('oneof { @a @b }', '20'), balances, CHOICE),
        transfer_case(send_source('oneof { max [EUR 3] from @a @b }'), balances, CHOICE),
        transfer_case(send_source('oneof { { 1/2 from @a remaining from @c } @b }'), balances, CHOICE),
    ]
    for destination in ('oneof { max [USD 11] to @x max [USD 20] to @y remaining to @z }',
                        'oneof { max [USD 10] to @x max [USD 20] to @y remaining to @z }',
                        'oneof { max [USD 1] to @x remaining to @z }',
                        'oneof { max [USD 1] to @x remaining kept }'):
        cases.append(transfer_case(send_source('@b', destination=destination) + send_source('@b', '*', '@left'), balances, CHOICE))
    rows = execute_transfers(tmp_path, cases)
    expected = [
        [posting_row('b', 'sink', 11), posting_row('a', 'recovered', 4)],
        [posting_row('b', 'sink', 11)],
        [posting_row('b', 'sink', 13), posting_row('c', 'sink', 7)],
        [posting_row('a', 'sink', 4)],
    ]
    for row, postings in zip(rows, expected):
        assert_transfer(row, postings)
    for row, error in zip(rows[4:7], ['MissingFundsErr', 'MismatchedCurrencyError', 'MissingFundsErr']):
        assert_transfer_failure(row, error)
    for row, dest in zip(rows[7:10], ['x', 'y', 'z']):
        assert_transfer(row, [posting_row('b', dest, 11), posting_row('b', 'left', 2)])
    assert_transfer(rows[10], [posting_row('b', 'left', 13)])


def test_colored_scoped_nested_funds(tmp_path):
    balances = [balance_row('a', 5, color='RED', scope='s'), balance_row('a', 8, color='BLUE', scope='s'),
                balance_row('a', 7, scope='s'), balance_row('a', 19, color='RED')]
    source = (send_source('{ max [USD 3] from scoped(@a, "s") \\ "RED" { scoped(@a, "s") \\ "BLUE" } }', '9',
                          '{ 1/3 to scoped(@out, "t") remaining to @out }')
              + send_source('scoped(@a, "s") \\ ""', '*') + send_source('@a \\ "RED"', '*')
              + send_source('scoped(@a, "s") \\ "RED"', '*', '@rest')
              + send_source('scoped(@out, "t") \\ "RED"', '*', '@scopeout')
              + send_source('@out \\ "BLUE"', '*', '@plainout'))
    cases = [transfer_case(source, balances, COLOR)]
    for color in ('A', 'ABCDEFGHIJKLMNOP', '', 'a', 'A1', 'ABCDEFGHIJKLMNOPQ'):
        cases.append(transfer_case('vars { string $color }' + send_source('@a \\ $color', '2'),
                                  [balance_row('a', 3, **({'color': color} if color else {}))], COLOR, Vars={'color': color}))
    rows = execute_transfers(tmp_path, cases)
    assert_transfer(rows[0], [
        posting_row('a', 'out', 3, color='RED', sourceScope='s', destinationScope='t'),
        posting_row('a', 'out', 6, color='BLUE', sourceScope='s'),
        posting_row('a', 'sink', 7, sourceScope='s'), posting_row('a', 'sink', 19, color='RED'),
        posting_row('a', 'rest', 2, color='RED', sourceScope='s'),
        posting_row('out', 'scopeout', 3, color='RED', sourceScope='t'),
        posting_row('out', 'plainout', 6, color='BLUE'),
    ])
    for row, color in zip(rows[1:4], ['A', 'ABCDEFGHIJKLMNOP', '']):
        assert_transfer(row, [posting_row('a', 'sink', 2, **({'color': color} if color else {}))])
    for row in rows[4:]:
        assert_transfer_failure(row, 'InvalidColor')


def test_save_reservations_and_later_credits(tmp_path):
    cases = []
    for save, initial in [('4', 10), ('40', 10), ('*', 10), ('*', 0), ('*', -5)]:
        operation = 'overdraft' if initial < 0 else 'balance'
        scope = 'reserved' if save == '4' else ''
        account = 'scoped(@a, "reserved")' if scope else '@a'
        source = (f'save [USD {save}] from {account} set_tx_meta("reserved", {operation}({account}, USD))'
                  + send_source('@world', '3', account)
                  + send_source(f'{account} allowing overdraft up to [USD 10]', '*')
                  + send_source(f'{account} \\ "RED"', '*', '@colored'))
        balances = [balance_row('a', initial, **({'scope': scope} if scope else {})),
                    balance_row('a', 7, color='RED', **({'scope': scope} if scope else {}))]
        if scope:
            balances.append(balance_row('a', 23))
            source += send_source('@a', '*', '@plain')
        cases.append(transfer_case(source, balances,
                                   [*MID, 'experimental-overdraft-function', 'experimental-asset-colors',
                                    'experimental-scoped-function']))
    cases.append(transfer_case('save [USD -2] from @a', [balance_row('a', 10)]))
    rows = execute_transfers(tmp_path, cases)
    for i, (row, remaining, reserved) in enumerate(zip(rows[:5], [19, 13, 13, 13, 8], ['USD 6', 'USD 0', 'USD 0', 'USD 0', 'USD 5'])):
        source_identity = {'sourceScope': 'reserved'} if i == 0 else {}
        destination_identity = {'destinationScope': 'reserved'} if i == 0 else {}
        postings = [posting_row('world', 'a', 3, **destination_identity),
                    posting_row('a', 'sink', remaining, **source_identity),
                    posting_row('a', 'colored', 7, color='RED', **source_identity)]
        if i == 0:
            postings.append(posting_row('a', 'plain', 23))
        assert_transfer(row, postings, {'reserved': reserved})
    assert_transfer_failure(rows[5], 'NegativeAmountErr')


def assert_scaling_transfer(row, postings, metadata):
    assert 'error' not in row, row
    actual = row['result']['postings']
    # Conversion legs precede the requested transfer. Their totals per identity
    # matter; returning converted funds once or after each precision is equivalent.
    payment_identity = {key: value for key, value in postings[-1].items() if key != 'amount'}
    start = next((i for i, leg in enumerate(actual)
                  if {key: value for key, value in leg.items() if key != 'amount'} == payment_identity), None)
    assert start is not None, row

    def conversion_totals(legs):
        totals = defaultdict(int)
        for leg in legs:
            assert type(leg['amount']) is int and leg['amount'] > 0, leg
            identity = tuple(sorted((key, value) for key, value in leg.items() if key != 'amount'))
            totals[identity] += leg['amount']
        return dict(totals)

    assert conversion_totals(actual[:start]) == conversion_totals(postings[:-1]), row
    assert conversion_totals(actual[start:]) == conversion_totals(postings[-1:]), row
    assert row['result']['txMeta'] == metadata, row
    assert row['after'] == row['before'], 'execution modified caller ledger state'


def test_asset_scaling_priority_remainders_and_all(tmp_path):
    balances = [balance_row('a', 2, 'USD/2'), balance_row('a', 157, 'USD/3'),
                balance_row('a', 8, 'USD/1'), balance_row('a', 4),
                balance_row('a', 100, 'USD/0'), balance_row('a', 100, 'USD/02'),
                balance_row('a', 900, 'EUR/2'), balance_row('a', 900, 'USD/3', color='RED')]
    suffix = ('set_tx_meta("fine", balance(@a, USD/3)) set_tx_meta("same", balance(@a, USD/2))'
              'set_tx_meta("coarse", balance(@a, USD/1))')
    cases = [transfer_case(send_source('@a with scaling through @swap', '24', asset='USD/2') + suffix, balances, SCALE),
             transfer_case(send_source('@a with scaling through @swap', '2', asset='USD/2') + suffix, balances, SCALE),
             transfer_case(send_source('@a with scaling through @swap', '*', asset='USD/2') + suffix, balances, SCALE),
             transfer_case(send_source('@a with scaling through @swap', '*') + 'set_tx_meta("fine", balance(@a, USD/2))',
                           [balance_row('a', 259, 'USD/2'), balance_row('a', 3)], SCALE),
             transfer_case(send_source('@world with scaling through @swap'), [], SCALE),
             transfer_case(send_source('@a with scaling through @swap', '1'), [balance_row('a', 200, 'USD/0'), balance_row('a', 200, 'USD/02')], SCALE)]
    rows = execute_transfers(tmp_path, cases)
    assert_scaling_transfer(rows[0], [posting_row('a', 'swap', 150, 'USD/3'), posting_row('a', 'swap', 1, 'USD/1'),
                              posting_row('swap', 'a', 25, 'USD/2'),
                              posting_row('a', 'sink', 24, 'USD/2')], {'fine': 'USD/3 7', 'same': 'USD/2 3', 'coarse': 'USD/1 7'})
    assert_scaling_transfer(rows[1], [posting_row('a', 'sink', 2, 'USD/2')], {'fine': 'USD/3 157', 'same': 'USD/2 0', 'coarse': 'USD/1 8'})
    assert_scaling_transfer(rows[2], [posting_row('a', 'swap', 150, 'USD/3'), posting_row('a', 'swap', 8, 'USD/1'),
                              posting_row('a', 'swap', 4), posting_row('swap', 'a', 495, 'USD/2'),
                              posting_row('a', 'sink', 497, 'USD/2')], {'fine': 'USD/3 7', 'same': 'USD/2 0', 'coarse': 'USD/1 0'})
    assert_scaling_transfer(rows[3], [posting_row('a', 'swap', 200, 'USD/2'), posting_row('swap', 'a', 2), posting_row('a', 'sink', 5)], {'fine': 'USD/2 59'})
    assert_transfer_failure(rows[4], 'InvalidUnboundedAddressInScalingAddress')
    assert_transfer_failure(rows[5], 'MissingFundsErr')
