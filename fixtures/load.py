"""Generate trace, initial, sparse and dense public backend workloads."""
import sys,json
from pathlib import Path
mode=sys.argv[1];out=sys.stdout.buffer
if mode=='initial':
    json.dump({str(k):list(range(k*64,(k+1)*64)) for k in range(4096)},sys.stdout,separators=(',',':'))
elif mode=='trace':
    lines=Path(__file__).with_name('replay.ndjson').read_bytes().splitlines()
    for line in lines:
        out.write(line[:-2]+b',"trace":"')
        for _ in range(1024):out.write(b'x'*65536)
        out.write(b'"}]\n')
elif mode in ('sparse','dense'):
    # Same initial state, 16 sequential successful patches; only write coverage differs.
    for batch in range(16):
        keys=range(4096) if mode=='dense' else range(1)
        ops=[{'op':'replace','path':'/'+str(k)+'/0','value':batch} for k in keys]
        out.write(json.dumps(ops,separators=(',',':')).encode()+b'\n')
else:raise SystemExit('trace|initial|sparse|dense')
