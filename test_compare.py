import copy
import json
from pathlib import Path
import unittest
import compare

ROOT = Path(__file__).resolve().parent


class StrictComparison(unittest.TestCase):
    def setUp(self):
        self.raw = (ROOT / 'fixtures/186434/01-request.body').read_bytes()
        self.data = json.loads(self.raw)
        self.expected = compare.normalize(self.raw)

    def encoded(self, data):
        return json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()

    def test_allowed_runtime_fields_only(self):
        data = copy.deepcopy(self.data)
        for item in data['system']:
            item['text'] = item['text'].replace('/home/jarvis/.openclaw/workspace/recovery-20261204/sc826/workspace', '/tmp/new/workspace')
            item['text'] = item['text'].replace('~/away-missions/sc828-release/node_modules/openclaw', '/tmp/new/node_modules/openclaw')
            item['text'] = item['text'].replace('/home/jarvis/away-missions/sc828-release/node_modules/openclaw', '/tmp/new/node_modules/openclaw')
            item['text'] = item['text'].replace('session=agent:main:sc826-dec04-payload', 'session=agent:main:new')
            item['text'] = item['text'].replace('repo=/home/jarvis/.openclaw/workspace', 'repo=/tmp/new')
            item['text'] = item['text'].replace('os=Linux 6.8.0-151-generic (x64)', 'os=Linux different (arm64)')
            item['text'] = item['text'].replace('node=v24.23.0', 'node=v24.24.0')
        for item in data['messages']:
            if isinstance(item['content'], str):
                item['content'] = item['content'].replace('Fri 2026-12-04 10:02 UTC', 'Thu 2026-12-10 09:50 UTC')
            else:
                for block in item['content']:
                    if 'text' in block:
                        block['text'] = block['text'].replace('Current date: 2026-12-04', 'Current date: 2026-12-10')
        self.assertEqual(self.expected, compare.normalize(self.encoded(data)))

    def test_question_and_prompt_and_tools_and_model_fail(self):
        for mutate in (
            lambda d: d['messages'][0].update(content=d['messages'][0]['content'].replace('17*23', '17*24')),
            lambda d: d['system'][0].update(text=d['system'][0]['text'].replace('act now', 'wait now')),
            lambda d: d['system'][1].update(text=d['system'][1]['text'].replace('Search ClawHub', 'Ignore ClawHub')),
            lambda d: d.update(model='another-model'),
            lambda d: d['messages'][1]['content'][0]['cache_control'].update(type='different'),
            lambda d: d['tools'][0].update(description='changed schema prose'),
            lambda d: d['messages'].reverse(),
        ):
            data = copy.deepcopy(self.data)
            mutate(data)
            self.assertNotEqual(self.expected, compare.normalize(self.encoded(data)))

    def test_raw_whitespace_order_and_escaping_not_hidden(self):
        self.assertNotEqual(self.expected, compare.normalize(b' ' + self.raw))
        data = dict(reversed(list(self.data.items())))
        self.assertNotEqual(self.expected, compare.normalize(self.encoded(data)))
        with self.assertRaises(ValueError):
            compare.normalize(self.raw.replace(b'17*23', b'17\\u002a23'))

    def test_duplicate_keys_rejected(self):
        with self.assertRaises(ValueError):
            compare.normalize(b'{"model":"a","model":"b"}')

    def test_assistant_and_non_context_dates_not_normalized(self):
        for role, content in [('assistant', '[Fri 2026-12-04 10:02 UTC] Conversation info: ⟦openclaw:ctx⟧\n'),
                              ('user', 'Instruction expires on 2026-12-04')]:
            data = {'messages': [{'role': role, 'content': content}]}
            original = self.encoded(data)
            self.assertEqual(compare.normalize(original), original)

    def test_missing_workspace_file_state_not_normalized(self):
        data = copy.deepcopy(self.data)
        data['system'][0]['text'] = data['system'][0]['text'].replace('[MISSING]', '[PRESENT]', 1)
        self.assertNotEqual(self.expected, compare.normalize(self.encoded(data)))


if __name__ == '__main__':
    unittest.main()
