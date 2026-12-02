# feature: F19
"""Real HTTP and event-stream observations layered on the session driver."""

from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from F02_helpers import f02_assert_completed
from F18_helpers import f18_execute


F19_JS = r'''
const f19HTTP=require('node:http');
async function f19Request(server, resource, options={}) {
  const {tls,...requestOptions}=options;
  const transport=tls ? require('node:https') : f19HTTP;
  return f08Bounded(new Promise((resolve,reject)=>{
    const request=transport.request({hostname:'127.0.0.1',port:server.port,path:resource,
      agent:false,...(tls||{}),...requestOptions},response=>{
      const chunks=[];
      const clientAddress=response.socket.localAddress+':'+response.socket.localPort;
      response.on('data',chunk=>chunks.push(chunk));
      response.on('error',reject);
      response.on('end',()=>resolve({status:response.statusCode,headers:response.headers,
        body:Buffer.concat(chunks),clientAddress}));
    });
    request.on('error',reject);
    request.setTimeout(5000,()=>request.destroy(new Error('HTTP response timed out')));
    request.end();
  }));
}
// The Node client discards any bytes after the headers of a HEAD response, so the
// omitted body is observed on the socket.
async function f19RawHead(server, resource) {
  return f08Bounded(new Promise((resolve,reject)=>{
    const chunks=[];
    let timer,done=false;
    const socket=require('node:net').connect(server.port,'127.0.0.1',()=>socket.write(
      `HEAD ${resource} HTTP/1.1\r\nHost: 127.0.0.1:${server.port}\r\nConnection: close\r\n\r\n`));
    const finish=()=>{
      if(done) return;
      done=true;clearTimeout(timer);socket.destroy();
      const all=Buffer.concat(chunks),end=all.indexOf('\r\n\r\n');
      if(end<0) reject(new Error('Incomplete HEAD response'));
      else resolve({statusLine:all.subarray(0,end).toString('latin1').split('\r\n')[0],body:all.subarray(end+4)});
    };
    socket.on('data',chunk=>{
      chunks.push(chunk);
      // A server may keep the connection open; trailing bytes get a short chance to show.
      if(!timer&&Buffer.concat(chunks).includes('\r\n\r\n')) timer=setTimeout(finish,300);
    });
    socket.on('end',finish);
    socket.on('error',error=>{if(!done) {done=true;clearTimeout(timer);reject(error);}});
  }));
}
function f19NoHeadBody(raw, status) {
  assert.match(raw.statusLine,new RegExp('^HTTP/1\\.[01] '+status+'( |$)'));
  assert.deepEqual(raw.body,Buffer.alloc(0));
}
function f19Type(response) {
  return response.headers['content-type'].split(';')[0].trim().toLowerCase();
}
async function f19Serve(ctx, options={}) {
  return ctx.serve({host:'127.0.0.1',port:0,...options});
}
function f19Body(response, expected, status=200) {
  assert.equal(response.status,status);
  assert.deepEqual(response.body,Buffer.from(expected));
}
function f19Answer(response, expected) {
  assert.equal(response.status,200);
  assert.deepEqual(plain(executeCommonJS(response.body.toString()).answer),expected);
}
async function f19Stream(server) {
  const events=[],waiters=[];
  let terminal,request,response,closed;
  const ended=new Promise(resolve=>closed=resolve);
  const fail=error=>{terminal=error;while(waiters.length) waiters.shift().reject(error);};
  await f08Bounded(new Promise((resolve,reject)=>{
    request=f19HTTP.get({host:'127.0.0.1',port:server.port,path:'/velnora',
      agent:false,headers:{Accept:'text/event-stream'}},res=>{
      response=res;
      try {
        assert.equal(res.statusCode,200);
        assert.equal(res.headers['content-type'].split(';')[0].trim().toLowerCase(),'text/event-stream');
      } catch(error) {reject(error);res.destroy();return;}
      let pending='',event='',data=[];
      res.setEncoding('utf8');
      res.on('data',chunk=>{
        try {
          pending+=chunk;
          let end;
          while((end=pending.indexOf('\n'))>=0) {
            const line=pending.slice(0,end).replace(/\r$/,'');pending=pending.slice(end+1);
            if(line==='') {
              if(event==='change') {
                const value=JSON.parse(data.join('\n'));
                if(waiters.length) waiters.shift().resolve(value);else events.push(value);
              }
              event='';data=[];
            } else if(line.startsWith('event:')) event=line.slice(6).trimStart();
            else if(line.startsWith('data:')) data.push(line.slice(5).trimStart());
          }
        } catch(error) {fail(error);}
      });
      res.on('error',fail);
      res.on('end',()=>fail(new Error('Change stream ended')));
      res.on('close',closed);
      resolve();
    });
    request.on('error',error=>{reject(error);fail(error);});
  }));
  return {
    next:()=>f08Bounded(new Promise((resolve,reject)=>{
      if(terminal) reject(terminal);
      else if(events.length) resolve(events.shift());
      else waiters.push({resolve,reject});
    })),
    close:()=>{response.destroy();request.destroy();},
    ended,
  };
}
function f19Changes(event, expected) {
  for(const field of ['added','removed','updated']) {
    assert.ok(Array.isArray(event[field]));
    assert.equal(new Set(event[field]).size,event[field].length);
    assert.deepEqual(new Set(event[field]),new Set(expected[field]||[]));
  }
}
'''


def f19_execute(files, body):
    return f18_execute(files, F19_JS + body)


def f19_project(files, body):
    return f02_assert_completed(f19_execute(files, body))


def f19_links(document, directory):
    """Read HTML anchor destinations without depending on listing layout."""
    class Links(HTMLParser):
        def __init__(self):
            super().__init__()
            self.destinations = set()

        def handle_starttag(self, tag, attrs):
            if tag == "a":
                for name, value in attrs:
                    if name == "href" and value is not None:
                        self.destinations.add(urlparse(urljoin(directory, value)).path)

    parser = Links()
    parser.feed(document)
    parser.close()
    return parser.destinations
