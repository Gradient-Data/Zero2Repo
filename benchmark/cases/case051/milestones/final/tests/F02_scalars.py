# feature: F02
import datetime as dt
from decimal import Decimal
import hashlib
import math
import struct
import uuid

import pytest

from _helpers import TemporalValue, IntervalValue
from F01_helpers import session_database, sql_ok, sql_rows
from F02_helpers import scalar_row, scalar_error, decimal_result, iana_2026e_zone


@pytest.fixture
def c():
    with session_database() as database:
        connection = database.connect()
        sql_ok(connection, 'SET errors_as_json=true')
        yield connection


INTEGER_TYPES = [('TINYINT',8,True),('SMALLINT',16,True),('INTEGER',32,True),
                 ('BIGINT',64,True),('HUGEINT',128,True),('UTINYINT',8,False),
                 ('USMALLINT',16,False),('UINTEGER',32,False),('UBIGINT',64,False),
                 ('UHUGEINT',128,False)]


def test_scalar_types_and_typed_nulls(c):
    cases = [('BOOLEAN','true',True), *[(t,'23',23) for t,_,_ in INTEGER_TYPES],
             ('FLOAT','1.25',1.25),('DOUBLE','1.25',1.25),
             ('DECIMAL(9,2)','12.75',Decimal('12.75')),('VARCHAR',"'雪é'",'雪é'),
             ('BLOB',"'\\x00\\xFFZ'",b'\x00\xffZ'),
             ('DATE',"'1970-01-03'",TemporalValue(2,'days')),
             ('TIME',"'01:02:03.000004'",TemporalValue(3723000004,'microseconds')),
             ('TIME WITH TIME ZONE',"'01:02:03+02'",TemporalValue(3723000000,'microseconds',7200)),
             ('TIMESTAMP',"'1970-01-02 00:00:00.000007'",TemporalValue(86400000007,'microseconds')),
             ('TIMESTAMP WITH TIME ZONE',"'1970-01-02 02:00:00.000007+02'",TemporalValue(86400000007,'microseconds')),
             ('INTERVAL',"'2 months 3 days 4 microseconds'",IntervalValue(2,3,4)),
             ('UUID',"'89abcdef-0123-4567-89ab-cdef01234567'",uuid.UUID('89abcdef-0123-4567-89ab-cdef01234567'))]
    for type_name, literal, expected in cases:
        result = sql_ok(c, f'SELECT {literal}::{type_name} AS present, NULL::{type_name} AS missing')
        assert result.rows == ((expected,None),), type_name
        assert result.columns[0].logical_type == result.columns[1].logical_type
        expected_name = {'TIME WITH TIME ZONE':'TIME_TZ', 'TIMESTAMP WITH TIME ZONE':'TIMESTAMP_TZ'}.get(type_name, type_name.split('(')[0])
        assert result.columns[0].logical_type.name == expected_name
    bit = sql_ok(c, "SELECT '101001'::BIT::VARCHAR, NULL::BIT")
    assert bit.rows == (('101001',None),)
    assert bit.columns[1].logical_type.name == 'BIT'
    result = sql_ok(c, "SELECT '12345678901234567890123456789012345678901234567890'::BIGNUM::VARCHAR, NULL::BIGNUM")
    assert result.rows == (('12345678901234567890123456789012345678901234567890',None),)
    assert result.columns[1].logical_type.name == 'BIGNUM'


def test_fixed_integer_ranges_and_arithmetic(c):
    for type_name,bits,signed in INTEGER_TYPES:
        low = -(2**(bits-1)) if signed else 0
        high = 2**(bits-int(signed))-1
        cast = lambda value: f"'{value}'::{type_name}"
        result = sql_ok(c, f'SELECT {cast(low)}, {cast(high)}, {cast(high-1)}+{cast(1)}, {cast(high)}-{cast(1)}, {cast(high//3)}*{cast(3)}')
        assert result.rows == ((low,high,high,high-1,(high//3)*3),)
        assert all(column.logical_type.name == type_name for column in result.columns[:2])
        for value in (low-1,high+1):
            scalar_error(c, f'SELECT {cast(value)}', 'Conversion')
        for expression in (f'{cast(high)}+{cast(1)}',f'{cast(low)}-{cast(1)}',f'{cast(high)}*{cast(2)}'):
            scalar_error(c, 'SELECT '+expression, 'Out of Range')
        if signed:
            assert scalar_row(c, f'-({cast(low+1)})') == (high,)
            # A column uses the selected fixed width; constant minima may widen.
            sql_ok(c, f'CREATE OR REPLACE TABLE negate_probe AS SELECT {cast(low)} AS n')
            scalar_error(c, 'SELECT -n FROM negate_probe', 'Out of Range')
        else:
            assert scalar_row(c, f'-({cast(0)})') == (0,)
            scalar_error(c, f'SELECT -({cast(1)})', 'Out of Range')


def test_integer_quotients_remainders_and_policies(c):
    for type_name,bits,signed in INTEGER_TYPES:
        pairs = [(17,5)] + ([(-17,5),(17,-5),(-17,-5)] if signed else [])
        for a,b in pairs:
            q = (abs(a)//abs(b)) * (-1 if (a<0) != (b<0) else 1)
            result = sql_ok(c, f'SELECT ({a})::{type_name}//({b})::{type_name}, ({a})::{type_name}%({b})::{type_name}')
            assert result.rows == ((q,a-q*b),)
            assert all(col.logical_type.name in {t for t,_,_ in INTEGER_TYPES} for col in result.columns)
        if signed:
            low = -(2**(bits-1))
            scalar_error(c, f"SELECT '{low}'::{type_name}//(-1)::{type_name}", 'Out of Range')
            assert scalar_row(c, f"'{low}'::{type_name}%(-1)::{type_name}") == (0,)
        for op in ('//','%'):
            scalar_error(c, f'SELECT 17::{type_name}{op}0::{type_name}', 'Invalid Input')
    result = sql_ok(c, 'SELECT 17/5')
    assert result.rows == ((3.4,),) and result.columns[0].logical_type.name == 'DOUBLE'
    sql_ok(c, 'SET integer_division=true')
    assert scalar_row(c, '17/5') == (3,)
    scalar_error(c, 'SELECT 17/0', 'Invalid Input')
    sql_ok(c, 'SET error_on_division_by_zero=false')
    for type_name,_,_ in INTEGER_TYPES:
        assert scalar_row(c, f'17::{type_name}//0::{type_name},17::{type_name}%0::{type_name}') == (None,None)
    assert scalar_row(c, '17/0, 17/5') == (None,3)


def test_variable_length_integer_computation(c):
    a = 10**95 + 123456789012345678901
    b = 10**61 + 987654321
    for left,right in ((a,b),(-a,b),(a,-b)):
        expressions = [f"('{left}'::BIGNUM {op} '{right}'::BIGNUM)::VARCHAR" for op in ('+','-','*')]
        assert scalar_row(c, ','.join(expressions)) == tuple(str(x) for x in (left+right,left-right,left*right))
        assert scalar_row(c, f"'{left}'::BIGNUM < '{right}'::BIGNUM, '{left}'::BIGNUM = '{left+1}'::BIGNUM") == (left<right,False)


def test_decimal_declarations(c):
    decimal_result(c, '1.125::DECIMAL', Decimal('1.125'),18,3)
    decimal_result(c, '17::DECIMAL(7)', Decimal(17),7,0)
    for precision in range(1,39):
        for scale in {0,precision}:
            value = '9'*precision if scale == 0 else '0.'+'9'*precision
            decimal_result(c, f"'{value}'::DECIMAL({precision},{scale})",Decimal(value),precision,scale)
    for declaration in ('DECIMAL(0,0)','DECIMAL(39,0)','DECIMAL(4,5)','DECIMAL(4,-1)'):
        scalar_error(c, f'SELECT 1::{declaration}', 'Binder')


def test_decimal_exactness_rounding_and_division(c):
    for op,expected in (('+','1234567890123456.80'),('-','1234567890123456.74'),('*','37037036703703.7031')):
        assert scalar_row(c, f"'1234567890123456.77'::DECIMAL(20,2) {op} '0.03'::DECIMAL(3,2)") == (Decimal(expected),)
    for value,expected in [('1.245','1.25'),('-1.245','-1.25'),('1.244','1.24'),('-1.244','-1.24')]:
        assert scalar_row(c, f"'{value}'::DECIMAL(5,3)::DECIMAL(4,2)") == (Decimal(expected),)
    scalar_error(c, "SELECT '99.995'::DECIMAL(5,3)::DECIMAL(4,2)", 'Conversion')
    result = sql_ok(c, 'SELECT 7::DECIMAL(4,1)/2::DECIMAL(3,1)')
    assert result.rows == ((3.5,),) and result.columns[0].logical_type.name == 'DOUBLE'


def test_decimal_result_precision_and_scale(c):
    for op,expected in (('+',Decimal('1000.013')),('-',Decimal('999.967'))):
        decimal_result(c, f"'999.99'::DECIMAL(5,2){op}'0.023'::DECIMAL(4,3)",expected,7,3)
    decimal_result(c, '2::DECIMAL(18,2)*3::DECIMAL(18,2)',Decimal('6.0000'),18,4)
    decimal_result(c, '0.2::DECIMAL(18,9)*0.3::DECIMAL(18,9)',Decimal('0.06'),36,18)
    decimal_result(c, '2::DECIMAL(22,2)*3::DECIMAL(22,2)',Decimal('6'),38,4)
    decimal_result(c, '1::DECIMAL(38,0)+2::DECIMAL(38,0)',Decimal(3),38,0)
    scalar_error(c, 'SELECT 0.1::DECIMAL(38,20)*0.1::DECIMAL(38,20)', 'Out of Range')
    scalar_error(c, "SELECT '9999999999999999'::DECIMAL(18,0)*1000::DECIMAL(4,0)", 'Out of Range')
    scalar_error(c, "SELECT '99999999999999999999999999999999999999'::DECIMAL(38,0)+1::DECIMAL(38,0)", 'Out of Range')


def test_ieee_precision_special_values_and_order(c):
    for type_name,code,value in [('FLOAT','f',1.23456789012345),('DOUBLE','d',1.23456789012345)]:
        expected = struct.unpack('>'+code,struct.pack('>'+code,value))[0]
        result = sql_ok(c, f"SELECT '{value}'::{type_name}")
        assert result.rows == ((expected,),) and result.columns[0].logical_type.name == type_name
        limit = '3.4028234663852886e38' if type_name == 'FLOAT' else '1.7976931348623157e308'
        assert scalar_row(c, f"'{limit}'::{type_name}") == (float(struct.unpack('>'+code,struct.pack('>'+code,float(limit)))[0]),)
        tiny = '1.401298464324817e-45' if type_name == 'FLOAT' else '4.9406564584124654e-324'
        assert scalar_row(c, f"'{tiny}'::{type_name}") == (float(tiny),)
        positive,negative,nan = scalar_row(c, f"'inf'::{type_name},'-inf'::{type_name},'nan'::{type_name}")
        assert positive == math.inf and negative == -math.inf and math.isnan(nan)
        assert scalar_row(c, f"'nan'::{type_name}='nan'::{type_name}, 'nan'::{type_name}>'inf'::{type_name}, '-inf'::{type_name}<(-1)::{type_name}") == (True,True,True)


def test_floating_zero_divisor_modes(c):
    assert scalar_row(c, "current_setting('ieee_floating_point_ops'), current_setting('error_on_division_by_zero')") == (True,True)
    for type_name in ('FLOAT','DOUBLE'):
        positive,negative,nan,remainder = scalar_row(c, f'3::{type_name}/0,(-3)::{type_name}/0,0::{type_name}/0,3::{type_name}%0')
        assert positive == math.inf and negative == -math.inf
        assert math.isnan(nan) and math.isnan(remainder)
    sql_ok(c, 'SET ieee_floating_point_ops=false')
    for type_name in ('FLOAT','DOUBLE'):
        for expression in (f'3::{type_name}/0',f'0::{type_name}/0',f'3::{type_name}%0'):
            scalar_error(c, 'SELECT '+expression, 'Invalid Input')
    sql_ok(c, 'SET error_on_division_by_zero=false')
    for type_name in ('FLOAT','DOUBLE'):
        assert scalar_row(c, f'3::{type_name}/0,0::{type_name}/0,3::{type_name}%0,3::{type_name}/2') == (None,None,None,1.5)


def test_numeric_and_boolean_conversion(c):
    for type_name,bits,signed in INTEGER_TYPES:
        for source in ('FLOAT','DOUBLE'):
            for value in ([2.5,3.5,-2.5,-3.5] if signed else [2.5,3.5]):
                result = sql_ok(c, f'SELECT ({value})::{source}::{type_name}')
                assert result.rows == ((round(value),),) and result.columns[0].logical_type.name == type_name
        for value in (['2.5','-2.5'] if signed else ['2.5']):
            expected = -3 if value[0]=='-' else 3
            assert scalar_row(c, f"'{value}'::DECIMAL(3,1)::{type_name},'{value}'::{type_name}") == (expected,expected)
    assert scalar_row(c, '127.49::DOUBLE::TINYINT,(-128.5)::DOUBLE::TINYINT') == (127,-128)
    for expression in ('127.5::DOUBLE::TINYINT','(-128.6)::DOUBLE::TINYINT',"'255.5'::UTINYINT",'255.5::DECIMAL(4,1)::UTINYINT'):
        scalar_error(c, 'SELECT '+expression, 'Conversion')
    assert scalar_row(c, '0::BOOLEAN,(-0.25)::BOOLEAN,13::BOOLEAN,false::INTEGER,true::DOUBLE') == (False,True,True,0,1.0)


def test_text_temporal_and_nonthrowing_conversion(c):
    assert scalar_row(c, "'true'::BOOLEAN, 'false'::BOOLEAN, '42'::INTEGER, 42::VARCHAR, '2024-02-29'::DATE, '12:34:56.000007'::TIME") == (True,False,42,'42',TemporalValue((dt.date(2024,2,29)-dt.date(1970,1,1)).days,'days'),TemporalValue(45296000007,'microseconds'))
    assert scalar_row(c, "DATE '2024-02-29'::TIMESTAMP, TIMESTAMP '2024-02-29 12:34:56'::DATE") == (TemporalValue(1709164800000000,'microseconds'),TemporalValue(19782,'days'))
    for type_name,valid,invalid,expected in [('INTEGER','37','no',37),('TINYINT','127','128',127),('BOOLEAN','true','perhaps',True),('DATE','2024-02-29','2023-02-29',TemporalValue(19782,'days')),('TIMESTAMP','1970-01-02 00:00:00','bad-time',TemporalValue(86400000000,'microseconds'))]:
        scalar_error(c, f"SELECT '{invalid}'::{type_name}", 'Conversion')
        result = sql_ok(c, f"SELECT TRY_CAST(s AS {type_name}) FROM (VALUES (1,'{valid}'),(2,'{invalid}'),(3,NULL)) t(i,s) ORDER BY i")
        assert result.rows == ((expected,),(None,),(None,))
        assert result.columns[0].logical_type.name == type_name


def test_three_valued_logic_and_missing_values(c):
    values = [('true',True),('false',False),('NULL::BOOLEAN',None)]
    for a,x in values:
        assert scalar_row(c,f'NOT ({a})') == (None if x is None else not x,)
        for b,y in values:
            conjunction = False if x is False or y is False else (None if x is None or y is None else True)
            disjunction = True if x is True or y is True else (None if x is None or y is None else False)
            assert scalar_row(c,f'({a}) AND ({b}),({a}) OR ({b})') == (conjunction,disjunction)
    assert scalar_row(c, 'NULL=1,NULL<>1,NULL<1,NULL>1,NULL<=1,NULL>=1,NULL=NULL,NULL IS NULL,1 IS NOT NULL,NULL IS NOT DISTINCT FROM NULL,NULL IS DISTINCT FROM 1,NULL IS NOT DISTINCT FROM 1,1 IS NOT DISTINCT FROM 1,1 IS DISTINCT FROM 1,1 IS DISTINCT FROM 2') == (None,None,None,None,None,None,None,True,True,True,True,False,True,False,True)
    assert sql_rows(c, 'SELECT n FROM (VALUES (1,true),(2,false),(3,NULL)) t(n,b) WHERE b ORDER BY n') == ((1,),)
    assert scalar_row(c, "CASE WHEN NULL THEN 9 ELSE 7 END,CASE WHEN true THEN 8 ELSE 4 END,coalesce(NULL,NULL,6,8),coalesce(NULL,NULL),nullif(4,4),nullif(4,5)") == (7,8,6,None,None,4)


def test_unicode_text_operations_and_binary_storage(c):
    assert scalar_row(c, "'雪'||'é',length('A雪é🙂'),octet_length(encode('A雪é🙂')),trim('  cedar  '),ltrim('  cedar  '),rtrim('  cedar  '),upper('Abz'),lower('AbZ'),replace('red-red','red','blue'),string_split('a::b::','::')") == ('雪é',4,10,'cedar','cedar  ','  cedar','ABZ','abz','blue-blue',('a','b',''))
    sql_ok(c, 'CREATE TABLE binary_values(b BLOB)')
    sql_ok(c, "INSERT INTO binary_values VALUES (from_hex('00FF4180007F'))")
    assert sql_rows(c, 'SELECT b,unhex(hex(b)),octet_length(b) FROM binary_values') == ((b'\x00\xffA\x80\x00\x7f',b'\x00\xffA\x80\x00\x7f',6),)
    assert scalar_row(c, "decode(encode('A雪é🙂'))") == ('A雪é🙂',)


def test_substring_codepoint_positions(c):
    for expression,expected in [("substring('A雪é🙂Z',2,3)",'雪é🙂'),("substring('A雪é🙂Z',-2,1)",'🙂'),("substring('A雪é🙂Z',3)",'é🙂Z'),("substring('A雪é🙂Z',-2)",'🙂Z'),("substring('A雪é🙂Z',2,99)",'雪é🙂Z'),("substring('A雪é🙂Z',9,2)",''),("substring('A雪é🙂Z',2,0)",''),("substring(NULL,2,3)",None),("substring('abc',NULL,3)",None),("substring('abc',2,NULL)",None)]:
        assert scalar_row(c,expression) == (expected,)


def test_regular_expressions(c):
    assert scalar_row(c, "regexp_full_match('ab123','(ab|xy)[0-9]+'),regexp_full_match('xy123','(ab|xy)[0-9]+'),regexp_full_match('!ab123!','(ab|xy)[0-9]+'),regexp_matches('!ab123!','(ab|xy)[0-9]+'),regexp_matches('ABC','abc'),regexp_matches('ABC','abc','i')") == (True,True,False,True,False,True)
    assert scalar_row(c, "regexp_extract('q12-r34','([a-z])([0-9]+)'),regexp_extract('q12-r34','([a-z])([0-9]+)',2),regexp_extract('abc','[0-9]+'),regexp_replace('ab12ab34','ab[0-9]+','X'),regexp_replace('ab12ab34','ab[0-9]+','X','g'),regexp_replace('stay','[0-9]+','X'),regexp_split_to_array('a12b333c','[0-9]+')") == ('q12','12','','Xab34','XX','stay',('a','b','c'))
    for function in ("regexp_matches('abc','[')","regexp_full_match('abc','[')","regexp_extract('abc','[')","regexp_replace('abc','[','x')","regexp_split_to_array('abc','[')"):
        scalar_error(c,'SELECT '+function,'Invalid Input')


def test_text_wildcard_matching(c):
    assert scalar_row(c, "'abc' LIKE 'b','abc' LIKE '%b%','ab' LIKE 'a_b','a雪b' LIKE 'a_b','ab' LIKE 'a%b','ABC' LIKE 'a%','ABC' ILIKE 'a%','a%b' LIKE 'a!%b' ESCAPE '!','axb' LIKE 'a!%b' ESCAPE '!','a_b' LIKE 'a!_b' ESCAPE '!',NULL LIKE '%','abc' LIKE NULL") == (False,True,False,True,True,False,True,True,False,True,None,None)
    scalar_error(c,"SELECT 'abc' LIKE 'abc!' ESCAPE '!'",'Syntax')


def test_numeric_transformations(c):
    assert scalar_row(c, 'abs(-17),sign(-7),sign(0),sign(9),floor(-2.3),ceil(-2.3),trunc(-2.9),round(12.345::DECIMAL(5,3),2),round(-12.345::DECIMAL(5,3),2),round_even(2.5,0),round_even(3.5,0),round_even(-2.5,0)') == (17,-1,0,1,-3,-2,-2,Decimal('12.35'),Decimal('-12.35'),2,4,-2)
    actual = scalar_row(c,'pow(3,4),sqrt(81),cbrt(27),ln(2),log10(100),sin(0.7),cos(0.7),tan(0.7),asin(0.4),acos(0.4),atan(0.4)')
    expected = (81,9,3,math.log(2),2,math.sin(.7),math.cos(.7),math.tan(.7),math.asin(.4),math.acos(.4),math.atan(.4))
    assert actual == pytest.approx(expected,rel=1e-12,abs=1e-12)
    for expression in ('sqrt(-1)','ln(-1)','log10(-1)'):
        assert math.isnan(scalar_row(c,expression)[0])
    sql_ok(c,'SET ieee_floating_point_ops=false')
    for expression in ('sqrt(-1)','ln(-1)','log10(-1)'):
        scalar_error(c,'SELECT '+expression,'Out of Range')


def test_standard_text_digests(c):
    # Distinct suffixes after multiple digest blocks defeat prefix-only hashing.
    # Row-varying input also checks that a batch does not reuse its first digest.
    prefix = uuid.uuid4().hex * 4
    texts = ('','cedar','雪é🙂','e\u0301','é', prefix + 'A', prefix + 'B',
             ("雪é🙂'" + uuid.uuid4().hex) * 43)
    values = ','.join("(%d,'%s')" % (i,text.replace("'","''"))
                      for i,text in enumerate(texts))
    actual = sql_rows(c, 'SELECT md5(s),sha1(s),sha256(s) FROM (VALUES ' +
                      values + ') t(i,s) ORDER BY i')
    expected = tuple(tuple(hashlib.new(algorithm,text.encode('utf-8')).hexdigest()
                           for algorithm in ('md5','sha1','sha256'))
                     for text in texts)
    assert actual == expected


def test_calendar_construction_and_arithmetic(c):
    assert scalar_row(c, "make_date(2024,2,29),make_time(12,34,56.125),make_timestamp(2024,2,29,12,34,56.125),DATE '2024-02-29'<DATE '2024-03-01'") == (TemporalValue(19782,'days'),TemporalValue(45296125000,'microseconds'),TemporalValue(1709210096125000,'microseconds'),True)
    assert scalar_row(c, "(DATE '2024-01-31'+INTERVAL '1 month')::DATE,(DATE '2024-01-31'+INTERVAL '30 days')::DATE,(DATE '2024-03-31'-INTERVAL '1 month')::DATE,INTERVAL '2 months 3 days'+INTERVAL '1 month 4 hours',INTERVAL '2 months 3 days'-INTERVAL '1 month 4 hours'") == (TemporalValue(19782,'days'),TemporalValue(19783,'days'),TemporalValue(19782,'days'),IntervalValue(3,3,14400000000),IntervalValue(1,3,-14400000000))
    timestamp = "TIMESTAMP '2024-05-16 13:14:15.123456'"
    for unit,expected in [('year',2024),('quarter',2),('month',5),('week',20),('day',16),('hour',13),('minute',14),('second',15),('millisecond',15123),('microsecond',15123456)]:
        assert scalar_row(c,f"date_part('{unit}',{timestamp})") == (expected,)
    for unit,date in [('year','2024-01-01'),('quarter','2024-04-01'),('month','2024-05-01'),('week','2024-05-13'),('day','2024-05-16')]:
        days = (dt.date.fromisoformat(date)-dt.date(1970,1,1)).days
        assert scalar_row(c,f"date_trunc('{unit}',{timestamp})::DATE") == (TemporalValue(days,'days'),)
    for unit,micros in [('hour',13*3600000000),('minute',13*3600000000+14*60000000),('second',47655000000),('millisecond',47655123000),('microsecond',47655123456)]:
        assert scalar_row(c,f"date_trunc('{unit}',{timestamp})::TIME") == (TemporalValue(micros,'microseconds'),)
    for unit,expected in [('year',1),('quarter',4),('month',12),('week',52),('day',366),('hour',8784),('minute',527040),('second',31622400),('millisecond',31622400000),('microsecond',31622400000000)]:
        assert scalar_row(c,f"date_diff('{unit}',TIMESTAMP '2024-01-01',TIMESTAMP '2025-01-01')") == (expected,)


def test_timestamp_precisions(c):
    for type_name,unit,ticks in [('TIMESTAMP_S','seconds',86401),('TIMESTAMP_MS','milliseconds',86401123),('TIMESTAMP','microseconds',86401123456),('TIMESTAMP_NS','nanoseconds',86401123456789)]:
        result = sql_ok(c,f"SELECT '1970-01-02 00:00:01.123456789'::{type_name}")
        assert result.rows == ((TemporalValue(ticks,unit),),)
        assert result.columns[0].logical_type.name == type_name
    result = sql_ok(c,"SELECT TIMESTAMPTZ '1970-01-02 02:00:01.123456+02'")
    assert result.rows == ((TemporalValue(86401123456,'microseconds'),),)
    assert result.columns[0].logical_type.name == 'TIMESTAMP_TZ'


def test_named_zone_conversion_and_session_rendering(c):
    # Historical seasons retain the previous distinct winter/summer checks.
    scenarios = [(zone, instant)
                 for zone in ('America/New_York','Asia/Kathmandu','Australia/Sydney')
                 for instant in (dt.datetime(2024,1,15,12,34,56,123456,tzinfo=dt.timezone.utc),
                                 dt.datetime(2024,7,15,12,34,56,123456,tzinfo=dt.timezone.utc))]
    # Independent upstream NEWS identifies these release-specific distinctions.
    # They extend this test in place; no collected-case or Cartesian expansion.
    scenarios += [(zone, dt.datetime(2027,1,15,12,34,56,123456,tzinfo=dt.timezone.utc))
                  for zone in ('America/Vancouver','America/Edmonton','America/Inuvik','America/Winnipeg')]
    scenarios += [('Africa/Casablanca',dt.datetime(2026,10,15,12,34,56,123456,tzinfo=dt.timezone.utc)),
                  ('Europe/Dublin',dt.datetime(1925,9,25,12,34,56,123456,tzinfo=dt.timezone.utc))]
    for zone, instant in scenarios:
        civil = instant.astimezone(iana_2026e_zone(zone)).replace(tzinfo=None)
        instant_text = instant.isoformat(sep=' ')
        civil_text = civil.isoformat(sep=' ')
        civil_ticks = (civil-dt.datetime(1970,1,1))//dt.timedelta(microseconds=1)
        instant_ticks = (instant-dt.datetime(1970,1,1,tzinfo=dt.timezone.utc))//dt.timedelta(microseconds=1)
        assert scalar_row(c,f"timezone('{zone}',TIMESTAMPTZ '{instant_text}'),timezone('{zone}',TIMESTAMP '{civil_text}')") == (TemporalValue(civil_ticks,'microseconds'),TemporalValue(instant_ticks,'microseconds'))
        sql_ok(c,f"SET TimeZone='{zone}'")
        assert scalar_row(c,f"TIMESTAMPTZ '{instant_text}', TIMESTAMPTZ '{instant_text}'::TIMESTAMP") == (TemporalValue(instant_ticks,'microseconds'),TemporalValue(civil_ticks,'microseconds'))


def test_text_comparison_collations(c):
    assert scalar_row(c, "'Cedar'='cedar','Cedar' COLLATE nocase='cedar','cafe' COLLATE noaccent='café','cafe' COLLATE noaccent='café','CAFE' COLLATE nocase.noaccent='café','Cedar' COLLATE noaccent='cedar','cafe' COLLATE nocase='café'") == (False,True,True,True,True,False,False)
    # Independent frozen NFC equivalence vectors from Unicode normalization rules;
    # all these characters' canonical decompositions are stable in Unicode 15.1.
    for composed,decomposed in [('é','e\u0301'),('Å','A\u030a'),('가','\u1100\u1161'),('ḋ','d\u0307')]:
        assert scalar_row(c,f"'{composed}' COLLATE nfc='{decomposed}'") == (True,)
    assert scalar_row(c,"'é' COLLATE nfc='e', 'A' COLLATE nfc='a'") == (False,False)
    scalar_error(c,"SELECT 'a' COLLATE nonexistent_collation='b'",'Catalog')
    scalar_error(c,'CREATE TABLE invalid_collation(i INTEGER COLLATE nocase)','Parser')
