#!/usr/bin/env python3
"""Stock 20-turn image history scenario against bounded loopback canned upstream."""
import argparse,datetime,hashlib,http.server,json,os,re,shutil,subprocess,sys,threading,time,traceback,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];HERE=ROOT/'scenarios/native-image-result'
sys.path.insert(0,str(HERE));sys.path.insert(0,str(ROOT/'scenarios/upgrade-gate'))
from compatibility import detect_runtime
sys.path.insert(0,str(ROOT));import capture,rig
from analyze import measure,consecutive
from qualify import tool_response
from native_result import finish
from storage import read_storage
from compaction import evidence as compaction_evidence
sha=lambda x:hashlib.sha256(x).hexdigest()
def require(c,m):
 if not c:raise RuntimeError(m)
def main():
 p=argparse.ArgumentParser();p.add_argument('--cli',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--fixture',type=Path,required=True);a=p.parse_args()
 run=a.out.resolve();run.mkdir(parents=True,exist_ok=False);cli=a.cli.resolve();fixture=a.fixture.resolve();node=shutil.which('node');version=json.loads((cli.parent/'package.json').read_text())['version']
 capability=detect_runtime(cli,version);require(capability['qualified'],'actual published source capability unqualified');capture.verify_rig()
 (run/'source-capability.json').write_text(json.dumps(capability,indent=2)+'\n')
 manifest=json.loads((fixture/'manifest.json').read_text());response=rig.events()
 bundle=run/'frozen-fixture';bundle.mkdir();(bundle/'manifest.json').write_bytes((fixture/'manifest.json').read_bytes())
 for row in manifest['turns']:
  if 'file' in row:
   raw=(fixture/row['file']).read_bytes();require(sha(raw)==row['sha256'] and len(raw)==row['bytes'],'frozen image differs');(bundle/row['file']).write_bytes(raw)
 def save(name,value):
  target=run/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(value if isinstance(value,bytes) else (json.dumps(value,indent=2)+'\n').encode())
 rows=[];receipts=[];storage=[];errors=[];active=0;gateway=None;observer=None;lock=threading.Lock()
 class Handler(http.server.BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def do_POST(self):
   raw=self.rfile.read(int(self.headers.get('Content-Length',0)))
   with lock:
    n=len(rows)+1;file=f'{n:02d}-request.body';save(file,raw)
    record={'n':n,'file':file,'activeTurn':active,'path':self.path,'receivedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'requestBytes':len(raw),'requestSha256':sha(raw)};rows.append(record);save('rows.json',rows)
   try:
    require(n<=manifest['hardRequestCeiling'],'hard bounded request ceiling')
    require(self.path in ('/v1/messages','/messages'),'unexpected path')
    body=json.loads(raw);require(body['model']=='repro','unknown model')
    require(1<=active<=len(manifest['turns']),'background request')
    within=sum(r['activeTurn']==active for r in rows);image=active<=manifest['imageTurns'];require(within<=(2 if image else 1),'extra request within turn rejected')
    require(manifest['turns'][active-1]['message'] in raw.decode(),'expected ordinary source turn absent')
    require(body.get('stream') is True,'expected streaming Messages route')
    record.update(measure(raw));record['toolCount']=len(body.get('tools',[]));record['syntheticUsage']=True
    reply=response
    if image and within==1:
     names=[t['name'] for t in body.get('tools',[])];require('read' in names,'stock read not exposed')
     reply=tool_response(str(fixture/manifest['turns'][active-1]['file']),active)
    elif image:
     require(record['images'],'read followup has no actual image: setup invalid')
    record['withinTurn']=within;record['phase']='tool-use' if image and within==1 else 'tool-result' if image else 'plain'
    save('rows.json',rows);save(f'{n:02d}-response.body',reply)
    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(reply)));self.end_headers();self.wfile.write(reply);self.wfile.flush()
   except BaseException as ex:
    errors.append({'request':n,'error':str(ex),'trace':traceback.format_exc()});save('errors.json',errors)
    try:self.send_response(400);self.end_headers()
    except OSError:pass
 server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start();gp=capture.free_port()
 home,state,work=[run/n for n in ('home','state','workspace')]
 for d in (home,state,work):d.mkdir(mode=0o700)
 config={'gateway':{'mode':'local','bind':'loopback','port':gp,'auth':{'mode':'token','token':'synthetic-only'}},'agents':{'defaults':{'workspace':str(work),'skipBootstrap':True,'utilityModel':'','timeoutSeconds':120,'model':{'primary':'fixture/repro','fallbacks':[]}}},'models':{'mode':'replace','catalogRefresh':{'enabled':False},'providers':{'fixture':{'baseUrl':f'http://127.0.0.1:{server.server_port}','api':'anthropic-messages','apiKey':'synthetic-only','models':[{'id':'repro','name':'Synthetic image replay','contextWindow':200000,'maxTokens':2048,'input':['text','image'],'cost':{'input':0,'output':0,'cacheRead':0,'cacheWrite':0}}]}}},'tools':{'profile':'full','codeMode':False,'toolSearch':{'enabled':True,'mode':'tools'}},'plugins':{'enabled':False,'slots':{'memory':'none'}},'update':{'checkOnStart':False},'cron':{'enabled':False},'browser':{'enabled':False},'discovery':{'mdns':{'mode':'off'}},'logging':{'level':'debug','file':str(run/'gateway-file.log')}}
 save('state/openclaw.json',config)
 for n in ('runtime-user.npmrc','runtime-global.npmrc'):(run/n).write_text('')
 (run/'runtime-npm-cache').mkdir()
 env={'NPM_CONFIG_USERCONFIG':str(run/'runtime-user.npmrc'),'NPM_CONFIG_GLOBALCONFIG':str(run/'runtime-global.npmrc'),'NPM_CONFIG_CACHE':str(run/'runtime-npm-cache'),'HOME':str(home),'PATH':str(Path(node).parent)+':/usr/bin:/bin','LANG':'C.UTF-8','TZ':'UTC','SHELL':'/bin/bash','OPENCLAW_STATE_DIR':str(state),'OPENCLAW_CONFIG_PATH':str(state/'openclaw.json'),'OPENCLAW_AGENT_DIR':str(state/'agents/main/agent'),'OPENCLAW_GATEWAY_TOKEN':'synthetic-only','OPENCLAW_NO_RESPAWN':'1'};save('isolated-env.json',env)
 save('frozen-inputs.json',{'fixtureManifestSha256':sha((fixture/'manifest.json').read_bytes()),'fixture':str(fixture),'fixtureBundle':{'schema':'native-frozen-fixture-bundle-v1','relativePath':'frozen-fixture','manifestSha256':sha((fixture/'manifest.json').read_bytes())},'responseSha256':sha(response),'sourceFiles':{str(f.relative_to(ROOT)):sha(f.read_bytes()) for f in HERE.rglob('*') if f.is_file() and '__pycache__' not in f.parts},'sealedFiles':{n:sha((ROOT/n).read_bytes()) for n in ('capture.py','rig.py','provenance.json')},'version':version,'configSha256':sha((state/'openclaw.json').read_bytes()),'compatibilityDriver':{'schema':'native-compatibility-driver-v1','profile':capability['profile']['id'],'files':{str(f.relative_to(ROOT)):sha(f.read_bytes()) for f in [ROOT/'scenarios/upgrade-gate'/name for name in ('compatibility.py','source-profiles.json','native-v1/run.py','native-v1/native_result.py')]}}})
 def snapshot(turn,archive=False):
  target=run/('initial-durable' if turn==0 else 'final-durable') if archive else None
  if target:target.mkdir(exist_ok=True)
  value=read_storage(state,turn,target);storage.append(value);save('storage.json',storage);return value
 try:
  proc=subprocess.run([node,str(cli),'config','validate'],env=env,cwd=run,capture_output=True,timeout=40);save('config-validate.stdout',proc.stdout);save('config-validate.stderr',proc.stderr);require(proc.returncode==0,'config validation failed')
  with (run/'gateway.log').open('wb') as log:gateway=subprocess.Popen([node,str(cli),'gateway','run','--bind','loopback','--port',str(gp)],env=env,cwd=run,stdout=log,stderr=subprocess.STDOUT)
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+90
  while time.monotonic()<deadline:
   require(gateway.poll() is None,'Gateway startup failed')
   try:
    with opener.open(f'http://127.0.0.1:{gp}/readyz',timeout=.5) as r:
     if r.status==200:break
   except OSError:time.sleep(.5)
  else:raise RuntimeError('Gateway readiness timeout')
  with (run/'observer.log').open('wb') as log:observer=subprocess.Popen([node,str(HERE/'observe.mjs'),str(cli),f'ws://127.0.0.1:{gp}',str(run/'ws-events.jsonl')],env=env,cwd=run,stdout=log,stderr=subprocess.STDOUT)
  deadline=time.monotonic()+25
  while time.monotonic()<deadline:
   require(observer.poll() is None,'WS observer exited')
   if (run/'ws-events.jsonl').exists() and '"type":"hello"' in (run/'ws-events.jsonl').read_text():break
   time.sleep(.25)
  else:raise RuntimeError('WS observer handshake failed')
  snapshot(0,True)
  for turn in range(1,len(manifest['turns'])+1):
   active=turn
   proc=subprocess.run([node,str(HERE/'driver.mjs'),str(cli),f'ws://127.0.0.1:{gp}',str(fixture),str(turn)],env=env,cwd=run,capture_output=True,timeout=125)
   save(f'turn-{turn:02d}.stdout',proc.stdout);save(f'turn-{turn:02d}.stderr',proc.stderr);require(proc.returncode==0,f'turn {turn} driver failed exit {proc.returncode}')
   lines=[l for l in proc.stdout.decode().splitlines() if l.startswith('ROW3_RECEIPT ')];require(len(lines)==1,'missing actual terminal receipt');receipt=json.loads(lines[0][len('ROW3_RECEIPT '):]);receipts.append(receipt);save('terminal-receipts.json',receipts)
   require(receipt['wait'].get('status')=='ok','run not terminal OK');require(len(rows)==2*min(turn,manifest['imageTurns'])+max(0,turn-manifest['imageTurns']) and not errors,'unexpected provider sequence');snapshot(turn)
   print(json.dumps({'turn':turn,'requestBytes':rows[-1]['requestBytes'],'images':len(rows[-1]['images']),'transcriptBytes':storage[-1]['transcriptBytes'],'eventCount':storage[-1]['eventCount']}),flush=True)
  active=0;time.sleep(2);snapshot(len(manifest['turns']),True)
  ws=[json.loads(l) for l in (run/'ws-events.jsonl').read_text().splitlines()]
  logs='\n'.join(p.read_text(errors='replace') for p in (run/'gateway.log',run/'gateway-file.log') if p.exists())
  compact=compaction_evidence(ws,logs,storage,receipts)
  save('compaction.json',compact)
  comparisons=[consecutive(a,b,a['file'],b['file']) for a,b in zip(rows,rows[1:])];save('consecutive.json',comparisons)
  result=finish(run,version,manifest,rows,receipts,storage,compact,cli)
  save('result.json',result);print(json.dumps(result,indent=2),flush=True)
 except BaseException as ex:
  save('STOP.json',{'verdict':'SETUP_UNQUALIFIED','error':str(ex),'trace':traceback.format_exc(),'requests':len(rows),'terminalOK':len(receipts)});raise
 finally:
  active=0
  for proc in (observer,gateway):
   if proc:
    proc.terminate()
    try:proc.wait(15)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
  server.shutdown();server.server_close();snapshot(len(receipts),True)
if __name__=='__main__':main()
