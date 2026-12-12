import base64,json,unittest
from analyze import measure,spans,exact_diff
from freeze import png
from qualify import tool_response
class NativeTests(unittest.TestCase):
 def test_valid_noise(self):
  raw=png(1);self.assertEqual(raw[:8],b'\x89PNG\r\n\x1a\n');self.assertTrue(990000<len(raw)<1010000);self.assertNotEqual(raw,png(2))
 def test_nested_image(self):
  raw=json.dumps({'messages':[{'role':'user','content':[{'type':'tool_result','content':[{'type':'image','source':{'type':'base64','data':base64.b64encode(b'abc').decode()}}]}]}]}).encode();m=measure(raw);self.assertEqual(m['decodedImageBytes'],3);self.assertEqual(len(m['images']),1)
 def test_marker_raw(self):
  a=b'{"messages":[{"role":"user","content":"hi","cache_control":{"type":"ephemeral"}}]}';b=a.replace(b',"cache_control":{"type":"ephemeral"}',b'');_,af,_=spans(a);_,bf,_=spans(b);self.assertEqual(len(af)-len(bf),37);self.assertTrue(exact_diff(af,bf,'a','b')['reconstructionVerified'])
 def test_tool_shape(self):
  response=tool_response('/synthetic/noise.png',1).decode();self.assertIn('input_json_delta',response);self.assertIn('read',response);self.assertIn('/synthetic/noise.png',response)

from compaction import evidence,actual_ws_compaction,benign_log_hit
class CompactionTests(unittest.TestCase):
 def sample(self):
  def event(stream,data):return {'type':'event','event':{'event':'agent','payload':{'runId':'r','stream':stream,'data':data}}}
  return [event('lifecycle',{'phase':'start'}),event('lifecycle',{'phase':'end'})], [{'turn':1,'compactionFields':[{'path':'node/compactionCount','value':0}],'compactionEntries':[]}], [{'start':{'runId':'r'}}]
 def test_availability_is_not_execution(self):
  ws,s,r=self.sample();ws.append({'type':'hello','methods':['sessions.compact']});self.assertTrue(evidence(ws,'',s,r)['qualifiedAbsent'])
 def test_actual_compaction_blocks_absence(self):
  ws,s,r=self.sample();ws.append({'type':'event','event':{'event':'agent','payload':{'stream':'compaction','data':{'phase':'start'}}}});self.assertFalse(evidence(ws,'',s,r)['qualifiedAbsent'])
 def test_timing_not_execution(self):
  ws,s,r=self.sample();self.assertTrue(evidence(ws,'slow chat send detail.reply.preflight_compaction=9ms',s,r)['qualifiedAbsent'])
 def test_unknown_log_blocks(self):
  ws,s,r=self.sample();self.assertFalse(evidence(ws,'compaction started',s,r)['qualifiedAbsent']);self.assertFalse(benign_log_hit('compaction started detail.reply.preflight_compaction=9ms'))
 def test_preflight_check_not_execution(self):
  self.assertTrue(benign_log_hit(json.dumps({'0':{'message':'preflightCompaction check: tokenCount=100 threshold=180000'},'message':'preflightCompaction check: tokenCount=100 threshold=180000'})))
 def test_catalog_word_not_execution(self):
  self.assertTrue(benign_log_hit(json.dumps({'1':'tool-search: cataloged 44 tools behind compact prompt surface'})))
 def test_missing_counter_blocks(self):
  ws,s,r=self.sample();s[0]['compactionFields']=[];self.assertFalse(evidence(ws,'',s,r)['qualifiedAbsent'])
 def test_positive_counter_blocks(self):
  ws,s,r=self.sample();s[0]['compactionFields'][0]['value']=1;self.assertFalse(evidence(ws,'',s,r)['qualifiedAbsent'])
 def test_durable_compaction_blocks(self):
  ws,s,r=self.sample();s[0]['compactionEntries']=[{'type':'compaction'}];self.assertFalse(evidence(ws,'',s,r)['qualifiedAbsent'])
 def test_missing_lifecycle_blocks(self):
  ws,s,r=self.sample();self.assertFalse(evidence(ws[:1],'',s,r)['qualifiedAbsent'])

from review import response_usage
class UsageTests(unittest.TestCase):
 def test_missing_usage_rejected(self):
  with self.assertRaises(ValueError):response_usage(b'data: {"type":"message_stop"}\n')
 def test_exact_low_stream_usage(self):
  self.assertEqual(response_usage(tool_response('/fixture',1)),{'input_tokens':100,'output_tokens':20,'cache_read_input_tokens':0,'cache_creation_input_tokens':0})
 def test_high_usage_not_hidden(self):
  raw=tool_response('/fixture',1).replace(b'100',b'199000',1)
  self.assertEqual(response_usage(raw)['input_tokens'],199000)
class RetainedLogTests(unittest.TestCase):
 def test_actual_log_envelope_not_severity_or_subsystem(self):
  self.assertTrue(benign_log_hit(json.dumps({'0':{'message':'preflightCompaction check: tokenCount=100 threshold=180000'},'1':'verbose','message':'preflightCompaction check: tokenCount=100 threshold=180000 verbose'})))
  self.assertTrue(benign_log_hit(json.dumps({'0':'{"subsystem":"agent/embedded"}','1':'tool-search: cataloged 44 tools behind compact prompt surface','message':'tool-search: cataloged 44 tools behind compact prompt surface'})))
from review import qualify_evidence
class VerdictGateTests(unittest.TestCase):
 def sample(self):
  rows=[];receipts=[];usage=[];budgets=[]
  for turn in range(1,21):
   for phase in (('tool-use','tool-result') if turn<=18 else ('plain',)):
    n=len(rows)+1;rows.append({'n':n,'activeTurn':turn,'phase':phase});usage.append({'request':n,'input_tokens':100,'output_tokens':20,'cache_read_input_tokens':0,'cache_creation_input_tokens':0})
   run='run-'+str(turn);receipts.append({'turn':turn,'start':{'runId':run},'wait':{'runId':run,'status':'ok','terminalReceipt':{'successfulToolNames':['read'] if turn<=18 else []}}})
   budgets.append({'turn':turn,'sessionId':'same','totalTokens':120,'contextBudgetStatus':{'source':'pre-prompt-estimate','contextTokenBudget':200000,'estimatedPromptTokens':6075,'route':'fits','shouldCompact':False,'promptBudgetBeforeReserve':180000}})
  return [rows,receipts,usage,budgets,{'qualifiedAbsent':True,'allRunsHaveStartAndEnd':True},200000,True]
 def check_not_low(self,args,verdict=None):
  result=qualify_evidence(*args);self.assertFalse(result['usageProof']['alreadyLowNoNewCaptureRequired']);self.assertNotIn('_LOW_REPORTED_USAGE',result['verdict'])
  if verdict:self.assertEqual(result['verdict'],verdict)
 def test_complete_low_usage_verdict(self):
  result=qualify_evidence(*self.sample());self.assertTrue(result['checks']['evidenceComplete']);self.assertEqual(result['verdict'],'HISTORY_LOSS_WITHOUT_OBSERVED_COMPACTION_LOW_REPORTED_USAGE')
 def test_high_reported_usage_changes_verdict(self):
  args=self.sample();args[2][0]['input_tokens']=199000;self.check_not_low(args,'HISTORY_LOSS_WITHOUT_OBSERVED_COMPACTION_USAGE_NOT_LOW')
 def test_missing_usage_changes_verdict(self):
  args=self.sample();del args[2][0]['input_tokens'];self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_missing_response_changes_verdict(self):
  args=self.sample();args[2].pop();self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_near_window_estimate_changes_verdict(self):
  args=self.sample();args[3][0]['contextBudgetStatus']['estimatedPromptTokens']=190000;self.check_not_low(args,'HISTORY_LOSS_WITHOUT_OBSERVED_COMPACTION_USAGE_NOT_LOW')
 def test_near_window_stored_usage_changes_verdict(self):
  args=self.sample();args[3][0]['totalTokens']=190000;self.check_not_low(args)
 def test_unknown_budget_changes_verdict(self):
  args=self.sample();args[3][0]['contextBudgetStatus']={};self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_unknown_window_changes_verdict(self):
  args=self.sample();args[5]=None;self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_missing_turn_budget_changes_verdict(self):
  args=self.sample();args[3].pop();self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_compact_budget_changes_verdict(self):
  args=self.sample();args[3][0]['contextBudgetStatus']['shouldCompact']=True;self.check_not_low(args)
 def test_incomplete_lifecycle_changes_verdict(self):
  args=self.sample();args[4]['allRunsHaveStartAndEnd']=False;self.check_not_low(args,'COMPACTION_OBSERVED_OR_UNRESOLVED')
 def test_missing_receipt_changes_verdict(self):
  args=self.sample();args[1].pop();self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_failed_wait_changes_verdict(self):
  args=self.sample();args[1][0]['wait']['status']='error';self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_mismatched_run_changes_verdict(self):
  args=self.sample();args[1][0]['wait']['runId']='different';self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_missing_read_changes_verdict(self):
  args=self.sample();args[1][0]['wait']['terminalReceipt']['successfulToolNames']=[];self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_incomplete_requests_changes_verdict(self):
  args=self.sample();args[0].pop();self.check_not_low(args,'REVIEW_REQUIRED_INCOMPLETE_EVIDENCE')
 def test_no_loss_not_positive(self):
  args=self.sample();args[-1]=False;self.assertEqual(qualify_evidence(*args)['verdict'],'NO_HISTORY_LOSS_OBSERVED_LOW_REPORTED_USAGE')
 def test_truncated_stream_rejected(self):
  with self.assertRaises(ValueError):response_usage(tool_response('/fixture',1).split(b'event: message_stop')[0])
if __name__=='__main__':unittest.main()
