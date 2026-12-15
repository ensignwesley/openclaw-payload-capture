#!/usr/bin/env python3
"""Published Gateway, real scheduler + chat.send, isolated loopback fixture."""
import datetime
import argparse,hashlib,http.server,json,os,shutil,subprocess,sys,threading,time,traceback,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HERE=ROOT/'scenarios/scheduled-widget'
sys.path.insert(0,str(HERE));sys.path.insert(0,str(ROOT/'scenarios/upgrade-gate'))
from widget_row import inspect_widget_runtime
sys.path.insert(0,str(ROOT))
import capture,rig
from compare_blocks import compare,cache_paths

def require(c,m):
    if not c:raise RuntimeError(m)

def future_schedule(now=None):
    """Keep the isolated job dormant; cron.run(force) supplies the real occurrence."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        raise ValueError('schedule clock must be timezone aware')
    return {'kind':'at','at':(now.astimezone(datetime.timezone.utc)+datetime.timedelta(days=7)).isoformat().replace('+00:00','Z')}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cli',type=Path,default=HERE/'runtime/node_modules/openclaw/openclaw.mjs')
    p.add_argument('--mode',choices=['tools','directory'],default='tools')
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();run=args.out.resolve();run.mkdir(parents=True,exist_ok=False)
    scenario=json.loads((HERE/'scenario.json').read_text());cli=args.cli.resolve();node=shutil.which('node')
    package=json.loads((cli.parent/'package.json').read_text());capability=inspect_widget_runtime(cli,package['version']);require(capability['qualified'],'unreviewed actual scheduled widget source contract')
    (run/'source-capability.json').write_text(json.dumps(capability,indent=2)+'\n')
    sources=run/'published-source';sources.mkdir();(sources/'openclaw-entrypoint.mjs').write_bytes(cli.read_bytes())
    for name in capability['profile']['sources']:(sources/name).write_bytes((cli.parent/'dist'/name).read_bytes())
    capture.verify_rig();rig.RUN=run;rig.rows=[];rig.errors=[];rig.created=False;rig.JOB={};rig.phase='setup'
    (run/'scenario.json').write_bytes((HERE/'scenario.json').read_bytes())
    files=['run.py','scenario.json','compare_blocks.py','README.md']
    (run/'frozen-inputs.json').write_text(json.dumps({f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in files},indent=2))
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),rig.Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start();gp=capture.free_port();gateway=None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    home,state,work=[run/n for n in ('home','state','workspace')]
    for d in (home,state,work):d.mkdir(mode=0o700)
    config={'gateway':{'mode':'local','bind':'loopback','port':gp,'auth':{'mode':'token','token':'synthetic-only'}},
      'agents':{'defaults':{'workspace':str(work),'skipBootstrap':True,'utilityModel':'',
                           'model':{'primary':'fixture/repro','fallbacks':[]}}},
      'models':{'mode':'replace','catalogRefresh':{'enabled':False},'providers':{'fixture':{'baseUrl':f'http://127.0.0.1:{server.server_port}',
        'api':'anthropic-messages','apiKey':'synthetic-only','models':[{'id':'repro','name':'Synthetic',
        'contextWindow':200000,'maxTokens':2048,'input':['text'],'cost':{'input':0,'output':0,'cacheRead':0,'cacheWrite':0}}]}}},
      'tools':{'profile':'full','codeMode':False,'toolSearch':{'enabled':True,'mode':args.mode}},
      'plugins':{'enabled':False,'slots':{'memory':'none'}},
      'update':{'checkOnStart':False},'cron':{'enabled':True},'browser':{'enabled':False},'discovery':{'mdns':{'mode':'off'}},
      'logging':{'level':'debug','file':str(run/'gateway-file.log')}}
    (state/'openclaw.json').write_text(json.dumps(config,indent=2))
    env={'HOME':str(home),'PATH':str(Path(node).parent)+':/usr/bin:/bin','LANG':'C.UTF-8','TZ':'UTC','SHELL':'/bin/bash',
         'OPENCLAW_STATE_DIR':str(state),'OPENCLAW_CONFIG_PATH':str(state/'openclaw.json'),
         'OPENCLAW_AGENT_DIR':str(state/'agents/main/agent'),'OPENCLAW_GATEWAY_TOKEN':'synthetic-only','OPENCLAW_NO_RESPAWN':'1'}
    for name in ('runtime-user.npmrc','runtime-global.npmrc'):(run/name).write_text('')
    (run/'runtime-npm-cache').mkdir()
    env.update(NPM_CONFIG_USERCONFIG=str(run/'runtime-user.npmrc'),NPM_CONFIG_GLOBALCONFIG=str(run/'runtime-global.npmrc'),NPM_CONFIG_CACHE=str(run/'runtime-npm-cache'))
    (run/'isolated-env.json').write_text(json.dumps(env,indent=2)+'\n')
    counter=0
    rpc_receipts=[]
    calls=[]
    def call(command,label,timeout=120):
        nonlocal counter
        counter+=1;label=f'{counter:02d}-{label}'
        proc=subprocess.run([node,str(cli),*command],env=env,cwd=run,capture_output=True,timeout=timeout)
        (run/(label+'.stdout')).write_bytes(proc.stdout);(run/(label+'.stderr')).write_bytes(proc.stderr)
        calls.append({'label':label,'command':command,'exitCode':proc.returncode})
        (run/'cli-processes.json').write_text(json.dumps(calls,indent=2)+'\n')
        require(proc.returncode==0,f'{label} exit{proc.returncode}; see retained stdout/stderr')
        return proc.stdout
    def rpc(method,params,label):
        raw=call(['gateway','call',method,'--params',json.dumps(params),'--timeout','95000','--json'],label)
        value=json.loads(raw[raw.index(b'{'):]);rpc_receipts.append({'method':method,'params':params,'label':label,'result':value})
        (run/'rpc-receipts.json').write_text(json.dumps(rpc_receipts,indent=2)+'\n');return value
    (run/'capture-provenance.json').write_text(json.dumps({'schema':'widget-capture-provenance-v1','version':package['version'],'mode':args.mode,'configSha256':hashlib.sha256((state/'openclaw.json').read_bytes()).hexdigest(),'scenarioSha256':hashlib.sha256((HERE/'scenario.json').read_bytes()).hexdigest(),'rigSha256':hashlib.sha256((ROOT/'rig.py').read_bytes()).hexdigest(),'driverSha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'profile':capability['profile']['id']},indent=2)+'\n')
    result={'version':package['version'],'mode':args.mode,'normalization':'none','pairs':[],'externalProviderCalls':0}
    try:
        call(['config','validate'],'validate')
        with (run/'gateway.log').open('wb') as log:
            gateway=subprocess.Popen([node,str(cli),'gateway','run','--bind','loopback','--port',str(gp)],env=env,cwd=run,stdout=log,stderr=subprocess.STDOUT)
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            require(gateway.poll() is None,'Gateway startup failed')
            try:
                with opener.open(f'http://127.0.0.1:{gp}/readyz',timeout=.5) as response:
                    if response.status==200:break
            except OSError:time.sleep(.5)
        else:raise RuntimeError('Gateway readiness timeout')
        for order_index,order in enumerate(scenario['orders']):
            session='agent:main:main';requests=[]
            rpc('sessions.reset',{'key':session,'reason':'new'},f'pair{order_index+1}-reset')
            for kind in order:
                label=f'pair{order_index+1}-{kind}';rig.phase=label;before=len(rig.rows)
                if kind=='ordinary':
                    start=rpc('chat.send',{'sessionKey':session,'message':scenario['message'],'deliver':False,'idempotencyKey':label},label+'-start')
                    require(start.get('runId'),'chat.send missing runId')
                    done=rpc('agent.wait',{'runId':start['runId'],'timeoutMs':90000},label+'-wait');require(done.get('status')=='ok','ordinary turn failed')
                else:
                    job=rpc('cron.add',{'name':'synthetic scheduled pair','schedule':future_schedule(),
                       'sessionTarget':'session:'+session,'payload':{'kind':'agentTurn','message':scenario['message'],
                       'toolsAllow':scenario['scheduledToolsAllow']},'delivery':{'mode':'none'},'deleteAfterRun':False},label+'-add')
                    jobid=job['id'];done=rpc('cron.run',{'id':jobid,'mode':'force'},label+'-run')
                    deadline=time.monotonic()+120
                    while time.monotonic()<deadline:
                        receipt=rpc('cron.runs',{'id':jobid,'limit':1},label+'-receipt')
                        entries=receipt.get('entries',receipt.get('runs',[]))
                        if entries:
                            require(entries[0].get('status')=='ok','scheduled receipt not OK');break
                        time.sleep(1)
                    else:raise RuntimeError('scheduled completion timeout')
                    rpc('cron.remove',{'id':jobid},label+'-remove')
                require(not rig.errors,'capture handler error')
                require(len(rig.rows)==before+1,'expected exactly one request per turn')
                requests.append({'kind':kind,'file':f'{len(rig.rows):02d}-request.body','sessionKey':session})
            blocks=compare(run/requests[0]['file'],run/requests[1]['file'])
            bodies=[json.loads((run/r['file']).read_bytes()) for r in requests]
            pair={'order':order,'sessionKey':session,'requests':requests,'blocks':blocks,
                  'toolDefinitionsEqual':bodies[0].get('tools')==bodies[1].get('tools'),
                  'toolCounts':[len(b.get('tools',[])) for b in bodies],
                  'cacheBreakpoints':[cache_paths(b) for b in bodies]}
            print('cache breakpoints:',pair['cacheBreakpoints'],flush=True)
            print('tool definitions equal:',pair['toolDefinitionsEqual'],'counts:',pair['toolCounts'],flush=True)
            result['pairs'].append(pair)
            print(f"{package['version']} {args.mode} {' -> '.join(order)} session={session}",flush=True)
            for block in blocks:
                print(f"block {block['block']}: {'EQUAL' if block['equal'] else 'DIFF'} text={'EQUAL' if block['textEqual'] else 'DIFF'} cache={block['left']['cache_control']} -> {block['right']['cache_control']} first={block['firstDifferingLine']}",flush=True)
        require(len(rig.rows)==4,'unexpected background requests')
        require('plugin tool name conflict' not in (run/'gateway.log').read_text(),
                'Plugin name conflict: fixture NOT exercised; this is setup failure, not a negative')
        result['rows']=rig.rows
        result['rawHashes']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in run.glob('*-*.body')}
        (run/'complete.json').write_text(json.dumps(result,indent=2)+'\n')
    except BaseException as ex:
        (run/'STOP.json').write_text(json.dumps({'error':str(ex),'trace':traceback.format_exc(),'rows':rig.rows,'meaning':'SETUP/PROOF FAILURE IS NOT A NEGATIVE RESULT'},indent=2)+'\n');raise
    finally:
        if gateway is not None:
            gateway.terminate()
            try:gateway.wait(20)
            except subprocess.TimeoutExpired:gateway.kill();gateway.wait()
        server.shutdown();server.server_close()
if __name__=='__main__':main()
