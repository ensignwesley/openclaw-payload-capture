"""Conservative published-source capability detection, independent of version allowlists."""
import hashlib,json,os,re,shutil,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
load=lambda p:json.loads(Path(p).read_text())

def detect_runtime(cli, version, profiles=None):
    cli=Path(cli).resolve();package=cli.parent;doc=load(package/'package.json')
    if doc.get('name')!='openclaw' or doc.get('version')!=version or cli.name!='openclaw.mjs':
        raise ValueError('runtime package identity/version/entrypoint mismatch')
    profiles=profiles or load(HERE/'source-profiles.json')['profiles']
    attempts=[]
    for profile in profiles:
        files=[]
        for name,digest in profile['sources'].items():
            path=package/'dist'/name;actual=sha(path) if path.is_file() else None
            files.append({'file':name,'expectedSha256':digest,'actualSha256':actual,'matched':actual==digest})
        public_export=doc.get('exports',{}).get('./plugin-sdk/gateway-runtime',{})
        if isinstance(public_export,dict):public_export=public_export.get('default')
        entrypoint=sha(cli)==profile['entryPointSha256']
        qualified=all(f['matched'] for f in files) and entrypoint and public_export==profile['publicGatewayExport']
        attempts.append({'profile':profile['id'],'qualified':qualified,'entryPointMatched':entrypoint,'publicGatewayExportMatched':public_export==profile['publicGatewayExport'],'files':files})
        if qualified:
            return {'schema':'native-source-capability-v1','qualified':True,'version':version,'profile':profile,'sourceDirectory':str(package/'dist'),'cli':str(cli),'attempts':attempts,'reason':'exact-reviewed-source-and-entrypoint-contract'}
    return {'schema':'native-source-capability-v1','qualified':False,'version':version,'cli':str(cli),'attempts':attempts,'reason':'no-reviewed-source-operation-selector-cap-contract-matched'}

def install_runtime(base, release):
    """Ignored scripts and isolated HOME/npmrc/cache. Caller owns resource admission."""
    base=Path(base);base.mkdir(parents=True,exist_ok=False)
    runtime=base/'runtime';runtime.mkdir()
    for name in ('home','npm-cache'):(base/name).mkdir()
    for name in ('user.npmrc','global.npmrc'):(base/name).write_text('')
    version=release['resolved']
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?',version):raise ValueError('invalid resolved release version')
    frozen=HERE/'native-v1/runtime-12.10'
    if version=='2026.12.10':
        for name in ('package.json','package-lock.json'):shutil.copyfile(frozen/name,runtime/name)
        command=['npm','ci','--ignore-scripts','--no-audit','--no-fund']
    else:
        (runtime/'package.json').write_text(json.dumps({'private':True,'dependencies':{'openclaw':version}})+'\n')
        command=['npm','install','--ignore-scripts','--no-audit','--no-fund']
    npm=shutil.which('npm');node=shutil.which('node')
    if not npm or not node:raise ValueError('Node/npm unavailable')
    command[0]=npm
    env={'HOME':str(base/'home'),'PATH':str(Path(node).parent)+':'+str(Path(npm).parent)+':/usr/bin:/bin','LANG':'C.UTF-8','TZ':'UTC','NPM_CONFIG_USERCONFIG':str(base/'user.npmrc'),'NPM_CONFIG_GLOBALCONFIG':str(base/'global.npmrc'),'NPM_CONFIG_CACHE':str(base/'npm-cache')}
    with (base/'install.stdout').open('wb') as stdout,(base/'install.stderr').open('wb') as stderr:
        result=subprocess.run(command,cwd=runtime,env=env,stdout=stdout,stderr=stderr)
    (base/'install-process.json').write_text(json.dumps({'command':command,'exitCode':result.returncode,'isolatedEnv':env},indent=2)+'\n')
    if result.returncode:raise ValueError('runtime installation failed exit '+str(result.returncode))
    entry=load(runtime/'package-lock.json')['packages']['node_modules/openclaw']
    if entry['version']!=version or entry.get('integrity')!=release.get('packageIntegrity'):
        raise ValueError('installed lock integrity/version differs from resolved release metadata')
    return runtime/'node_modules/openclaw/openclaw.mjs'
