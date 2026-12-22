# feature: F05
from collections import Counter
from _helpers import isolated_workspace, read_csv, read_xml, quantity_records
from F01_helpers import f01_run, f01_success, f01_fields
from F03_helpers import f03_journal
from F04_helpers import f04_rows, f04_failure, f04_equal


def test_f05_t01():
    journal = '''2020-01-10=2020-01-12 (C51) Header  ; transaction note
    Assets:Inherited  3
    Assets:Override  4  ; [2020-01-15=2020-01-17] posting note
    Assets:AuxOnly  5  ; [=2020-01-19]
    Assets:NoteOnly  7  ; local detail
    Equity  -19
2020-02-01 (R72) Fallback
    Assets:Fallback  2
    Assets:PrimaryOnly  6  ; [2020-02-04]
    Equity  -8
'''
    with isolated_workspace() as ws:
        fields = ['account', 'code', 'date', 'primary_date', 'aux_date',
                  'xact.note =~ /transaction note/ ? 1 : 0',
                  'note =~ /posting note/ ? 1 : 0']
        expected = [
            ['Assets:Inherited','C51','2020/01/10','2020/01/10','2020/01/12','1','0'],
            ['Assets:Override','C51','2020/01/15','2020/01/15','2020/01/17','1','1'],
            ['Assets:AuxOnly','C51','2020/01/10','2020/01/10','2020/01/19','1','0'],
            ['Assets:NoteOnly','C51','2020/01/10','2020/01/10','2020/01/12','1','0'],
            ['Assets:Fallback','R72','2020/02/01','2020/02/01','','0','0'],
            ['Assets:PrimaryOnly','R72','2020/02/04','2020/02/04','','0','0']]
        assert Counter(tuple(row) for row in quantity_records(map(tuple, f04_rows(ws, journal, fields)), (5, 6))) == Counter(tuple(row) for row in quantity_records(map(tuple, expected), (5, 6)))
        auxiliary = [row.copy() for row in expected]
        for row in auxiliary:
            row[2] = row[4] or row[3]
        # primary_date on an inherited posting follows the transaction's
        # selected date in the original; test selected reporting dates here.
        selected_fields = [field for field in fields if field != 'primary_date']
        assert Counter(tuple(row) for row in quantity_records(map(tuple, f04_rows(ws, journal, selected_fields, ['--aux-date'])), (4, 5))) == Counter(tuple(row) for row in quantity_records(
            (tuple(row[:3] + row[4:]) for row in auxiliary), (4, 5)))
        notes = read_csv(f01_success(f01_run(ws, ['csv','Assets'], journal)))
        note_rows = {row[3]:row[7] for row in notes}
        assert note_rows['Assets:Inherited'].strip() == 'transaction note'
        assert Counter(line.strip() for line in note_rows['Assets:NoteOnly'].split(r'\n')) == Counter([
            'local detail','transaction note'])
        assert note_rows['Assets:Fallback'] == ''


def test_f05_t02():
    journal = '''2020-01-01 Default
    Assets:U  1
    * Assets:C  2
    ! Assets:P  3
    Equity  -6
2020-01-02 * Cleared
    Assets:CI  4
    ! Assets:PO  5
    Equity  -9
2020-01-03 ! Pending
    Assets:PI  6
    * Assets:CO  7
    Equity  -13
'''
    expected = {'Assets:U':'', 'Assets:C':'*', 'Assets:P':'!',
                'Assets:CI':'*', 'Assets:PO':'!', 'Assets:PI':'!', 'Assets:CO':'*'}
    with isolated_workspace() as ws:
        csv = read_csv(f01_success(f01_run(ws, ['csv','Assets'], journal)))
        assert len(csv) == len(expected)
        assert all(len(row) == 8 for row in csv)
        assert {row[3]:row[6] for row in csv} == expected
        root = read_xml(f01_success(f01_run(ws, ['xml','Assets'], journal)))
        assert root.tag == 'virela'
        postings = root.findall('./transactions/transaction/postings/posting')
        assert len(postings) == len(expected)
        names = {'':None, '*':'cleared', '!':'pending'}
        assert {p.findtext('./account/name'):p.get('state') for p in postings} == {
            key:names[value] for key,value in expected.items()}
        assert {t.findtext('payee'):t.get('state') for t in root.findall('./transactions/transaction')} == {
            'Default':None, 'Cleared':'cleared', 'Pending':'pending'}


def test_f05_t03():
    journal = '''2020-01-01 Metadata
    ; :Flag:
    ; Project: Outer
    ; Other: retained
    ; Count:: 2 + 3
    ; Text: 007
    ; Due:: [2020/03/04]
    ; Price:: 7 USD
    Assets:One  3
      ; Project: Local
      ; Count:: 4 * 2
      ; :LocalFlag:
    Assets:Two  4
    Equity  -7
2020-01-02 Plain
    Assets:Plain  2
    Equity  -2
'''
    with isolated_workspace() as ws:
        fields = ['account', 'tag("Project")', 'tag("Other")',
                  'tag("Count") * 2', 'tag("Text") + "x"',
                  'tag("Due") == [2020/03/04] ? 1 : 0',
                  'quantity(tag("Price") * 3)',
                  'has_tag("Flag") ? 1 : 0', 'tag("Flag")',
                  'has_tag("Missing") ? 1 : 0', 'tag("Missing")',
                  'has_tag("LocalFlag") ? 1 : 0']
        assert Counter(tuple(row) for row in quantity_records(map(tuple, f04_rows(ws, journal, fields, ['--limit','has_tag("Flag")'])), (3, 5, 6, 7, 9, 11))) == Counter(tuple(row) for row in quantity_records(map(tuple, [
            ['Assets:One','Local','retained','16','007x','1','21','1','','0','','1'],
            ['Assets:Two','Outer','retained','10','007x','1','21','1','','0','','0']]), (3, 5, 6, 7, 9, 11)))
        # Value queries must use a posting override rather than matching its
        # transaction's shadowed value; the untagged posting stays observable.
        assert f04_rows(ws, journal, ['account'], options=['--limit', 'has_tag(/Project/, /^Outer$/)']) == [['Assets:Two']]
        assert f04_rows(ws, journal, ['account'], options=['--limit', 'has_tag(/Project/, /^Local$/)']) == [['Assets:One']]
        assert f04_equal(f04_rows(ws, journal, ['account','has_tag("Flag") ? 1 : 0','tag("Flag")'],
                        selection='Assets:Plain'), [['Assets:Plain','0','']], (1,))
        malformed = journal.replace('4 * 2', '4 +')
        failure = f01_run(ws, ['register','Assets'], malformed)
        # Typed metadata is parsed before report posting evaluation begins.
        f04_failure(failure, '4 +', posting_context=False)
        assert 'While parsing value expression:' in failure.stderr, failure.stderr


def test_f05_t04():
    transactions = {name:f03_journal(amount=1, day=f'2020-01-{day:02d}',
        payee=name, account='Assets:' + name, unit='')
        for day,name in enumerate(['Before','Outer','Nested','Restored','After'], 1)}
    journal = (transactions['Before'] + 'apply tag Outer: branch\n' +
               transactions['Outer'] + 'apply tag Inner: leaf\n' +
               'apply tag Flag\n' + transactions['Nested'] +
               'end apply tag\nend apply tag\n' + transactions['Restored'] +
               'end apply tag\n' + transactions['After'])
    with isolated_workspace() as ws:
        assert Counter(tuple(row) for row in quantity_records(map(tuple, f04_rows(ws, journal, ['account','has_tag("Outer") ? 1 : 0',
            'tag("Outer")','has_tag("Inner") ? 1 : 0','tag("Inner")',
            'has_tag("Flag") ? 1 : 0','tag("Flag")'])), (1, 3, 5))) == Counter(tuple(row) for row in quantity_records(map(tuple, [
                ['Assets:Before','0','','0','','0',''],
                ['Assets:Outer','1','branch','0','','0',''],
                ['Assets:Nested','1','branch','1','leaf','1',''],
                ['Assets:Restored','1','branch','0','','0',''],
                ['Assets:After','0','','0','','0','']]), (1, 3, 5)))


def test_f05_t05():
    journal = '''2020-01-01 Deposit
    Assets:Bank  12
    Income:Checks  -3  ; Payee: Person One
    Income:Checks  -4  ; Payee: Person Two
    Income:Checks  -5  ; Payee: Person One
2020-01-02 Other
    Assets:Bank  2
    Income:Checks  -2  ; Payee: Person Two
'''
    with isolated_workspace() as ws:
        assert Counter(map(tuple, f04_rows(ws, journal, ['account','payee'], selection=''))) == Counter(map(tuple, [
            ['Assets:Bank','Deposit'],['Income:Checks','Person One'],
            ['Income:Checks','Person Two'],['Income:Checks','Person One'],
            ['Assets:Bank','Other'],['Income:Checks','Person Two']]))
        inventory = f01_success(f01_run(ws, ['payees'], journal)).splitlines()
        assert Counter(inventory) == Counter(['Deposit','Other','Person One','Person Two'])
        grouped = f01_success(f01_run(ws, ['register','Income','--by-payee',
            '--format',r'%(payee)|%(account)|%(quantity(amount))\n'], journal))
        assert Counter(tuple(row) for row in quantity_records((tuple(row) for row in f01_fields(grouped, 3)), (2,))) == Counter(tuple(row) for row in quantity_records([
            ('Person One','Income:Checks','-8'),
            ('Person Two','Income:Checks','-6')], (2,)))
