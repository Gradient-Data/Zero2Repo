# feature: F19
"""Application-owned computations registered through the public C ABI."""
import ctypes as ct
import sys
from pathlib import Path
from _helpers import run_process
from F18_helpers import P, U, I, S, integration_api


def run_computation(scenario):
    r = run_process([sys.executable, str(Path(__file__).resolve()), scenario], timeout=120)
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)


def computation_error(a, sql, category, cause=None):
    r = a.query(sql)
    assert r.status == 1 and r.error is not None, (sql, r)
    error = r.error.json()
    assert error['exception_type'] == category, error
    if cause is not None:
        # This text was supplied by the caller, rather than database prose.
        assert cause in error['exception_message'], error
    return error


def logical(a, type_id):
    return P(a.call('create_logical_type', P, [I], type_id))


def vector_numbers(a, vector, ctype=ct.c_int64):
    return ct.cast(a.call('vector_get_data', P, [P], vector), ct.POINTER(ctype))


def input_values(a, chunk, index=0, ctype=ct.c_int64):
    vector = a.call('data_chunk_get_vector', P, [P, U], chunk, index)
    data = vector_numbers(a, vector, ctype)
    validity = a.call('vector_get_validity', ct.POINTER(U), [P], vector)
    return [data[i] if a.call('validity_row_is_valid', ct.c_bool, [ct.POINTER(U), U], validity, i) else None
            for i in range(a.call('data_chunk_get_size', U, [P], chunk))]


def scalar_definition(a, name, type_id, transform, *, special=False, cause=None, caller_nulls=False):
    handle = P(a.call('create_scalar_function', P, []))
    kind = logical(a, type_id)
    out = logical(a, 5)
    a.call('scalar_function_set_name', None, [P, S], handle, name.encode())
    a.call('scalar_function_add_parameter', None, [P, P], handle, kind)
    a.call('scalar_function_set_return_type', None, [P, P], handle, out)
    if special:
        a.call('scalar_function_set_special_handling', None, [P], handle)
    failures = []

    @ct.CFUNCTYPE(None, P, P, P)
    def callback(info, chunk, output):
        try:
            if cause:
                a.call('scalar_function_set_error', None, [P, S], info, cause.encode())
                return
            values = input_values(a, chunk, ctype=ct.c_int64 if type_id == 5 else ct.c_double)
            target = vector_numbers(a, output)
            if caller_nulls:
                a.call('vector_ensure_validity_writable', None, [P], output)
                mask = a.call('vector_get_validity', ct.POINTER(U), [P], output)
            for i, value in enumerate(values):
                if caller_nulls:
                    result = transform(value)
                    a.call('validity_set_row_validity', None, [ct.POINTER(U), U, ct.c_bool], mask, i, result is not None)
                    if result is not None:
                        target[i] = result
                elif value is not None or special:
                    target[i] = transform(value)
        except BaseException as exc:
            failures.append(repr(exc))
            a.call('scalar_function_set_error', None, [P, S], info, b'fixture callback failed')

    a.call('scalar_function_set_function', None, [P, P], handle, callback)
    a.destroy('logical_type', kind)
    a.destroy('logical_type', out)
    return handle, callback, failures


def register_scalar(a, name, transform, *, special=False, cause=None, caller_nulls=False):
    handle, callback, failures = scalar_definition(a, name, 5, transform, special=special, cause=cause, caller_nulls=caller_nulls)
    try:
        assert a.call('register_scalar_function', I, [P, P], a.con, handle) == 0
    finally:
        a.destroy('scalar_function', handle)
    return callback, failures


def register_aggregate(a, name, *, cause=None):
    handle = P(a.call('create_aggregate_function', P, []))
    kind = logical(a, 5)
    a.call('aggregate_function_set_name', None, [P, S], handle, name.encode())
    a.call('aggregate_function_add_parameter', None, [P, P], handle, kind)
    a.call('aggregate_function_set_return_type', None, [P, P], handle, kind)
    failures = []
    states = ct.POINTER(P)

    @ct.CFUNCTYPE(U, P)
    def size(info):
        return ct.sizeof(ct.c_int64)

    @ct.CFUNCTYPE(None, P, P)
    def init(info, state):
        ct.cast(state, ct.POINTER(ct.c_int64))[0] = 0

    @ct.CFUNCTYPE(None, P, P, states)
    def update(info, chunk, targets):
        try:
            if cause:
                a.call('aggregate_function_set_error', None, [P, S], info, cause.encode())
                return
            for i, value in enumerate(input_values(a, chunk)):
                if value is not None:
                    ct.cast(targets[i], ct.POINTER(ct.c_int64))[0] += value * value + 3
        except BaseException as exc:
            failures.append(repr(exc))
            a.call('aggregate_function_set_error', None, [P, S], info, b'fixture callback failed')

    @ct.CFUNCTYPE(None, P, states, states, U)
    def combine(info, source, target, count):
        for i in range(count):
            ct.cast(target[i], ct.POINTER(ct.c_int64))[0] += ct.cast(source[i], ct.POINTER(ct.c_int64))[0]

    @ct.CFUNCTYPE(None, P, states, P, U, U)
    def finalize(info, source, output, count, offset):
        data = vector_numbers(a, output)
        for i in range(count):
            data[offset+i] = ct.cast(source[i], ct.POINTER(ct.c_int64))[0]

    callbacks = (size, init, update, combine, finalize)
    a.call('aggregate_function_set_functions', None, [P]*6, handle, *callbacks)
    assert a.call('register_aggregate_function', I, [P, P], a.con, handle) == 0
    a.destroy('aggregate_function', handle)
    a.destroy('logical_type', kind)
    return callbacks, failures


def register_table(a, name, *, cause=None):
    handle = P(a.call('create_table_function', P, []))
    kind = logical(a, 5)
    a.call('table_function_set_name', None, [P, S], handle, name.encode())
    a.call('table_function_add_parameter', None, [P, P], handle, kind)
    owned = []
    failures = []
    capacity = a.call('vector_size', U, [])
    assert capacity > 0

    @ct.CFUNCTYPE(None, P)
    def bind(info):
        for column in (b'ordinal', b'payload'):
            a.call('bind_add_result_column', None, [P, S, P], info, column, kind)
        value = P(a.call('bind_get_parameter', P, [P, U], info, 0))
        n = a.call('get_int64', ct.c_int64, [P], value)
        a.destroy('value', value)
        data = ct.c_int64(n)
        owned.append(data)
        a.call('bind_set_bind_data', None, [P, P, P], info, ct.byref(data), None)

    @ct.CFUNCTYPE(None, P)
    def init(info):
        state = ct.c_int64(0)
        owned.append(state)
        a.call('init_set_init_data', None, [P, P, P], info, ct.byref(state), None)

    @ct.CFUNCTYPE(None, P, P)
    def execute(info, output):
        try:
            state = ct.cast(a.call('function_get_init_data', P, [P], info), ct.POINTER(ct.c_int64))
            n = ct.cast(a.call('function_get_bind_data', P, [P], info), ct.POINTER(ct.c_int64))[0]
            if cause and state[0] > 0:
                a.call('function_set_error', None, [P, S], info, cause.encode())
                return
            count = min(127, capacity, n-state[0])
            vectors = [vector_numbers(a, a.call('data_chunk_get_vector', P, [P, U], output, j)) for j in (0, 1)]
            for i in range(count):
                x = state[0]+i
                vectors[0][i] = x
                vectors[1][i] = x*x-2*x
            state[0] += count
            a.call('data_chunk_set_size', None, [P, U], output, count)
        except BaseException as exc:
            failures.append(repr(exc))
            a.call('function_set_error', None, [P, S], info, b'fixture callback failed')

    for phase, callback in (('bind', bind), ('init', init), ('function', execute)):
        a.call('table_function_set_'+phase, None, [P, P], handle, callback)
    assert a.call('register_table_function', I, [P, P], a.con, handle) == 0
    a.destroy('table_function', handle)
    # bind callback retains kind until the database has finished all queries.
    return (bind, init, execute, owned, kind), failures


if __name__ == '__main__':
    import F19_computations as scenarios
    getattr(scenarios, sys.argv[1])()

# Precompiled application fixture: public C extension ABI v1.5.6, Linux x86_64.
# Its initializer registers a SQL macro; it has an independently generated RSA signature.
EXTENSION_B85 = 'c%1E9e{dAl9e;aC-~uE$F#Hx+98y4<H3<X(4O}=bSxQ1^lB?0`tb2Ex+`;88-t9pGMbH%CNTGDJ7AviYAmFs6PSN5tmdiviEyV`ywAj*;DMf-%8_TG{O1AIqzIWMu+yOf6w14bpX797_`}5t~cen3uzi)%HqRhfDfFKPl1cNOA?3jOAte4FL!{O^>FiEvd2dS|;!^ps<5%SB>wP}9YVr0FanvcbDiYpi+>-~nnqc2};_mvo##d(@;Gx}MuAK<Wjp^@W^k*!#rj*kO4F3oiJX}>OPNAombWHR<O=Vk8~$+rUgd9i}#Il#yy-&djE5OC`tm$w?{OLZM=79*3(n2uwhIa9veg|15+$<lQCT--+bvQ1;xJTvOWYjalSA1eR&#Qxf|wLe34<a(0%08wGX=R@H!(f{hfXE$5d-ROO=N#rf?7?niMq_F>T3V9hk?nol{s`0bI_>s6Dcwk)c7zxG$yIpIuSPulDp)nK`BC;5k1px?4Ybyn>6qXwN5m^e?RyqQqpj0cm1Cpjot`R)VqEPP-iUI#x33#KPRbICsHOqq7<OlVI^M$5x$Sn!}pkEd|s!%{FJ*xzdZ<SCl`U4=~cYC-<h?@(_E0!*H2t`~GSDZMXqmGdU9t^y8OyYVY*;X((Z=w_Ynds_1g=M*Ze-^r$yRn|kA2P3PcpUmEc{dJdwHxK69bcp|nIi;UI{8qYyjv$v)5%Zk<ofT&9-TZxCnsODD7FQdFk!-k2@@tvm@x6*!IhlJpYpAjt$bTX$6WyMo8q!X>E>JCuy(3?rTEuStmOR$zUEA^tM)#mxcFB^QR;V~wvzWW)Yj)rS)#>L@?K1|`E4Z!QQU1Adl1d<mq)`?WjIx)(vve~BMR4v8QQm~_QhdDGY9xsAK&r8BEF+Pjc1PYrv~I)7+?|(U{!jwJj5U6-&o>=Y7m{};#*5TML*p6*m-#b-&QgP%6pf>j`w=u%W*Xf^APkk_+MNDmFUC;{ovr(`Plj{J{FC8`L^`D8EQOde_@<&bHZbV4RRO1E$iiMq<D*uy{Wtn4SM<3^}QfE?1(yA`;k}MXcvbF>SD)_OtT>SKk%`REBrnj%c{o05&Ga8ou)eQ<DeWi;kdYZ_}K4}#i`bQCOTE~BVCxQ>w=p1QW4bj@NF(=RN1AedJCaqi}NguemoyVUs1qsgGR_H=T#(k^?UhQx#~NWGkRwZD9W!ob>q<l$KwDTkKKICwez|$$#_H!%KKnn(GVSg*YbE4(!)N-obAw}N=w@W)5g`bt?S!C&QozZ^Py`f^WYp!%t{j`OqeiX!h{JECQO(x@p-YjkSpfq0#GLU1Cp1OLu{x?3bLM1FerIse<+AVUQrg^Vnl-Wj%sIVt&^=RbyQce=mDVAEK9)%G!#~gfv7a2c_v$0!#1;bvW2tRd=`}rFcZ`6DFE8@uJ(T@N(JOIkY&i1A%6?<D}9Qx7xJ+W73B?}J<CO4)>Z?i*~Uy9G1R()(VlzX4i6vnW066&tt@-oS8|50v2Fy5Cd|Kc_B8eJDe_+ekB6b1P4|A0{6TosQF0U$^(PbdLw&aD%(gvYabyii8_K}csvbRiybASeflhCE1gTA!Fk!-k2@@tvm@r}D{|=-svRhXdjj$E-h=id=S-80u7q^bbZBlPJ5x2=tpb3~s-R13+{-XgUr269`M^XcM8W&HJn&NS|Jq)*B!aSVlF_W6hUR+mcq4eZ;B&pdPi+M|iQQnnq>}MQvCKYc$(fYp=+bg(D#<35#AIJKuxUH`Z{hwfAa&ZAw4_oeVEMRB2+|i&Mg}>mr*<3;X+^E_tdbDT`S1^YwoQV}TN~hK7f2h!MG`}n$8$4_?%CoV22PL11<=vG0ZZ*evz}g4%Avo0Y+{FANSc&71`A@J~wZAPfp9#L3qW{n1I5Y9*VJ#TUpUnQKsv8CPskA1!{Yf=`PU7=M@Qxa1T;e(r^r-UD*InO>>g&iv9Y4WmIF5~qV`Y$hY~pi7FquL988%pmjWLZ$UcYW<lGmeGG0E%Ky-f1D`3))JZ%-jVz$CAm2cEDTk)!qXoCge+zYB7s;6Y{X5g-WOkkAkaxy69sl|$i(AV!;kC)C&!kYvdVXL(W!R21(Q#Bf+_5u~6TZUOaSu~8Dd(Z<FW=%Q<B)$w}MGEz7XJC&@69-hKZ2E_mjR90PD=@gvHm!Kkkloa(R5)yo3(2FYcm)yU+v~sBfO3RnK1SgLj_$Ad)R9opFuH_X~i%Tnns<N^gXRT0My12p#r6}hO_Xd2Cl7IVPaeuO12)D4)z^>ma0Jum?qb#~1%VCXu<SZDHC9WYD<zT0pq_Etg6S<@QfH&Xo1!~JDMtp$twgh1?jpeYWSuKUp|Cfe_0Ciz0AR<G2))bHdr;Zmo<r+fxBqDhLC&K{(oO*e<a0vZh3OLD!XMxWf9&BkbwCSLEkaL(yZ1lrmFtnCUi{p+&00$>zBb+?RX87j<x?k(}7^K=KL_q(w$x;5P_9qe0d&5fM@iDw75`VG|AUuQeqw_BV+8Q8npHDM#9Lv$|ozeM|`*#h{?#0BPtUCykbp`=LwZ9Iudp_|e_j$tPYm)TeLNThH8_@Zabp&B@Q>FV)um;CYjDNb3<5Yh7{Xd3vi*cK*g9sBlWHUC2e;Y9Dow{z{9$60((AWP7%Ad7SOxe@h1HVK0+igasZd2F!f1mPSVKeg0{9mB_$vTFxgW9}9$2&;*llwg3EXtl9zeCtRk%l$0o3f|p&(A6URQvr><v&LG?_`a9_$K*(3$(Q!Sq~@n|K%sQw^IBkc;x8($vUt97X2>(YOfYqH{t!AWFKb+<wvd~S{E`pf3jaJewW7N`zuxcKFXi0w|cQZdlUbwlz(C$TY=Gz_9sxVjQErFvkm*(sr514pL9mcPcQz7e?BE=l5n#9ZFcOx8!OT8#?j#V@1IPN{I^t3k;a|W7dHL<Ju-#=3wYvZ-NYX}nQp^tqKLmCD9X{WwDCq8p#LLq2sO3UE=O%DeIZwH!=Gd1DQ_wS{6V;+6&t;C>CeB0<kCSf1z(ypd20E&2On=+y05k7>@)ofGCdalN_OdqfBvGn%ksOAA}2>Yw=Dd6@1v2v`FS5)c<Bst=5K%Aa<1}^T}-@sQ^$q3rtfR*Jo?VA`;J~aJl!|x@N27%6%~K&8>{^u>)k!`f4u$V;fZxwzF)plx4HZ;_b$xsUA4cp=+dqQV?ODA{{7B>t&1P4`z*HX2ls!or2Qvt54<-oQulhnp3tdTf%A0(B^#{SJ1#%)=E~{s9<zONy6VW*`}k+4T<za`YM>+h_w(y2b4r)jpE%dBVpq*(|2_M+dUic@@4+z(@3>O>ZVmgRqu>7FrhV4>?zgM+F3sz5pYL%$$&Wkv+H;mY-y7S${p9;)?IWIk@81F{{TK'
EXTENSION_KEY = 'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAqSQgsOZNBNm9mP+UhLQ51BKJSgm3ojyPgaSrh17fXGC/uiSA0l0s7pFS07tUAmbcV0xvbAmLWgFfqB0nhqKR6zUctSUlZ5pAojWzs/iH1uFYRmHFZ9oBbgERHm22BCftksXEJVbmmnV1mRCt0fy35qmxCoW0f7KA1n8JnlvW0jTX862GQ7F1nDHtzDKnfq/p5OcVYVvMPI3sI6e8a5qWK96twMOIs485aLl1GWevGxleqo4YyjBRvxaHMiwwErj8mShRJz04YQEjiw2s90mP19EnWXwA+1NT7jiAPqn6aACULFQwVbtQLqoZmHVjfNpnJ4rMRC1Ijck2i4/1sPyskQIDAQAB'

# Independently signed multi-block interoperability fixture; same native initializer.
EXTENSION_LARGE_B85 = 'c%1Fq50F&#eE{&c2MGQF&i^Q)tAiO#$_5Z<Y>OTq2TKBC;cmtzO_#m91uh<Uc(*5DYQ!=|5$)*2B*spr#{5x}POY&?qvPmVlwuMsNvGDCB!-%Cf{krR920aZ+xK?gJ9eLYYBG~)r}O#Dy!-C&&-eFx_ugao9s7INb*x(6lF0;#3Bkp|(NYk!#qsYJ)z^I>I6nM&b}*~jcVaNUyC*fqptTmFyh(NCbbPR-G1li*=gY?RskkcB80+(n3AaOYYvn^r8e=w|XUoZrc`b2Xkc;atZj7Uu#yBNzo)~ZU#p9-9diT?L`{I7-I6G*J$+2JeQn~lHneXyAuQzT;$Av*-Oy>LJFz=Y)-AhjI+IYV4&O>WUV@yut#CVM8nptsKS9D%Rqq+%o?We@$sD1ejr*Hk-Nnd$$;m77au;N$WxwrGjoexF*lJl8d52019@$1RqHnZ=W_y5(6Q$GH7zel!7{q}G>sY!iioc_NzPW|$5JFiK7Z*}}>!5JsU`w<_Qu5ddsI3s9ltCh2Hdr&BB+&nl?7%mrw%7sEuSlPL{&|4ZRZR{H^mxel5xAzYYlsb#u{iRx4^Oi!-wqjvJ-$1dy@0wE3JJNGyZ+D@ztz0N>=?gZ@zo@WfXt29f=o{!O7ka9dg=os2D+@iFt}JXQ_Vow-ece5|;lbSEV8yDHm$nxc<QC)>jlEu2Jw`3zmI=>YX6$@NbvFk`ubYuG`;Lvy?j3R6DSdrYqqBK;+@4%N$#vZtABV%K`u*{MQ`#Eqlk(^#wU}HZiG6kTlk4jD*VRv`tAD<(zW)93KwbT$y87geHX6Gn004mBjaR3i{YHN0D^v2jCq420Ajsb^T5hTA&+mM4%ARU_Wzo08>dN`w4S!BQr>)w5Q`GSCi<L@c!);Nya{gz+)(z9oSymgba{gDw%K2ND+#ij5>!f?4aM9uNso_-1<Ef6V9GHI2j%c_&aSZ!!ul8Rw6om_p<aZs)Kk;9e<exY^A)ncs|K5@EDd7OK;sK^q4%FsJ@}v28Ea?cFgOT@j<##T5Bl^QVzw4#)3HjYiP7CV~t_*klU~l+iZ*`c=N5kBP{Fk?ejnRv)FfTkfZTVf-?#u5Q8STyQo_PM8>UbT8=a1%hcZA#Jtzq1kzjf+^)1roF^Sl13^8K*G!Tio^4+bO0eXDx3?v1i`pW2m+LfE!z@3&^RME(CQzw3!t^Iwj~no=Dr9^p{<i_Wel<Y$ESVKF=|T?g{Jo{M^XZ|C96$hoz=WEU3K?Lu|lpDhSm4&--tg`HOKt2G^*A2!_7@#Apxy>p|{FQ1pcHS826P5)+8-*vb*|GrbIziD~W!3&O5Do^jJJ04rY<8fbjJnqi#>bmnS$7Iq~)j{){!hMYn(S6~$+&eXD5BGUj$D?77HMMECgwu{zr`>t&qrvn$M$<Dt@Mbjg(Q9<<sssQ4;5T*k{M@44;viUF?CUS}X3K-w!7ZhMY|r4pK&hwPH#iVg^%l#;?&5GM?BBk&V`*nccJ<QswQI7`7l5U0<<h`#*s*YRv45mAXWIqYrR%cWvhU5#zc4#D8!a2i%$)Ft^Mcy<U61~}Qdt$oABM3U##h34OBla#s8ab-7@zt@rSfD@`z|+<xn^yU+18qwdBWr=w`FSId!H3<o5H+o)L~ld@@X?ZIQ{soQ+5QGoO#iEFPvTd`ZUU47H;dqeyw%CZ&d%M;dVu;J{mLHpJT)QsD8KFF|GBJE$vf}nJ_sMPF-z}zI%K<Y`-R`Yj3$KY6buR_&+CE7rDP~U3BE;IG!-pu@<Jr#V^H+ThEBg$$HC~aXI-D=*&1K>n_hqwZC?xGFZ)z7da+tAfJyHPbO=MXT;^>;__GHczn_x$7Idr!FXL|OR7EjJ2F|bd3qdgn$%doZ(`$qj>hrW)ObfKwf(;{?q7+^$#Fasm;WMee?2bOuMPcQadGqNd8zfVE85%tAUmh4dt{(I68;6ByD&Fz?&6VZalt1REX>VYn45n=-0*hO)z<0%qLQwUuCJD0TCl#gv3^=ye_N{l+_-*!s{Z$@bDR-m+m6l`X|KLMW$gM(d@LR(x&9MZSNoqlc0DIPJ<k4rAs**~_}{}d!O{7f^?$tDc2bZ(H{H^_|1;I`r;q)6OZ-c9oEc;1DRH1$f9hM#@5|MnCyuS-PyBa0PHSqMDVeDL^s#?OiL*1&{v3C7A$Dwbruq8ywoLQ&=xZ{~*RS_xny;I`Zk+M|a-916GR@b`2R%dO;qu6a4Y{7+=<@eMd2^vBTIN0+6bikAg^m4#-NpVwZ+UQNxKJF~7W52m-qK$xmwLmiylIbUQG8#aI5bq;UMLNehqebBhKid@h2D|Po41E4b*0+s`1-EPlZEr)PBmLZAHEECa-i5B4zzsj($yV>j?0!si}<5Sqx~5kENm(c^hPW6m;K3QOINRK4{KLk)>Y`p#|immYs0F})$K{@idAbaUAn5UX8H1U9i4^FrI)Vi2y3G`-}c#n-)6~w+tJ1S&7MMd7f%|r)jui_<c7CzE*HDQSRSgyP06c)!E!0LabP4D?$nmjP<eY@Rrg3=fA8GB-k@6AR2<$E<a)OcgoD*$d8pQMb!jO2|I3C#A#58e^%tX#@vANU<ser*UeU|k#=-c-aH%KAmBRxR<f^A9H#8Xie`$~_ZHljgO}#@$OSLg-mqRThc^ytw+}sxq77ksTtu{{g@Nkd|FUZZ|#nbEx|BXbS*Y(dBjQ5;SBK=>Rxm5mm&nG3)&xS1xw_k;yiAjEPACSa3sl4?39|~&s0Aru?6B^@aTpxYBXX^5k&+m0X?Xx(^PwqRCnA~S1GO6-Mg4$<(lAnCeCoy@OO!mJe6{EFtN9yvE`-mhaAFAp7Pi&3H9y|UM8{=qd{`BvEecX0wTu$zTl9=?1`kdY*e|OOE?9^MH+e_{T6Y2B+$y9!}H5F6+(~k$<p2}})ZH%dpskh|cmCC=owK2X^{ufjE$$d-`+fxtkq{q8Im7jdhCvj@3fBN`65a*9glWmOMss8Ef=O0q}<2~;;-uzFc^6$(x#=n1u`Tsen-RmXy!(-3?&28R)N-F*!+@{y%C--@W-(~(!gVeKH$$eA&d}s0;=cH6#avr1m!c1L$^1RsS`)e_I{~B-pL#h1ae(PYIpM8h?*Higp&#}#G?3d0@RN}fMKe>Nyjq}@5_s8k|nV6}~pT7A|^5>@NGfiT%=iA!i{JZ1E=<mi;gSWo_92+$MTk61qTHKR*!%n|{pEyqb7vl?m>O15IpPJYj-xCe@Z5$|;M}|r}-tGZt00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000O0?r_QJZ(wO#F<<F(Jv&CAVuoBXTi=N9D_kKf+kH!!lTP~6<Rcwy7_=CwzCcwqgC#ZS+k{L=alPPqBQ*@suH{Pmjet{Z;jub+I+rYnB*)miua>%#dT`9a5=lOMYIAE*Ch|KB_`;l*En_G^!=zUqc+zJL9rADA`m&5p-jduGOK(?(xwz4wH*KhH1QdHaKFX1&n4{<tmk&wuver?x)+@$;tM`s~G@>)v+9T?dvd+S&P@XKp<6Z-06FzyHyT*%wNOKRa`K`LrueT`=+6k9=Xv*YBCPqO|@$PFu5e!koPy>c0NZ+CF{G<m=B{^wZWCo_^|%SzllJ#-G1>(%0tPvM2cRp^rYdJ3r^9S02CkuIE3s<KfSb?wNV%y(=Fn?|*J|M*Cx**?G%%et6?I&e+j4^Yk^JpZ25N{)21pcxBx$hp&6^XU9+bMAr*HIcwG>58gQXpZ^2M5%k6'
EXTENSION_LARGE_KEY = 'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAkEc7V+SXMonSx1GcvJRM3n2N/e0PvchlmMAuQsELYMXjRlph9924xcwtVhGPh+jqWCAS+76QiByMguLgRIuFMebwrPcJairR8X2RD6zUZTHLxuZb/CvrE1u444qudMuog+QPavCPIVnWq12C7PB2uN7Sh0uWYClUHK/B32QBFfG+AAfGaR5b7FYuoMB9P8ZEhYuj1W2ujiWpM3I0yRema+uUAPqiNTIvZgZ7+YBNrOQHTCVBLqB9v6vXrHOD8VAChtPClOKf8ngka5XkwSSmykjuSlwAkm/wxB9v5/1Y3kuGSskz6iVkqNZsm8OADpQbmyTkLhR42YpZztB5MV8NfQIDAQAB'
