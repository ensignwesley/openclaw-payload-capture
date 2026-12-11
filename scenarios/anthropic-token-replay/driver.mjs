// Read fixtures in process, never place base64 in argv. Public package exports only.
import fs from 'node:fs';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
const [cli,url,fixture,turnString]=process.argv.slice(2);
const require=createRequire(cli);
const evidence={};
let sdk;
for(const specifier of ['openclaw/plugin-sdk/gateway-runtime','openclaw/plugin-sdk']) {
  try {const file=require.resolve(specifier);const candidate=await import(pathToFileURL(file));
    if(typeof candidate.callGatewayFromCli==='function'){sdk=candidate;evidence.export=specifier;evidence.file=file;break;}
  } catch(e){(evidence.exportErrors??=[]).push(String(e));}
}
if(!sdk)throw new Error('Public callGatewayFromCli unavailable: '+JSON.stringify(evidence));
const turn=Number(turnString),m=JSON.parse(fs.readFileSync(fixture+'/manifest.json','utf8')),r=m.turns[turn-1];
const params={sessionKey:'agent:main:main',message:r.message,deliver:false,idempotencyKey:r.idempotencyKey};
if(r.file)params.attachments=[{type:'image',mimeType:r.mimeType,fileName:r.file,content:fs.readFileSync(fixture+'/'+r.file).toString('base64')}];
const options={url,token:'synthetic-only',timeout:'110000'};
const start=await sdk.callGatewayFromCli('chat.send',options,params);
if(!start?.runId)throw new Error('missing runId');
const wait=await sdk.callGatewayFromCli('agent.wait',options,{runId:start.runId,timeoutMs:90000});
console.log('ROW3_RECEIPT '+JSON.stringify({turn,start,wait,evidence}));
if(wait?.status!=='ok')process.exitCode=3;
