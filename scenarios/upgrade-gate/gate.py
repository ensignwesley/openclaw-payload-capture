#!/usr/bin/env python3
"""Additive fail-closed release gate. Image, scheduled-widget and child-result rows with qualified evidence.

Fresh supported captures must be run inside the caller's resource admission gate.
Offline review reopens immutable raw evidence, never trusting driver exit zero.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NATIVE = ROOT / 'scenarios/native-image-result'
sys.path.insert(0, str(NATIVE))
from review import audit
sys.path.insert(0,str(HERE))
from compatibility import detect_runtime, install_runtime
from widget_row import run_widget_row
from child_row import run_child_row

ROWS = ('image-tool-replay', 'scheduled-widget', 'child-result-duplicates')
AUDIT_SCHEMA = 'native-image-additive-audit-v3'
LOSS = 'HISTORY_LOSS_WITHOUT_OBSERVED_COMPACTION_LOW_REPORTED_USAGE'
NO_LOSS = 'NO_HISTORY_LOSS_OBSERVED_LOW_REPORTED_USAGE'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
load = lambda p: json.loads(Path(p).read_text())

def save(path, value):
    with Path(path).open('x') as out:
        json.dump(value, out, indent=2)
        out.write('\n')

def capabilities():
    return load(HERE / 'native-capabilities.json')

def protected_check():
    return {name: sha(ROOT / name) == digest
            for name, digest in capabilities()['protectedDriverFiles'].items()}

def resolve_release(requested, out):
    """Resolve registry versions/tags explicitly; never substitute the serving install.

    CLI releases intentionally exclude semver ranges, URLs, paths and package names.
    Proxy settings and credentials from the user environment are not consumed.
    """
    if not re.fullmatch(r'(?:[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?|latest|next|beta|dev)', requested):
        raise ValueError('release must be an exact version or latest/next/beta/dev tag')
    url = 'https://registry.npmjs.org/openclaw/' + urllib.parse.quote(requested, safe='')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=30) as response:
        raw = response.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError('registry metadata exceeds bound')
    (out / 'release-metadata.json').write_bytes(raw)
    doc = json.loads(raw)
    version = doc.get('version')
    if doc.get('name') != 'openclaw' or not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?', version):
        raise ValueError('unrecognized registry release metadata')
    if requested[0].isdigit() and requested != version:
        raise ValueError('registry exact-version mismatch')
    return {'requested': requested, 'resolved': version, 'status': 'resolved',
            'resolvedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'registryUrl': url, 'metadataPath': str(out / 'release-metadata.json'),
            'metadataSha256': sha(out / 'release-metadata.json'),
            'packageIntegrity': doc.get('dist', {}).get('integrity')}

def adapt_image(a, result, bounds, source, guard, version):
    """Strict adapter: accepted audit != successful process. Inputs retained in row.

    This is classification, not a promise that an overlay may safely be retired.
    """
    reasons = []
    if a.get('schema') != AUDIT_SCHEMA:
        reasons.append('unrecognized-audit-schema')
    if a.get('version') != version or result.get('version') != version:
        reasons.append('capture-release-mismatch')
    checks = a.get('qualificationChecks', {})
    required = ('requestsComplete', 'terminalReceiptsComplete', 'stockReadReceiptsComplete',
                'responseUsageComplete', 'perTurnBudgetsComplete', 'evidenceComplete', 'lifecycleComplete')
    if not all(checks.get(k) is True for k in required) or a.get('requests') != 38 or a.get('terminalOK') != 20:
        reasons.append('incomplete-38requests-20turns-18stockreads')
    usage = a.get('usageProof', {})
    numeric = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0
    low_fields = ('maxSingleResponseTotal', 'sumAllResponseUsageFields', 'maxStoredTotalTokens', 'maxEstimatedPromptTokens')
    low = (usage.get('configuredWindow') == 200000 and all(numeric(usage.get(k)) for k in low_fields)
           and usage['maxSingleResponseTotal'] < 2000
           and all(usage[k] < 20000 for k in low_fields[1:]))
    if not low or usage.get('alreadyLowNoNewCaptureRequired') is not True or usage.get('allStoredBudgetFits') is not True:
        reasons.append('high-or-unknown-usage-or-budget')
    c = a.get('compaction', {})
    if c.get('schema') != 'execution-compaction-v2' or any(c.get(k) is not True for k in ('qualifiedAbsent', 'allRunsHaveStartAndEnd', 'explicitCountsAllZero')):
        reasons.append('compaction-observed-or-unresolved')
    if source.get('qualified') is not True or bounds.get('verified') is not True:
        reasons.append('source-selector-operation-cap-not-qualified')
    if guard.get('exercised') is not True:
        reasons.append('applicable-guard-unexercised')
    if result.get('verdict') not in ('HISTORY_LOSS_OBSERVED', 'NO_HISTORY_LOSS_AT_EXERCISED_BOUND'):
        reasons.append('unrecognized-or-unqualified-driver-verdict')
    verdict = a.get('correctedVerdict')
    if verdict not in (LOSS, NO_LOSS):
        reasons.append('audit-verdict-not-qualified-low-usage')
    metrics = a.get('wireMetrics', [])
    if len(metrics) != 38 or any(not isinstance(m.get('oldestSourceTurn'), str) for m in metrics):
        reasons.append('missing-actual-wire-source-metrics')
    # Source loss includes missing images, not merely text markers/message counts.
    losses = []
    for left, right in zip(metrics, metrics[1:]):
        missing_markers = sorted(set(left.get('sourceTurnMarkers', [])) - set(right.get('sourceTurnMarkers', [])))
        missing_images = sorted({i['sha256'] for i in left.get('images', [])} - {i['sha256'] for i in right.get('images', [])})
        first_changed = left.get('oldestSourceTurn') != right.get('oldestSourceTurn')
        if missing_markers or missing_images or first_changed or right.get('messageCount', 0) < left.get('messageCount', 0):
            losses.append({'pair': [left['n'], right['n']], 'lostMarkers': missing_markers,
                           'lostImageSha256': missing_images, 'firstSourceChanged': first_changed})
    has_loss = bool(a.get('rawHistoryDrops') or losses or result.get('realHistoryLoss'))
    # Existing audit's recognized loss verdict must agree with raw drops. Image-only
    # loss can additionally make a no-marker-drop audit present, never fixed.
    if (verdict == LOSS) != bool(a.get('rawHistoryDrops')):
        reasons.append('audit-loss-inconsistent-with-raw-drops')
    if reasons:
        value = 'inconclusive'
    else:
        value = 'present' if has_loss else 'fixed'
    return {'verdict': value, 'reasons': reasons or ['qualified-fixture-history-loss' if has_loss else 'qualified-fixture-no-source-or-history-loss'],
            'rawAuditVerdict': verdict, 'rawDriverVerdict': result.get('verdict'),
            'qualificationChecks': checks, 'usageProof': usage, 'sourceQualification': source,
            'guardQualification': guard, 'sourceHistoryLoss': losses,
            'scope': 'Only the unchanged synthetic 18-stock-image-read/20-turn/38-request low-reported-usage fixture. Not provider-tokenizer, cache-cost or general release correctness.'}

def source_qualification(capture, source_dir, cap, version):
    evidence = {'qualified': False, 'version': version, 'operation': cap['operation'], 'files': []}
    target = capture / 'published-upgrade-source'
    target.mkdir()
    for name, digest in cap['sources'].items():
        p = source_dir / name
        actual = sha(p) if p.is_file() else None
        evidence['files'].append({'file': name, 'expectedSha256': digest, 'actualSha256': actual, 'matched': actual == digest})
        if actual == digest:
            (target/name).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p, target / name)
    evidence['qualified'] = all(f['matched'] for f in evidence['files'])
    evidence['retainedDirectory'] = str(target)
    return evidence

def verify_fixture_wire(a, manifest):
    """Qualify actual wire exercise, not only receipts bearing the word read."""
    metrics = a['wireMetrics']
    inventory = a['providerInventory']
    if len(metrics) != 38 or len(inventory) != 38 or metrics[0]['oldestSourceTurn'] != 'ROW3_IMAGE_01':
        raise ValueError('incomplete wire fixture or initial source missing')
    for metric, request in zip(metrics, inventory):
        turn = manifest['turns'][request['turn'] - 1]
        if turn['message'] not in metric['sourceTurnMarkers']:
            raise ValueError('current fixture source absent from actual request')
        if request['phase'] == 'tool-result':
            images = {image['sha256'] for image in metric['images']}
            if turn['sha256'] not in images:
                raise ValueError('stock-read followup missing the actual frozen image')


def verify_selector_replay(replay, version, profile):
    checks=replay.get('checks',[])
    if (replay.get('schema')!='native-shipped-selector-replay-v1' or replay.get('version')!=version
        or replay.get('profile')!=profile['id'] or replay.get('module')!=profile['selectorModule']
        or replay.get('moduleSha256')!=profile['sources'][profile['selectorModule']]
        or replay.get('allMatched') is not True or [c.get('turn') for c in checks]!=list(range(1,21))
        or not all(c.get('matched') is True and isinstance(c.get('wireFirstSource'),str)
                   and c.get('selectorFirstSource')==c['wireFirstSource']
                   and c.get('limits')=={'maxBytes':profile['initialMaxBytes'],'maxEvents':profile['maxEvents']} for c in checks)):
        raise ValueError('actual shipped selector replay missing/unmatched/unrecognized')


def resolve_fixture(capture, frozen, override=None):
    """Use explicit or packaged relative fixture roots, never receipt absolute paths.

    Original frozen-inputs.json remains immutable provenance. Every selected
    manifest/image is revalidated against both its frozen receipt and the stock
    scenario. Absolute legacy fixture strings are not followed automatically.
    """
    capture=Path(capture).resolve()
    bundle=frozen.get('fixtureBundle')
    if bundle is not None and (bundle.get('schema')!='native-frozen-fixture-bundle-v1'
        or bundle.get('relativePath')!='frozen-fixture'
        or bundle.get('manifestSha256')!=frozen.get('fixtureManifestSha256')):
        raise ValueError('unrecognized/unsafe frozen fixture bundle contract')
    candidates=[Path(override).resolve()] if override else [capture/'frozen-fixture',capture.parent/'fixture',capture.parent.parent/'fixture']
    for directory in candidates:
        manifest_path=directory/'manifest.json'
        if not manifest_path.is_file():continue
        if not override and (directory.is_symlink() or manifest_path.is_symlink() or not directory.resolve().is_relative_to(directory.parent.resolve())):
            raise ValueError('fixture bundle path escapes evidence root')
        if sha(manifest_path)!=frozen.get('fixtureManifestSha256'):
            raise ValueError('frozen fixture manifest changed')
        manifest=load(manifest_path)
        if manifest!=load(HERE/'fixture-manifest.json'):
            raise ValueError('nonstandard fixture; do not tune scenario')
        for turn in manifest['turns']:
            if 'file' in turn and sha(directory/turn['file'])!=turn['sha256']:
                raise ValueError('frozen image changed')
        return manifest_path,manifest
    raise ValueError('packaged frozen fixture missing: retain capture/frozen-fixture or use --image-fixture HASH_VALIDATED_DIR; legacy receipt absolute paths are not trusted')


def review_capture(capture, out, version, source_dir, fixture_override=None):
    """Never write into the capture; all additive artifacts are in new row directory."""
    cap = capabilities()['releases'].get(version)
    result = load(capture / 'result.json')
    bounds = load(capture / 'reader-bounds.json')
    frozen = load(capture / 'frozen-inputs.json')
    # A missing log is unknown, not proof of no compaction.
    for name in ('gateway.log', 'gateway-file.log', 'ws-events.jsonl'):
        if not (capture / name).is_file():
            raise ValueError('missing compaction/lifecycle input: ' + name)
    if frozen.get('version') != version:
        raise ValueError('frozen source version mismatch')
    # Original captures preceded the additive classifier corrections. Admit only
    # their explicitly reviewed frozen snapshots OR the unchanged published driver.
    pins = capabilities()
    supplied = frozen.get('sourceFiles', {})
    published = pins['protectedDriverFiles']
    required_capture = ('run.py', 'analyze.py', 'qualify.py', 'freeze.py', 'storage.py', 'driver.mjs', 'observe.mjs', 'install.sh')
    names = ['scenarios/native-image-result/' + name for name in required_capture]
    current_ok = all(supplied.get(name) == published[name] for name in names)
    originals = pins['acceptedCaptureDrivers'].get(version,{})
    original_ok = any(supplied == snapshot for snapshot in originals.values())
    compatibility=frozen.get('compatibilityDriver')
    if compatibility:
        if compatibility.get('schema')!='native-compatibility-driver-v1':raise ValueError('unknown compatibility driver contract')
        files=compatibility.get('files',{})
        names=('scenarios/upgrade-gate/compatibility.py','scenarios/upgrade-gate/source-profiles.json','scenarios/upgrade-gate/native-v1/run.py','scenarios/upgrade-gate/native-v1/native_result.py')
        current_compat=set(files)==set(names) and all(sha(ROOT/name)==files[name] for name in names)
        reviewed_original=any(files==snapshot for snapshot in pins.get('acceptedCompatibilityDrivers',{}).values())
        if not current_compat and not reviewed_original:
            raise ValueError('unrecognized or changed compatibility harness snapshot')
        capability=load(capture/'source-capability.json')
        profiles=load(HERE/'source-profiles.json')['profiles']
        matched=[p for p in profiles if p==capability.get('profile')]
        if len(matched)!=1 or capability.get('schema')!='native-source-capability-v1' or capability.get('qualified') is not True or capability.get('version')!=version or compatibility.get('profile')!=matched[0]['id']:
            raise ValueError('unrecognized actual source capability snapshot')
        cap=matched[0]
        entry=capture/'published-source/entrypoint/openclaw.mjs'
        if sha(entry)!=cap['entryPointSha256']:raise ValueError('retained entrypoint hash mismatch')
        replay=load(capture/'selector-replay.json')
        verify_selector_replay(replay,version,cap)
    if cap is None:raise ValueError('unsupported-release: actual source capability unavailable')
    if not current_ok and not original_ok:
        raise ValueError('capture driver snapshot not recognized')
    if any(frozen.get('sealedFiles', {}).get(name) != published[name] for name in ('capture.py', 'rig.py', 'provenance.json')):
        raise ValueError('capture sealed rig differs')
    if sha(capture / 'state/openclaw.json') != frozen.get('configSha256'):
        raise ValueError('frozen config changed')
    manifest_path,manifest=resolve_fixture(capture,frozen,fixture_override)
    a = audit(capture)
    verify_fixture_wire(a, manifest)
    save(out / 'native-audit.json', a)
    source = source_qualification(out, source_dir or capture / 'published-source', cap, version)
    storage = load(capture / 'storage.json')
    guard = {'operation': cap['operation'], 'maxBytes': cap['initialMaxBytes'], 'maxEvents': cap['maxEvents'],
             'sourceVersion': version, 'exercised': False}
    actual_bounds_match = bounds.get('normalInitialReader') == cap['initialMaxBytes'] and bounds.get('maxEvents') == cap['maxEvents'] and bounds.get('contextBudget') == cap['contextWindow']
    source['boundsMatchPinnedInitialOperation'] = actual_bounds_match
    source['qualified'] = source['qualified'] and actual_bounds_match
    save(out / 'source-qualification.json', source)
    guard['qualifyingTurns'] = [{'turn': s['turn'], 'transcriptBytes': s['transcriptBytes'], 'eventCount': s['eventCount']}
                               for s in storage if 1 <= s['turn'] <= 18 and (s['transcriptBytes'] > cap['initialMaxBytes'] or s['eventCount'] > cap['maxEvents'])]
    guard['exercised'] = bool(guard['qualifyingTurns']) and source['qualified']
    value = adapt_image(a, result, bounds, source, guard, version)
    if compatibility:
        value['selectorReplay']={'path':str(capture/'selector-replay.json'),'allMatched':True,'checks':20,'profile':cap['id']}
    value['paths'] = {'capture': str(capture), 'nativeAudit': str(out / 'native-audit.json'),
                      'sourceQualification': str(out / 'source-qualification.json'), 'rawResult': str(capture / 'result.json'),
                      'readerBounds': str(capture / 'reader-bounds.json'), 'frozenFixture': str(manifest_path)}
    return value

def exit_code(rows):
    return 0 if all(row['verdict'] == 'fixed' for row in rows) else 1

def validate_contract(report):
    """Dependency-free producer checks mirrored by evidence.schema.json."""
    scope=report.get('scope');rows=report.get('rows',[])
    expected=list(ROWS[:1] if scope=='partial-image-only' else ROWS)
    if scope not in ('partial-image-only','full-three-row-gate') or not isinstance(rows,list) or [r.get('id') for r in rows]!=expected:
        raise ValueError('gate row identity/order/scope contract mismatch')
    for i,row in enumerate(rows):
        if type(row.get('implemented')) is not bool or (i==0 and row['implemented'] is not True):raise ValueError('row implementation contract mismatch')
        if row.get('verdict') not in ('fixed','present','inconclusive'):raise ValueError('unknown row verdict')
        if not row['implemented'] and row['verdict']!='inconclusive':raise ValueError('unimplemented row cannot qualify')
        if not isinstance(row.get('reasons'),list) or not row['reasons'] or not all(isinstance(s,str) for s in row['reasons']):raise ValueError('missing row reasons')
        if not isinstance(row.get('evidencePath'),str) or not row['evidencePath']:raise ValueError('missing row evidence path')
        if row['id']=='child-result-duplicates' and not row['evidencePath'].endswith('/child-result-duplicates/row.json'):raise ValueError('child evidence must use child-result-duplicates/row.json')
    all_fixed=all(r['verdict']=='fixed' for r in rows)
    if type(report.get('exitCode')) is not int or report['exitCode']!=(0 if all_fixed else 1):raise ValueError('exit code/verdict mismatch')
    expected_pass=scope=='full-three-row-gate' and all_fixed
    if type(report.get('fullGatePass')) is not bool or report['fullGatePass'] is not expected_pass:raise ValueError('full pass/scope/verdict mismatch')
    release=report.get('release',{})
    if release.get('status')=='unresolved':
        if release.get('resolved') is not None or any(r['verdict']!='inconclusive' for r in rows):raise ValueError('unresolved release must be inconclusive')
    elif release.get('status')=='resolved':
        if not isinstance(release.get('resolved'),str) or not re.fullmatch(r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?',release['resolved']):raise ValueError('resolved release requires exact version')
    else:raise ValueError('unknown release status')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--release', required=True, help='exact published version or latest/next/beta/dev (resolved via npm registry)')
    p.add_argument('--out', required=True, type=Path, help='new evidence directory')
    p.add_argument('--first-row-only', action='store_true', help='PARTIAL gate: image only, never full three-row pass')
    p.add_argument('--review-image', type=Path, help='offline raw audit of existing capture; not a new Gateway run')
    p.add_argument('--review-child',type=Path,help='review retained real two-child requester-settle capture')
    p.add_argument('--child-cli',type=Path,help='reuse an isolated actual-source-qualified runtime for child row')
    p.add_argument('--review-widget',type=Path,help='review retained stock scheduled-widget both-order capture')
    p.add_argument('--widget-cli',type=Path,help='reuse an isolated actual-source-qualified runtime for widget row')
    p.add_argument('--image-cli',type=Path,help='reuse an isolated installed package; exact identity and actual source contract are verified before capture')
    p.add_argument('--image-fixture',type=Path,help='reuse unchanged frozen native image fixture; never tune scenario')
    p.add_argument('--image-source-dir', type=Path, help='retained published dist/source-chain files, checked against exact capability pins')
    a = p.parse_args(argv)
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    rowdir = out / 'image-tool-replay'
    rowdir.mkdir()
    release = {'requested': a.release, 'resolved': None, 'status': 'unresolved'}
    image = {'verdict': 'inconclusive', 'reasons': ['not-run']}
    cli=None
    try:
        release = resolve_release(a.release, out)
        version = release['resolved']
        protected = protected_check()
        save(out / 'protected-driver-check.json', protected)
        if not all(protected.values()):
            raise ValueError('protected published driver snapshot changed')
        capture = a.review_image.resolve() if a.review_image else out / 'native-run/capture'
        source = a.image_source_dir.resolve() if a.image_source_dir else None
        process = None
        if not a.review_image:
            if version in capabilities()['releases'] and not a.image_cli:
                command = [str(ROOT / 'run-native-image-result'), '--version', version, '--out', str(out / 'native-run')]
            else:
                cli=a.image_cli.resolve() if a.image_cli else install_runtime(out/'installed-release',release)
                capability=detect_runtime(cli,version)
                save(rowdir/'actual-source-capability.json',capability)
                if capability['qualified'] is not True:
                    raise ValueError('unsupported-source-capability: '+capability['reason'])
                fixture=a.image_fixture.resolve() if a.image_fixture else out/'fixture'
                if not a.image_fixture:
                    subprocess.run([sys.executable,str(NATIVE/'freeze.py'),str(fixture)],check=True)
                if load(fixture/'manifest.json')!=load(HERE/'fixture-manifest.json'):
                    raise ValueError('frozen fixture differs; scenario tuning prohibited')
                (out/'native-run').mkdir()
                command=[sys.executable,str(HERE/'native-v1/run.py'),'--cli',str(cli),'--fixture',str(fixture),'--out',str(capture)]
            with (rowdir / 'driver.stdout').open('wb') as stdout, (rowdir / 'driver.stderr').open('wb') as stderr:
                process = subprocess.run(command, stdout=stdout, stderr=stderr).returncode
            save(rowdir / 'driver-process.json', {'command': command, 'exitCode': process, 'exitZeroIsNotFixed': True})
            if process != 0:
                raise ValueError('capture process failed: ' + str(process))
            if (capture/'source-capability.json').exists():
                # Run the unchanged shipped selector in the same isolated HOME.
                env=load(capture/'isolated-env.json')
                replay_command=[shutil.which('node'),str(HERE/'native-v1/replay_selector.mjs'),str(cli),str(capture)]
                with (rowdir/'selector.stdout').open('wb') as stdout,(rowdir/'selector.stderr').open('wb') as stderr:
                    replay_exit=subprocess.run(replay_command,env=env,cwd=capture,stdout=stdout,stderr=stderr).returncode
                save(rowdir/'selector-process.json',{'command':replay_command,'exitCode':replay_exit})
                if replay_exit:raise ValueError('actual published selector replay incomplete/unmatched exit '+str(replay_exit))
                source=capture/'published-source'
            else:
                source = out / 'native-run/runtime/node_modules/openclaw/dist'
        image = review_capture(capture, rowdir, version, source, a.image_fixture)
        image['captureMode'] = 'retained-raw-review' if a.review_image else 'new-isolated-loopback-capture'
        image['driverProcessExitCode'] = process
    except Exception as e:
        image = {'verdict': 'inconclusive', 'reasons': [type(e).__name__ + ': ' + str(e)],
                 'captureMode': 'retained-raw-review' if a.review_image else 'new-capture-not-qualified'}
    image.update(id=ROWS[0], implemented=True, evidencePath=str(rowdir / 'row.json'))
    save(rowdir / 'row.json', image)
    rows = [image]
    if not a.first_row_only:
        if release.get('resolved'):
            reuse=a.widget_cli.resolve() if a.widget_cli else cli
            legacy_runtime=out/'native-run/runtime/node_modules/openclaw/openclaw.mjs'
            if reuse is None and legacy_runtime.is_file():reuse=legacy_runtime
            widget=run_widget_row(release['resolved'],out/'scheduled-widget',release,cli=reuse,review=a.review_widget)
        else:
            path=out/'scheduled-widget.json'
            widget={'id':ROWS[1],'implemented':True,'verdict':'inconclusive','reasons':['release-unresolved'],'evidencePath':str(path)}
            save(path,widget)
        rows.append(widget)
        if release.get('resolved'):
            child_reuse=a.child_cli.resolve() if a.child_cli else reuse
            widget_runtime=out/'scheduled-widget/installed-release/runtime/node_modules/openclaw/openclaw.mjs'
            if child_reuse is None and widget_runtime.is_file():child_reuse=widget_runtime
            child=run_child_row(release['resolved'],out/ROWS[2],release,cli=child_reuse,review=a.review_child)
        else:
            child_dir=out/ROWS[2];child_dir.mkdir()
            path=child_dir/'row.json'
            child={'id':ROWS[2],'implemented':True,'verdict':'inconclusive','reasons':['release-unresolved'],'evidencePath':str(path)}
            save(path,child)
        rows.append(child)
    code = exit_code(rows)
    report = {'schema': 'openclaw-upgrade-gate-v1', 'scope': 'partial-image-only' if a.first_row_only else 'full-three-row-gate',
              'fullGatePass': not a.first_row_only and code == 0, 'release': release, 'rows': rows, 'exitCode': code,
              'evidencePath': str(out / 'gate.json'), 'externalProviderCalls': 0,
              'qualification': 'Synthetic fixture-scoped only; unimplemented/unsupported/unexercised/unknown evidence is inconclusive, never fixed.'}
    validate_contract(report)
    save(out / 'gate.json', report)
    print('release ' + (release['resolved'] or 'UNRESOLVED') + ' (requested ' + a.release + ')')
    print('scope ' + report['scope'])
    for row in rows:
        print(row['id'] + ' ' + row['verdict'] + ' ' + row['evidencePath'])
    return code

if __name__ == '__main__':
    sys.exit(main())
