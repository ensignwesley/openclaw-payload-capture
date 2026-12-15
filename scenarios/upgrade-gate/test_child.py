import copy,importlib.util,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('child_row_tested',HERE/'child_row.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
class AChildContractTests(unittest.TestCase):
 def sample(self):
  counts={m:{'rawAsciiCount':1,'decodedJsonStringOccurrences':1,'fullBodyDecodedCount':1,'keyOccurrences':[]} for m in ['MARK_A','MARK_B']}
  return {'schema':'child-result-audit-v1','checks':{k:True for k in c.CHECKS},'markers':['MARK_A','MARK_B'],'captures':{'completion':copy.deepcopy(counts),'nextOrdinary':copy.deepcopy(counts)}}
 def test_00_setup_failure_never_fixed(self):
  e=self.sample();e['checks']['fixtureFrozen']=False;self.assertEqual(c.adapt_child(e)['verdict'],'inconclusive')
 def test_01_unexercised_marker_never_fixed(self):
  e=self.sample();e['captures']['completion']['MARK_A']['fullBodyDecodedCount']=0;self.assertEqual(c.adapt_child(e)['verdict'],'inconclusive')
 def test_exactly_one_each_in_completion_and_next_fixed(self):self.assertEqual(c.adapt_child(self.sample())['verdict'],'fixed')
 def test_qualified_completion_or_next_duplicates_present(self):
  for stage in ['completion','nextOrdinary']:
   for field in ['rawAsciiCount','decodedJsonStringOccurrences','fullBodyDecodedCount']:
    e=self.sample();e['captures'][stage]['MARK_B'][field]=2;self.assertEqual(c.adapt_child(e)['verdict'],'present')
 def test_delivered_preview_duplicate_not_deduplicated(self):
  raw=json.dumps({'messages':[{'role':'user','content':'MARK_A result'},{'role':'user','content':'Child results awaiting delivery\nMARK_A result'}]}).encode();counts=c.original.occurrences(raw,'MARK_A','MARK_A result');self.assertEqual(counts['fullBodyDecodedCount'],2);self.assertEqual(counts['rawAsciiCount'],2);self.assertTrue(counts['occurrences'][1]['nearbyAwaitingDelivery'])
 def test_each_unknown_or_missing_qualification_inconclusive(self):
  for key in c.CHECKS:
   e=self.sample();del e['checks'][key];self.assertEqual(c.adapt_child(e)['verdict'],'inconclusive')
 def test_unknown_audit_inconclusive(self):
  e=self.sample();e['schema']='unknown';self.assertEqual(c.adapt_child(e)['verdict'],'inconclusive')
 def test_zero_raw_or_decoded_or_body_not_fixed(self):
  for field in ['rawAsciiCount','decodedJsonStringOccurrences','fullBodyDecodedCount']:
   e=self.sample();e['captures']['nextOrdinary']['MARK_A'][field]=0;self.assertEqual(c.adapt_child(e)['verdict'],'inconclusive')
 def test_missing_or_foreign_marker_inconclusive(self):
  for change in ['missing','foreign']:
   e=self.sample()
   if change=='missing':del e['captures']['completion']['MARK_B']
   else:e['captures']['completion']['FOREIGN']=e['captures']['completion'].pop('MARK_B')
   self.assertEqual(c.adapt_child(e)['verdict'],'inconclusive')
 def test_repeated_markers_in_fixture_inconclusive(self):
  e=self.sample();e['markers']=['MARK_A','MARK_A'];self.assertEqual(c.adapt_child(e)['verdict'],'inconclusive')
 def test_unknown_marker_key_not_fixed(self):
  e=self.sample();e['captures']['completion']['MARK_A']['keyOccurrences']=[{'count':1}];self.assertEqual(c.adapt_child(e)['verdict'],'inconclusive')
 def test_frozen_original_inputs_have_zero_markers(self):
  s=json.loads((HERE.parents[0]/'child-result-references/scenario.json').read_text());inputs=json.dumps([s['ordinaryMessage'],s['nextMessage'],s['spawn']]);self.assertTrue(all(m not in inputs for m in s['markers']))
 def test_zero_driver_without_qualified_capture_never_fixed(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp)
   with patch.object(c,'inspect_child_runtime',return_value={'qualified':True}),patch.object(c.subprocess,'run',return_value=type('P',(),{'returncode':0})()):row=c.run_child_row('2026.12.11',root/'out',{},cli=root/'openclaw.mjs')
   self.assertEqual(row['verdict'],'inconclusive')
 def test_failed_driver_not_fixed(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp)
   with patch.object(c,'inspect_child_runtime',return_value={'qualified':True}),patch.object(c.subprocess,'run',return_value=type('P',(),{'returncode':9})()):row=c.run_child_row('2026.12.11',root/'out',{},cli=root/'openclaw.mjs')
   self.assertEqual(row['verdict'],'inconclusive')
 def test_unknown_source_never_launches_driver(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp)
   with patch.object(c,'inspect_child_runtime',return_value={'qualified':False}),patch.object(c.subprocess,'run') as process:row=c.run_child_row('2026.12.11',root/'out',{},cli=root/'openclaw.mjs')
   process.assert_not_called();self.assertEqual(row['verdict'],'inconclusive')
class ChildBatchTests(unittest.TestCase):
 def sample(self):
  cs=[{'runId':x,'childSessionKey':'child-'+x,'childSessionIdentity':{'sessionId':'child-id-'+x},'requesterSessionKey':'agent:main:main','controllerSessionKey':'agent:main:main','completionRequesterSessionId':'parent-id','model':'fixture/child-'+x,'execution':{'status':'terminal','outcome':{'status':'ok'}},'completion':{'resultText':'BODY_'+x},'requesterSettleWake':{'batchRunIds':['a','b']}} for x in ['a','b']]
  m={'content':'BODY_a\nBODY_b','idempotencyKey':'announce:requester-settle:actual:user','provenance':{'kind':'inter_session','sourceTool':'subagent_settle','sourceChannel':'internal','sourceSessionKey':'child-a'},'__openclaw':{'subagentCompletions':[{'runId':x,'sessionKey':'child-'+x} for x in ['a','b']]}}
  return cs,[('parent-id',1,{'message':m})],'parent-id',['a','b'],['BODY_a','BODY_b']
 def test_genuine_unique_batch(self):self.assertEqual(len(c.strict_batch(*self.sample())['childRunIds']),2)
 def reject(self,args):
  with self.assertRaises((ValueError,RuntimeError,KeyError)):c.strict_batch(*args)
 def test_missing_child(self):
  args=self.sample();args[0].pop();self.reject(args)
 def test_repeated_child(self):
  args=self.sample();args[0][1]=copy.deepcopy(args[0][0]);self.reject(args)
 def test_foreign_requester_child(self):
  args=self.sample();args[0][0]['requesterSessionKey']='agent:foreign:main';self.reject(args)
 def test_repeated_typed_envelope(self):
  args=self.sample();t=args[1][0][2]['message']['__openclaw']['subagentCompletions'];t.append(copy.deepcopy(t[0]));self.reject(args)
 def test_mismatched_typed_run_session_pair(self):
  args=self.sample();t=args[1][0][2]['message']['__openclaw']['subagentCompletions'];t[0]['sessionKey'],t[1]['sessionKey']=t[1]['sessionKey'],t[0]['sessionKey'];self.reject(args)
 def test_duplicate_batch_occurrence_ids(self):
  args=self.sample();args[0][0]['requesterSettleWake']['batchRunIds']=['a','b','a'];self.reject(args)
 def test_foreign_next_requester_session(self):
  args=list(self.sample());args[2]='next-foreign-session';self.reject(args)
 def test_wrong_completion_provenance(self):
  args=self.sample();args[1][0][2]['message']['provenance']['sourceTool']='manufactured';self.reject(args)
 def test_missing_child_session_identity(self):
  args=self.sample();del args[0][0]['childSessionIdentity'];self.reject(args)
 def test_model_result_pair_mismatch(self):
  args=self.sample();args[0][0]['completion']['resultText'],args[0][1]['completion']['resultText']=args[0][1]['completion']['resultText'],args[0][0]['completion']['resultText'];self.reject(args)
 def test_nonterminal_child(self):
  args=self.sample();args[0][0]['execution']['status']='running';self.reject(args)
class ChildFrozenUsageTests(unittest.TestCase):
 def sample(self):return [{'type':'message_start','message':{'usage':{'input_tokens':100,'output_tokens':0}}},{'type':'message_delta','usage':{'output_tokens':20}}]
 def test_exact_frozen_usage(self):c.require_frozen_response_usage(self.sample())
 def test_high_or_unknown_usage_is_not_frozen(self):
  for value in (199900,None):
   events=self.sample();events[0]['message']['usage']['input_tokens']=value
   with self.assertRaises(ValueError):c.require_frozen_response_usage(events)
 def test_missing_response_usage_rejected(self):
  with self.assertRaises(ValueError):c.require_frozen_response_usage(self.sample()[:1])
 def test_nonzero_cache_usage_rejected(self):
  events=self.sample();events[0]['message']['usage']['cache_read_input_tokens']=10
  with self.assertRaises(ValueError):c.require_frozen_response_usage(events)
 def test_bool_counter_rejected(self):
  events=self.sample();events[0]['message']['usage']['output_tokens']=False
  with self.assertRaises(ValueError):c.require_frozen_response_usage(events)
if __name__=='__main__':unittest.main()
