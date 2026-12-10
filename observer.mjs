// Export mapping is specific to the unmodified published OpenClaw 2026.11.10.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const [dist, configPath, output] = process.argv.slice(2);
const {n:buildSessionObserverPrompt,t:systemPrompt,o:prepare,i:complete,u:normalize} =
  await import(pathToFileURL(path.join(dist, 'session-observer-model-CE_ChzRE.mjs')));
const config = JSON.parse(fs.readFileSync(configPath, 'utf8'));
const prompt = buildSessionObserverPrompt({previousDigest:null,planProgress:null},
  [{kind:'note',text:'Synthetic agent is checking a fixture.'}]);
fs.writeFileSync(path.join(output, 'observer-input.json'), JSON.stringify({systemPrompt,prompt},null,2));
const prepared = await prepare({cfg:config,agentId:'main',useUtilityModel:false});
const result = await complete({...prepared,purpose:'session-observer',config,systemPrompt,prompt,
  timeoutMs:60000,answerTokenBudget:300,streamParams:{temperature:0.2}});
console.log(JSON.stringify({text:result.text,normalizedCannedResponse:normalize(result.text),
  note:'Canned OK is not model behavior.'}));
