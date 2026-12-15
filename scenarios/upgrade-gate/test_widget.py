import copy,importlib.util,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('widget_row_under_test',HERE/'widget_row.py');w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
class WidgetContractTests(unittest.TestCase):
 def sample(self):return {'schema':'scheduled-widget-audit-v1','checks':{k:True for k in w.CHECKS},'pairs':[{'blocks':[{'block':1,'textEqual':True,'equal':False}]},{'blocks':[{'block':1,'textEqual':True,'equal':True}]}]}
 def test_00_setup_failure_never_fixed(self):
  e=self.sample();e['checks']['completeFourRequests']=False;self.assertEqual(w.adapt_widget(e)['verdict'],'inconclusive')
 def test_01_unexercised_core_widget_never_fixed(self):
  e=self.sample();e['checks']['coreWidgetExercised']=False;self.assertEqual(w.adapt_widget(e)['verdict'],'inconclusive')
 def test_both_qualified_no_text_drift_fixed(self):self.assertEqual(w.adapt_widget(self.sample())['verdict'],'fixed')
 def test_text_drift_in_either_order_present(self):
  for i in [0,1]:
   e=self.sample();e['pairs'][i]['blocks'][0]['textEqual']=False;self.assertEqual(w.adapt_widget(e)['verdict'],'present')
 def test_marker_only_not_text_drift(self):self.assertEqual(w.adapt_widget(self.sample())['verdict'],'fixed')
 def test_each_missing_trigger_session_grant_mode_or_source_is_inconclusive(self):
  for name in w.CHECKS:
   with self.subTest(check=name):
    e=self.sample();del e['checks'][name];self.assertEqual(w.adapt_widget(e)['verdict'],'inconclusive')
 def test_truthy_not_boolean_qualification(self):
  e=self.sample();e['checks']['sourceQualified']='true';self.assertEqual(w.adapt_widget(e)['verdict'],'inconclusive')
 def test_unknown_audit_fails_closed(self):
  e=self.sample();e['schema']='widget-unknown';self.assertEqual(w.adapt_widget(e)['verdict'],'inconclusive')
 def test_missing_order_fails_closed(self):
  e=self.sample();e['pairs'].pop();self.assertEqual(w.adapt_widget(e)['verdict'],'inconclusive')
 def test_empty_block_comparison_not_fixed(self):
  e=self.sample();e['pairs'][0]['blocks']=[];self.assertEqual(w.adapt_widget(e)['verdict'],'inconclusive')
 def test_nonzero_driver_is_inconclusive(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp)
   with patch.object(w,'inspect_widget_runtime',return_value={'qualified':True}),patch.object(w.subprocess,'run',return_value=type('P',(),{'returncode':7})()):
    row=w.run_widget_row('2026.12.11',root/'out',{'resolved':'2026.12.11'},cli=root/'openclaw.mjs')
   self.assertEqual(row['verdict'],'inconclusive');self.assertIn('exit 7',row['reasons'][0])
 def test_zero_driver_without_complete_capture_never_fixed(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp)
   with patch.object(w,'inspect_widget_runtime',return_value={'qualified':True}),patch.object(w.subprocess,'run',return_value=type('P',(),{'returncode':0})()):
    row=w.run_widget_row('2026.12.11',root/'out',{'resolved':'2026.12.11'},cli=root/'openclaw.mjs')
   self.assertEqual(row['verdict'],'inconclusive')
 def test_unknown_actual_source_never_runs_capture(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp)
   with patch.object(w,'inspect_widget_runtime',return_value={'qualified':False}),patch.object(w.subprocess,'run') as process:
    row=w.run_widget_row('2026.12.11',root/'out',{'resolved':'2026.12.11'},cli=root/'openclaw.mjs')
   process.assert_not_called();self.assertEqual(row['verdict'],'inconclusive')

class WidgetTriggerReceiptTests(unittest.TestCase):
 def sample(self):
  scenario={'orders':[['scheduled','ordinary'],['ordinary','scheduled']],'message':'synthetic fixed fixture','scheduledToolsAllow':['*','show_widget']};receipts=[]
  def add(label,method,params,result):receipts.append({'label':label,'method':method,'params':params,'result':result})
  for pair,order in enumerate(scenario['orders'],1):
   p=f'pair{pair}';sid=f'session{pair}';jid=f'job{pair}';run=f'ordinary{pair}'
   add(p+'-reset','sessions.reset',{'key':'agent:main:main','reason':'new'},{'ok':True,'key':'agent:main:main','entry':{'sessionId':sid}})
   for kind in order:
    if kind=='scheduled':
     job={'sessionTarget':'session:agent:main:main','payload':{'kind':'agentTurn','message':scenario['message'],'toolsAllow':['*','show_widget']},'delivery':{'mode':'none'}}
     add(p+'-scheduled-add','cron.add',copy.deepcopy(job),{'id':jid,**copy.deepcopy(job)})
     add(p+'-scheduled-run','cron.run',{'id':jid,'mode':'force'},{'ok':True})
     add(p+'-scheduled-receipt','cron.runs',{'id':jid,'limit':1},{'entries':[{'jobId':jid,'action':'finished','status':'ok','sessionKey':'agent:main:main','sessionId':sid,'runId':f'cron{pair}'}]})
     add(p+'-scheduled-remove','cron.remove',{'id':jid},{'ok':True})
    else:
     add(p+'-ordinary-start','chat.send',{'sessionKey':'agent:main:main','message':scenario['message'],'deliver':False},{'runId':run})
     add(p+'-ordinary-wait','agent.wait',{'runId':run},{'runId':run,'status':'ok','terminalReceipt':{'sessionId':sid}})
  return receipts,scenario
 def test_complete_real_trigger_receipt_shape(self):self.assertEqual(len(w.qualify_trigger_receipts(*self.sample())),2)
 def test_concurrent_foreign_session_cannot_qualify(self):
  receipts,scenario=self.sample();r=next(r for r in receipts if r['label']=='pair1-scheduled-receipt');r['result']['entries'][0]['sessionId']='foreign'
  with self.assertRaises(ValueError):w.qualify_trigger_receipts(receipts,scenario)
 def test_extra_concurrent_occurrence_cannot_qualify(self):
  receipts,scenario=self.sample();r=next(r for r in receipts if r['label']=='pair1-scheduled-receipt');r['result']['entries'].append(copy.deepcopy(r['result']['entries'][0]))
  with self.assertRaises(ValueError):w.qualify_trigger_receipts(receipts,scenario)
 def test_misordered_interleaved_triggers_cannot_qualify(self):
  receipts,scenario=self.sample();receipts[1],receipts[2]=receipts[2],receipts[1]
  with self.assertRaises(ValueError):w.qualify_trigger_receipts(receipts,scenario)
 def test_missing_explicit_core_grant_cannot_qualify(self):
  receipts,scenario=self.sample();r=next(r for r in receipts if r['method']=='cron.add');r['result']['payload']['toolsAllow']=['*']
  with self.assertRaises(ValueError):w.qualify_trigger_receipts(receipts,scenario)
 def test_non_ok_scheduled_terminal_cannot_qualify(self):
  receipts,scenario=self.sample();r=next(r for r in receipts if r['method']=='cron.runs');r['result']['entries'][0]['status']='error'
  with self.assertRaises(ValueError):w.qualify_trigger_receipts(receipts,scenario)
 def test_forged_ordinary_run_identity_cannot_qualify(self):
  receipts,scenario=self.sample();r=next(r for r in receipts if r['method']=='agent.wait');r['result']['runId']='different'
  with self.assertRaises(ValueError):w.qualify_trigger_receipts(receipts,scenario)
 def test_wrong_job_identity_cannot_qualify(self):
  receipts,scenario=self.sample();r=next(r for r in receipts if r['method']=='cron.runs');r['result']['entries'][0]['jobId']='wrong'
  with self.assertRaises(ValueError):w.qualify_trigger_receipts(receipts,scenario)


class WidgetContrastTests(unittest.TestCase):
 def sample(self):
  return [{'system':[{'text':'show_widget: widget guidance. Inline availability is per turn.'}]},{'system':[{'text':'same scheduled guidance'}]},{'system':[{'text':'Custom authoring is unavailable this turn, not unsupported.'}]},{'system':[{'text':'same ordinary guidance'}]}]
 def test_actual_scheduled_and_ordinary_first_branches_required(self):self.assertTrue(w.widget_contrast_exercised(self.sample()))
 def test_widget_unavailable_in_scheduled_first_is_unexercised(self):
  b=self.sample();b[0]['system'][0]['text']='Custom authoring is unavailable';self.assertFalse(w.widget_contrast_exercised(b))
 def test_always_widget_surface_without_ordinary_baseline_is_unexercised(self):
  b=self.sample();b[2]=copy.deepcopy(b[0]);self.assertFalse(w.widget_contrast_exercised(b))
 def test_missing_order_is_unexercised(self):self.assertFalse(w.widget_contrast_exercised(self.sample()[:2]))

class WidgetFutureScheduleTests(unittest.TestCase):
 def driver(self):
  spec=importlib.util.spec_from_file_location('widget_schedule_driver',HERE/'widget-v2/run.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
 def test_future_after_original_expiry(self):
  import datetime
  now=datetime.datetime(2027,12,31,23,59,tzinfo=datetime.timezone.utc)
  schedule=self.driver().future_schedule(now)
  self.assertEqual(schedule,{'kind':'at','at':'2028-01-07T23:59:00Z'})
 def test_no_timezone_ambiguity(self):
  import datetime
  with self.assertRaises(ValueError):self.driver().future_schedule(datetime.datetime(2027,1,1))

class WidgetHistoryTests(unittest.TestCase):
 def sample(self):
  first={'role':'user','content':'frozen input'};reply={'role':'assistant','content':[{'type':'text','text':'OK'}]}
  return [{'messages':[first]},{'messages':[first,reply,first]},{'messages':[first]},{'messages':[first,reply,first]}]
 def test_earlier_history_present(self):self.assertTrue(w.earlier_history_retained(self.sample()))
 def test_fresh_second_session_rejected(self):
  b=self.sample();b[1]=b[0];self.assertFalse(w.earlier_history_retained(b))
 def test_prior_assistant_missing_rejected(self):
  b=self.sample();b[3]['messages']=[{'role':'user','content':'frozen input'}]*3;self.assertFalse(w.earlier_history_retained(b))

if __name__=='__main__':unittest.main()
