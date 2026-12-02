# feature: F00
"""Controlled remote peer: successful receives are distinct from refused attempts."""
import http.server
import socket
import threading
import time
from _helpers import PeerRequest, PeerResponse
from F00_helpers import decoded_write, V2


def acknowledge(request):
    version,rows,_=decoded_write(request)
    counts=[sum(len(row[key]) for row in rows) for key in ('samples','histograms','exemplars')]
    headers=tuple(('X-Prometheus-Remote-Write-'+name+'-Written',str(count))
                  for name,count in zip(('Samples','Histograms','Exemplars'),counts)) if version==V2 else ()
    return PeerResponse(204,headers)


class RemotePeer:
    def __init__(self):
        self.mode=204
        self.records=[]
        self.errors=[]
        self.stop=threading.Event()
        owner=self
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                try:
                    self.connection.settimeout(5)
                    length=int(self.headers['Content-Length'])
                    body=self.rfile.read(length)
                    assert len(body)==length
                    request=PeerRequest('POST',self.path,tuple(self.headers.items()),body)
                    mode=owner.mode if self.path=='/write' else 404
                    owner.records.append((time.monotonic(),mode,request))
                    if mode=='silent':
                        owner.stop.wait(100)
                        return
                    if mode=='close':
                        self.connection.shutdown(socket.SHUT_RDWR)
                        return
                    self.send_response(mode)
                    if mode==204:
                        for key,value in acknowledge(request).headers:self.send_header(key,value)
                    self.send_header('Content-Length','0')
                    self.end_headers()
                except (BrokenPipeError,ConnectionResetError):pass
                except BaseException as e:owner.errors.append(e)
        self.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.daemon_threads=True
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.05},daemon=True)
        self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)
    @property
    def requests(self):
        assert not self.errors,self.errors
        return [r for _,_,r in list(self.records)]
    def attempts(self,name,*,success=False):
        assert not self.errors,self.errors
        return [(start,r) for start,status,r in list(self.records) if (not success or status==204)
                and any(row['labels'].get('__name__')==name for row in decoded_write(r)[1])]
    def points(self,name):
        return {p for _,r in self.attempts(name,success=True) for row in decoded_write(r)[1]
                if row['labels'].get('__name__')==name for p in row['samples']}
    def __enter__(self):return self
    def __exit__(self,*exc):
        self.stop.set();self.server.shutdown();self.thread.join(3);self.server.server_close()
        assert not self.errors,self.errors
