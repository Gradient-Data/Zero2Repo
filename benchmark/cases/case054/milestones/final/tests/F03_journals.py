# feature: F03
import re
import secrets
from _helpers import isolated_workspace, write_input, snapshot_bytes, run_cli
from F01_helpers import f01_success
from F02_helpers import f02_refusal
from F03_helpers import (f03_run, f03_journal, f03_csv, f03_report,
                         f03_expected, f03_same, f03_frames)


def test_f03_t01():
    with isolated_workspace() as w:
        a = write_input(w.root/'first.virela', f03_journal())
        b = write_input(w.root/'second.virela', f03_journal(13, payee='Second input'))
        before = snapshot_bytes([a, b])
        f03_same(f03_report(w, ['-f', a]), [f03_expected()])
        f03_same(f03_report(w, ['-f', a, '-f', b]),
                 [f03_expected(), f03_expected(13, payee='Second input')])
        f03_same(f03_report(w, ['-f', '-'], stdin=b.read_text()),
                 [f03_expected(13, payee='Second input')])
        f03_same(f03_report(w, ['-f', a, '-f', '-'], stdin=b.read_text()),
                 [f03_expected(), f03_expected(13, payee='Second input')])
        assert snapshot_bytes([a, b]) == before


def test_f03_t02():
    with isolated_workspace() as w:
        a = write_input(w.root/'valid.virela', f03_journal(account='Assets:Orchard:North:Trees', unit='SAP'))
        f03_same(f03_report(w, ['-f', a]),
                 [f03_expected(account='Assets:Orchard:North:Trees', unit='SAP')])
        for path in [w.root/'missing.virela', write_input(w.root/'private.virela', f03_journal(), mode=0)]:
            r = f03_run(w, ['-f', path, 'csv'])
            f02_refusal(r)
            if path.name == 'missing.virela':
                assert str(path) in r.stderr
        bad = write_input(w.root/'malformed.virela',
            '2021-03-04 Unbalanced\n    Assets:Chosen  7 TOKEN\n    Equity  -2 TOKEN\n')
        r = f03_run(w, ['-f', bad, 'csv'])
        f02_refusal(r)
        location = re.search(r'While parsing file "' + re.escape(str(bad)) +
                             r'", line ([0-9]+):', r.stderr)
        assert location is not None, r.stderr
        assert 1 <= int(location[1]) <= 3, r.stderr


def test_f03_t03():
    with isolated_workspace() as w:
        main = write_input(w.root/'bundle/main.virela', 'include nested/child.virela\ninclude parts/*.virela\n')
        child = write_input(main.parent/'nested/child.virela', 'include ../leaf.virela\n' + f03_journal(3))
        leaf = write_input(main.parent/'leaf.virela', f03_journal(11))
        one = write_input(main.parent/'parts/one.virela', f03_journal(17))
        two = write_input(main.parent/'parts/two.virela', f03_journal(29))
        before = snapshot_bytes([main, child, leaf, one, two])
        f03_same(f03_report(w, ['-f', main]), [f03_expected(n) for n in (3,11,17,29)])
        assert snapshot_bytes(before) == before
        missing = main.parent/'nested/absent.virela'
        write_input(child, 'include absent.virela\n')
        r = f03_run(w, ['-f', main, 'csv'])
        f02_refusal(r)
        assert str(missing) in r.stderr, r.stderr


def test_f03_t04():
    with isolated_workspace() as w:
        text = '; comment\n# comment\n% comment\n| comment\n* comment\ncomment\n'
        text += f03_journal(99) + 'end comment\nY 2018\n'
        text += f03_journal(2, day='02/03') + f03_journal(5, day='2022-06-07')
        text += 'Y 2019\n' + f03_journal(8, day='04/05')
        f03_same(f03_report(w, ['-f','-','--date-format','%Y-%m-%d'], stdin=text),
                 [f03_expected(2, day='2018-02-03'), f03_expected(5, day='2022-06-07'),
                  f03_expected(8, day='2019-04-05')])


def test_f03_t05():
    with isolated_workspace() as w:
        envfile = write_input(w.root/'environment.virela', f03_journal(2))
        initfile = write_input(w.root/'initial.virela', f03_journal(5))
        a = write_input(w.root/'explicit.virela', f03_journal(11))
        b = write_input(w.root/'extra.virela', f03_journal(19))
        init = write_input(w.root/'settings', f'--file {initfile}\n--date-format %Y\n')
        w.env.update(VIRELA_FILE=str(envfile), VIRELA_DATE_FORMAT='%m')
        f03_same(f03_report(w, [], isolated=False), [f03_expected(2, day='03')])
        f03_same(f03_report(w, ['--init-file',init], isolated=False), [f03_expected(5, day='2021')])
        opts = ['--init-file',init,'--date-format','%d','-f',a,'-f',b]
        f03_same(f03_report(w, opts, isolated=False),
                 [f03_expected(11, day='04'), f03_expected(19, day='04')])
        for options, expected in [([], '%m\n'), (['--init-file',init], '%Y\n'),
                                  (opts, '%d\n')]:
            assert f01_success(f03_run(w, [*options,'eval','options.date_format'], isolated=False)) == expected


def test_f03_t06():
    with isolated_workspace() as w:
        journal = write_input(w.root/'prices.virela', f03_journal(3, unit='SHARE'))
        write_input(w.home/'.pricedb', 'P 2021-01-01 SHARE 7 USD\n')
        write_input(w.home/'.virelarc', '--date-format %Y\n')
        w.env['VIRELA_DATE_FORMAT'] = '%m'
        options = ['-f',journal,'--now','2021-06-01','--market']
        f03_same(f03_report(w, options, isolated=False), [f03_expected(21, day='2021', unit='USD')])
        f03_same(f03_report(w, options), [f03_expected(3, day='2021/03/04', unit='SHARE')])


def test_f03_t07():
    with isolated_workspace() as w:
        journal = write_input(w.root/'stack.virela', ''.join(f03_journal(n) for n in (2,5,9)))
        commands = ['eval 91001','csv Assets','eval 91002',
            'push --limit "quantity(amount)>3"','csv Assets','eval 91003',
            'push --limit "quantity(amount)>6"','csv Assets','eval 91004',
            'pop','csv Assets','eval 91005','pop','csv Assets','eval 91006','quit']
        r = f03_run(w, ['-f',journal], '\n'.join(commands)+'\n')
        output = f01_success(r)
        assert not r.stderr, r.stderr
        frames = f03_frames(output, range(91001,91007))
        for frame, amounts in zip(frames, [(2,5,9),(5,9),(9,),(5,9),(2,5,9)]):
            f03_same(f03_csv(frame), [f03_expected(n, day='2021/03/04') for n in amounts])


def test_f03_t08():
    with isolated_workspace() as w:
        journal = write_input(w.root/'commands.virela', f03_journal())
        commands = 'eval 92001\ncsv Assets\neval 92002\ncsv Equity\neval 92003\n'
        script = write_input(w.root/'commands.script', commands)
        for args, stdin in [(['--script',script],None), ([],commands+'quit\n')]:
            r = f03_run(w, ['-f',journal,*args], stdin)
            frames = f03_frames(f01_success(r), range(92001,92004))
            f03_same(f03_csv(frames[0]), [f03_expected(day='2021/03/04')])
            f03_same(f03_csv(frames[1]), [f03_expected(-7, day='2021/03/04', account='Equity:Funding')])
        for args in [['nonexistent-command'], ['--nonexistent-option','csv']]:
            f02_refusal(f03_run(w, ['-f',journal,*args]))
        r = f03_run(w, ['-f',journal], 'nonexistent-command\neval 92001\ncsv Assets\neval 92002\nquit\n')
        assert any(line.startswith('Error:') for line in r.stderr.splitlines()), r.stderr
        f03_same(f03_csv(f03_frames(r.stdout,[92001,92002])[0]), [f03_expected(day='2021/03/04')])


def test_f03_t09():
    with isolated_workspace() as w:
        keyhome = w.root/'keys'; keyhome.mkdir(mode=0o700)
        w.env['GNUPGHOME'] = str(keyhome)
        def gpg(*args):
            return f01_success(run_cli('gpg', ['--batch','--pinentry-mode','loopback',*args], env=w.env))
        try:
            gpg('--passphrase','','--quick-generate-key','Journal Reader <reader@example.invalid>', 'rsa1024','encr','0')
            # FP-03.07: accounting data must come from the encrypted journal.
            amount = 20 + secrets.randbelow(80)
            payee = 'Encrypted ' + secrets.token_hex(6)
            plain = write_input(w.root/'plain.virela', f03_journal(amount, payee=payee))
            cipher = w.root/'journal.gpg'
            gpg('--trust-model','always','--recipient','reader@example.invalid','--output',str(cipher),'--encrypt',str(plain))
            plain.unlink()
            before = snapshot_bytes([cipher])
            f03_same(f03_report(w, ['-f',cipher]), [f03_expected(amount, day='2021/03/04', payee=payee)])
            emptyhome = w.root/'no-keys'; emptyhome.mkdir(mode=0o700)
            w.env['GNUPGHOME'] = str(emptyhome)
            r = f03_run(w, ['-f',cipher,'csv'])
            f02_refusal(r)
            assert any(line.startswith('Error: Decryption error:')
                       for line in r.stderr.splitlines()), r.stderr
            w.env['GNUPGHOME'] = str(keyhome)
            corrupt = write_input(w.root/'corrupt.gpg', cipher.read_bytes()[:-16])
            r = f03_run(w, ['-f',corrupt,'csv'])
            f02_refusal(r)
            assert any(line.startswith('Error: Decryption error:')
                       for line in r.stderr.splitlines()), r.stderr
            assert snapshot_bytes([cipher]) == before
        finally:
            for home in (keyhome, w.root/'no-keys'):
                if home.exists():
                    env = dict(w.env, GNUPGHOME=str(home))
                    f01_success(run_cli('gpgconf', ['--kill','gpg-agent'], env=env))


def test_f03_t10():
    with isolated_workspace() as w:
        journal = write_input(w.root/'regular.virela', f03_journal())
        init = write_input(w.root/'init', '--date-format %Y-%m-%d\naccount Assets:Chosen:Leaf\ncommodity TOKEN\n')
        options = ['--init-file',init,'-f',journal]
        f03_same(f03_report(w, options, isolated=False), [f03_expected(day='2021-03-04')])
        for content in [f03_journal(), '= /Assets/\n    Expenses:Automatic  1 TOKEN\n    Equity:Automatic  -1 TOKEN\n',
                        '~ monthly\n    Expenses:Periodic  1 TOKEN\n    Equity:Periodic  -1 TOKEN\n']:
            write_input(init, content)
            r = f03_run(w, [*options,'csv'], isolated=False)
            assert r.returncode == 1, (r.stdout, r.stderr)
            assert any(line.startswith('Exception during initialization:')
                       for line in r.stderr.splitlines()), r.stderr
            assert str(init) in r.stderr, r.stderr
