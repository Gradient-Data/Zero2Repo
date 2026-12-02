# feature: F01
"""Public server drivers and protocol readers for configuration acceptance."""
import json
import pathlib
import socket
import time
import urllib.error

from _helpers import (ManagedProcess, http_request, wait_for, write_file,
                      PeerResponse)


def config_file(path, config):
    return write_file(path, json.dumps(config))


def scrape_job(name, peer, **settings):
    return dict(job_name=name, static_configs=[{'targets': [peer.url.split('://')[1]]}], **settings)


def metrics_response(text):
    return PeerResponse(200, (('Content-Type', 'text/plain; version=0.0.4'),), text.encode())


class ConfigServer:
    def __init__(self, directory, config, *, flags=(), env=None):
        self.directory = pathlib.Path(directory)
        self.config_path = self.directory / 'config' / 'main.json'
        config_file(self.config_path, config)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        self.url = f'http://127.0.0.1:{port}'
        self.args = [str(pathlib.Path.cwd() / 'velmora'),
                     '--config.file=' + str(self.config_path),
                     '--storage.tsdb.path=' + str(self.directory / 'data'),
                     f'--web.listen-address=127.0.0.1:{port}',
                     '--web.enable-lifecycle', '--scrape.discovery-reload-interval=100ms', *flags]
        self.process = ManagedProcess(self.args, env=env)

    def __enter__(self):
        try:
            deadline = time.monotonic() + 30
            last = None
            while True:
                assert self.process.returncode is None, self.process.output()
                remaining = deadline - time.monotonic()
                assert remaining > 0, (f'Timed out waiting for server readiness; last={last!r}',
                                       self.process.output())
                try:
                    last = self._readiness_request(timeout=min(1, remaining))
                except (urllib.error.URLError, TimeoutError) as error:
                    last = error
                else:
                    if last.status == 200:
                        return self
                time.sleep(min(.05, max(0, deadline - time.monotonic())))
        except BaseException as error:
            error.add_note(f'Server readiness output: {self.process.output()!r}')
            try:
                self.process.close()
            except BaseException as cleanup_error:
                error.add_note(f'Server cleanup failed: {cleanup_error!r}')
            raise

    def _readiness_request(self, *, timeout):
        return http_request(self.url + '/-/ready', timeout=timeout)

    def __exit__(self, *exc):
        self.process.close()

    def data(self, route, **params):
        response = http_request(self.url + '/api/v1/' + route, params=params, timeout=5)
        assert response.status == 200, response
        envelope = response.json()
        assert envelope['status'] == 'success', envelope
        return envelope['data']

    def accepted(self):
        return config_yaml(self.data('status/config')['yaml'])

    def runtime(self):
        return self.data('status/runtimeinfo')

    def targets(self):
        return self.data('targets')['activeTargets']

    def vector(self, expression):
        data = self.data('query', query=expression)
        assert data['resultType'] == 'vector', data
        return data['result']

    def values(self, expression):
        return {tuple(sorted(row['metric'].items())): float(row['value'][1])
                for row in self.vector(expression)}

    def expect_value(self, expression, value, *, timeout=20):
        return wait_for(lambda: self.vector(expression),
                        lambda rows: len(rows) == 1 and float(rows[0]['value'][1]) == value,
                        timeout=timeout, description=f'{expression} = {value}')

    def reload(self, success=True):
        response = http_request(self.url + '/-/reload', method='POST', body=b'', timeout=10)
        assert response.status == (200 if success else 500), response
        assert self.runtime()['reloadConfigSuccess'] is success
        return response


def rules_file(path, value, *, record='config_record', alert=False):
    rules = [{'record': record, 'expr': f'vector({value})'}]
    if alert:
        rules.append({'alert': 'ConfigAlert', 'expr': 'config_probe > 0', 'labels': {'owner': 'alert-owner'}})
    return config_file(path, {'groups': [{'name': 'configuration', 'interval': '1s', 'rules': rules}]})


def target_jobs(server, expected):
    return wait_for(server.targets,
                    lambda targets: {t['labels']['job'] for t in targets} == set(expected),
                    timeout=20, description=f'active jobs {expected}')


def assert_rule_value(server, value, record='config_record'):
    wait_for(lambda: server.data('rules')['groups'],
             lambda groups: any(r.get('name') == record and r['health'] == 'ok'
                                for g in groups for r in g['rules']),
             timeout=15, description='effective rule expression')
    server.expect_value(record, value)


# Offline safe YAML reader: vendored PyYAML 6.0 pure-Python loader modules.
# Copyright (c) 2017-2019 Ingy döt Net
# Copyright (c) 2006-2016 Kirill Simonov
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies
# of the Software, and to permit persons to whom the Software is furnished to do
# so, subject to the following conditions: The above copyright notice and this
# permission notice shall be included in all copies or substantial portions of
# the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
# EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
# MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO
# EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES
# OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
# ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
# DEALINGS IN THE SOFTWARE.
_YAML_SOURCES = (
    'c-rl~4S(FYjX3;Ol=xE3#N$~zZMVB~adO_o>E+jKHkX(7>DlgBo{?=eW66~?>$scTXa5rbDe(o=%Xpk*`_#L!XCx8?K@bE15d7tC'
    'oab47cM{w^OsCUmv6xPS-QXbnG0NYEqagh2-j6T#p$L3|hw;3Abaa>=rn5y<6al=Nz}G<h%;VEwI!)4~oK6Qtyf_^NX><{ff+U^C'
    'A4b6<NyV30wpd=Iqu^wDdK%}W;4(|nGR}t+0s=o!cMMepPVmQigW$v~{A;~~HpDCVW4)nv#XI_7y(MhKTl!$Vl{kvm@{``>v$&iV'
    'X>xfPm$KJ@SX%D>ZWLTZAEt{qJuA<5|L}Xgi^-|cZc+p<vozKUz)v2R%RI$5^^5a3nhQk2P{Xl|@=`q0ajoB8ohOS}mU$Fx2T?lL'
    '+djZITRTTVnw0|eAUr(WK0M41MIR48eE0jq!{vkR2j9`3??Vek0=u;v?3mA0|0FhBs`;8A-#pmbv4H8_3&!Jd5W4RP(B^LNd-vT*'
    '9!Kx%$7Pf(EK0@cyoF9s;$a|A9B4EeIz$u2RwEd|-{i<8UThi6)`3{6hdyFKV_RKFCHYs;M(2zPbhR!ic`^*b`^4tKCXLx<1!R-('
    '+62O+VGtZ1y6tZwgaLurbXjE+MgZUrhfwx!p($jFGM6&OkQ-(%^ocpt$2rbHMjYM^VDtobckdPOn<P|lZ?1%t_y~pA4%`a{m6#gU'
    'vS)K=q>G!)ouN7BC5B?Y1M@I*p0L{l^d`VjcQ<7nX9%!lEs87oJlOv*i!aM0OBHP{#d}j`YvO!ReHu1N@>wPZ=R>&*C|BR67XlVN'
    'GJA2EXD5sJLY9`_w9?S~7(Y64UxG$Kji31U2&^uIUu~&P&4SdXPyBlYN&jlEMFLw`i^QKUd<cwCz<PS*3VhW)KL=p#aU{k(oe%Un'
    'LoYPyf(Fv%SrA|YgDi5*39_6ahkWVsJ^ZK|dh4`a-`RCxjm;&z6%bBB7Ld8Bw*r!rm<2`ehK-~z^MM0&$P9u;(9T0D>-eELL)r;d'
    'y)uU?GIAe0p~BFW{vg=Le-{FKfK`StD}?;KTW0U$v>?5bq|IA+GRRK;9?wceZbrPI&_}dKuxe2UY|&5`0uf(*u}Z1xqKx{eH=D<o'
    '+?<WdGEYvHB~9G-@pW)2m<s-iH3H#Ir}JbcFm^dmP!|X)3Pa<?RZ^Z0LTor39&t^Ki!3+Rq$odIUWk<t8V8k|XnPReD|YYYAuKim'
    '_y|-@03vB79_eGOel)!67LS-gyjKkF6~nMv%BE8svguTOf;l^#j%vhkh&O0VfB5M~8dm%bRNO!^pyKxM<hlf*G8ZZgkl;~RFFj9_'
    'T(Cj%b8J=DYR^@XM`6pZ;^%0wj5~6Ue=~tl#4G%}K7OluoXwDaZ=iNVuVpc6#UPn{v!Bj8R2K;7mEV*?&AVu6yTC$q%dIn1F5#-P'
    '-1;A<vuvKEXZ#X>!+ETgpjNO1eYE@DNH*DXi)cSAvf2AL@jsRVX52!%6DTW?p~CLyA*>&TKozKU0(C)UJ&+oELjbJKJX>T}-THE1'
    ')#`-xFP^5F5Iy1>YO3-{tMaG#+FS0iR_@O*p}i$1E@{i$4|vPMxw-U6E4{Z!qQXCD5xj1gb$x`~EsL_fbatNQ4PC+azmC4Vjn4cX'
    'DWkJrM=##YqD9m&A_cy0@5|*PN>aW{@br4&*{U^l4`ITt3jW@b{72Lfg!rpe(D-LiS4aij2=-2dkdJ0%fD{v&S53WrDA-3c<<`Bg'
    'M@KyfX##@!C^#7YBo~*9WR{fh8OJC*VwKnPsIb(^qhFnBN@Mymo5wV+_`6|PiCDddm#PU;(1-QU=_lD@0Sa)I;>t^%sk+snLt^Yl'
    'fg1UqYTKz;+NKQ?zPb0JW${Y<w(a#288F$)kGCWcYWzi+`U^*0p>8mYqAX<_!E=FW4D1y_X<cq;N_96@YZ-#CN?C583A3SDOaHB%'
    '!w2FJS@h>PF9iMNH^E!QEmP@3#jEP0z334}u<X$%cNP>h4GMM_ciS}kyrePIT#v9a8HkjY8_P9PT^MIn!$kW6lI@l>z-Bc_5?bH('
    '5xu#^#WPCvM$WFP9{Icr^|rBZqxDX(Yn!0(rGkkJlOu3dyIzO<)JK{3F~Kbkaicb<+O3hO-)#u3E-8{!G${sgAiKFpic*KLA@x7-'
    'wPBHAu)7;<+a>hI!iVw2WqJK5w93Q_2hL72oSh&k;|m5*5jR)7H^-V{*DTb-x=F1L2g5|~QSgV~H?;yJr?Ll=KWrauE~Sfg*c00t'
    '&d?n=_NAr)3sw^<wq(-XR()78sjM)xMJ`SY_+{=AX_FXsnI~(LwqIZ>wMolb);M%pCsEoo>@P`~R_$3W3P>T7U=~lwf}tbZTdPU~'
    'XsD#S&`akrMk;LtZ_kq=xX9*9fgw2MA|c>{Nbc}KOUDgnc^-=m=H(KM>7dn)gTH3WV4kI6DR#O)$3dBag1^YJ_oBiw7v({{K)-t='
    '{-s%PDQ01LE!vpJLh;{#;(v*O55P59US-Of5I`kWB0$gjpvac_EH<N^hPb0B!y@?mvM7T{%<@^5&(SHHh@EwoF0O-Rfv&mBTy$^-'
    'ih7#N;s67+f{VB)qBAsKYy_{OyohtrqnI3dSh2*uN9lEtL05vyWqz5F!9!yA8Yx-fH;>8)@uKIVcV(PkpywJWSZx=w)8H7&9wWAb'
    '>_Y7oD2oQmELaL0C6N>yf&b6RTtYb&Bb{9Vn2WeP&*lXJsrUZUbwq<azKrAd0~s#0GYqzrFa$^`IL(jg<#8}Ok6_G&0&V~hB)E$5'
    'xdG!MgCQ3XX3IPWABiAK0^9=lGXTd1M2a=rA{3SvC!&LbAUe3Jrdg4OUvi-IL=zbFZvz<+3cYE7X$I&Kk--i_pR|a)(>%Kf#>6i|'
    '8_n{vjtLndZ$c^g21adGi~>D^M1$BdD1;nwilCz!?|M@UO+-bO_HfBnP$0ZReRd-9<RI==&3D=F8YKuZT!`UAm&guNtunD41>pHC'
    'hI|m;;a#z$heY>a7J)DlpTsw;6>NOCxBcM5B!Eby6oQVpm?QXMqLwOJ$Z#cZU8OzLV<Uu+)r;XsC(eim<P7A<92HHUu{0!uBFi+I'
    'L8wx60s_4nb)d!XbXwdlHM9X-OV7>eWNk#0n5@2T*@72jZ7qEnnHwpo3(^Hfu?96ek7r_06I@!$GhEZa;0lsBo(Fl9p2b?7XfC8O'
    'gfNBxoJ9Y8tR_Px)@h^)^%N=w$H?%<0d;X?z7xptZ%&g%ytPQ)$MS6e@e;TU9)s*WmP>_X6CeV@x-k$*wPUSse~qK_k*FmW=H;1K'
    'f-%ZdkZIf?^GKxo#F-g1CDk+ZGB>=N*73#LwiFX9!*1|4ca**=VA%)+HiMOIV0m;kt?Dt@z<Vi_*!P-9W!|c=>}@_Id)pU}z3mmR'
    'NF1cNEmU=qAKravPKZZ`cbU>SH>Q`O0LmK)eaMuoNJK?8adPMqjYpG}{uZJr>zlANhKL|Dr7DpzRYNjp7P%%Pdf`e$D_@T6SqRUC'
    '&LKJg^G;ySk&RgOStMF->zEr_*wC$dCZc{=huDAE-PXxn=GXi}V}vwoGh`EiXs)gp180Nh@EDaJj*81mA)#Z8T>fB$_x5Q~>r*av'
    '6(3};D!r9CDWE`5nc&f`6QtgNEmd;O3_e6BOp^xMO4II(_vX$@m>YzqKz({))tsH%A?z9oM@%b9Sh^wknoMKk^+i(@`_D%G`_&Gi'
    'oeu!bU8tLf?r{tqV+dZwV9OyB{a;I07r{m`TS+m22Q{#Kw*Tx|IBACAwjz0vj(?aZVlHqm?5fYYBx*eM@}mNvt6B0SQPp!J*xsYE'
    'X~Z2FgWgF?T^kx?|3RaVPAf*{*;FHbhn;>UXX|KgO|EJI-PHuEUk`(a!GngGHWft&!^W*n4a~FJsqw7~l5vVcVrkDg{^6$|r|;fA'
    '+xd3-V&BWwhAJW}F3Z!YsI`dY8&6eDO9@4lt(|YT7IDaMe;-tTSP9jW{-~a~s5-3K+Vpq*n*GjJA*JlysW|oJPcNshUO#{NcJGH5'
    '`?zBk%zkkx_;L^){7neJ?eF2&9{hSLem&UU62JejFGb^rJ@~$S`iE!F#Gn1`ZT$M|*)vi0o%pu1O^@Ee$5Zihq%7?)MI6ly*BrE8'
    'X@t3m%3Asx_>PM>%4g>TY4OsS73(-lNNs(<_v5oXTV4*Vm0mMI)FNSXV6SY(k*?t;0YpZ#0p?Ls#D)z<lRCAD1$OM(W}TNcp;U-b'
    'XDcq_SrRSmEg{GgxhF(@uBNvfeSK-?gt#ktSPAOew|G^Lqb~cIN(V5H={@At0vVvM#HVjM@q*Cqvz&1LQxv>1s(yeAM`}+WSH}@+'
    '$d0USwnT)motQz4m+Br9cqKL4cf=M?u^nWxAS&Rc2UmSASXdp1TExgld|h{~Zy=X%R+;<bEpA!ctPtVBdgLe5Vhf;-6SOubHIEy#'
    'RvY5rn>3Vm68~r=at6gMr}G(5&ys=O-LbEnoW4R8gc7YASc_*WY$iwi{A!q-b<5U%yw5gMJNjzNJDm2?#FP9p-u>P7_uuMbPp7yv'
    '>w~3f0ELGuNJkf4lcK&|yjH~-1<t0l$qu}fi12jc-OH2N3A}K{EK1WjS5dWZ=&STqf#DL*eJM9a?e!_IFQt>`&D+=edp~ZydAs-e'
    't@eHY<x}|f^!e-kCvTtsd4Hgt?LqI<)1RKa`*Hu}+q!1;MArS`#ZOQEwDo5Hf8OoCe6nAcqvt>Fy?XWh<sa?GvhK4NKmCQNijSR|'
    'W?>zIDr#UPP<;K@sz~+iPy6`i&wDT4?PG-Ui|2c926cz`UOxHnpI&PZ-tPTT`}XF^-iy8013Pm2dV#N%A5P5s3kupz$bF_p43{qO'
    '6kcRGcr@Xpw)7F2jwV?FJWcXrv#ZHERjkTL#*l^X8!-tL(1BIi6OsfWR`H+W>&kZiCXR!XSg@LyvG5LJiv=$V_AjCHO;%jQYf2tH'
    'a8dnZndI@@ld6Ib2ht#b%U=8H_?ZYg>do}=Gi0=ozJBM#08riU)6=_oco+VAE?x@tQAjytBq<5T^imIfd5(vgMJvmT7@V6?S#cd~'
    'SEV1}Dp@SZ4Id$sij{XB7qd8>M>t|NJmr@rr^GzT%j@7O6P?QBmH-3{u(H^t>3$NFJLh^Zlne(z30`JO3mOB)(W1!61@iLU3)2Bo'
    'RcDYYmY2ZL9w)aM5JXBWm@bpu?P2u-p46W0WUD;qoSiiQvJ)=Asm%dc7(Q{QdgU3H^*7K@%~wZaR&H~-j#QJ0YX7&Wd=&!_F%)w}'
    'HMIcH67<;O$a#jGEG@)3w6}(LeJPkVD+JW=7c!592jMt4#)y<f{Byj(C^c~LL_)OSu{Rx<Jgz<FqFZEj*h%PBUL-{cEsOO`tY*-('
    'lv~KfYPWP9mqC1yltO<QbHYF!`PU)u&51br@<+fO{9>^+oXW+!+9B$&Ue@sk8g^F@w<6IJPsCpJ>>Qgs1~VL%RNgQi>uDK@KQ2+;'
    'Y5@t9rvpRb1Ek@Ykzgsr!EWuCP+mm^Q@!Bpa}@k@lqaB)7J}Ip5q2_bk@u4HS}BxF_yK7qHzT6S3;>>7Bf-MQAz+%!qB6@3QMCUd'
    'LP&!2TFX}8-`3Wa`9K~Httw3H=q)Jpm^R{iF|)uV_yvQpTtLAmz2skr3$Q0b#~>aN%i}35^kQ8{l!dC0LE?}UChutiu{dIamx6dg'
    '#Ou)N#zs(7Y-fS&qC;W?WZ;V6jN&p&(U25Qe58A$jZ|@-Ef<2^5CbDnrJ;nbr)LW-E@o%@!SBp~939}3C^g6>GXg~=8|3rYWP^+7'
    '+UO-FxY3_%DL^OjS(2tQ07`}JVBQkZ^<|2yjLz1@Wh6w08wxrQ3K%hh%HlDy+B*d;U5L67$hi@m9>q$yvcR}E*Lw_ACh%*ku4guA'
    'jK_1P1Vq1yDRH`p&S*g_lCv~9O=1ish^oRWYEOqJDB3&%_Dn~c)0D<!3S*-789LNI#qnhTVSTvT3s6M@F(TUJ8&fnO&TGiaAX<v@'
    '>oH0#@!nYd3w`l8{!ba}Cv+2F#WW*b7zG2YP)ut&G|)I;)su1%8>H!oxKvuIjPbK(^Ps=t>6K|U=`r{LHxeVce;C2GVWf5o(0h}A'
    'kkvBeJGq*S-3TirgEmwko`3mNhflm(o-C4?(s~Sao9qb)S!&$(XXjZmGkpePHbXh!vPu&nxs?<+7IN;LB|nR2xS1R~iOtXm6UXx@'
    '3?nsJ3|L18EwM&1cjHcPcmtyB0%M|(-Xb$lLmhdfYOoda17O@Ogvr77(MZ-CdhA$i<MN@QZ7C<ZHZbOJytV=^u^i;;D?tyZHFFU|'
    '4w=&cH+WF;AIo?dj~OuNjY87NDP}X;XB<J@;aw57ivy61NTzeM7x}(Se_aL7b>F%)5wresuszhKc%J+WOFlQpoi6y?y>qXV*NPU='
    '?etBfXmYx#s*?Nw*?1D`+Kr*ofEHvxfWDB1lf73#;bS+>UdTaCE^?y+48Rp0;Nci&c$zw@g<UxOplEKWtFSFN7YY_BC315t4ML#1'
    'EULYmpI52NVv!UrO|dh?_1323b&Na3?4-z0FtBTNFG3p2Lw0c)<!1c0u60q*V6nvAJdC>7%!}c@P|`++2Bqim4D9TFknHwmnTq}W'
    'd`jg8n)SuP_m#0H*TcBo2o*F5SoNP%kY~M{c6QPfwXrL$;0;2~*iS+}FSaRAo@Bx$wvl^UfC{bYRr$fNwRNqmub*b-BNm4(7YA8M'
    '?UUOPu`0A;BM8RgGWO$wH13WGGbC?+div8u*_JBP7ASWK?s>@TV4m`;n869*+29d4$u0(H0(!W$B~*?=D6T4>mt}4cl5>Jop=4f;'
    'abHCn7s1P)-l{#rEOIvDHF;?tYh+8Rw~Z{l587FrPAW;DZ3B!L7)h2|5cs7d0upAY_A3g&ByVp1sBizhGu`QZd*h#a_PxFB81g2y'
    'v^wh8D#G%&r_y1yH|WY2tg9Mm#l|S@Lx<9yG@<d>K?Ajg*5<L4uUWY>ZESerG>o-6G%d@q3k#e$NTPym@qYUdV`V>RJf+XV{!Iti'
    'SlhQCmeCmt_)a@uQPl@^A=I%Pv`{>5%Qo<l#-Y-HYnw%D!xFl$aUrwkLceWj`_bxc6L4SC(zy4JC0be=FgQF6JE$`V&8x~}%ae|6'
    '9o`K)EY$$cX-ue@aEOz37ntRWT7vneE6`PrUJ9*%k{za$EN3spkLmcRV14wuj)NC5e3uS*fr)!qR6~VAR}7cy;a#~Ig@?+MW^M-H'
    'G!>I=gj|EC*%EZ`DnRI7P8Ku(mzBySm|iPT!97uU<cZp-0)~g$*7HrPPuIJ}YTlU}$2iki>@SLv+qaB^y;-@87K>|Zvq)!&wJqbN'
    ';dr?^7h562DEXHdw<dWkMi&f0r49{^ca~<A&F!=T`qr4+IWbuX*y{r}EUx2V9WWUUAi^?{(N|oZF>T+5M`PX-E-Ftgm$`}9DTXbB'
    'doD>kbrXKbe(diE0(4`I9Avc6X&89p-9x81V}@h8X9IFfb9Nn_wHvm`9CPCy95j$5Hk_7%Iny%;)L|{?do!?5qrW`U;Q=#3Fh+o('
    'qoC7MXq#5q^hLBgc1FGmHI4%9l=1!4)t)9rbh04#J{^>w#q*`;C&m<@U%_w;Vx0W7I;0?$Hyzk{oSdDP!2ssvEP^BSGIuumJamJA'
    'XzC<Kqf&Veb6oeQ7)%T4Rs0iVxE|I8t}-&D<Cmt>CUu0#7F4EKlSfEt-VP0=lw)Gj6bsqBpy*CISV{marr2qYi#)tLL*4*shaSrK'
    'gWy8oDM;FScf_n1PH?0ck9NXplP&r=?zoP;HQf}N_sdu~{u0yf7<ma7Y6;yoM?uqgY_)Qikzea{na&jV3GHGbx__EkaUrb^AM)~G'
    '1jR3*?M7ATMV6bqidJg(=V^gWjN({tDpYX5t{%6<M1W{?#mR{(mQGeudL+%nCn;;Ksm)-jbTQlc$Oc%VH04dVW^qg4J2u_TDqfkM'
    '4mk->IShTS!G=>!&F7F>W{Q7?SOa-Pi<v%S8ffHQo-i;-4Bfn5jer7G0Jg<%XfLphv1%MOE?c9vVE5as&5Gg%IeAMmas~Nl0&A9z'
    'E)A4E{#;uVm3T58Lavp(N`PZ}C@>5`4{jK#kS3`ZKxhe^>etrcu~EO$%qbQnof8k$dd0CWc^;`4$z#Z4!09}s^gyHI;D=>N8b%El'
    'H4LF3oF^v<U{x*?Fl#TaDGp{<8lXhIqRf{vCsDB!yUwUEN&qKLf?tehpG?DUn>2kSyX07WUAC)_9*%g;UNBXX{v0imxuN+8<)Mzn'
    'I|yaGfZ#C?lqSxrB2Ua=w-l}9EX~Ahk~^mNM#!lU28E$_!oCfTz9b}EQd3=30<>rpAD$yi7T#90%oT0t)CQ1@=zwVzTi)pE_75PP'
    'W1~D?CM`W@lhaZ^f0mZyz#V#B!Rl@o^ELrWe5me>spoSv_fBR;k+_O$iloxX#?N0h46+9gc|sW7((k09XN@GWBcgjnNo)kqz!am0'
    'p4GlrBS6z#>;3|<c2|+ueSja*i296Vv~ZFaO3i^eT_1#yC3J9$sHi=&b{sN-v)#6B>|+O~>L~K@p^Em-Wg<1(_-_9&PMZ!5EIf2o'
    'gKWFB-^8WYV=EYLYp2;`yS3xEtqTFM!AIRq3-m>_S#b^B0;+CjWCde&8P`T(Q0wSLDG&1r)gvj+-AHH|<jn^z)c#=Stii8-tc@Pb'
    'BAVPF1gf)5&BIW~TWDVMAwxscmF?Vt$hev-_s_t+j;N^xeKPiguehlRdR>ba7p(9Ej;Vb9$&b!%GMvfa&`QU~O=wdDtPI56+S&?l'
    'ov~nEn<wHxDbr8Hjjd~8r)^@xI3Dubp>bDgx5_3T*TXnq(<(D8!Fli-_zsKLV<9W>Hy!y}Gu`zoHRfE9<ZH{R-Nx^rYfGz*&%$I!'
    'R7HL^Gj&-l`ib3P+uM#!Ew_v7mx<_X0VbA{^Pt9krO0pKaOPAdu(^9G^JdKc74UkCgtgfRigVX&wQ>21%~&^cb>MH+P!o5P^kqB}'
    'L6#a~o@LEuk!rXL;=a7T<?#AT^Qe(z@gv#_f9k^F9wF|WC3YD6#<Kj&u{VXnuxfm>>=>;kGd>qbRRf2Ixxe)2SohF%9U(nhi5sFH'
    'bXy1R=y5NLb}-B$13`adK4#mntC)L2K|S!))k6-a_~g2l#xgSOu|I7~i{-wL<;%6GY5{rVLbVd)V4iQo?$tGn!LSVIMkCl6aG49n'
    'd}0jC6yv$SxU2oB$tuL$7U|y-8bK*l2#FqgC%T%=#QY1GBW;Eq5zd%gK}sLe^)F?T^SA^%FqmV<ji)tKu7J+6X6x&hHCi5tFD-2B'
    'J2JaU8_py2g{2LQ)c}B`F&y@e1d}S&dibRTkc!EznDuiBAD=q?Wn_<g=d54!v`lY2%k3U@?J(yV{`ztv;7|KseCk&h?slE?6cx<r'
    '7Ej^WRh{zE*wQ|}iI>-z{SN7F?*HxUH}x@ml8S|`9N6JuTTb|ZXU13KQ8|k%w=p;MpP!O5vpOnYNR7+5aC)S>Z^VSRp>&cK?a{*?'
    'u>$z}rOLVqsD3;mryE({sx#!$MhLgU7{O=2-YANqG_y_<_S`R;5y!BIL1Y`8=o8gGSmq!`HFCzX=bB5k1~hramKxmd#46|U#bcnv'
    'H95#nfFMhZ+_~12I2%%wUSCDm<6%esaR-syY&pBSE2_wY50okw@7GCAIY?KO2%yo#wxT+46P3VJ3$QaQC<fh>10^AdWb2g?0dTKk'
    '4pQb}jn*~|kkcg>3}Zv9`DcxSrbU10qr<F6kLje#Oj>oB8|X7P)M-}KYcT!Ym)30l3=H2-x1nQ6oNj~Bn9^@#2QIE?t!J%|*v|Oo'
    'Zb=r7&m}2OOyMoBWDDkKLxou4V2rAy&idRLJb|#Sbx?=})J7uw<E0Ut5aS5+cJGg$hdQF6HIRmZ;-d?miDM|Cj;uBKCCF4sr>h2Z'
    'X=3;><gCtg1g$5iN1@j|stU>*e;~W&q#?T)?5*kaPUR~m2w$~{$rw=z9Pc`)E;+d&mZ$aFJWuARz&SuRY+!lPAJ*N_>w@br!gN@h'
    '4)@)@VAonJ)-Xl;4X8srZanF1A}im`laRMhEWNpcLUz+CgyR^yghh@~`83i)p2G!bTE;V(d<yF5fla<da7K7ulE&*Bs^CXBi$v%h'
    '+hC5nj-)(5svV@n2u(Yh(N5;Unrl?#(nLM`8)gI<kH>ag7(A{5dN32(0uqc~Q#(eOSamK|rmr<`oNh>d!{+{A@iro4CWJS{=LCZg'
    'j#=Y{I(-nT?lPhztiK&n-T;8;J$Y5dYh#`lQH5>`+7=bc!^7NjZ%|umF)uZIfs=Y{&_s=)7{E2t0wI23TC{pLYj=ud=+MU!#tB)#'
    'd8Z@JE>^k+#7J?t|JQ+$-w|;NABVle)w%qM0=St3azeoQ?)tNzt%Cx7dob<-9V);%mNn3TfZJ4n&GZ+bLFc8@O6mv)Sko-s!c1P;'
    'aeKPZ!#evR*m<O91RYg5MUUVYrWpMcTBkR{4S4(;_;nwC-GN^p;nySh1?t#HW=yba-h(&)1;36%U&3sal?&5~R{d(g+sNDrrzdey'
    '&ZI@;1e|pYL43{Eah+H4a55!xg}C}0?h%(MzYR7C2J*fXYq<w;QQy5IGy^&~EFfP+Y3aDP0rp8unPJUr<ntI7?bt|o?j{Da*iaMz'
    'Q%)BK+<H729UT4gY2!Ed?|ghDh7d2v{jXz>h=wca3?}c|PUts1;tgeWf*okWcScm+r1y9d4vqW|WHdF^7A7GbdkBLL63MK*lvb54'
    '{xGxQnW=G4wXDc>4c7LCw$LJ0gC3pffL!G*Fwd`{%7k};Qfe)<T?saa^GrgYn^(t%>jNY8)F*VzG{$t#J={^BRjJBV9x=!vmZU{8'
    'kG0(F%vlr9>8W5(h#)+}hFDgH{tQ9p(wd8Y2_2eDuc7o4-~6PMXMd^f%5>^0IthdxJjcWSFii_eAX-F1-xd<{EQ70kVfrRk%H_Aw'
    'Nuj(lLPMFwb1o5Jz=qz8I1BcuKGbE2ziN#gj`X!=I5O}5&~$zhHPzh(@){{8&&R{Jdp|s4@_De^i^4r^B2OU+fvfxbtEMqb=a_**'
    'wuoaZ8N{&>On<C0io>Bd=tM=GvAw;4xr=QfSw<)t=`^~rd8?2VOm&gXA?@_sIP9dK7W;r2sijX2eHrkYOvaSI#-Uw(*CH0MfN6*L'
    'w3Y+!#hFaIh6-K7*x+Ee&1r(Um)_hJBNVS7`lcxQ2E$3S7p&3$(r)!K4vp~_U8!-hRetNFjJpWH<uK|@Z!Ok<AM0Ch*5iGUw<a?O'
    'c&6}5^DStV$k}Em!2#MLG{F*(fyEw6RjY36I=WbB4N6^`Yq6`N1n<VIuz0)o$95#j=xp6MILy$c+IlCAZ@jsImIs${?(kigTHI4r'
    'h5Sz1byuT+bwc@>UUHYTU{+18JPTx^9OIrvODlEmktS+~+hOo<7Yd8t;rA3Czo$R@UwRhl&;IFGN2N-*HMPe@;^^kGZbMW`E%tiI'
    'ZkZY?x?_@sdZ>88cX+qT%MdLt&!dyLOlHuvROmyw_*mZ)h@r0}=kDe9t?=px)2B6L^e`r+x-7^hf_W8?{noz&q0D*auAt*Y`d6T>'
    'oVxP%7Hc~40(fncvZKo3lT{bd-?O}F!JybFUSwH%${oyq{F%pBR6P@$b`T!p&>l`PavFk7nR3{1^%5;f*G9Cja?)r-4c1LmIavnC'
    'c_X6bux-{Tg05}aG|Dm<lYzZv4Zp}3FvM?`Mcg87EW*wjDErrCAytb=qC%z2g{1RJ(kL)lW$|l~muPipQf{dLKlN|eHW9m_Z8;iE'
    '>g9m&8%bcp7V4|std0Eq-as}JRt<+nYu#0lI~+Z4d8YCr@&+0MKd84n1j{^G1O30o)oktK<J;AJEi$T$`RMj{!97^z>(P6p-5)d`'
    '-NfH*o6u#ez+2HA7Slo{?W6Kmz8!;|=2=WPSE|%!`mL?NYXrBjGh$-YYOL<e1Ap8CvkYZb(%TVMSND&N4BNeBiarSLBRpxg2#$>C'
    '8oE>uuZ$Iv4X6(OimNPuq*x;}4;}(Lyi2q2t_jHMLEUUH@>Rhj8EBlwa|)6|vhUDY(lW^dwD;!8^XG8d)Jikl%@kONy7=dSR))Ls'
    'Kw1q$#4l_#eN{zqbi?)y%)c!;O#&nh?iIL3kn!!`rX0V6_wi(O^a&it|B7_(Vo_GnC3Pl@Ubb32-1|0N6V`a|47pn`9@?W=ZFWp2'
    'gu`AB>|Be>Q*NVzDyI10Q!YIwrAJ}E<hgJth!g?QRwos}Ru~_xX7gyado-R;S<on~686?KNNOCyJ7HHuoW-SDD=aa*EY$YU^^(@>'
    '#j1M(lQZx5e3k|huFp{Ypqk~r@-8u5mKlTg4uJ*kHEs;@9y@~C2)E1<k1y1ZPMd#s#Tokrw}V~h_6;|JYOSs8CPb+fSBdD1yn4OX'
    'h^7-K{niX~iwH2}-A)txPGY<c%AQdS*HtB*5cb*mGJOxhCkIDe7b_?J9r|-FHX`m-tL%O=yP#93m|gfn%YE#SvCb`7@YXV4HLn-f'
    'Of07I7eEJ`yF+n%ah9pbLJHr4kj41ovb?s>48SEYTqftu9b+`LVh@8IJ7u&EW5?QrC|b!YZmg;l69*?#KS&TGhvQlDsy;iBBnl4!'
    'aZn?sx6r&E)c~r>n^iBic6jvLQKpgu2ZMT>4std0aA|@G$ko~VIvUV9<)ztO>JWO_B|B>A4u6R&&8%_!p@f)z!h2}1*%4$^o~Dpe'
    '5(8m(Sz8Y%8lh*o-)=S-Dd)keW}}Af9d=JYx8n6Ov~P5rA@mtw*2^{gQHl0(<}whxOGWR>Wg3<7;(CN4w+?&6)8H2;$=Nbn7EDTl'
    '4Gtn&d6Gh1Du&?ndk@@&gc(3qUz6(r^iZcdb}$XG+F^4{u*<qOxeVs@=!Mb-K*KZfw`ek(P!O1d{2pb?tzP$d*o9p6IEam-V6y$6'
    'qqGQ%+BQaO#sDKVWsETl3I{3v5JB)<!NucoEYLbs9GotM-Dq)h`vz^J@2G6F49~`j<FwHPuOl1}2)PR}FGmnc3uSW`I@;LMpGlzs'
    '4gvC^iZy8xmMlURBv9$PEhu)ta1It<LpPCX?HiPZq}hhy`0rVg4hZIOL|F5xE_d4_Dz=R(u%WxHF&;pY$cebrlu7eV+vW$@eRC^x'
    'kH^VP?It%5G(0+oz-o1veR$Kh&))^J8{0b%e*3%MfBT2;_<g!YB8Uu_oe$Z?K`ZAT8|=6H)3vM4CLU`$Xk0B*A5A4eo8u|lovrWn'
    '9pm;2$#lBz!gUjnpWLma?n35UB=IehcQwmeA1-$%YljKjI%!)~h^EQACI{=fjW4}<L*t98!^jN`j}&VS%4Ey}Ez8TlefnRaPyZ$y'
    '*V(P_yMwwzlxVw4-)kVbng55iv(>f~b0goyR_St))Z06bC*#2hcumLI=Q~8?c4Hlnd3Z!_(>lRy+8=48^yY*6U>WG_%f%{51Rds0'
    'Y0castqdfLq^)7S4AYY_By}G8EE>H;8_#f^`E3P0TH&bBN<D7swZ#-(MrcSzwA%RFXWp~SyoXO3mZ0)KmKn&;DvQql;CJIpusow_'
    '-gqC)G5M(uRGozvLKbg-31*8p$`{u<FdPyyr4E#ZCov@HM8oRE*o@<WZE5Spk1lQM<I7@ei|IcV@^}W;yzN|2O2s;f@w|+3R8y*S'
    'n?kWzEaw!-<mP8GTrG!pZ62Y#Rb6~7RY^-vT*1?#O5p(emUO=opqmTW6j8PHt{4#7h7#2{`Ne{PXf+xs_*Of$xb`mGB<bXBTTu4j'
    'JlT7-KYhLb>c!rZeaQ3k2CfvWtA*Pk<&^;gv<5DWs^=fJ|6sg1(cXM#yeYLe-y3hx>c_uIwMu)&o1e8eKNxRLwKq?UH@WuasqrSR'
    '-|U#sg8I#aZ3}Ifu+=B))nWDO(0KKYg!hf{^kv=3cfU8@OzSs$X8SLyH@E^C?_L@2Dw=+>hW^P<PxtLH|3FnA=-`(0?05RJcl7K#'
    '8#K2#>GOrwDQ4EJS7{;H!5B1G_hI2UAL38{<WpXkmRJJVXv9_AUEN$>ttJoXvRqJPiWRc_hoPm~><p_nt=OyFjE(p{a1?cc&Va{d'
    'SmlK=-_u~xNQJ{zyjX)|(@p?!;!uJ)-+xolJQ{`(3QI9kyORUTSNULeel+Z#^uaPq>d;ZDcyOv_pHl(wSPcz|HOT`^wu8n)#rF-)'
    'J!2>OzMkf_d3EoHCr|gEMJF>M(ZWfyX}9Cq17w;lLv!wBpl0kBu>f-ka!X!9B^2R%klg)4G#8TdB3h`xb=RKJtu6SG^c)!^8;&|y'
    'w2==XRgL#t;3(MncG!i1XXp6<Kn=TaD=YZiXv$TxptQsX^id<_-o0HXZLt%7CiXkLOY9>$mS$I};=MY%RHvx9hQ1j4-bRJu^C}bm'
    'bF;3#;B#cN3V;Ao#?+VFjoIJj!-cvrPJfQ6Ii(g<v`eQ9VhF?^TffR2T``cyDBNvsy82t)^c{bQMCbT`wlIpe2#A&#u(&N!Kx0au'
    'O{#Hj8Wzbfr|83l#c<<1vR#!oO|v^;8ooNKnX=;8P->%&6+&emxvo;$I_xn}1y$N#(U|rKvfmDa&yoN3mL|Jr!n;<n=2_q9Unp;w'
    'Caw2!zl!B}l|{|W?YgSf7D9055U-`*#Z*~3Wkoy1sC6{cOsvP;xT#Vj!dEC7j_5Ss<8aL74}2fTmq95sgZC=zl}T-hNz}n)YbMil'
    'EY4`j1#9%2?aFv97Ej$MS5+|1Z8k<)%dP`j|BUm@FmVIYlC-3Vqv=_@5~-3yIy}~}%x9LjL&G=d5GfPsv0?N@!@tr)Ze&O4nxBw4'
    'cH?cU>yaBXWTRC^wuPL6eL?C@lh8a=+!%<WA-LH+>vOlQ*k&+ThM1o><gPjd85AtTP{^j1jx{9H9X&?)zU_1015=fS%NKLR0BpGp'
    'p<$zC>n*nvHr~}sXzKR0#8(>_<?C%yFEL>z!2v1aOfD}EH|0&{9GAoPvFYNIfC=37{E|To-G{v%jgiZPkQC}3La}(9F6lVvNd__*'
    '^8bnnVBQa63HZOmZHl6`lZ5Utl$QoV{QVg2C<TIpGgASBOq_Sty}$grHkY@%PwSoq_E)En<7D#eN)L`Ys>b~e&31}Q=w|%&nxm)>'
    'y`y(J58?WTa_vLfG_=1$OMz%WlOk)k8fd4QN%q^x9&RG}pTT08U0~9Bj3^e}E3&j0F)*s!IHbOZQ@D`Gi1UDL3SwG}gXiMo&-F!{'
    'NvUq7?U#$}&T7`UmGffY?HsFS4BY9S45lI5+HK^Ck(!P-SIk-t^EZrIci+QpjPDx8*h`=_<dSL4Wd~UV)<5?lifw||#gjrtyK6Cs'
    '?_NI#1@J0fEVe}D3*&OJ&brwbPKWfL-#niD*Kc+=|6?>A-}%4$hlk-{cyM&jf12oC_}PLBnoI*tb~V8VQ}QPj1BVm38QN}=6p9VO'
    'xP{Zk3}xgZPK|Y65$a4fD=!FQGOU{X(AxAlQ(GU-bx&__0=q%&eFN9odC{cwS|J7xhHVP=%25TkwNALh&xH>>=n_59+{itH3T<l-'
    'j;ESsc9g&a3J@4}%rI5v*PaU};Krl^0|<)YSoBVO7=+96bn83gA~(9b>s^{afu~puM*uD=5--=Pv4Lg^w}lPm<?bDqO>G<H`VHO+'
    '?kr$sEA0E-Xde^O6B(SChHjxyJ@A)FJCuPy#<nsPxTuw(2W+|T1FPKkRyjeRXt^lsV&TdbjIjCI$_Fa!E%$8TT4LIIA3jk+*Ce9p'
    'CU4rAc7Q!QXJq_gdUq7ug_S1G?@j_S>&c)-H|ha%gLNx7%cBdyz@S*YcmY9yu$>lPu%f(nFOO$Sv0#a9lbC=rbhB<y0my)|0pH~1'
    'V%pDSvKzd4`+9%xN4ifd0Q*leOUml%(#K*_T959lD*G>=0$8UGf~7MwDTF5Jx18RG8V*RTQC(<z-?}4KgZ0=2R==EP>TDOBNtjkL'
    'R{)2C{LkKt=X-DbuRlT(*2_3A6R{-H9b!}Ti3y}X23l+K%#dtz__ztA0j8;-7rxnXeK`B{$H1c>#%S%<+wR>sLg>=AUJ#kOhM_h6'
    'cJGhD-peQd{nP8mq7Hq6hmUJgsc}<P)YHWxCMRyymiC0Mf3CW$!$2TSHJk>tW-IPg#Jvy;w3zW)OLeunC9N8M*J@dCWi9S5y<nhS'
    'f~U`};r;r`IGozdY$C8;2%9x361TuaMPA@HMNItTJ{bII|F7+n`*G7u8{o}<oq!DQ`@t9_F-Jjl?b(Z;{$dfi0WAXt-HA*Pkep4Z'
    'Ff|+cZ(_xDKsK&17|!XBaDQU`{js8C{e;M_vtVEn!?>rhjTRC_e^M9~+bE$>(g|U<yec68+_UGe-@JueM?o>v*4s(&i@C;rVwXTD'
    'R;_^c0{DqtXD8I=pyuzPxh?=q6v>)&l;Vk(3(OUp9BVTpOej`lsavikv1+*wKtpf?&~>9Nar$HncxY<{5Vpkch4Lpx_V>W!le-9b'
    'oB!lU>AI*FYJ&uA8t-)vnZELT@~l#Tk5=M_L^VXFukt5brc?#nAd>J|!;}G8^@$g4>w|unPN&ggF`a^iD13!G47ePeKH(lcJc44U'
    'd3F(uW8B;e*#);9|0s6h@f`LvSWcCpJAhT8`&HGS;TCA;aY5Dq?fGFkgY4gdhQh#VN^RmVqoS}YOsY$*6Ij!)@}wlYLba#bqCM3d'
    'E)u6b6>PsE^n4{}=cU~G1!Yvchp1NtP+G^&U|V(px5cZgtyM@K6@0q?Z13HRw^K1D_G!U8bj<ONar*EMK84)C6S%5toaJYu2iw~Z'
    'CLwoNa4IIOST&}OF@r)>mU%8Pnj*2CG+S5%uLJuz7L*XWC|jcTGlJdlmrr(njxs78iz2=OvkdzJt5h}xAo-M*(<$0_^#0A0;xa3^'
    'TV`L!>Jo4Q7nNn6oGbyC0fYp?DR^vQE00gbfTX5xwFP&DBGIG92Yn$#PidOHKReHoS!~@P@&tV*n11g1GFD-RaCdrumB(%Z8gsDt'
    'q_Nd)!GNC64q}gbU4zSe<1`CQ%{NV!cI>S`RM(9xIYsXaR0C^^9{>bh7V09Dfs5Qo*7b$fu?WbAMiyllNHAq-<7kfFA0=mfP2(jy'
    ';?~f61!m&zouVtj^K1rTw5Q8lyv@ISM-9iR)zco*jk5ylX0kPy#|UI!6B*T7qnS)&YDbn<e4ujzu8dN2A~~?AHuAV;>mDI|U_^UM'
    'n!iB+Z=n7@@*S2O>vnp2(vVm|h~^A3)9$L0^wmm~`6`Dn?zm=QWSnvP(&CJdxyop~;!LMT01c##(uympF!ZtGv?M0R1%>Eq-cUUX'
    'p3167UV7$Ik49iWonwI^XS_C7aD1d|C1wp{>`_WOgYO&)&;okx@wd$Pl5LEh5#w~s!a;r}qU|n9^`V{IxdX3Q8i47g#zC*fT09^6'
    'Dw>Q|Pf;5qj=wzK3|-7ym=M<uT?XyJm)C-LLa(h4N5IL#IzgZ(pSsSYvSK5{86tz79%=~tOpj(xUxja*nN@1VBZyzqf`G+xDK?|k'
    'Rd|Ib2ZWb$^=uw`&zb3)9az>zxVUwUVtQDge1WFiJ9nBc*>lJ@PUda7Lyh9zVEpz)#X1{cE*!TiNGR%F4*0Gy@VoG9c*~-rs#3W^'
    '8bpM?fY<4}<XS#niRi{^E@oJ_wcLUtHr;Vv*33@?YA%C&#0DC%I-O^o*6H4&_vqr!r}ywOr2o2Ci8|*1PNiV?kgw~VMKx+xk~C|2'
    'RV>kQa#a&ceOQ+=x2g_jPcUbH#EyljkGb7s6tut|z)_2aW^9Jk>Vg;6=*bB?%2=0dQc7KBm!8-KYiHF-C8;$XOC50+N7gQN6Qh$)'
    'FEPeywOJ#0fMyF_`?(v0U}9`K3u1J{Z#%i+;;x?&pD$rT!2o0Qh;bvYErXco(u?TtSw4are((lWsv-BtOee88L~ifgUXPL#4uM5w'
    '0y&|mQ%X7y6lr(H_vz>v=9UzzYFoPa4y52X(Mt~u7qXZ`?43gIU2&uOG)^0l<>hiJ5tPRIw?Xupf$C!!Dtc9-z8=zQ{Wze%M}inc'
    '6<6;1du`Z*^zj-wHOI5;^19{L#RhPu9Kw**__`Vweaq}xzo4WHSnV*14uM4VBW`bwFWQV+ouZ^v{7!X>eLaCtJUA<)h%eL-0A=^f'
    'ib3MwwFW@>E3w#`K~Q}gw*sL2b<6-LDrW{kwFE%vq`FZMl-BJYfly}i{eq#47JCIm+3KC9kk|@`tG!?`tbzMJ#-LJ-eOGA1CX_sr'
    'vOlIH&KvIQLxui`$i6GH-Ettvj@F_L@4<EHH`$X&MHk`d8%%j;XV2YcS5=o;0_Zk(_F`XH6WI%YecL`E!{tY}5=%vF+iU*mM#`Rs'
    'tR6c;gFJ1Di_<xE4Xe*X*S&XgEV}ovXCLdaZdUnvb#c|f>(kF3eQfF9iX7U19D5E+JNtnu9-X!9x6EsWiOh}ackAx0F56wv^Q-Lc'
    'Q8e@%^v!5m=MEF1KS?1U(rRkGKI4W>6UL|9ZxW?@B|DH1nTi{7kl9PhH`Yed4UU#@Ww1I+he*J!-*-n9d75FoTEtPIa^r>PWqCRI'
    '=9|lF70mO^Rq{Uh2KKpv)!xWfgjA8~q0hlAcAYKrAQP&N(1*r{cbV*Lwfx}y@l9)1lRb%FvYDmrqOu$g<XnV8aL~3MHSPvAcW+WB'
    ')X{{{51_K_LvWi{5H<G5FJdZNw`^bY9FXL}aUNAYY;u0^S$f#b9_N^Li9zvvosK+lqFc)>^hHEB<P@QDlm!Sc8L7ErXtGCBf@zJt'
    'Nb^;$UKYzmy&^QoZyT^wh^79_11@?3YeZ9V9*$BI%jrvB+r5aKL7wia*j3sD-CN;x-*vPX`*oscV!LEar$!E3ao(<Z?)qs*J5MBF'
    '18evuwHf@2SI~2lx|x_i(mwaI&{A*fD<q`~bS6r^k9~BcYwY}M$(s1Hbqn&DIkZXMG{>p*;L$ePu7_Q_lJ+w(?CO;5%Cd5!qisCY'
    '`q;h~*$DQ*MObB=#oOv-N+lo^EX5JRg46eD-IfoW)OU@PF1;47LA`nr=|({qt}qB|Td9hMeH;!{!^)o0tqUQR3s+JO6bN9cu!An<'
    '4_WH7hrCzFJrATz5Fb`cZh>xjz+W1InM5a~TQtT7wK$77hrM&q^@gWhd7~^R`W$O)yP{kNu&5xQ_TKu%Fkvxl#hJ&J(<EB<P@R3^'
    'Y&4q%d=$tBbMFGs95luCa_Bu|;EhG-nk%AxS@bN31_E5PhSzA_LdhFNHFgmVw2Ie`mMWn<vhcyy&QW{PqlW}U^zKoUOlX?+Jz~q{'
    'P^=P<)^)ki=CJjK7f(LtYSWQ<C!XB5@BjK{HO~-#iq)k5Gwe{;BLKWq`Mgq~qfzE&qM*a9?mY?E$<}omG_A#*GClYl+<mh>G{WhZ'
    '@u3M+tBT<0@Lx(lP>28u!!~R=JUJPnCh&TN$E}D3vx8_6>nRX??)P<Q3kF{Qddh-|xA@vM1!)radK3lU1VujSG)3zv^sAesLJEC_'
    'Q<SyCtUf^*Tvo)R>#XgDsxgy{5UXx^jT#r=_S{BI)%pBJO*NPtM@)xql;;THDX@_Fm~N$)@-WZl%b9kQ62yd_WaT-FKy}9rn|=r^'
    'bfSE;z!d694p(}{`K1_EOxH>#ym@kpxeC;AI7-BR%(Qk)nb-w~mBDd)M~@Y}vp9`&%$JY~3?Lh(lJan?jSv{uX&HSOjy*wfUx(?0'
    'p~nCbY7FROHd~{Bs&N5utoYPjT|Rj!>muZij#~iR?Cs{yR`v<CSii9mFA=MPcDpJG+>u3j8QPINs(2>I*GE%8aIK+tKCQPWb^Lw^'
    'EefCR@$nO2g=6xj7;SQ@b@NT)Ea<d6T1SK`2gb@Xq+O$6Q0=5s)RDXYA||Is8P>S*Ywxvh2sO>nrMW4pMnRYH?mgCx8@`UC-a|uc'
    '#b6~>jJ>$4V}oCGkFd%R-)xxOlhQo~dWEe)3oc)1qtFYhTi-Tx<5vBw^$Pv#WfPTs>AKtZZ-pw8rZ1zZZ&T8q(bQLy&1mW?>}E9e'
    'ZYx&Y_OL_z6&O7YJOG1swccI>SJLTgp8B^+-`nihpwWN2fkuBL9lnvKD=9ur3Q!CC^jIL<EZsfV#TE|g6nf_|Zr^NKY~Mt5plJ_!'
    '5?0;)2RGbEe8m=NcWl2pWplkl-_;(yR^{@`o1L4{_}uCvGY|XejciX^(QC<_;-)TfYRl_|CZ21YUCWPgU;%?51Df$wn{Y1-<h;nL'
    'n_={<%TMGR$h)jQuatS&lVUl=8^GKI%SKz>QY@<~lkO>rDP~k9b+HrcvS+S0f~R?QiRNx2VW&4StCpkJ&QIx0S4YLIG)2!bvlfKb'
    'ihmbbUMG$!g6QWcSwts`__4zomYmZuQ47M*&f4nfxk}oaXIV)hnR+VWPRaAw<{MJ{NY1QMCJh{1L04SFHyf;G!b`>qv_yr8p5;tM'
    'NaJkPpjM^rGi$4nMFZDD8X1$F7Ry|EkThf=iZ)78K-uD=8xNe3J<1@btNEJ~TvOJgfJRg!cB<j;O}109pRU&&-mSg;k?4__KUG05'
    'B;pQ6H1jMaw#2;{O0su_hAwyPA#Gr2D<$u0EN#qYt+tF8H~0)^SiQFRsG{cs?u8X2ksVPsk2!K_*(D&68-$311OJ0xi=^i3<PWQH'
    'a&<VIx=CLhMN^j2k7>(ZdNXdClS5z6-4oUkbfPtrraB$L@U~C%N+b{H?~%K$sMQ&VIxUo8&znqqlv|BzZjLeu?q2?%WIGA68D;GT'
    'e_<Emaby{Hyw|yih2WhVO*W1Owk0ovnC5YjEq;#kfyv%2+D5Gs+U(6uZ_+YpE>Yj?`{UgfoO5NJ8d5gbK216P%`Pn|EuC+OM$;nj'
    'u(Qz7=|!?fwlML`6jqE-&H>^BBPWD;h`8~rvX%)!_Ct>SOFVN!z-3+=`l3!p4IPPJR~+C$D!sDD`)n+@^u#{<tIC;Yf4fKlZpsNX'
    'X;8Y3l)-Smv7%md9Wkx+TE|VIN+U-iUvH{m;Ix`FbO)S;R0pPyn<rbJ=HAz9){k#vI8nHnH*1q+m{&<HFF7X|h=C2$jG;Tw;WQGe'
    'wxtM>F>fLV_HJhsY*;&FTGe9CLbq_RA;`XJ29|QVKmTeKf934kz^j%a)@Id>_wn_#gLZ}JmhlCcpI9wDt;j!g6WLTXlT@1={-idx'
    'T1EY%_Q+48yJ+|U>X7HA*3-bKCO}ohXmH9vSIjF~m}xEhYm=hx`++I~gIU9DlOqFFZKPGw<;Shd39{X#VrRUZm6>b4ql)1VQ4v3>'
    'i>ZUq;hX4`eg15@Sa8qZrG=+P%QLbV9;QB<VS_nPey&dn7USq-HVWo~Q_2LcVLuVQ`}TL@Z;}daE=fj$N`euuixFOTWmpJJjJnws'
    'E$UU~MNHSKQD5J*;=7CGqD;6Foo`H2Rpa?IJNdilKYQs}b$MJ<A+%&qWxy?=;@mSfkK@Z4-#SISZ5S1_j~LU$iUvweO1kMQ={X@^'
    '`_y4JYfX#YoA?ip4N&TUXrbM}_RU3Ho@etSKo&cRL1sa4F{A_v()em|9nA7rG@!+_5Fx=Y204Op3NM8S+ydiS4y-s27^p&bhBxzN'
    'US$-eeu%09r{tdz9d*V3oV^<wGgU_+3vD!ezetKwY);PN50``C_#!H2=L4(rx}dh$yD<^-;oYhQfitWJ;k_aRs;FDf<Xv_sp3zwj'
    'O^=3_`A6AdJxoy{g(*Aakhj>39gb);5KH)`(QI6qv4=j3u?OKcv#D#JgpSp-CMi93G}~Bh$3D)R(*Ct{SzgI&m3Hn6<Y_g+#&s$H'
    'Y3dbKRia5@x22`Pw`I)4Nn2`*Ahw#%qv)4jsOyR4q$+?mqh@SWo%!<O0(GIPq$fOqR)t#=&_3a7n~lZL@M9{6ryfzUND7#q(4%>s'
    '<DKb67w)S|9{{)`qXB5y0+KD}Q+TX~-Rv+k=nh59YeDR8I8<JPkkl2_Wm@3^3t4?<Yn9j$H95aE&q0vr=D3G6jlp>bSs$w;qKsEb'
    'Ab`8KR7)wZYakX)%%=D%2MX#@qv!vWc8XJZ(}012s|oROYkGYx5mAI`FbN5wZ*i5B=YzWV(4W$?CYJ(nu!vKm?h#+vM;x~|2Q@Sg'
    'tP`<_yziPy5j)+VfZh(@xO;%mktcDKi);rpJMmpptJ>YHB<gCz<*<93(<!R>)2X(~kzKcQvzpoMrVSex4zxF|Sxj!&vXKK{n~IW='
    '_(YacN6?zkm5D}C;jLOX>VPpR01)K%Zv02JZod^@ZA#P{!LD378AL!89aJSffuH7Tv|eSRQ(Tv($|ws2hja5H?T}#}FB(^;wpE>9'
    'snuHFLwzx#oNR?u#v}BY^{cP;dL#mZm&%luH=w9en)#EC`IQ09h%+`WPq7H1U(L`#qbvJKr}Yp>9pk<o5*_e6keS$W%q1=0*N~r#'
    'Sj@C?9`U4>0`LZuZV<+6A+$OqvSvCfu;zY5UN$tP#*lDRrD}UE#)d808n7CeZ_He}qFvQ8`;GrQD$YUq9ySC4Sahxp*7Aj8v$n|7'
    '=*CxDfpdw7Zmjl`8GbA?wMC(t$bK40l-2c2mW^6Y8Rk}+y0ObB$&3I0aXEI|G8udU9=|yUU`HzV1I`e~=^*(4iz+VoFVy+SVp;P='
    'G@t7V_h7atWcpO?DZ>__qpG9XP*fM%<vbBxn%dh;@rpB-v(KG-)7Vn5<vKEz$oAekTbruSa`!e0oFZNVxcj8eWMDl54R8G<Y2J$p'
    's7`^}v0=G?29~2^I9W|m>mxN*nuW5RO5`g4wD>zw7h8-TY;Ql9U~OM&f8L}jdsm~voDf`ILZpyeNfxh(cDjhlGEN!&LMOyUoS(&('
    'c=E<T(2Iuw*f44e4P8Oy(sVb_U7i5vh`Twkji`t&M^xBKw6x%|h%WXz>}YYcY_hV0WvrZl@>uNhKyKEh$G#I-_J&(WvdfOYSe|f$'
    'YID9QrkLGEs_CK!XK|KrIuY=u+EV+yJ<M9%u@<Wf0HJ`G;<K$1bc1?N(HW0<s?UvAhBk7WgwRw?4u2JJB-?B{Mp@MXcVk|}zH_rc'
    '4pJn*<|ZpOjJ3=9{SIY*2CdpV^rEZao`h2-@=>umJKWRf7;u92)yoVh2yU{_n02|Tf_zLyb}sC!$!N?JhZ~a_=BPOlv;&k<o2|Bp'
    'UK`{-3IIF9x-PqVc~fcT`hfaUx?C(g%P_A9w0l-hvTQ-IKj_!1%ZAr+5l-l{m4PWtGxdi2eEK`lek|YG)lQ)-y>qH%X$8`*mYtre'
    'cY3u?4TOSTc?jj%$21ZQ%W9N5phzmXBSMVnQ3E20*Gt_C4^^1j&Ev~OB=|F&!of!UZm=RbgOjM6=0qZmX8Q=I|CT+`Wt}Zg9U-X0'
    'O{bE9(812+$gPa6ZHK%wcH0V>r;cgfv2gn&^hHhxgzp1ksqqJsqfzi+*beYRAAmdGvJe#&ef=^)je_rNDB&cmG$z}zkensxT|WQ-'
    'kdAPO3kD`8RCUJ1<svBu0?hD;tL|HYA<ist1hN{&ZFggX;GkK8%ZP2NEW|dJxDPG3g|OZGyTP~HetKE9AZC?dsar|PBt5O-D0kxD'
    'Zp)_BmP5U~vs-_;UwzW0e^vCpR+QeSQChXJRlWPBt^(0FZ}V$d`O8eK`0wG!<v*55Tm~<rm%(6>h$m0J|K7|8X^D%|MHYPqfuSVV'
    'S1dTjg0f9>45?s^kvUZfj2O4DAs(a})>Wn{jn?O#sN-MLR3!qLla*VolQgQbh}vvl=GT)>mPmafjKv-oqSQi+snu7=_`@u|EQ5Dx'
    '0tNQ57;XxJsDPL23%iLD2&WXXK%gi_x|E^5<hB(;EDI31iLwui#(Ud_UE<))x&_3K4peAyIFF&1C)cIW=vdza4H=amYo*yOmq&@`'
    'fC!>h77lj|RLJxAmg!Hp=;SwO&XAX2LV&h-d~qpbSOv@FF~;Z%$O8+{Fbw}Tc>L<&bsXi74z{<xKeB!?8`mwUaFM0uxmM$`ui!ko'
    'ZYef+JQ4pNye*GD9t4Mn<<TZv=+(pXY?-&fnjmgTx-8>Ijh(=PbUw7Xpg`^La15nS^9a3SRQ~>O_?RtCeYg)b%6~rk-;eZR3X<i~'
    '!Pe%{P(J9;8v$)1OS^p<K8F7v|3?V<MZ^gIe@(KgVv2RF(ijq5-2-j0n+%v{Z7<b^4a<zr@@#ntMtglR0ZxPyAxd2;4nlYo>SKe<'
    'XBEO{Mk&F0RvGccC?TzS>NSi=c*HLZ>gdB5J`4b(5upL6BJ^V}0K{sR;Oh9}VA>tPhekPhe%UNX4~=q)GfkDa{HIVfGA?9Mfl~FH'
    'PHO<&vImoIE!BWjR<Mq%Qp4b3@GTdwqX2K>Zp7Ovbhv`W;x4C@gSwnq7SZI>(4OJd%yP@C@c@h1wpDE&FEEIy;tKeM4+qdpu`Amf'
    '$)Uyv^wIUfJ3Zp{R=wRV{9t!Q4!42SKgHM&ur#|d#AX>9`aq4B<&29js^<oLaOTG-(5W$!j6JGGyo;@xklLj`O|mY#h<sv>68uks'
    'D>zAjbDu70r!X?@EL<@PPU2a#6sverhJ{#<Gvk28t9M&qJ53>WOFMc1O<Vql>m**x@x`r#4)HeOR50y4&f&z2Xt%Rrm<=;(hzV#='
    '@hn%1*U7TFW94%Y#BU`(1#x#KR-qk+KAP{N(P7bS2T!mK%aH-*fSs>}8uCz%A_^SHG^jDhM?@31D>tEy$Jc5!Aa?WpBS}^aAF-;z'
    'boYdec*T|-C&bAuJR22Vz<7%Oimk^nBm0iW%~3cckz}mO=MqWO+`lDJPdfZ-3ZR=3;oow{BX^o&)x3hIh+B^&nmaU<A7(_m2VakK'
    '5$cY`)(^H)t!6gy*@IqVFp(1%<n;O<&AoO-rWM2wosd3$8wC|bj-Z>c@T;m43q3^mGZUUU+c;Yk42~3im&RAqDa7`*u!?5tqZ1|J'
    '6j+dsTTC5GpOFo=(GAVqg@gUo!4L3nOFG^57Wrl<{!r0ZwZzf4$|UFG?3K=z&$8uWj*HklF5~<HuJ($I^GJAJQ0Nd47$K9ft3U|`'
    'B4=T=;uptuJge?fcfu|p5FpeVvVk#i12=CJ9N;|~h2l4FG)c=IZ6-1u?2Vd4uSJhWvHTjyi(ZgE1jY(CZ@4l%_Gr7RbMxjw)9%qS'
    '6u)_+xW4yj70cheSs_1rG%8B3p~*7u(`1>iqnH2a)ysd}yvcq%)Rl#-1;P)tT84&ofV!23XkgV=tJFpilI|12QB^&wNo_ZSH{z3c'
    'bge3B$6~I_^DLE0##F4Wi)-+DiM|BK00}ktV|*kN#;A)c6)b{KWlpj3jW9`FoWvvQ#9R0`>dSvXoWbA35`KR={g3d-$zjrvD2BN}'
    '0TyDV>CiGCHb4mdSElh5Out?@2!qWa{1}e^o+as^F}clPIE1pp&=WG&(5UB#6OHBiHFXJiNpA1k0ZuOCe|z!&?Zy9^y!b4uE;8?V'
    '7Jd>`!JO^W00hY*{=kEm(DgDN=5KDKT#EY5J*bOx+fa-3Yp%dwWb<VWKY~Pcl&W%xN%XvDE}`g6+%3T?T8gNBFl==*ZKheeg%=ng'
    '1_9Y^h;QUBO~EpKpwu1PY3EEw_?b>AnV;DDLL2sUqRH?ai!{uH+og!yy+$eBu$IncHL*nv2KR*iih0mzJOyq;jwDDxmG1qz7!!oz'
    'GmdJFvrMBygpVnWTg{EkqFdv80OgK+{0%R^9CwqdcKh5NjxmUlL7Rv)rM^qe5n=CQ>2WTD7so=6+i5oPXrSPT$jLHUh~5@fM1tGK'
    '8s?$a^yi+AorbX6bTr1oH!F22-_GRh$dt{K)98zxt$}Lp8naZZaOBnbsgS{_!_U}deE{#}>Oz-_5Wb^ZVrVslN3sIgcg5G~bm$Xe'
    'Vzc4xb)!z82{j`P(W=pDDzs%Cq{bP)iqjHEO|nm(sL;GqWOtR%Thp=7VJ&A7&?wbeeKgdgua4IBGW#`AThXioz2WeLs#g1u9b#ME'
    'iSn~zm$nq|ujcAw8efSCL`!<>0uLZ2E>!z;I~9gT?1Ss#k>zTdEvihRJ$TP*YCw1gnBKjj2xWhOv|($JhL!newb%kQdNB+G2%<Bq'
    '_qG^1kE4ev6xojRA*PlaZ4}&xQ51jf!vGDt9A6OC26nBQL5sMw`IGEJl1tUY5xKw``A#izb)9B6o+{Vh8@I?x<&o1l)IIkqk;V<='
    '5Q&eze{2FmDj!VPyA3cNQELSMdhHrUf63v;nl<DUkTU>~LAVqD0dsjf02UjA@omtQPC!f7Tqo-0?>W^-&wD7H!`D7kD>5}fkbN0x'
    'C+4eaXw)6F(yJ*CMYlc|QX8p<OACf*TqF&zw{MZ$2%cs6MN}G(g5b^_0`d(3nMmCU)!$!&@pvqK%kb%wet=Kr{@ztr`f>}2zJ#dt'
    '!E$+%yWKR1Q%5laaO<2k?ltM?b+<AmkpbB&Xe<%aWhlruz%8W4D%pQ{z9FZBdOr|+YnKoW3{4og)&>VSgyOTzv=85o%!0Vi%25}*'
    'ca`Py!XEeyMd^vj9A=5i8=~5+9&qi#6qlu`@#=xwIz+~u!%YvT-O1J3^|wM9n<uBIG2XZqoW$i-9H$;=AQ%~<>+r;e?L51}pjCVi'
    '59HkeBN@KUO&E&l7GfY-SeI<}igA>RRFgf@AAZ6pR{G?!pV#B+rm(3;(X7X;m>oib{3y%*(pgZkryGRuB!sJh_|9o1;fW~u%cmjV'
    'U#%!U;>zkY(8^bjIZSlgXmzT`b~`J`ThghZgG%aH7XdOWW^Ylb$6Z!)-lImzz_Y5HS-lnl?AlC+Zuug5D=O<@RTdvOo2GifX&2^#'
    'cr9xy@5x}7goY*YFtr@n9>+WvWI@s>6&o?-oVQ{50+nvsrXH)*(q<K>bkjDqNDF_HwTE{tZAyo3=XPcJ_0SkykzHHH(ral~3kho('
    'S``j<(-y&9*tw%ncrC3OacC_)tz*z`+NyL-cJ8h$zaBaZA>6UUDr)GaP2wiEb7yHwypDEZCFs~y6|KZI>E;A&mB!!=>fGVV>P#_B'
    '&K+t43xb(;vx7^STd*)ymeUm7U_9iEii{7hTD>~E|89l}g6x7vSL0>}duD%(*~Tqpt3_S&_pGN?tUvbt26)}hHosLEJ1wj@mx%qU'
    '+2n%tcn;Qzgfx-#K!R%A0ur#}?2pKlj00;&26fvN(7}3$(1vb9hwU;R8H^Y?I1XOM<dI**(a&%Jn<y<d2bgyW6DwoNosHl!&cqTD'
    'oI@endc<(ZO6&}B(e~nc%v|^A&It3aN4Q8+-2v|0qKWrszLswxEVKH&`hAvpTrUX<9Jv@e+(xM?R4c{P{bzgcUc8;Yd9wFn@AdTU'
    '-XGg?O;$Db|L5KQ%P0E{b>e?mb$;A?_3HV{Kl-acD6w%%rn>gGx@X<FEAuic&z-kj@5xm4rtyaev)q^G?ERKiIZBUh6l_Z!?sP#*'
    'mrn7hBe6i{Md{5K?h>IbUw9+gn0<7W72K`J?W~<bYLDFj2a6ooH)b_dfMgcVLxVy{HP0nO^iGVBbr%#}?*V<r5|hs8zzQgaG!hbV'
    'Fgr&BPIX368_PPb&(9GC%WB*J&&7f-G#gYnxU<v8PW@vb0Qds)1Z<hnVjQ6La_`mifX-5##G=PhdKS+Oo9r<-=>QZ$h@kZ{#w#`>'
    'Br2x20r%n=++ImnT0(KUw^V%7f#sRtRv8n8$4M0wdB3R;p9vn;7uX#`0oiiAh~+h}xd9KA{USI<L*En)r1F||`Z7GO0O5Dp2W%SY'
    'ZqV+yzU}9DB)(~;QuwZ&j6Mc)@-a{!8^8}bBqEAvD!s;mf+Nh-EELxeJg$jPP=r2*318zV)d5PMeiTroulf!_Q$f1CIEnKL541BM'
    'qxN|$(-+CH(E$QxlvZyF$W{03KxO@wi~`_-R(4!>$^#9K_fki70HXe$!rJV46TAup8F-ORW?3${`7%rA1s#=;w<m#cx;jrpKj98l'
    'xG*&-bYP-u(L!;Zi2_+r1%_bQE5*#rc^nPgB%^DW6A_Y-!xY<~WXV;t2E?&Pc$@1}=ZhYkWzF-(x!^&~YUb7wIoVJ*5+x>0erQ>C'
    '6rgohIix*KPjFGo3SK9*iZ@^;GhAIxwLJ;-ZTLH_@N1CHL3ShabyeEDA+&RPb5jF5y!$*AER)PhP)ZEySb5onPNxBkzL?3c_#Ut%'
    'lvjJoLZC&Ld0S((uw=aICN$uUR&biMZ3PIEq79%XuAAY>V9kTNL#CU|$cb?j1c!(GP}41<PF@kk$zV@zsjGL<b5C<SPtoEAV1xp%'
    '=MIreVp}E<ja|gF7Ffe1EQiD9j_XWz6YNQL+UV;`x|MBS%CSnx@@WF5(+C%3me27G&)t-)U)E%JT2*B^*{IC$udK{+ZC$r7ukwQi'
    '1Ex^%-3Q*zV*sHVA^5`GA7m~=2Xx{^4cd^@SlANaEwZ)#D-@5J7|vS#CHvHDDO7;8lxa!SHymbWTU1~BYGT30lj*0X^i7_=9b&e1'
    'T9Z0*c0%I#5|>&G((>*Unc$*Y*VnG0W~v@+?Huuot`<mS)f^yJ`hKDzNWLTGnH3)gI(S4hXo&LCyHm~P8n>b6zLJKu*BZ<N#cMvk'
    'IH+4|zlxd}nRZswn3GYh)`xQk;`AW5*9M~MX^)0oOd_hD#r)d#mzn+Ro8bQbTxOSpZat7CwIBd?ijmlAn`j*;mtQXi$OqVpkONHt'
    'K)N#GD)u@ac%jUlU9C~?SyXGG>ZHfGdWT5_O=0QKE_BpXKtNH)b<Ut>(}L%M99S@MPmK}Y=5w^dG_AD`4&B=KDP{cNVH7$;PpoR('
    'WZX@Q6B{T41b-2nmkWHzgD%Ob%0?j!_+U1k8hUpu^g7@rU0Ae-t7op9vvRKD^i=j0W#6-8kJ6oLniBP7X|b1_@R@Hh+il3AT5sWN'
    'sm7QWG1`j@4D+5A?*Uk)bYs9@C5!ni%IDKw0LdZh0K?QwwJ{VH&>HL}(-yys8cDdl+^L_pj?Q=kxMoB?umotwHO5pLy(`RtA)gI)'
    'N_80ibN`NV;D7_7uLRDrfwPR>a8ZZrB=YQj^bJcFc$y2z15w-bbO5ONms}^=KzD%IE;99e%zJEl<>t~7n#ijOCf9NC@vrc2|INoV'
    '`}k7){}a#9AK?zKk8knU>v#Jf@!qbF&*=Bwi#Pk8YFYa6C-MKwkJ;(z$DiQevu8sst-gjIW={#P|C+um-=03pehSHFaT5|aX}cI2'
    'z_kI7;jha6KRvoXJUkrBkMJhmKY~(NVw1a>0J|#d9QCe<7+6&So!`r+!_69<CJ=a)!X!ygKR$<lFP{zln2LgFlzw~}z5Muc@8z&@'
    'NVYb&cOLxqcfbGk58r)1Uc;zZ`P+PBvV9`@yfZ!8Z0hs2DD#JwG6LZC$AcYxc$*-8fKt)c>E70}7Qi}8XUsa2bPW`x8*F_v1&Tg='
    'DDctoI0zqN!v32zY$qLL#xnRn4+){}$Cvo)-HR8VLV<^j2jTxg;6e(&Ug8Z_H}4Fa^p4|B<|>yh_M?w^7yyA*?XmI2V{5Rlb!o4m'
    'A#Qx8TUg}9D^1O*%U34<`>_&h)S~2mb$trnp3=nsYvq2rtF(#xcOB;6mHa|SYEHAoBD(_jpK1{n`7B*r(@B?Xh6i#Yyg=h}nO|lF'
    'I4Yl)flLH&mF4dNn99#~xro3>gIY|X3gL-X^4f)WfM<UbqDM8nAC7NE0r=KPfIA<5Bc%R)iwratcYbqU4gv%Xi4}A13mJNW?*MZM'
    '@vOf=8oT;i{fT0f<aaH!D39TZ6I)aOotWpBf`-gv=wZgc&;qoqclG#cAxw2365%>{jR@i%7BCtGuMmY%@I<yb3aq>3M}e)zd18HV'
    'HyuY8`p$ux8}sF~T!Vy-Sx$RTNP1r@+`R>?E;W{`xYaJCr#kFTO)F%06#Tj=X~$6e%C%Clo>^U}_{NTr{dH5(&aJsJ6}waLUx<1)'
    'q})cJOK(^XtNSq`MbThDVK5NmB=*Hu;zhK$imnTFG(ST?%T(Zj=}VLJa#;??!8<T(o(8d43I!AiOh{{^$>Ll^D&<iQf!hflgWIS?'
    'i&i2!S;QD=3y-74MF#OQi$wsjrvboRT#tjgD~tFP+?r)HD*>RW7^lTDhg5>I_g4{|CWh5TtoJ9$A}Q+#TphuG^HX<zy8G$>0mqDZ'
    'AO'
 )

def config_yaml(data):
    """Parse YAML using the offline safe loader, independent of product code."""
    import base64
    import sys
    import types
    import zlib
    package = '_f01_vendored_yaml'
    if package not in sys.modules:
        sources = json.loads(zlib.decompress(base64.b85decode(_YAML_SOURCES)))
        pkg = types.ModuleType(package)
        pkg.__path__ = []
        sys.modules[package] = pkg
        for name, source in sources.items():
            module = types.ModuleType(package + '.' + name)
            module.__package__ = package
            sys.modules[module.__name__] = module
            exec(compile(source, '<vendored PyYAML/' + name + '.py>', 'exec'), module.__dict__)
    loader = sys.modules[package + '.loader'].SafeLoader(data)
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()


def protobuf_fields(data):
    """Read the standard protobuf wire format, including unknown fields."""
    position = 0

    def varint():
        nonlocal position
        result = 0
        for shift in range(0, 70, 7):
            assert position < len(data), 'Truncated protobuf varint'
            byte = data[position]
            position += 1
            result |= (byte & 127) << shift
            if byte < 128:
                return result
        raise AssertionError('Oversized protobuf varint')

    while position < len(data):
        tag = varint()
        number, wire = tag >> 3, tag & 7
        assert number > 0
        if wire == 0:
            value = varint()
        elif wire in (1, 2, 5):
            size = varint() if wire == 2 else (8 if wire == 1 else 4)
            value = data[position:position + size]
            assert len(value) == size, 'Truncated protobuf field'
            position += size
        else:
            raise AssertionError(f'Unsupported protobuf wire type {wire}')
        yield number, wire, value


def snappy_block(data):
    """Decode raw Snappy blocks (the Remote Write Content-Encoding)."""
    pos, size, shift = 0, 0, 0
    while True:
        byte = data[pos]
        pos += 1
        size |= (byte & 127) << shift
        if byte < 128:
            break
        shift += 7
        assert shift < 64
    out = bytearray()
    while pos < len(data):
        tag = data[pos]
        pos += 1
        kind = tag & 3
        if kind == 0:
            length = tag >> 2
            if length < 60:
                length += 1
            else:
                count = length - 59
                length = int.from_bytes(data[pos:pos + count], 'little') + 1
                pos += count
            block = data[pos:pos + length]
            assert len(block) == length
            out.extend(block)
            pos += length
        else:
            if kind == 1:
                length = 4 + ((tag >> 2) & 7)
                offset = ((tag & 224) << 3) | data[pos]
                pos += 1
            else:
                length = (tag >> 2) + 1
                count = 2 if kind == 2 else 4
                offset = int.from_bytes(data[pos:pos + count], 'little')
                pos += count
            assert 0 < offset <= len(out)
            for _ in range(length):
                out.append(out[-offset])
        assert len(out) <= size
    assert len(out) == size
    return bytes(out)


def exposition_samples(text):
    """Read text exposition samples, with quoted/escaped label values."""
    import re
    sample = re.compile(r'([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{(.*)\})?\s+([^\s]+)(?:\s+[-0-9]+)?\s*')
    label = re.compile(r'[ \t]*([a-zA-Z_][a-zA-Z0-9_]*)[ \t]*=[ \t]*("(?:[^"\\]|\\[\\"n])*")[ \t]*(?:,|$)')
    result = []
    for line in text.splitlines():
        if not line or line.startswith('#'):
            continue
        match = sample.fullmatch(line)
        assert match, line
        name, raw_labels, value = match.groups()
        labels, pos = {'__name__': name}, 0
        for item in label.finditer(raw_labels or ''):
            assert item.start() == pos and item[1] not in labels, line
            labels[item[1]] = re.sub(r'\\([\\"n])', lambda m: '\n' if m[1] == 'n' else m[1], item[2][1:-1])
            pos = item.end()
        assert not (raw_labels or '')[pos:].strip(' \t'), line
        result.append((labels, float(value)))
    return result


def duration_seconds(value):
    """Parse the duration grammar carried by configuration and status fields."""
    import re
    parts = list(re.finditer(r'(\d+(?:\.\d+)?)(ms|us|µs|ns|s|m|h|d|w|y)', value))
    assert parts and ''.join(p[0] for p in parts) == value, value
    scale = {'ns': 1e-9, 'us': 1e-6, 'µs': 1e-6, 'ms': .001,
             's': 1, 'm': 60, 'h': 3600, 'd': 86400, 'w': 604800, 'y': 31536000}
    return sum(float(p[1]) * scale[p[2]] for p in parts)


def size_bytes(value):
    """Parse binary size units from accepted configuration YAML."""
    import re
    if isinstance(value, (int, float)):
        return value
    match = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(B|[KMGTPE]i?B)?', value)
    assert match, value
    unit = match[2] or 'B'
    power = 0 if unit == 'B' else 'KMGTPE'.index(unit[0]) + 1
    return float(match[1]) * 1024 ** power
