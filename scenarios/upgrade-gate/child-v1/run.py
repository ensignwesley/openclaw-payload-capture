#!/usr/bin/env python3
"""Two real children -> stock yield -> actual completion(s) -> next ordinary turn."""
import argparse, base64, ctypes, sqlite3, datetime, hashlib, http.server, json, os, shutil, subprocess, sys, threading, time, traceback, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HERE=ROOT/'scenarios/child-result-references'
sys.path.insert(0,str(HERE));sys.path.insert(0,str(ROOT/'scenarios/upgrade-gate'))
from child_row import inspect_child_runtime
sys.path.insert(0,str(ROOT)); import capture
from analyze import analyze_run,delivery_ready

def require(c,m):
    if not c: raise RuntimeError(m)
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(b): return hashlib.sha256(b).hexdigest()
def sse(model,number,tool=None,params=None,text='SYNTHETIC_COMPLETION_DONE'):
    content={'type':'tool_use','id':f'synthetic-{number}','name':tool,'input':{}} if tool else {'type':'text','text':''}
    events=[{'type':'message_start','message':{'id':f'synthetic-{number}','type':'message','role':'assistant','model':model,'content':[],'stop_reason':None,'stop_sequence':None,'usage':{'input_tokens':100,'output_tokens':0}}},
      {'type':'content_block_start','index':0,'content_block':content},
      {'type':'content_block_delta','index':0,'delta':{'type':'input_json_delta','partial_json':json.dumps(params)} if tool else {'type':'text_delta','text':text}},
      {'type':'content_block_stop','index':0},
      {'type':'message_delta','delta':{'stop_reason':'tool_use' if tool else 'end_turn','stop_sequence':None},'usage':{'output_tokens':20}}, {'type':'message_stop'}]
    return ''.join('event: '+e['type']+'\ndata: '+json.dumps(e)+'\n\n' for e in events).encode()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cli',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--mode',choices=['tools','directory'],default='tools');a=p.parse_args()
    run=a.out.resolve();run.mkdir(parents=True,exist_ok=False);cli=a.cli.resolve();node=shutil.which('node')
    package=json.loads((cli.parent/'package.json').read_text());scenario=json.loads((HERE/'scenario.json').read_text())
    capability=inspect_child_runtime(cli,package['version']);require(capability['qualified'],'unsupported actual child source contract')
    (run/'source-capability.json').write_text(json.dumps(capability,indent=2)+'\n');sources=run/'published-source';sources.mkdir()
    for name in capability['profile']['sources']:(sources/name).write_bytes((cli.parent/'dist'/name).read_bytes())
    (sources/'openclaw-entrypoint.mjs').write_bytes(cli.read_bytes())
    capture.verify_rig();rows=[];errors=[];root_count=0;lock=threading.Lock();release=threading.Event();completion=threading.Event();child_seen=set();both_seen=threading.Event();gateway=None;observer=None;completion_runs=[];next_turn=threading.Event()
    def save(name,value):
        target=run/name;temp=target.with_name(target.name+'.tmp-'+str(threading.get_ident()));temp.write_bytes(value if isinstance(value,bytes) else (json.dumps(value,indent=2)+'\n').encode());os.replace(temp,target)
    def database_snapshot(dest):
        output={}
        allowed={'subagent_runs','task_runs','session_state_events','session_nodes','session_windows','session_pending_inputs','session_input_completions','message_tool_run_outcomes','transcript_events'}
        for path in (run/'state').rglob('*.sqlite'):
            if path.name not in ('openclaw.sqlite','openclaw-agent.sqlite'):continue
            source=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);source.row_factory=sqlite3.Row
            dbname=str(path.relative_to(run/'state')).replace('/','--')
            target=sqlite3.connect(dest/(dbname+'.snapshot'));source.backup(target);target.close()
            tables={}
            for table, in source.execute("select name from sqlite_master where type='table'"):
                if table not in allowed:continue
                values=[]
                for row in source.execute('select * from '+table):
                    value=dict(row)
                    if table=='transcript_events' and value.get('event_zstd'):
                        z=ctypes.CDLL('libzstd.so.1');z.ZSTD_decompress.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t];z.ZSTD_decompress.restype=ctypes.c_size_t
                        blob=value['event_zstd'];size=value['event_utf8_bytes'];buf=ctypes.create_string_buffer(size);actual=z.ZSTD_decompress(buf,size,blob,len(blob));require(actual==size,'zstd event length mismatch')
                        value['decoded_event_json']=buf.raw[:actual].decode()
                    for key,v in list(value.items()):
                        if isinstance(v,bytes):value[key]={'base64':base64.b64encode(v).decode()}
                    values.append(value)
                tables[table]=values
            source.close();output[dbname]=tables
        (dest/'database-rows.json').write_text(json.dumps(output,indent=2)+'\n')
        return output
    def snapshot(label):
        dest=run/label;dest.mkdir(exist_ok=True)
        database_snapshot(dest)
        for path in (run/'state').rglob('*'):
            if path.is_file() and (path.suffix in ('.json','.jsonl') or 'log' in path.name):
                target=dest/path.relative_to(run/'state');target.parent.mkdir(parents=True,exist_ok=True)
                try: shutil.copyfile(path,target)
                except FileNotFoundError: pass
    def snapshot_read(label):
        snapshot(label);return json.loads((run/label/'database-rows.json').read_text())
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            nonlocal root_count
            raw=self.rfile.read(int(self.headers['Content-Length']))
            try:
                require(self.path in ('/v1/messages','/messages'),'unexpected upstream path')
                save('incoming-'+str(time.monotonic_ns())+'.body',raw)
                body=json.loads(raw);model=body['model'];require(model in ('requester-fixture','child-a','child-b'),'unexpected model')
                with lock:
                    n=len(rows)+1;require(n<=10,'request ceiling exceeded')
                    if model=='requester-fixture': root_count+=1
                    step=root_count if model=='requester-fixture' else None
                    phase=('ordinary-spawn-a' if step==1 else 'ordinary-spawn-b' if step==2 else 'ordinary-yield' if step==3 else 'next-ordinary' if next_turn.is_set() else 'candidate-announce') if step else 'real-child'
                    row={'n':n,'receivedAt':now(),'model':model,'phase':phase,'file':f'{n:02d}-request.body','toolCount':len(body.get('tools',[])),'toolNames':[x['name'] for x in body.get('tools',[])],'rawSha256':sha(raw)}
                    rows.append(row);save(row['file'],raw);save('rows.json',rows)
                if model in ('child-a','child-b'):
                    with lock:
                        child_seen.add(model)
                        if child_seen=={'child-a','child-b'}:both_seen.set()
                    require(release.wait(100),'parent yield release timeout');text=scenario['childResults'][0 if model=='child-a' else 1];tool=None;params=None
                elif step in (1,2):
                    require(all(m.encode() not in raw for m in scenario['markers']),'result marker leaked into precompletion input')
                    tool='dispatch_action';params={'id':'sessions_spawn','args':scenario['spawn'][step-1]};require(tool in row['toolNames'],'actual deferred dispatcher not available');text=''
                elif step==3:
                    require(all(m.encode() not in raw for m in scenario['markers']),'result marker leaked before completion')
                    require(raw.count(b'childSessionKey')>=2,'two spawn results absent before yield');tool='sessions_yield';params={'message':'Waiting for both synthetic children.'};require(tool in row['toolNames'],'sessions_yield not available');text=''
                elif phase=='next-ordinary':
                    tool=None;params=None;text='OK'
                    snapshot('at-next-ordinary-capture')
                else:
                    require(release.is_set(),'unexpected completion before release')
                    require(any(m.encode() in raw for m in scenario['markers']),'no child result in completion')
                    snapshot(f'at-completion-{n:02d}');completion_runs.append(n)
                    tool=None;params=None;text='Both results recorded.'
                response=sse(model,n,tool,params,text);save(f'{n:02d}-response.body',response)
                self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(response)));self.end_headers();self.wfile.write(response);self.wfile.flush()
                if phase=='candidate-announce': completion.set()
                row['responseSentAt']=now();save('rows.json',rows)
            except BaseException as ex:
                errors.append({'at':now(),'error':str(ex),'trace':traceback.format_exc()});save('errors.json',errors)
                try:self.send_response(400);self.end_headers()
                except OSError:pass
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start();gp=capture.free_port()
    home,state,work=[run/n for n in ('home','state','workspace')]
    for d in (home,state,work):d.mkdir(mode=0o700)
    models=[{'id':m,'name':'Synthetic '+m,'contextWindow':200000,'maxTokens':2048,'input':['text'],'cost':{'input':0,'output':0,'cacheRead':0,'cacheWrite':0}} for m in ('requester-fixture','child-a','child-b')]
    config={'gateway':{'mode':'local','bind':'loopback','port':gp,'auth':{'mode':'token','token':'synthetic-only'}},
      'agents':{'defaults':{'workspace':str(work),'skipBootstrap':True,'utilityModel':'','timeoutSeconds':180,'model':{'primary':'fixture/requester-fixture','fallbacks':[]},'subagents':{'model':'fixture/child-a','maxConcurrent':2}}},
      'models':{'mode':'replace','catalogRefresh':{'enabled':False},'providers':{'fixture':{'baseUrl':f'http://127.0.0.1:{server.server_port}','api':'anthropic-messages','apiKey':'synthetic-only','models':models}}},
      'tools':{'profile':'full','codeMode':False,'toolSearch':{'enabled':True,'mode':a.mode}},
      'plugins':{'enabled':False,'slots':{'memory':'none'}},'update':{'checkOnStart':False},'cron':{'enabled':False},'browser':{'enabled':False},'discovery':{'mdns':{'mode':'off'}},'logging':{'level':'debug','file':str(run/'gateway-file.log')}}
    save('state/openclaw.json',config);save('scenario.json',scenario)
    save('frozen-inputs.json',{str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts});save('build-info.json',json.loads((cli.parent/'dist/build-info.json').read_text()))
    env={'HOME':str(home),'PATH':str(Path(node).parent)+':/usr/bin:/bin','LANG':'C.UTF-8','TZ':'UTC','SHELL':'/bin/bash','OPENCLAW_STATE_DIR':str(state),'OPENCLAW_CONFIG_PATH':str(state/'openclaw.json'),'OPENCLAW_AGENT_DIR':str(state/'agents/main/agent'),'OPENCLAW_GATEWAY_TOKEN':'synthetic-only','OPENCLAW_NO_RESPAWN':'1'};(run/'runtime-user.npmrc').write_text('');(run/'runtime-global.npmrc').write_text('');(run/'runtime-npm-cache').mkdir();env.update(NPM_CONFIG_USERCONFIG=str(run/'runtime-user.npmrc'),NPM_CONFIG_GLOBALCONFIG=str(run/'runtime-global.npmrc'),NPM_CONFIG_CACHE=str(run/'runtime-npm-cache'));save('isolated-env.json',env)
    save('capture-provenance.json',{'schema':'child-capture-provenance-v1','version':package['version'],'configSha256':sha((state/'openclaw.json').read_bytes()),'scenarioSha256':sha((HERE/'scenario.json').read_bytes()),'driverSha256':sha(Path(__file__).read_bytes()),'originalAnalyzeSha256':sha((HERE/'analyze.py').read_bytes()),'rigSha256':sha((ROOT/'rig.py').read_bytes()),'profile':capability['profile']['id']})
    counter=0
    rpc_receipts=[];process_receipts=[]
    def rpc(method,params,label):
        nonlocal counter
        counter+=1;label=f'{counter:02d}-{label}';proc=subprocess.run([node,str(cli),'gateway','call',method,'--params',json.dumps(params),'--timeout','110000','--json'],env=env,cwd=run,capture_output=True,timeout=120)
        save(label+'.stdout',proc.stdout);save(label+'.stderr',proc.stderr);process_receipts.append({'label':label,'method':method,'params':params,'exitCode':proc.returncode});save('cli-processes.json',process_receipts);require(proc.returncode==0,label+' RPC failed')
        value=json.loads(proc.stdout[proc.stdout.index(b'{'):]);rpc_receipts.append({'label':label,'method':method,'params':params,'result':value});save('rpc-receipts.json',rpc_receipts);return value
    try:
        proc=subprocess.run([node,str(cli),'config','validate'],env=env,cwd=run,capture_output=True,timeout=30);save('config-validate.stdout',proc.stdout);save('config-validate.stderr',proc.stderr);require(proc.returncode==0,'config validation failed')
        with (run/'gateway.log').open('wb') as log:gateway=subprocess.Popen([node,str(cli),'gateway','run','--bind','loopback','--port',str(gp)],env=env,cwd=run,stdout=log,stderr=subprocess.STDOUT)
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            require(gateway.poll() is None,'Gateway startup failed')
            try:
                with opener.open(f'http://127.0.0.1:{gp}/readyz',timeout=.5) as r:
                    if r.status==200:break
            except OSError:time.sleep(.5)
        else:raise RuntimeError('readiness timeout')
        with (run/'observer.log').open('wb') as log:observer=subprocess.Popen([node,str(HERE/'observe.mjs'),str(cli),f'ws://127.0.0.1:{gp}',str(run/'ws-events.jsonl')],env=env,cwd=run,stdout=log,stderr=subprocess.STDOUT)
        time.sleep(2)
        session='agent:main:main';start=rpc('chat.send',{'sessionKey':session,'message':scenario['ordinaryMessage'],'deliver':False,'idempotencyKey':'child-result-references'},'ordinary-start')
        done=rpc('agent.wait',{'runId':start['runId'],'timeoutMs':90000},'ordinary-yield-wait');require(done.get('status')=='ok','ordinary requester did not finish normally')
        require(both_seen.wait(20),'not two actual child requests');require(root_count==3,'ordinary two-spawn and yield sequence incomplete')
        snapshot('after-yield-before-child-result')
        transcript=(run/'after-yield-before-child-result/database-rows.json').read_text()+'\n'+'\n'.join(p.read_text() for p in state.rglob('*.jsonl'))
        dbrows=json.loads((run/'after-yield-before-child-result/database-rows.json').read_text())
        events=[json.loads(r.get('event_json') or r.get('decoded_event_json')) for tables in dbrows.values() for r in tables.get('transcript_events',[]) if r.get('event_json') or r.get('decoded_event_json')]
        require(any(e.get('message',{}).get('toolName')=='sessions_yield' and e['message'].get('details',{}).get('status')=='yielded' for e in events),'no persisted genuine yielded tool result')
        save('child-release.json',{'releasedAt':now(),'ordinaryRunId':start['runId'],'ordinaryWait':done,'reason':'real requester yielded and ordinary run terminal; child fake response may now finish'})
        release.set();require(completion.wait(100),'no requester completion request captured');require(not errors,'fake upstream handler error')
        # Observe normal registry and requester terminal state, do not manufacture delivery.
        deadline=time.monotonic()+80
        terminal=None
        while time.monotonic()<deadline:
            time.sleep(1);terminal=snapshot_read('completion-progress-'+str(time.monotonic_ns()))
            children=[json.loads(r['payload_json']) for tables in terminal.values() for r in tables.get('subagent_runs',[])]
            nodes=[r for tables in terminal.values() for r in tables.get('session_nodes',[]) if r.get('session_key')==session]
            entry=json.loads(nodes[0]['entry_json']) if nodes else {}
            if delivery_ready(children,entry):break
        else: raise RuntimeError('completion terminal/delivery record update timeout; retained real state')
        snapshot('before-next-ordinary');save('completion-terminal.json',{'entry':entry,'children':children,'logicalDeliveryOnly':True})
        next_turn.set();nextstart=rpc('chat.send',{'sessionKey':session,'message':scenario['nextMessage'],'deliver':False,'idempotencyKey':'child-result-references-next'},'next-start')
        nextdone=rpc('agent.wait',{'runId':nextstart['runId'],'timeoutMs':90000},'next-wait');require(nextdone.get('status')=='ok','next ordinary failed')
        snapshot('terminal-state');save('complete.json',{'version':package['version'],'mode':a.mode,'sessionKey':session,'ordinaryRunId':start['runId'],'nextRunId':nextstart['runId'],'nextWait':nextdone,'requests':rows,'completionRequests':completion_runs,'externalProviderCalls':0,'rawHashes':{p.name:sha(p.read_bytes()) for p in run.glob('[0-9][0-9]-*.body')}})
        save('qualification.json',analyze_run(run));print((run/'qualification.json').read_text(),flush=True)
    except BaseException as ex:
        save('STOP.json',{'qualification':'SETUP_INVALID','error':str(ex),'trace':traceback.format_exc(),'rows':rows});raise
    finally:
        release.set()
        for proc in (observer,gateway):
            if proc is not None:
                proc.terminate()
                try:proc.wait(15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
        server.shutdown();server.server_close();snapshot('stopped-state')
if __name__=='__main__':main()
