# feature: F04
from fractions import Fraction
from _helpers import isolated_workspace, independent_quantity
from F01_helpers import (f01_run, f01_success, f01_eval, f01_numeric,
                         f01_journal, f01_fields, f01_number)
from F04_helpers import f04_rows, f04_failure, f04_equal


JOURNAL = '''commodity USD
    format 1.00 USD
2020-01-01 Alpha
    Assets:Root  3 USD
    Equity  -3 USD
2020-01-02 Beta
    Assets:Root:Child  5 USD
    Equity  -5 USD
2020-01-03 Gamma
    Assets:Root  2 USD
    Assets:Other  -2 USD
'''


def test_f04_t01():
    with isolated_workspace() as ws:
        for expr, expected in [('null', ''), ('true', '1\n'), ('17', '17\n'),
                ('[2024/02/03]', '2024/02/03\n'),
                ("to_datetime('2024/02/03 12:34:56')", '2024/02/03 12:34:56\n'),
                ("'orchid'", 'orchid\n'), ('commodity(12 USD)', 'USD\n'),
                ("'abc' =~ /b/", '1\n'),
                ('s=(9, 14);get_at(s,1)', '14\n'),
                ('to_amount(to_balance(12 USD)) == 12 USD', '1\n'),
                ('b=to_balance(12 USD)+to_balance(7 EUR);b == (12 USD + 7 EUR)', '1\n')]:
            if expr in ('17', 's=(9, 14);get_at(s,1)'):
                assert f01_numeric(ws, expr) == int(expected)
            else:
                assert f01_eval(ws, expr) == expected, expr


def test_f04_t02():
    with isolated_workspace() as ws:
        journal = 'define scale(x)=x*3\n' + f01_journal(['(scale(2))', '(scale(5))', '(scale(3))'])
        rows = f04_rows(ws, journal, ['quantity(amount)', 'quantity(display_amount)',
            'quantity(display_total)', "payee + ':' + to_string(quantity(amount))"],
            ['--limit', 'amount > 7', '--amount', 'amount * 2',
             '--total', 'total + 100', '--sort', '-amount'])
        assert f04_equal([row[:3] + row[3].split(':') for row in rows],
            [['15', '30', '130', 'Sample', '15'], ['9', '18', '148', 'Sample', '9']],
            (0, 1, 2, 4))


def test_f04_t03():
    with isolated_workspace() as ws:
        for expr, expected in [('2+3*4', 14), ('(2+3)*4', 20), ('18/3-2', 4),
                ('2+3*4 == 14 & 3 < 4 | false', 1), ('true | false & false', 1),
                ('!(3 >= 3)', 0), ('3 != 4', 1), ('3 <= 4', 1), ('4 > 3', 1),
                ("'rose' =~ /^ro/", 1), ("'rose' !~ /zz/", 1),
                ('true ? 19 : 1/0', 19), ('false ? 1/0 : 23', 23),
                ('false & (1/0)', 0), ('true | (1/0)', 1)]:
            if expected in (0, 1):
                assert f01_eval(ws, expr) == str(expected) + '\n', expr
            else:
                assert f01_numeric(ws, expr) == expected, expr
        f04_failure(f01_run(ws, ['eval', '(true & (1/0))']), 'true & (1/0)')
        # FP-04.02/.04: skipped operands have no observable assignment effect.
        for expression, expected in [
                ('s=0;(true ? 19 : (s=1));s', 0),
                ('s=0;(false ? (s=1) : 23);s', 0),
                ('s=0;(false & (s=1));s', 0),
                ('s=0;(true | (s=1));s', 0),
                ('s=0;(true ? (s=1) : 23);s', 1),
                ('s=0;(true & (s=1));s', 1)]:
            assert f01_numeric(ws, expression) == expected, expression



def test_f04_t04():
    with isolated_workspace() as ws:
        for value, truth in [('null', 0), ('false', 0), ('0', 0), ("''", 0),
                ('true', 1), ('-3', 1), ("'0'", 1), ('[2024/02/03]', 1),
                ("to_datetime('2024/02/03 12:34:56')", 1),
                ("(0,false,'')", 0), ('(0, 2)', 1), ('(false, (0, 3))', 1)]:
            assert f01_eval(ws, f's={value};to_boolean(s)') == str(truth) + '\n'
        rows = f04_rows(ws, f01_journal(['1', '2', '3']), ['quantity(amount)'],
            ['--limit', 's=(false, amount == 2);s'])
        assert f04_equal(rows, [['2']], (0,))
        f04_failure(f01_run(ws, ['eval', 'to_boolean(/rose/)']), 'to_boolean(/rose/)')


def test_f04_t05():
    with isolated_workspace() as ws:
        fields = ['(0.004 USD) ? 1 : 0', '(0.01 USD / 10) ? 1 : 0', 'unrounded(0.01 USD / 10) ? 1 : 0',
                  '(0.01 USD * 2) ? 1 : 0',
                  '(to_balance(1 USD)+to_balance(-1 EUR)) ? 1 : 0',
                  'to_balance(0 USD) ? 1 : 0']
        assert f04_equal(f04_rows(ws, JOURNAL, fields, selection='Assets:Root$'), [
            ['0','0','1','1','1','0'], ['0','0','1','1','1','0']], (0, 1, 2, 3, 4, 5))
        assert f04_rows(ws, JOURNAL, ['payee'],
            ['--limit', 'unrounded(0.01 USD / 10)'], selection='Assets:Root$') == [['Alpha'], ['Gamma']]
        assert f04_rows(ws, JOURNAL, ['payee'],
            ['--limit', '0.01 USD / 10'], selection='Assets:Root$') == []


def test_f04_t06():
    with isolated_workspace() as ws:
        for expr, expected in [('seed=7;seed*4', 28),
                ('calc(x,y)=x*2+y; calc(3, 4)+calc(5, 6)', 26),
                ('square=x->x*x;square(6)+square(2)', 40),
                ('apply(f,x)=f(x);apply((z->z+9),4)', 13),
                ('a=2;a=a+5;a*3', 21)]:
            assert f01_numeric(ws, expr) == expected
        journal = 'define bonus=4\ndefine calc(x)=x+bonus\n' + f01_journal(['(calc(8))'])
        assert f04_equal(f04_rows(ws, journal, ['quantity(amount)', 'calc(2)']), [['12','6']], (0, 1))


def test_f04_t07():
    with isolated_workspace() as ws:
        assert f04_equal(f04_rows(ws, f01_journal(['3','8','2']),
            ['peak=max(amount,peak);peak', 'peak=to_int(peak)+10;peak']), [
                ['3','10'], ['8','20'], ['8','30']], (0, 1))


def test_f04_t08():
    with isolated_workspace() as ws:
        assert f04_equal(f04_rows(ws, JOURNAL, ['account','payee',"format_date(date, '%Y-%m-%d')",'quantity(amount)']), [
            ['Assets:Root','Alpha','2020-01-01','3'],
            ['Assets:Root:Child','Beta','2020-01-02','5'],
            ['Assets:Root','Gamma','2020-01-03','2'],
            ['Assets:Other','Gamma','2020-01-03','-2']], (3,))
        output = f01_success(f01_run(ws, ['balance', 'Assets', '--flat', '--no-total',
            '--format', r'%(quantity(account("Assets:Root").amount))|%(quantity(account("Assets:Root").total))\n'], JOURNAL))
        assert f04_equal(f01_fields(output, 2), [['5','10']] * 3, (0, 1))
        assert f01_eval(ws, 'to_boolean(account("Absent"))') == '0\n'
        f04_failure(f01_run(ws, ['register', 'Assets', '--format',
            r'%(account("Absent").amount)\n'], JOURNAL), 'Absent', posting_context=True)
        assert f04_rows(ws, JOURNAL, ['payee','account'], ['--limit','any(account =~ /Child/)'], selection='') == [
            ['Beta','Assets:Root:Child'],['Beta','Equity']]
        assert f04_rows(ws, JOURNAL, ['payee','account'], ['--limit','all(account =~ /^Assets/)'], selection='') == [
            ['Gamma','Assets:Root'],['Gamma','Assets:Other']]


def test_f04_t09():
    with isolated_workspace() as ws:
        assert f01_eval(ws, "'tag-42' ==~ /[0-9]+/") == '42\n'
        for expr, expected in [('is_seq(s)', '1\n'), ('get_at(s,0)', 'ab12\n'),
                ('get_at(s,1)', 'ab\n'), ('get_at(s,2)', '12\n'),
                ('get_at(s,3)', ''), ('get_at(s,-1)', '')]:
            assert f01_eval(ws, "s='ab12' ==~ /([a-z]+)([0-9]+)/;" + expr) == expected
        assert f01_eval(ws, "s='b' ==~ /(a)?(b)/;get_at(s,1)") == '\n'
        assert f01_eval(ws, "to_boolean('abc' ==~ /ZZ/)") == '0\n'
        assert f01_numeric(ws, 'get_at(37, 0)') == 37
        assert f01_eval(ws, 'get_at(37, 1)') == ''
        assert f01_eval(ws, 'is_seq(37)') == '0\n'
        assert f01_eval(ws, "is_seq('abc' ==~ /a/)") == '0\n'


def test_f04_t10():
    with isolated_workspace() as ws:
        assert f01_numeric(ws, '3+4') == 7
        for expr in ['3 +', 'missing_calculation(2)', "[2024/02/03] + /x/", "'abc' =~ /[/"]:
            f04_failure(f01_run(ws, ['eval', expr]), expr)
        expr = 'missing_calculation(amount)'
        f04_failure(f01_run(ws, ['register','Assets','--amount',expr], JOURNAL),
                    'missing_calculation', posting_context=True)


def test_f04_t11():
    with isolated_workspace() as ws:
        for expr, expected in [('to_int(true)',1),('to_int(false)',0),('to_int(null)',0),
                ('quantity(to_amount(true))',1),('quantity(to_amount(false))',0),
                ('quantity(to_amount(null))',0),('quantity(to_amount(17))',17),
                ('quantity(to_amount(to_balance(23)))',23),
                ('quantity(to_amount(to_balance(12 USD)))',12),
                ('quantity(to_amount(to_balance(0)))',0),
                ('to_int(2.5)',2),('to_int(3.5)',4),('to_int(-2.5)',-2),
                ('to_int(-3.5)',-4),('to_int(2.6)',3),('to_int(-2.4)',-2)]:
            assert f01_numeric(ws,expr) == expected, expr
        assert f01_eval(ws,'commodity(to_amount(17))') == '\n'
        assert f01_eval(ws,'commodity(to_amount(to_balance(12 USD)))') == 'USD\n'
        assert f01_eval(ws,'to_string(null)') == '\n'


def test_f04_t12():
    with isolated_workspace() as ws:
        for expr, expected in [("to_int('-027')",'-27\n'),
                ("quantity(to_amount('12.50 USD'))",'12.5\n'),
                ("to_date('2024/02/03')",'2024/02/03\n'),
                ("to_datetime(to_date('2024/02/03'))",'2024/02/03 00:00:00\n'),
                ("to_date(to_datetime('2024/02/03 12:34:56'))",'2024/02/03\n'),
                ("'abc' =~ to_mask('^ab')",'1\n')]:
            if expr.startswith('to_int'):
                assert f01_numeric(ws,expr) == -27
            elif expr.startswith('quantity'):
                assert f01_numeric(ws,expr) == Fraction('12.5')
            else:
                assert f01_eval(ws,expr) == expected
        for value, checks in [('null', [('is_seq(s)','1\n'),('get_at(s,0)','')]),
                ('31', [('is_seq(s)','1\n'),('get_at(s,0)','31\n'),('get_at(s,1)','')]),
                ("(31,'orchid',false)", [('is_seq(s)','1\n'),('get_at(s,0)','31\n'),
                 ('get_at(s,1)','orchid\n'),('get_at(s,2)','0\n'),('get_at(s,3)',''),
                 ('is_seq(get_at(s,0))','0\n')])]:
            for access, expected in checks:
                expression = f'original={value};s=to_sequence(original);{access}'
                if access == 'get_at(s,0)' and value != 'null':
                    assert f01_numeric(ws, expression) == 31
                else:
                    assert f01_eval(ws, expression) == expected
        for value, expected in [('true','true'),('false','false'),('31','31'),
                ('[2024/02/03]','2024/02/03'),
                ("to_datetime('2024/02/03 12:34:56')",'2024/02/03 12:34:56'),
                ("'orchid'",'orchid'),('/ab/','ab')]:
            if value == '31':
                spelling = f01_eval(ws, f'to_string({value})')
                assert f01_number(spelling) == 31
                # FP-04.08/.09; to_string.md: the converted result is text.
                assert f01_eval(ws, f'to_string({value})*2') == spelling[:-1]*2 + '\n'
            else:
                assert f01_eval(ws, f'to_string({value})') == expected + '\n'
        for value in ['12 USD','to_balance(12 USD)', "(31,'orchid',false)"]:
            # Text conversion must preserve the displayed value; punctuation of
            # sequences and amount decoration are not fixed by the core.
            assert f01_eval(ws,f's={value};to_string(s)') == f01_eval(ws,f's={value};s')
        assert f01_eval(ws,"to_date('03.02.2024')", ['--input-date-format','%d.%m.%Y']) == '2024/02/03\n'


def test_f04_t13():
    with isolated_workspace() as ws:
        assert f01_numeric(ws,"to_int('17')") == 17
        for expr in ['to_date(17)', 'to_int(/x/)', 'to_int("7x")',
                'to_amount("no amount")', 'to_date("not a date")',
                'to_datetime("not a time")', 'to_mask("[")',
                'to_amount(to_balance(2 USD) + to_balance(3 EUR))']:
            f04_failure(f01_run(ws,['eval',expr]), expr)


def test_f04_t14():
    with isolated_workspace() as ws:
        for expr, expected in [("'red' + 'wood'",'redwood\n'),("'ab'*3",'ababab\n'),
                ("'ab'*0",'\n'),("'apple' < 'banana'",'1\n'),
                ("'apple' > 'banana'",'0\n'),("trim('  fern  ')",'fern\n')]:
            assert f01_eval(ws,expr) == expected
        for options, expected in [([],['0','']),
                (['--flat','--exchange','USD'],['1','USD']),
                (['--flat','--exchange','EUR'],['1','EUR'])]:
            assert f04_equal(f04_rows(ws,JOURNAL,['options.flat ? 1 : 0','options.exchange'],options,
                selection='Assets:Root$'), [expected,expected], (0,))
