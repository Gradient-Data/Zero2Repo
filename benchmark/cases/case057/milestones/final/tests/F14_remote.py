# feature: F14
"""Four independent remote-storage flows; ledgers come from fixture inputs."""
import math
import time
from _helpers import HTTPPeer, PeerResponse, http_request, wait_for
from F01_helpers import ConfigServer, config_file, scrape_job, metrics_response
from F03_helpers import (StorageServer, send_storage, storage_series, float_ledger,
    stored_matrix, exemplars_for, import_storage, wire_message, wire_int, wire_double)
from F04_helpers import snappy_literal
from F00_remote_helpers import RemotePeer, acknowledge
from F06_helpers import family_response
from F00_helpers import (V1, V2, BOTH, fields, one, histogram_wire, write_body,
    post_write, decoded_write, sent_rows, delivery, delivery_ready, write_destination,
    telemetry, read_query, post_read, ordinary_rows, remote_response, captured_queries,
    query_matchers, streamed_rows, histogram_content)


def point_set(peer, name):
    return {(tuple(sorted(r['labels'].items())), t, v)
            for r in sent_rows(peer, name) for t, v in r['samples']}


def require_ingestion(response, status=204):
    assert response.status == status, (response.status, response.text())
    if status in (400,415):
        assert response.body.strip(), response
    return response


def written(response, expected):
    assert tuple(int(response.header_values('X-Prometheus-Remote-Write-'+name+'-Written')[0])
                 for name in ('Samples','Histograms','Exemplars'))==expected


def test_remote_write_delivery_and_recovery(tmp_path):
    # FP-14.01: destination independence, external-label precedence, actual wire
    # contents, protocol/default selections, and sending options.
    with RemotePeer() as a, RemotePeer() as b:
        da = write_destination(a, name='first', write_relabel_configs=[
            {'source_labels':['pick'],'regex':'a','action':'keep'}])
        db = write_destination(b, name='second', protobuf_message=V2,
            send_native_histograms=True, send_exemplars=True,
            metadata_config={'send':False}, write_relabel_configs=[
            {'source_labels':['pick'],'regex':'b','action':'keep'}])
        cfg={'global':{'external_labels':{'region':'north','site':'external'}},
             'scrape_configs':[], 'remote_write':[da,db]}
        with StorageServer(tmp_path/'sender',cfg,flags=('--enable-feature=exemplar-storage',)) as s:
            stamp=delivery_ready(s,[a,b],labels=({'pick':'a'},{'pick':'b'}))
            for n,pick in enumerate(['a','b']):
                labels={'__name__':'exchange','pick':pick,'site':'local'}
                require_ingestion(send_storage(s,storage_series(labels,[(stamp,12.5+n),(stamp+1,-3-n)])))
                expected={(tuple(sorted(dict(labels,region='north').items())),stamp,12.5+n),
                          (tuple(sorted(dict(labels,region='north').items())),stamp+1,-3-n)}
                peer=a if pick=='a' else b
                wait_for(lambda:point_set(peer,'exchange'),lambda p:expected<=p,timeout=35)
                assert all(dict(labels).get('pick') != pick for labels,_,_ in point_set(b if pick=='a' else a,'exchange'))
                assert float_ledger(s,'exchange{pick="'+pick+'"}',stamp,stamp+1)=={
                    tuple(sorted(labels.items())):[(stamp,12.5+n),(stamp+1,-3-n)]}
            assert {decoded_write(r)[0] for r in a.requests} == {V1}
            assert {decoded_write(r)[0] for r in b.requests} == {V2}
            # Exemplar/histogram defaults versus explicit options on fresh data.
            for pick in ['a','b']:
                require_ingestion(post_write(s,[({'__name__':'wire_hist','pick':pick},[],
                    [histogram_wire(stamp+2)],[]),({'__name__':'wire_ex','pick':pick},
                    [(stamp+2,8)],[],[(stamp+2,7,{'trace_id':'abc'})])]))
            delivery(b,'wire_hist',lambda rows:any(r['histograms'] for r in rows))
            delivery(b,'wire_ex',lambda rows:any(r['exemplar_points'] for r in rows))
            delivery(a,'wire_ex')
            assert not sent_rows(a,'wire_hist')
            assert not any(r['exemplar_points'] for r in sent_rows(a,'wire_ex'))
            hist=histogram_content(sent_rows(b,'wire_hist')[0]['histograms'][0])
            assert (hist['timestamp'],hist['count'],hist['total'],hist['positive']) == (stamp+2,3,4.5,{0:1,1:2})
            assert any((stamp+2,7,{'trace_id':'abc'}) in r['exemplar_points'] for r in sent_rows(b,'wire_ex'))
            da['send_exemplars']=True;da['send_native_histograms']=True
            config_file(s.config_path,cfg);s.reload()
            stamp=delivery_ready(s,[a,b],labels=({'pick':'a'},{'pick':'b'}))
            require_ingestion(post_write(s,[({'__name__':'enabled_hist','pick':'a'},[],[histogram_wire(stamp)],[]),
                ({'__name__':'enabled_ex','pick':'a'},[(stamp,9)],[],[(stamp,6,{'trace_id':'next'})])]))
            delivery(a,'enabled_hist',lambda rows:any(r['histograms'] for r in rows))
            delivery(a,'enabled_ex',lambda rows:any(r['exemplar_points'] for r in rows))
            # FP-14.02: outage does not stop local ingestion or another destination.
            # Both ledgers use the same identity selection so each gets every point.
            da.pop('write_relabel_configs');db.pop('write_relabel_configs')
            config_file(s.config_path,cfg);s.reload();delivery_ready(s,[a,b])
            a.mode=503
            stamp=int(time.time()*1000)
            ledger=[(stamp+i,31+i*2) for i in range(5)]
            require_ingestion(send_storage(s,storage_series({'__name__':'backlog'},ledger)))
            delivery(a,'backlog');delivery(b,'backlog',lambda rows:set(ledger)<={p for r in rows for p in r['samples']})
            assert float_ledger(s,'backlog',stamp,stamp+4)=={(('__name__','backlog'),):ledger}
            wait_for(lambda:int(time.time()*1000)-stamp,lambda age:age>3500,timeout=5)
            before=len(a.requests);a.mode=204
            wait_for(lambda:len(a.requests),lambda n:n>before,timeout=20)
            wait_for(lambda:a.points('backlog'),lambda points:set(ledger)<=points,timeout=25)
            # A permanent 400 must be distinguishable from an endlessly retried outage.
            a.mode=400
            baseline=telemetry(s,'velmora_remote_storage_samples_failed_total',remote_name='first')
            now=int(time.time()*1000)
            require_ingestion(send_storage(s,storage_series({'__name__':'refused'},[(now,71)])))
            delivery(a,'refused')
            wait_for(lambda:telemetry(s,'velmora_remote_storage_samples_failed_total',remote_name='first'),lambda n:n>baseline)
            a.mode=204
            after=(int(time.time()*1000),79)
            require_ingestion(send_storage(s,storage_series({'__name__':'post_refusal'},[after])))
            wait_for(lambda:a.points('post_refusal'),lambda points:after in points,timeout=65)
            assert not a.points('refused'), 'Permanently refused data was retried after recovery'
            s.expect_value('refused',71)
    # FP-14.02: policies share the proven sender path but have different effects.
    for label,mode,queue in [('network','close',{}),('rate_default',429,{}),
                              ('rate_retry',429,{'retry_on_http_429':True}),
                              ('aged',503,{'sample_age_limit':'2s'})]:
        with RemotePeer() as peer:
            dest=write_destination(peer,name=label)
            dest['queue_config'].update(queue)
            with StorageServer(tmp_path/label,{'scrape_configs':[],'remote_write':[dest]}) as s:
                stamp=delivery_ready(s,[peer]);peer.mode=mode
                old=(stamp,83)
                require_ingestion(send_storage(s,storage_series({'__name__':'policy'},[old])))
                wait_for(lambda:peer.attempts('policy'))
                if label=='rate_default':
                    wait_for(lambda:telemetry(s,'velmora_remote_storage_samples_failed_total',remote_name=label),lambda n:n>=1)
                elif label=='aged':
                    # After the old point is beyond the public age bound, require
                    # a fresh successfully delivered point as the negative control.
                    wait_for(lambda:int(time.time()*1000),lambda now:now-stamp>3500,timeout=5)
                else:
                    wait_for(lambda:peer.attempts('policy'),lambda rs:len(rs)>=2,timeout=10)
                peer.mode=204
                fresh=(int(time.time()*1000),97)
                require_ingestion(send_storage(s,storage_series({'__name__':'policy'},[fresh])))
                if label=='aged':
                    submitted={fresh}
                    def fresh_progress():
                        points=peer.points('policy')
                        if submitted & points:return points
                        point=(int(time.time()*1000),97)
                        if point not in submitted:
                            require_ingestion(send_storage(s,storage_series({'__name__':'policy'},[point])))
                            submitted.add(point)
                        return set()
                    wait_for(fresh_progress,timeout=65,interval=.25)
                else:
                    wait_for(lambda:peer.points('policy'),lambda points:fresh in points,timeout=65)
                if label in ('aged','rate_default'):assert old not in peer.points('policy')
                else:wait_for(lambda:peer.points('policy'),lambda points:old in points,timeout=25)
    # FP-14.02: measure visible recoverable failure from independently observed
    # request start. Retry batching and TCP cleanup need not happen at that instant.
    for label,timeout,seconds in [('timeout_default',None,30),('timeout_explicit','2s',2)]:
        with RemotePeer() as peer:
            dest=write_destination(peer,name=label)
            if timeout:dest['remote_timeout']=timeout
            with StorageServer(tmp_path/label,{'scrape_configs':[],'remote_write':[dest]}) as s:
                stamp=delivery_ready(s,[peer])
                metric='velmora_remote_storage_samples_retried_total'
                baseline=telemetry(s,metric,remote_name=label)
                peer.mode='silent'
                require_ingestion(send_storage(s,storage_series({'__name__':'timeout_probe'},[(stamp,101)])))
                starts=wait_for(lambda:[t for t,mode,r in list(peer.records) if mode=='silent'])
                wait_for(lambda:telemetry(s,metric,remote_name=label),lambda n:n>baseline,
                         timeout=max(.1,seconds+5-(time.monotonic()-starts[0])))
                elapsed=time.monotonic()-starts[0]
                assert seconds-.5<=elapsed<=seconds+5,elapsed
                peer.mode=204
                wait_for(lambda:peer.points('timeout_probe'),lambda points:(stamp,101) in points,timeout=65)
    # Metadata comes from an independently supplied exporter, not the product.
    for label,version,options,should in [('default',None,{},True),('disabled',None,{'metadata_config':{'send':False}},False),
                                      ('v2',V2,{'metadata_config':{'send':False}},True)]:
        with HTTPPeer(lambda r:metrics_response('# HELP wire_meta Work units\n# TYPE wire_meta gauge\nwire_meta 17\n'),allow_response_disconnect=True) as exporter, HTTPPeer(lambda r:acknowledge(r) if r.target=='/write' else PeerResponse(404)) as peer:
            dest=write_destination(peer,**options)
            if version:dest['protobuf_message']=version
            else:dest.setdefault('metadata_config',{})['send_interval']='1s'
            cfg={'global':{'scrape_interval':'200ms','scrape_timeout':'100ms'},
                 'scrape_configs':[scrape_job('metadata',exporter)],'remote_write':[dest]}
            with StorageServer(tmp_path/label,cfg,flags=(('--enable-feature=metadata-wal-records',) if version==V2 else ())) as s:
                s.expect_value('wire_meta',17);delivery(peer,'wire_meta')
                if should:
                    def metadata():
                        if version==V2:
                            return [(m['type'],m['help'],m['unit']) for r in sent_rows(peer,'wire_meta') for m in r['decoded_metadata']]
                        return [(one(m,1),one(m,2),one(m,4)) for req in peer.requests for m in decoded_write(req)[2]]
                    expected=(2,'Work units','') if version==V2 else (2,b'wire_meta',b'Work units')
                    found=wait_for(metadata,lambda rows:expected in rows,timeout=20)
                    assert expected in found,found
                else:
                    # Several actual measurement deliveries establish sender progress.
                    began=time.monotonic()
                    wait_for(lambda:time.monotonic()-began,lambda elapsed:elapsed>=4)
                    later=int(time.time()*1000)
                    delivery(peer,'wire_meta',lambda rows:any(t>=later for row in rows for t,v in row['samples']))
                    assert all(not decoded_write(req)[2] for req in peer.requests)


def test_remote_receiver_validation(tmp_path):
    now=int(time.time()*1000)
    with ConfigServer(tmp_path/'disabled',{'scrape_configs':[]}) as s:
        assert post_write(s,[({'__name__':'disabled'},[(now,1)],[],[])]).status==404
    with StorageServer(tmp_path/'receiver',flags=('--enable-feature=exemplar-storage',)) as s:
        for version in [V1,V2]:
            name='valid_'+('one' if version==V1 else 'two')
            baseline=telemetry(s,'velmora_api_remote_write_invalid_labels_samples_total')
            reply=require_ingestion(post_write(s,[({'__name__':name},[(now,13)],[],[])] ,version))
            if version==V2:
                written(reply,(1,0,0))
            assert telemetry(s,'velmora_api_remote_write_invalid_labels_samples_total')==baseline
            s.expect_value(name,13)
        unicode_labels={'__name__':'温度.mean','café':'grün'}
        reply=require_ingestion(post_write(s,[(unicode_labels,[(now,17)],[],[])],V2))
        written(reply,(1,0,0))
        observed=stored_matrix(s,'{__name__="温度.mean"}',now,now)
        assert len(observed)==1 and observed[0]['metric']==unicode_labels
        assert [(round(t*1000),float(v)) for t,v in observed[0]['values']]==[(now,17)]
        bad=http_request(s.url+'/api/v1/write',method='POST',body=b'not snappy',headers={'Content-Type':'application/x-protobuf','Content-Encoding':'snappy','X-Prometheus-Remote-Write-Version':'0.1.0'})
        require_ingestion(bad,400)
        # Label violations differ in outward outcome but never store invalid data.
        invalid=[[],[('__name__','')],[('','x'),('__name__','bad_empty')],
                 [('__name__','bad_duplicate'),('x','a'),('x','b')],
                 [('__name__',b'bad_\xff')],[('__name__','bad_value'),('x',b'\xff')]]
        for i,labels in enumerate(invalid):
            before=telemetry(s,'velmora_api_remote_write_invalid_labels_samples_total')
            require_ingestion(post_write(s,[(labels,[(now,19)],[],[])]))
            wait_for(lambda:telemetry(s,'velmora_api_remote_write_invalid_labels_samples_total'),lambda n:n==before+1)
            good='retained_'+str(i)
            reply=require_ingestion(post_write(s,[({'__name__':good},[(now,23+i)],[],[]),(labels,[(now,19)],[],[])],V2),400)
            written(reply,(1,0,0))
            s.expect_value(good,23+i)
        assert s.vector('{__name__=~"bad_.*"}')==[]
        all_series=s.data('series',**{'match[]':'{__name__=~".+"}'})
        assert all(row.get('__name__','').startswith(('valid_','retained_')) or row==unicode_labels for row in all_series),all_series
        # FP-14.06: independent invalid histogram representations with nearby
        # valid count controls. Every refusal is followed by positive ingestion.
        invalid_hist=[dict(count=2),dict(buckets=(-1,4)),dict(count=-1,floating=True),
            dict(schema=-53,custom=(2,1)),dict(schema=-53,custom=(1,2),zero=1,count=4)]
        for i,options in enumerate(invalid_hist):
            name='invalid_hist_'+str(i)
            require_ingestion(post_write(s,[({'__name__':name},[],[histogram_wire(now,**options)],[])],V2),400)
            assert s.vector(name)==[]
            reply=require_ingestion(post_write(s,[({'__name__':'control_hist_'+str(i)},[],[histogram_wire(now)],[])],V2))
            written(reply,(0,1,0))
            control=s.vector('control_hist_'+str(i))
            assert len(control)==1
            assert float(control[0]['histogram'][1]['count'])==3 and float(control[0]['histogram'][1]['sum'])==4.5
        # Undefined sums allow extra unbucketed observations, not deficits.
        require_ingestion(post_write(s,[({'__name__':'nan_sum'},[],[histogram_wire(now,count=4,total=math.nan)],[])],V2))
        undefined=s.vector('nan_sum')
        assert len(undefined)==1 and float(undefined[0]['histogram'][1]['count'])==4
        assert math.isnan(float(undefined[0]['histogram'][1]['sum']))
        require_ingestion(post_write(s,[({'__name__':'nan_deficit'},[],[histogram_wire(now,count=2,total=math.nan)],[])],V2),400)
        assert s.vector('nan_deficit')==[]
        # Wide 60s reserves around the public ten-minute threshold avoid clock races.
        for suffix,offset,status in [('near',540000,204),('far',660000,400)]:
            require_ingestion(post_write(s,[({'__name__':'future_'+suffix},[(now+offset,37)],[],[])],V2),status)
            if status==204:
                points=stored_matrix(s,'future_'+suffix,now+offset,now+offset)[0]['values']
                assert [(round(t*1000),float(v)) for t,v in points]==[(now+offset,37)]
            else:assert stored_matrix(s,'future_'+suffix,now+offset,now+offset)==[]
        reply=require_ingestion(post_write(s,[({'__name__':'valid_ex'},[(now,39)],[],[(now+540000,5,{'trace':'near'})])],V2))
        written(reply,(1,0,1))
        assert exemplars_for(s,'valid_ex',now,now+700000)=={(('__name__','valid_ex'),):[(now+540000,5,{'trace':'near'})]}
        reply=require_ingestion(post_write(s,[({'__name__':'future_ex'},[(now,41)],[],[(now+660000,3,{'trace':'far'})])],V2))
        written(reply,(1,0,0))
        s.expect_value('future_ex',41)
        assert exemplars_for(s,'future_ex',now,now+700000)=={}
    for version,other in [(V1,V2),(V2,V1)]:
        with StorageServer(tmp_path/('only1' if version==V1 else 'only2'),flags=(
            '--web.remote-write-receiver.accepted-protobuf-messages='+version,)) as s:
            require_ingestion(post_write(s,[({'__name__':'selected'},[(now,43)],[],[])],version));s.expect_value('selected',43)
            require_ingestion(post_write(s,[({'__name__':'not_selected'},[(now,47)],[],[])],other),415)
            assert s.vector('not_selected')==[]


def test_remote_read_serving(tmp_path):
    # Seed through collection, independently of the receiver under test.
    now=int(time.time()*1000)-5000
    state=[now,2.5]
    def floats(request):
        return metrics_response(f'read_float{{side="left"}} {state[1]} {state[0]}\nread_other 19 {now}\n')
    h=wire_int(1,3)+wire_double(2,4.5)+wire_int(5,0)+wire_message(12,wire_int(1,0)+wire_int(2,2))+wire_int(13,2)+wire_int(13,2)
    # Build delimited MetricFamily directly: field 4 Metric includes timestamp_ms 6.
    metric=wire_int(6,now)+wire_message(7,h)
    family=wire_message(1,b'read_hist')+wire_int(3,4)+wire_message(4,metric)
    from F03_helpers import wire_uint
    from F06_helpers import PROTO_TYPE
    with HTTPPeer(floats,allow_response_disconnect=True) as f, HTTPPeer(lambda r:PeerResponse(200,(('Content-Type',PROTO_TYPE),),wire_uint(len(family))+family),allow_response_disconnect=True) as hp:
        cfg={'global':{'scrape_interval':'200ms','scrape_timeout':'100ms'},'scrape_configs':[
            scrape_job('floats',f),scrape_job('native',hp,scrape_native_histograms=True)]}
        with ConfigServer(tmp_path/'read',cfg,flags=('--enable-feature=native-histograms',)) as s:
            assert s.data('status/flags')['storage.remote.read-sample-limit']=='50000000'
            ledger=[]
            for delta,value in [(0,2.5),(117,9.25),(953,-7)]:
                state[:]=[now+delta,value];s.expect_value('read_float',value);ledger.append((now+delta,value))
            wait_for(lambda:s.vector('read_hist'))
            queries=[read_query(now,now+953,[(2,'__name__','read_float|read_hist')]),
                     read_query(now+117,now+117,[(0,'__name__','read_float')])]
            rows=ordinary_rows(post_read(s,queries))
            left=[r for r in rows[0] if r['labels']['__name__']=='read_float'];assert len(left)==1
            assert left[0]['labels']=={'__name__':'read_float','side':'left','job':'floats','instance':f.url.split('://')[1]}
            assert left[0]['samples']==ledger
            assert rows[1][0]['samples']==[ledger[1]]
            hr=[r for r in rows[0] if r['labels']['__name__']=='read_hist'];assert len(hr)==1
            assert hr[0]['labels']=={'__name__':'read_hist','job':'native','instance':hp.url.split('://')[1]}
            content=histogram_content(hr[0]['histograms'][0])
            assert content==dict(timestamp=now,schema=0,threshold=0,count=3,zero=0,total=4.5,positive={0:1,1:2},negative={})
            streamed=streamed_rows(post_read(s,queries[:1],True))
            got=[(t,v) for i,ls,t,v in streamed if ls['__name__']=='read_float']
            assert sorted(got)==ledger,streamed
            hs=[(t,v) for i,ls,t,v in streamed if ls['__name__']=='read_hist']
            assert len(hs)==1 and hs[0][0]==now
            assert hs[0][1]==dict(count=3,total=4.5,zero=0,schema=0,threshold=0,positive={0:1,1:2},negative={})
            assert all(i==0 and ls==(left[0]['labels'] if ls['__name__']=='read_float' else hr[0]['labels']) for i,ls,t,v in streamed)
            invalid=http_request(s.url+'/api/v1/read',method='POST',body=b'bad',headers={'Content-Type':'application/x-protobuf','Content-Encoding':'snappy','X-Prometheus-Remote-Read-Version':'0.1.0'})
            require_ingestion(invalid,400)
            assert ordinary_rows(post_read(s,queries))[1][0]['samples']==[ledger[1]]
        # Reopen same store to vary public limit, preserving the independently
        # seeded data; no receiver dependency and no repeated scrape changes.
        for name,limit in [('exact',4),('exceeded',3),('unlimited',0)]:
            with ConfigServer(tmp_path/'read',{'scrape_configs':[]},flags=(f'--storage.remote.read-sample-limit={limit}',)) as s:
                response=post_read(s,queries)
                if limit==3:require_ingestion(response,400)
                else:assert ordinary_rows(response)[0][0]
                assert streamed_rows(post_read(s,queries[:1],True))


def test_remote_sources_in_queries(tmp_path):
    stamp=int(time.time()*1000)
    status=[200]
    def respond(request):
        if status[0]!=200:return PeerResponse(status[0],body=b'unavailable')
        queries=fields(__import__('F01_helpers').snappy_block(request.body)).get(1,[])
        results=b''
        for q in queries:
            matchers=query_matchers(fields(q))
            region=next((v for k,n,v in matchers if k==0 and n=='region'),'north')
            results+=wire_message(1,wire_message(1,storage_series(
                {'__name__':'remote_mix','origin':'remote','region':region,'scope':'allowed'},[(stamp,29)])))
        return PeerResponse(200,(('Content-Type','application/x-protobuf'),('Content-Encoding','snappy')),snappy_literal(results))
    with HTTPPeer(respond) as peer:
        cfg={'global':{'external_labels':{'region':'north'}},'scrape_configs':[],
             'remote_read':[{'url':peer.url+'/read','read_recent':True,'required_matchers':{'scope':'allowed'}}]}
        with StorageServer(tmp_path/'client',cfg) as s:
            require_ingestion(send_storage(s,storage_series({'__name__':'remote_mix','origin':'local','scope':'allowed'},[(stamp,11)])))
            assert s.vector('remote_mix{scope="other"}')==[]
            assert not peer.requests
            assert len(s.vector('remote_mix'))==1
            assert not peer.requests
            rows=s.vector('remote_mix{scope="allowed"}')
            assert {r['metric']['origin']:float(r['value'][1]) for r in rows}=={'local':11,'remote':29}
            assert next(r['metric'] for r in rows if r['metric']['origin']=='remote')=={'__name__':'remote_mix','origin':'remote','scope':'allowed'}
            assert (0,'region','north') in query_matchers(captured_queries(peer)[-1])
            rows=s.vector('remote_mix{scope="allowed",region="south"}')
            assert len(rows)==1 and rows[0]['metric']['region']=='south' and float(rows[0]['value'][1])==29
            assert (0,'region','south') in query_matchers(captured_queries(peer)[-1])
            cfg['remote_read'][0]['filter_external_labels']=False;config_file(s.config_path,cfg);s.reload()
            rows=s.vector('remote_mix{scope="allowed"}')
            assert 'region' in next(r['metric'] for r in rows if r['metric']['origin']=='remote')
            assert not any(n=='region' for k,n,v in query_matchers(captured_queries(peer)[-1]))
            status[0]=503
            reply=http_request(s.url+'/api/v1/query',params={'query':'remote_mix{scope="allowed"}'}).json()
            assert reply['status']=='success' and reply.get('warnings'),reply
            assert len(reply['data']['result'])==1 and float(reply['data']['result'][0]['value'][1])==11
    # Default/recent gates are measured against an independently imported day
    # of persisted history, not a self-reported storage boundary.
    root=tmp_path/'history'
    end=int(time.time()*1000)-3600000
    start=end-30*3600000
    import_storage(root,[('history_local','one',start,3),('history_local','one',end,5)])
    with HTTPPeer(lambda r:remote_response()) as peer:
        cfg={'scrape_configs':[],'remote_read':[{'url':peer.url+'/read'}]}
        with ConfigServer(root,cfg) as s:
            requested_start=start-3600000
            s.data('query_range',query='history_local',start=str(requested_start/1000),end=str(end/1000),step='3600')
            q=captured_queries(peer)[-1]
            boundary=q.get(2,[0])[0]
            persisted=s.data('status/tsdb/blocks')['blocks']
            assert persisted and min(row['minTime'] for row in persisted)<=boundary<end,q
            before=len(peer.requests)
            s.data('query_range',query='history_local',start=str((boundary+600000)/1000),end=str((end+600000)/1000),step='3600')
            assert len(peer.requests)==before
            cfg['remote_read'][0]['read_recent']=True;config_file(s.config_path,cfg);s.reload()
            s.data('query_range',query='history_local',start=str(requested_start/1000),end=str(end/1000),step='3600')
            assert captured_queries(peer)[-1][2][0]==end
    from F00_helpers import CancellationPeer
    for label,timeout,seconds in [('default',None,60),('explicit','2s',2)]:
        with CancellationPeer() as peer:
            cfg={'scrape_configs':[],'remote_read':[{'url':peer.url+'/read','read_recent':True}]}
            if timeout:cfg['remote_read'][0]['remote_timeout']=timeout
            with StorageServer(tmp_path/('read_timeout_'+label),cfg) as s:
                stamp=int(time.time()*1000)
                require_ingestion(send_storage(s,storage_series({'__name__':'timeout_local'},[(stamp,53)])))
                began=time.monotonic()
                response=http_request(s.url+'/api/v1/query',params={'query':'timeout_local'},timeout=seconds+10)
                elapsed=time.monotonic()-began
                reply=response.json()
                assert response.status==200 and reply['status']=='success' and reply.get('warnings'),reply
                assert seconds-.5<=elapsed<=seconds+6,elapsed
                assert len(reply['data']['result'])==1 and float(reply['data']['result'][0]['value'][1])==53
                assert peer.requests
