#!/usr/bin/env python3
"""Synthetic local request capture. Replay is historical evidence, not a Gateway rerun."""
import argparse
import ast
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request

import rig

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / 'fixtures'


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def verify_rig():
    expected = json.loads((ROOT / 'provenance.json').read_text())
    source = (ROOT / 'rig.py').read_text()
    actual = {n.name: hashlib.sha256(ast.get_source_segment(source, n).encode()).hexdigest()
              for n in ast.parse(source).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    require(actual == expected['definitions'], 'SC807 definitions changed')
    return expected


def fixture_files(issue):
    manifest = json.loads((FIXTURES / 'manifest.json').read_text())[issue]
    for entry in manifest['files']:
        data = (FIXTURES / entry['file']).read_bytes()
        require(len(data) == entry['bytes'] and rig.sha(data) == entry['sha256'],
                'historical fixture differs: ' + entry['file'])
    return manifest


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def replay(args, port):
    manifest = fixture_files(args.issue)
    results = []
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for entry in manifest['files']:
        if not entry['file'].endswith('-request.body'):
            continue
        original = (FIXTURES / entry['file']).read_bytes()
        number = len(results) + 1
        request = urllib.request.Request(f'http://127.0.0.1:{port}/v1/messages', data=original,
                                         headers={'Content-Type': 'application/json'})
        with opener.open(request, timeout=10) as response:
            canned = response.read()
        captured = (rig.RUN / f'{number:02d}-request.body').read_bytes()
        expected_response = (FIXTURES / entry['file'].replace('-request.body', '-response.body')).read_bytes()
        require(captured == original, 'raw HTTP bytes differ; no normalization permitted')
        require(canned == expected_response, 'unchanged canned SSE differs')
        results.append({'request': number, 'bytes': len(captured), 'sha256': rig.sha(captured),
                        'byteIdentical': True, 'cannedResponseByteIdentical': True})
    return {'mode': 'historical-replay', 'issue': args.issue, 'requests': results,
            'meaning': 'Frozen synthetic bytes sent through unchanged SC807 handler; NOT a new Gateway run.'}


def live(args, port):
    cli = args.cli.resolve()
    node = shutil.which(args.node)
    require(node is not None, 'Node executable not found')
    require(cli.is_file(), 'Install the pinned published package or supply --cli /path/to/openclaw.mjs')
    package = json.loads((cli.parent / 'package.json').read_text())
    require(package['name'] == 'openclaw', 'Not an OpenClaw package')
    # This driver is pinned to the configuration/RPC contract of these worked examples.
    require(package['version'] in ('2026.11.10', '2026.11.13'), 'Unsupported published version; do not silently adapt')
    require(args.issue != '186434' or package['version'] == '2026.11.13',
            'Historical normalized gate requires the exact published 2026.11.13 release')
    require(args.issue != '211199' or package['version'] == '2026.11.10',
            'Observer export mapping is pinned to 2026.11.10; see examples/211199.md')
    state, work, home = [rig.RUN / n for n in ('state', 'workspace', 'home')]
    for path in (state, work, home):
        path.mkdir(mode=0o700)
    gp = free_port()
    require(gp != port, 'port allocation collided')
    model = 'claude-sonnet-5-5' if args.issue == '186434' else 'repro'
    session = 'agent:main:synthetic-payload-capture'
    config = {
        'gateway': {'mode': 'local', 'bind': 'loopback', 'port': gp,
                    'auth': {'mode': 'token', 'token': 'synthetic-capture-only'}},
        'agents': {'defaults': {'workspace': str(work), 'skipBootstrap': True, 'utilityModel': '',
                               'model': {'primary': 'fixture/' + model, 'fallbacks': []}}},
        'models': {'mode': 'replace', 'providers': {'fixture': {
            'baseUrl': f'http://127.0.0.1:{port}', 'api': 'anthropic-messages',
            'apiKey': 'synthetic-fixture-key', 'models': [{'id': model, 'name': 'Synthetic',
            'contextWindow': 200000, 'maxTokens': 2048, 'reasoning': args.issue == '186434',
            'input': ['text'], 'cost': {'input': 0, 'output': 0, 'cacheRead': 0, 'cacheWrite': 0}}]}}},
        'tools': {'profile': 'full', 'codeMode': False, 'toolSearch': False},
        'plugins': {'enabled': False, 'slots': {'memory': 'none'}},
        'cron': {'enabled': False}, 'browser': {'enabled': False},
        'discovery': {'mdns': {'mode': 'off'}}, 'logging': {'file': str(rig.RUN / 'gateway-file.log')}}
    (state / 'openclaw.json').write_text(json.dumps(config, indent=2))
    # Allowlist, not a provider-key denylist. Do not inherit auth, proxy, preload,
    # managed runtime or user's HOME. All provider credentials here are synthetic.
    env = {'HOME': str(home), 'PATH': os.path.dirname(node) + ':/usr/bin:/bin',
           'LANG': 'C.UTF-8', 'TZ': 'UTC', 'SHELL': '/bin/bash',
           'OPENCLAW_STATE_DIR': str(state), 'OPENCLAW_CONFIG_PATH': str(state / 'openclaw.json'),
           'OPENCLAW_AGENT_DIR': str(state / 'agents/main/agent'),
           'OPENCLAW_GATEWAY_TOKEN': 'synthetic-capture-only', 'OPENCLAW_NO_RESPAWN': '1'}
    rig.save('build-info.json', json.loads((cli.parent / 'dist/build-info.json').read_text()))
    rig.save('node-version.json', subprocess.check_output([node, '--version']).decode().strip())

    def call(command, label, timeout=120, binary=None):
        process = subprocess.run([binary or node, str(cli), *command], env=env, cwd=rig.RUN,
                                 capture_output=True, timeout=timeout)
        rig.save(label + '.stdout', process.stdout)
        rig.save(label + '.stderr', process.stderr)
        require(process.returncode == 0, f'{label} exit {process.returncode}')
        return process.stdout

    def rpc(method, params, label, binary=None):
        raw = call(['gateway', 'call', method, '--params', json.dumps(params),
                    '--timeout', '95000', '--json'], label, binary=binary)
        return json.loads(raw[raw.index(b'{'):])

    def turn(message, label, binary=None):
        rig.phase = label
        started = rpc('chat.send', {'sessionKey': session, 'message': message, 'deliver': False,
                                   'idempotencyKey': 'synthetic-' + label}, label + '-start', binary)
        require(started.get('runId'), 'chat.send missing runId')
        result = rpc('agent.wait', {'runId': started['runId'], 'timeoutMs': 90000}, label, binary)
        require(result.get('status') == 'ok', 'agent.wait did not finish ok')
        require(not rig.errors, 'capture errors: ' + repr(rig.errors))

    gateway = None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def stop():
        nonlocal gateway
        if gateway is not None:
            gateway.terminate()
            try:
                gateway.wait(20)
            except subprocess.TimeoutExpired:
                gateway.kill()
                gateway.wait()
            gateway = None

    def start(binary=node):
        nonlocal gateway
        label = 'gateway-' + str(len(rig.rows))
        log = (rig.RUN / (label + '.log')).open('wb')
        gateway = subprocess.Popen([binary, str(cli), 'gateway', 'run', '--bind', 'loopback',
                                    '--port', str(gp)], env=env, cwd=rig.RUN, stdout=log, stderr=subprocess.STDOUT)
        log.close()
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            require(gateway.poll() is None, 'Gateway startup exit; retained log contains details')
            try:
                with opener.open(f'http://127.0.0.1:{gp}/readyz', timeout=.5) as response:
                    if response.status == 200:
                        return
            except OSError:
                time.sleep(.5)
        raise RuntimeError('Gateway readiness timeout')

    try:
        if args.issue in ('210936', '207079'):
            for name, description, body in (
                ('tracker-rules', 'General rules for every write to the synthetic tracker.',
                 'Every tracker page must have the diamond icon.'),
                ('tracker-task', 'Create a task page in the synthetic tracker.',
                 'Create one task page with title and body.')):
                path = work / 'skills' / name
                path.mkdir(parents=True)
                (path / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: {description}\n---\n{body}\n')
        if args.issue == '211199':
            rig.phase = 'observer-builder'
            observer = (ROOT / 'observer.mjs').resolve()
            process = subprocess.run([node, str(observer), str(cli.parent / 'dist'),
                                      str(state / 'openclaw.json'), str(rig.RUN)],
                                     env=env, cwd=rig.RUN, capture_output=True, timeout=120)
            rig.save('observer.stdout', process.stdout)
            rig.save('observer.stderr', process.stderr)
            require(process.returncode == 0, f'observer exit {process.returncode}')
        else:
            call(['config', 'validate'], 'validate')
            start()
            if args.issue == '186434':
                turn('What is 17*23? Answer with the number only.', 'fresh')
                turn('What is 19*23? Answer with the number only.', 'second')
            else:
                turn('SC823 synthetic fixture: create a task page in the synthetic tracker, following tracker rules '
                     'and task procedure. This is a capture only: reply OK, do not call tools.', 'before')
                if args.issue == '207079':
                    require(args.second_node is not None, '#207079 requires --second-node to change real runtime identity')
                    second = shutil.which(args.second_node)
                    require(second is not None and subprocess.check_output([node, '--version']) !=
                            subprocess.check_output([second, '--version']), 'Node versions must actually differ')
                    stop()
                    start(second)
                    turn('SC823 after Node patch change. Reply only OK.', 'after-flip', second)
                    turn('SC823 next ordinary request. Reply only OK.', 'next-ordinary', second)
        require(len(rig.rows) == {'186434': 2, '210936': 1, '207079': 3, '211199': 1}[args.issue],
                'unexpected request count; extra background work is not silently discarded')
        require(not rig.errors, 'capture handler errors')
        observations = []
        for row in rig.rows:
            raw = (rig.RUN / f"{row['n']:02d}-request.body").read_bytes()
            data = json.loads(raw)
            observations.append({'request': row['n'], 'bytes': len(raw), 'sha256': rig.sha(raw),
                                 'roles': [message['role'] for message in data['messages']]})
        if args.issue == '186434':
            for item in observations:
                data = json.loads((rig.RUN / f"{item['request']:02d}-request.body").read_bytes())
                require('OpenClaw runtime context:' in rig.text(data['messages'][-1]['content']),
                        'No trailing runtime carrier observed on this published version')
                require(data['messages'][-2]['role'] == data['messages'][-1]['role'] == 'user',
                        'Question and runtime carrier not separate trailing user messages')
        equality = 'NOT CHECKED: normalized historical gate applies only to #186434'
        if args.issue == '186434':
            import compare
            fixture_files('186434')
            comparison = compare.compare_run(FIXTURES / '186434', rig.RUN, rig.RUN / 'normalized-comparison')
            require(comparison['passed'], 'non-allowlisted historical difference; see normalized diff')
            equality = comparison
        return {'mode': 'live-published-gateway' if args.issue != '211199' else 'live-published-observer-builder',
                'version': package['version'], 'issue': args.issue, 'requests': observations,
                'historicalByteEquality': 'NOT CLAIMED: fresh raw bodies retain runtime metadata',
                'normalizedHistoricalEquality': equality,
                'meaning': 'Captured serialization only. Canned OK is not model behavior, cost or a fix.'}
    finally:
        stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('replay', 'live'))
    parser.add_argument('issue', choices=('186434', '210936', '207079', '211199'))
    parser.add_argument('--out', type=Path)
    parser.add_argument('--cli', type=Path, default=ROOT / 'node_modules/openclaw/openclaw.mjs')
    parser.add_argument('--node', default='node')
    parser.add_argument('--second-node')
    args = parser.parse_args()
    os.umask(0o077)
    verify_rig()
    rig.RUN = (args.out or ROOT / 'runs' / (args.mode + '-' + args.issue + '-' + str(time.time_ns()))).resolve()
    rig.RUN.mkdir(parents=True, exist_ok=False)
    rig.rows, rig.errors, rig.phase, rig.created, rig.JOB = [], [], args.issue, False, {}
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), rig.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        result = (replay if args.mode == 'replay' else live)(args, server.server_port)
        result.update(externalProviderCalls=0, output=str(rig.RUN))
        rig.save('complete.json', result)
        print(json.dumps(result, indent=2))
    except BaseException as error:
        rig.save('STOP.json', {'reason': str(error), 'trace': traceback.format_exc(), 'rows': rig.rows,
                               'errors': rig.errors, 'externalProviderCalls': 0})
        raise
    finally:
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()
