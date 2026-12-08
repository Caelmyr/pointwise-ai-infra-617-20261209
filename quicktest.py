import json,subprocess,sys,tempfile,pathlib
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)/'out.json'
 r=subprocess.run([sys.executable,'-B','patch_relay.py','fixtures/initial.json','--output',str(p)],input=pathlib.Path('fixtures/normal.ndjson').read_bytes(),stdout=subprocess.PIPE,check=True)
 assert json.loads(r.stdout)['status']=='commit'
 assert json.load(open(p))['routes']['blue']==[10,20,30,40,50]
print('normal append OK')
