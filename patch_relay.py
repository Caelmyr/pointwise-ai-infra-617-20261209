"""Local patch replay and committed configuration publication."""
import argparse,hashlib,json,os,sys,tempfile
from wire import Reader
from patches import Session

def digest(routes):return hashlib.sha256(json.dumps(routes,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
def publish(path,rev,routes):
    folder=os.path.dirname(os.path.abspath(path));fd,tmp=tempfile.mkstemp(prefix='.route-',dir=folder)
    try:
        with os.fdopen(fd,'w') as f:json.dump({'rev':rev,'routes':routes},f,ensure_ascii=True,separators=(',',':'))
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('initial');ap.add_argument('--output',required=True);ap.add_argument('--chunk-size',type=int,default=4096);ns=ap.parse_args()
    if not 1<=ns.chunk_size<=1048576:ap.error('chunk size')
    with open(ns.initial) as f:routes=json.load(f)
    assert isinstance(routes,dict) and len(routes)<=4096
    assert all(isinstance(k,str) and len(k)<=64 and isinstance(a,list) and all(type(v)is int and -2147483648<=v<=2147483647 for v in a) for k,a in routes.items())
    assert sum(map(len,routes.values()))<=262144
    rev=0;batch=0;publish(ns.output,rev,routes)
    def fresh():
        s=Session(routes);return s,Reader(s.apply)
    session,reader=fresh();active=False;bad=False
    def end():
        nonlocal session,reader,active,bad,routes,rev,batch
        if not active:return
        valid=not bad
        if valid:
            try:reader.finish()
            except (ValueError,TypeError,UnicodeError):valid=False
        candidate=session.finish(valid)
        status='invalid' if not valid else 'reject' if session.failed is not None else 'commit'
        routes=candidate
        if status=='commit':rev+=1;publish(ns.output,rev,routes)
        print(json.dumps({'batch':batch,'status':status,'rev':rev,'failed':session.failed if valid else None,'sha256':digest(routes)}),flush=True)
        batch+=1;session,reader=fresh();active=False;bad=False
    while True:
        data=sys.stdin.buffer.read(ns.chunk_size)
        if not data:break
        parts=data.split(b'\n')
        for i,p in enumerate(parts):
            if p.strip() or active:
                active=True
                if not bad:
                    try:reader.feed(p)
                    except (ValueError,TypeError,UnicodeError):bad=True
            if i<len(parts)-1:end()
    end()
if __name__=='__main__':main()
