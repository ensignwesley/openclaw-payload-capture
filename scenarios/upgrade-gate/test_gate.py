import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('upgrade_gate', HERE / 'gate.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

class AdapterTests(unittest.TestCase):
    def sample(self, loss=False):
        metrics = [{'n': n, 'oldestSourceTurn': 'ROW3_IMAGE_01', 'sourceTurnMarkers': ['ROW3_IMAGE_01'],
                    'messageCount': n, 'images': [{'sha256': 'first'}]} for n in range(1, 39)]
        a = {'schema': g.AUDIT_SCHEMA, 'version': '2026.12.8', 'requests': 38, 'terminalOK': 20,
             'qualificationChecks': {k: True for k in ('requestsComplete', 'terminalReceiptsComplete', 'stockReadReceiptsComplete', 'responseUsageComplete', 'perTurnBudgetsComplete', 'evidenceComplete', 'lifecycleComplete')},
             'usageProof': {'configuredWindow': 200000, 'maxSingleResponseTotal': 120, 'sumAllResponseUsageFields': 4560, 'maxStoredTotalTokens': 120, 'maxEstimatedPromptTokens': 13857,
                            'alreadyLowNoNewCaptureRequired': True, 'allStoredBudgetFits': True},
             'compaction': {'schema': 'execution-compaction-v2', 'qualifiedAbsent': True, 'allRunsHaveStartAndEnd': True, 'explicitCountsAllZero': True},
             'correctedVerdict': g.LOSS if loss else g.NO_LOSS, 'rawHistoryDrops': [{'pair': [26, 27]}] if loss else [], 'wireMetrics': metrics}
        return [a, {'version': '2026.12.8', 'verdict': 'HISTORY_LOSS_OBSERVED' if loss else 'NO_HISTORY_LOSS_AT_EXERCISED_BOUND'}, {'verified': True}, {'qualified': True}, {'exercised': True}, '2026.12.8']
    def test_00_setup_failure_never_fixed(self):
        args=self.sample();args[0]['qualificationChecks']['evidenceComplete']=False
        self.assertEqual(g.adapt_image(*args)['verdict'],'inconclusive')
    def test_01_unexercised_guard_never_fixed(self):
        args=self.sample();args[4]['exercised']=False
        self.assertEqual(g.adapt_image(*args)['verdict'],'inconclusive')
    def test_qualified_no_loss_fixed(self):
        self.assertEqual(g.adapt_image(*self.sample())['verdict'], 'fixed')
    def test_qualified_loss_present(self):
        self.assertEqual(g.adapt_image(*self.sample(True))['verdict'], 'present')
    def test_missing_each_qualification(self):
        for field in self.sample()[0]['qualificationChecks']:
            with self.subTest(field=field):
                args=self.sample();del args[0]['qualificationChecks'][field]
                self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_truthy_not_true(self):
        args=self.sample();args[0]['qualificationChecks']['evidenceComplete']='true'
        self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_high_or_unknown_usage(self):
        for field, value in [('alreadyLowNoNewCaptureRequired',False), ('maxEstimatedPromptTokens',199999), ('maxStoredTotalTokens',None), ('configuredWindow',None), ('sumAllResponseUsageFields',25000), ('maxSingleResponseTotal',2000)]:
            with self.subTest(field=field):
                args=self.sample();args[0]['usageProof'][field]=value
                self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_missing_usage(self):
        args=self.sample();args[0]['usageProof']={}
        self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_guard_unexercised_is_never_fixed_or_present(self):
        for loss in (False,True):
            args=self.sample(loss);args[4]['exercised']=False
            self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_unqualified_source(self):
        args=self.sample();args[3]['qualified']=False
        self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_missing_bounds(self):
        args=self.sample();args[2]={}
        self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_unknown_audit_schema_and_verdict(self):
        for field,value in [('schema','native-image-v999'),('correctedVerdict','SOMETHING_NEW')]:
            args=self.sample();args[0][field]=value
            self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_unknown_driver(self):
        args=self.sample();args[1]['verdict']='exit-zero'
        self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_release_mismatch(self):
        args=self.sample();args[-1]='2026.12.10'
        self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_compaction_or_missing_lifecycle(self):
        for field in ('qualifiedAbsent','allRunsHaveStartAndEnd','explicitCountsAllZero'):
            args=self.sample();args[0]['compaction'][field]=False
            self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_incomplete_count(self):
        for field in ('requests','terminalOK'):
            args=self.sample();args[0][field]-=1
            self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_source_shift_present_even_if_marker_drop_audit_empty(self):
        args=self.sample();args[0]['wireMetrics'][-1]['oldestSourceTurn']='ROW3_IMAGE_02'
        self.assertEqual(g.adapt_image(*args)['verdict'], 'present')
    def test_image_loss_present_even_if_text_markers_survive(self):
        args=self.sample();args[0]['wireMetrics'][-1]['images']=[]
        self.assertEqual(g.adapt_image(*args)['verdict'], 'present')
    def test_inconsistent_audit_inconclusive(self):
        args=self.sample(True);args[0]['rawHistoryDrops']=[]
        self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_missing_wire_metrics(self):
        args=self.sample();args[0]['wireMetrics']=[]
        self.assertEqual(g.adapt_image(*args)['verdict'], 'inconclusive')
    def test_exit_policy(self):
        for value in ('present','inconclusive'):
            self.assertEqual(g.exit_code([{'verdict':value}]),1)
        self.assertEqual(g.exit_code([{'verdict':'fixed'}]),0)

class WireQualificationTests(unittest.TestCase):
    def sample(self):
        manifest=json.loads((HERE/'fixture-manifest.json').read_text())
        metrics=[];inventory=[]
        for turn in manifest['turns']:
            for phase in (('tool-use','tool-result') if turn['turn']<=18 else ('plain',)):
                metrics.append({'oldestSourceTurn':'ROW3_IMAGE_01', 'sourceTurnMarkers':[turn['message']], 'images':[{'sha256':turn['sha256']}] if phase=='tool-result' else []})
                inventory.append({'turn':turn['turn'],'phase':phase})
        return {'wireMetrics':metrics,'providerInventory':inventory},manifest
    def test_actual_wire_fixture_complete(self):
        g.verify_fixture_wire(*self.sample())
    def test_receipt_without_actual_frozen_image_is_inconclusive(self):
        a,m=self.sample();a['wireMetrics'][1]['images']=[]
        with self.assertRaises(ValueError):g.verify_fixture_wire(a,m)
    def test_absent_current_source_is_inconclusive(self):
        a,m=self.sample();a['wireMetrics'][-1]['sourceTurnMarkers']=[]
        with self.assertRaises(ValueError):g.verify_fixture_wire(a,m)
    def test_initial_source_missing_is_inconclusive(self):
        a,m=self.sample();a['wireMetrics'][0]['oldestSourceTurn']='ROW3_IMAGE_02'
        with self.assertRaises(ValueError):g.verify_fixture_wire(a,m)


class CommandTests(unittest.TestCase):
    def invoke(self, extra, resolved='2026.12.8', review=None):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'new'
            release={'requested':'latest','resolved':resolved,'status':'resolved'}
            with patch.object(g,'resolve_release',return_value=release), patch.object(g,'protected_check',return_value={'snapshot':True}), patch.object(g,'review_capture',return_value=review or {'verdict':'fixed','reasons':['test-only-qualified-fixture']}) as reader, patch.object(g,'run_widget_row',return_value={'id':'scheduled-widget','implemented':True,'verdict':'inconclusive','reasons':['unit-test-not-run'],'evidencePath':'/unit/widget.json'}), patch.object(g,'run_child_row',return_value={'id':'child-result-duplicates','implemented':True,'verdict':'inconclusive','reasons':['unit-test-not-run'],'evidencePath':'/unit/child-result-duplicates/row.json'}):
                code=g.main(['--release','latest','--out',str(out),'--review-image',str(Path(temp)/'capture'),*extra])
            return code,json.loads((out/'gate.json').read_text()),reader.call_count
    def test_default_full_gate_cannot_pass_unimplemented_rows(self):
        code,report,_=self.invoke([])
        self.assertEqual(code,1);self.assertEqual([r['id'] for r in report['rows']],list(g.ROWS))
        self.assertEqual([r['verdict'] for r in report['rows']],['fixed','inconclusive','inconclusive'])
        self.assertFalse(report['fullGatePass'])
    def test_partial_explicitly_labelled_never_fullpass(self):
        code,report,_=self.invoke(['--first-row-only'])
        self.assertEqual(code,0);self.assertEqual(report['scope'],'partial-image-only');self.assertFalse(report['fullGatePass'])
    def test_unsupported_actual_source_no_capture_or_review(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'out'
            with patch.object(g,'resolve_release',return_value={'requested':'latest','resolved':'2099.1.1','status':'resolved'}),patch.object(g,'detect_runtime',return_value={'qualified':False,'reason':'changed-unknown-owner'}),patch.object(g.subprocess,'run') as process:
                code=g.main(['--release','latest','--first-row-only','--image-cli',str(Path(temp)/'openclaw.mjs'),'--out',str(out)])
            process.assert_not_called()
            row=json.loads((out/'image-tool-replay/row.json').read_text())
            self.assertEqual(code,1);self.assertEqual(row['verdict'],'inconclusive');self.assertIn('unsupported-source-capability',row['reasons'][0])
    def test_release_resolution_failure_retains_nonzero_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'out'
            with patch.object(g,'resolve_release',side_effect=TimeoutError('registry down')):
                code=g.main(['--release','latest','--out',str(out)])
            report=json.loads((out/'gate.json').read_text())
            self.assertEqual(code,1);self.assertIsNone(report['release']['resolved']);self.assertEqual(len(report['rows']),3)
    def test_missing_capture_retains_inconclusive(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'out'
            with patch.object(g,'resolve_release',return_value={'requested':'2026.12.8','resolved':'2026.12.8','status':'resolved'}):
                code=g.main(['--release','2026.12.8','--out',str(out),'--review-image',str(Path(temp)/'missing'),'--first-row-only'])
            self.assertEqual(code,1);self.assertEqual(json.loads((out/'image-tool-replay/row.json').read_text())['verdict'],'inconclusive')
    def test_process_zero_cannot_make_missing_capture_fixed(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'out'
            with patch.object(g,'resolve_release',return_value={'requested':'2026.12.8','resolved':'2026.12.8','status':'resolved'}), patch.object(g.subprocess,'run',return_value=type('P',(),{'returncode':0})()):
                code=g.main(['--release','2026.12.8','--first-row-only','--out',str(out)])
            self.assertEqual(code,1)
            self.assertEqual(json.loads((out/'image-tool-replay/driver-process.json').read_text())['exitCode'],0)
            self.assertEqual(json.loads((out/'image-tool-replay/row.json').read_text())['verdict'],'inconclusive')
    def test_source_pins_missing_or_changed_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);out=root/'out';out.mkdir();src=root/'src';src.mkdir()
            (src/'owner.mjs').write_text('wrong source')
            result=g.source_qualification(out,src,{'operation':'initial','sources':{'owner.mjs':'0'*64,'missing.mjs':'1'*64}},'2026.12.8')
            self.assertFalse(result['qualified']);self.assertEqual(len(result['files']),2)
    def test_public_driver_snapshot_is_protected(self):
        self.assertTrue(all(g.protected_check().values()))
    def test_no_latest_capability_guess(self):
        self.assertEqual(set(g.capabilities()['releases']),{'2026.12.8','2026.10.33'})
    def test_release_url_or_package_injection_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            for version in ('https://evil','file:/x','openclaw@latest','../latest','^2026.12.8'):
                with self.assertRaises(ValueError):g.resolve_release(version,Path(temp))

class SelectorReplayTests(unittest.TestCase):
    def sample(self):
        profile={'id':'reviewed','selectorModule':'selector.mjs','sources':{'selector.mjs':'abc'},'initialMaxBytes':16777216,'maxEvents':10000}
        replay={'schema':'native-shipped-selector-replay-v1','version':'2026.12.10','profile':'reviewed','module':'selector.mjs','moduleSha256':'abc','allMatched':True,
                'checks':[{'turn':turn,'matched':True,'selectorFirstSource':'ROW3_IMAGE_01','wireFirstSource':'ROW3_IMAGE_01','limits':{'maxBytes':16777216,'maxEvents':10000}} for turn in range(1,21)]}
        return replay,'2026.12.10',profile
    def test_complete_replay_qualifies(self):g.verify_selector_replay(*self.sample())
    def test_incomplete_or_duplicate_replay_does_not_qualify(self):
        for modify in ('missing','duplicate'):
            args=self.sample()
            if modify=='missing':args[0]['checks'].pop()
            else:args[0]['checks'][-1]['turn']=19
            with self.assertRaises(ValueError):g.verify_selector_replay(*args)
    def test_truthy_summary_does_not_hide_actual_source_mismatch(self):
        args=self.sample();args[0]['checks'][-1]['selectorFirstSource']='ROW3_IMAGE_02'
        with self.assertRaises(ValueError):g.verify_selector_replay(*args)
    def test_wrong_operation_limits_do_not_qualify(self):
        args=self.sample();args[0]['checks'][0]['limits']['maxBytes']=1600000
        with self.assertRaises(ValueError):g.verify_selector_replay(*args)
    def test_wrong_selector_hash_does_not_qualify(self):
        args=self.sample();args[0]['moduleSha256']='unknown'
        with self.assertRaises(ValueError):g.verify_selector_replay(*args)


class SourceCapabilityTests(unittest.TestCase):
    def fixture(self,root,version='2026.12.10'):
        pkg=root/'package';(pkg/'dist').mkdir(parents=True)
        (pkg/'package.json').write_text(json.dumps({'name':'openclaw','version':version,'exports':{'./plugin-sdk/gateway-runtime':{'default':'./dist/sdk.js'}}}))
        (pkg/'openclaw.mjs').write_text('entry')
        (pkg/'dist/owner.mjs').write_text('reviewed-owner')
        profile={'id':'test-reviewed-source','entryPointSha256':g.sha(pkg/'openclaw.mjs'),'sources':{'owner.mjs':g.sha(pkg/'dist/owner.mjs')},'publicGatewayExport':'./dist/sdk.js'}
        return pkg,profile
    def test_exact_reviewed_source_capability_not_version_allowlist(self):
        with tempfile.TemporaryDirectory() as temp:
            pkg,profile=self.fixture(Path(temp),'2099.1.1')
            self.assertTrue(g.detect_runtime(pkg/'openclaw.mjs','2099.1.1',[profile])['qualified'])
    def test_changed_owner_unknown_even_known_version(self):
        with tempfile.TemporaryDirectory() as temp:
            pkg,profile=self.fixture(Path(temp));(pkg/'dist/owner.mjs').write_text('different-selector')
            self.assertFalse(g.detect_runtime(pkg/'openclaw.mjs','2026.12.10',[profile])['qualified'])
    def test_wrong_package_version_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            pkg,profile=self.fixture(Path(temp))
            with self.assertRaises(ValueError):g.detect_runtime(pkg/'openclaw.mjs','2026.12.11',[profile])
    def test_missing_source_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            pkg,profile=self.fixture(Path(temp));(pkg/'dist/owner.mjs').unlink()
            self.assertFalse(g.detect_runtime(pkg/'openclaw.mjs','2026.12.10',[profile])['qualified'])
    def test_changed_entrypoint_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            pkg,profile=self.fixture(Path(temp));(pkg/'openclaw.mjs').write_text('unknown-entry')
            self.assertFalse(g.detect_runtime(pkg/'openclaw.mjs','2026.12.10',[profile])['qualified'])
    def test_missing_public_cli_entrypoint_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            pkg,profile=self.fixture(Path(temp));doc=json.loads((pkg/'package.json').read_text());doc['exports']={};(pkg/'package.json').write_text(json.dumps(doc))
            self.assertFalse(g.detect_runtime(pkg/'openclaw.mjs','2026.12.10',[profile])['qualified'])


class PortableFixtureTests(unittest.TestCase):
    def fixture(self,root):
        capture=root/'moved/capture';capture.mkdir(parents=True)
        bundle=capture/'frozen-fixture';bundle.mkdir()
        manifest=json.loads((HERE/'fixture-manifest.json').read_text())
        (bundle/'manifest.json').write_bytes((HERE/'fixture-manifest.json').read_bytes())
        expected={t['file']:t['sha256'] for t in manifest['turns'] if 'file' in t}
        for name in expected:(bundle/name).write_bytes(b'expected')
        frozen={'fixture':'/untrusted/original/absolute/path','fixtureManifestSha256':g.sha(bundle/'manifest.json'),'fixtureBundle':{'schema':'native-frozen-fixture-bundle-v1','relativePath':'frozen-fixture','manifestSha256':g.sha(bundle/'manifest.json')}}
        original_sha=g.sha
        def synthetic_unit_sha(path):
            path=Path(path)
            if path.name in expected and path.read_bytes()==b'expected':return expected[path.name]
            return original_sha(path)
        return capture,bundle,frozen,synthetic_unit_sha
    def test_relative_bundle_survives_relocation_without_editing_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            capture,bundle,frozen,sha=self.fixture(Path(temp));before=copy.deepcopy(frozen)
            with patch.object(g,'sha',side_effect=sha):path,_=g.resolve_fixture(capture,frozen)
            self.assertEqual(path,bundle/'manifest.json');self.assertEqual(frozen,before)
    def test_explicit_legacy_fixture_override_is_hash_validated(self):
        with tempfile.TemporaryDirectory() as temp:
            capture,bundle,frozen,sha=self.fixture(Path(temp));del frozen['fixtureBundle']
            with patch.object(g,'sha',side_effect=sha):path,_=g.resolve_fixture(capture,frozen,bundle)
            self.assertEqual(path,bundle/'manifest.json')
    def test_missing_bundle_does_not_follow_original_absolute_path(self):
        with tempfile.TemporaryDirectory() as temp:
            capture,bundle,frozen,sha=self.fixture(Path(temp));frozen['fixture']=str(bundle);(bundle/'manifest.json').unlink()
            with self.assertRaises(ValueError):g.resolve_fixture(capture,frozen)
    def test_changed_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            capture,bundle,frozen,sha=self.fixture(Path(temp));(bundle/'manifest.json').write_text('{}')
            with self.assertRaises(ValueError):g.resolve_fixture(capture,frozen)
    def test_changed_image_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            capture,bundle,frozen,sha=self.fixture(Path(temp));(bundle/'noise-01.png').write_bytes(b'changed')
            with patch.object(g,'sha',side_effect=sha):
                with self.assertRaises(ValueError):g.resolve_fixture(capture,frozen)
    def test_absolute_or_traversal_bundle_metadata_rejected(self):
        for value in ('../fixture','/tmp/fixture'):
            with tempfile.TemporaryDirectory() as temp:
                capture,bundle,frozen,sha=self.fixture(Path(temp));frozen['fixtureBundle']['relativePath']=value
                with self.assertRaises(ValueError):g.resolve_fixture(capture,frozen)

class StrictContractTests(unittest.TestCase):
    def report(self,partial=False,fixed=False):
        names=g.ROWS[:1] if partial else g.ROWS
        rows=[{'id':name,'implemented':True if fixed or i==0 else False,'verdict':'fixed' if fixed else 'present' if i==0 else 'inconclusive','reasons':['test-qualified' if fixed else 'test-scope'],'evidencePath':('/new/child-result-duplicates/row.json' if name=='child-result-duplicates' else '/new/'+name+'.json')} for i,name in enumerate(names)]
        return {'schema':'openclaw-upgrade-gate-v1','scope':'partial-image-only' if partial else 'full-three-row-gate','fullGatePass':fixed and not partial,'release':{'requested':'2026.12.10','resolved':'2026.12.10','status':'resolved'},'rows':rows,'exitCode':0 if fixed else 1,'evidencePath':'/new/gate.json','externalProviderCalls':0,'qualification':'synthetic fixture only'}
    def invalid_reports(self):
        cases=[]
        r=self.report();r['rows'][1]['id']=r['rows'][0]['id'];cases.append(('duplicate',r))
        r=self.report();r['rows'][1],r['rows'][2]=r['rows'][2],r['rows'][1];cases.append(('swapped',r))
        r=self.report(True);r['rows'][0]['id']='scheduled-widget';cases.append(('wrong-partial-id',r))
        r=self.report();r['fullGatePass']=True;cases.append(('false-full-pass',r))
        r=self.report(fixed=True);r['fullGatePass']=False;cases.append(('missing-full-pass',r))
        r=self.report(fixed=True);r['exitCode']=1;cases.append(('false-failed-exit',r))
        r=self.report();r['exitCode']=0;cases.append(('false-zero-exit',r))
        r=self.report(True,True);r['fullGatePass']=True;cases.append(('partial-full-pass',r))
        r=self.report(fixed=True);r['rows'][1]['implemented']=False;cases.append(('unimplemented-fixed',r))
        r=self.report();r['release']['status']='unresolved';cases.append(('unresolved-nonnull',r))
        r=self.report(True,True);r['release']={'requested':'latest','resolved':None,'status':'unresolved'};cases.append(('unresolved-fixed',r))
        r=self.report();r['rows'][2]['evidencePath']='/new/child-result-duplicates.json';cases.append(('old-top-level-child-path',r))
        return cases
    def test_valid_producer_pass_combinations(self):
        for partial in (True,False):
            for fixed in (True,False):g.validate_contract(self.report(partial,fixed))
    def test_negative_identity_exit_pass_combinations(self):
        for name,report in self.invalid_reports():
            with self.subTest(case=name):
                with self.assertRaises(ValueError):g.validate_contract(report)
    def test_jsonschema_matches_all_negative_and_positive_cases_when_available(self):
        try:import jsonschema
        except ImportError:self.skipTest('Optional external JSON Schema validator unavailable; dependency-free producer regressions still run')
        schema=json.loads((HERE/'evidence.schema.json').read_text());jsonschema.Draft202012Validator.check_schema(schema)
        for partial in (True,False):
            for fixed in (True,False):jsonschema.validate(self.report(partial,fixed),schema)
        for name,report in self.invalid_reports():
            with self.subTest(case=name):
                with self.assertRaises(jsonschema.ValidationError):jsonschema.validate(report,schema)


if __name__=='__main__':unittest.main()
