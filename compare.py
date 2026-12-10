#!/usr/bin/env python3
"""Fail-closed #186434 comparison; only README-named runtime scalar slices vary."""
import argparse
import difflib
import json
from pathlib import Path
import re
import sys

STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
CLOCK = r'\[(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC\]'


def normalize_scalar(path, value):
    if path == ('system', 0, 'text'):
        m = re.search(r'(?m)^Working directory: (/[^\n]+)$', value)
        if m:
            workspace = m[1]
            # Replace only the declared workspace lines, not arbitrary prompt paths.
            value = value.replace('Working directory: ' + workspace + '\n', 'Working directory: <WORKSPACE>\n', 1)
            for name in ('AGENTS.md', 'SOUL.md', 'IDENTITY.md'):
                for prefix in ('## ', '[MISSING] Expected at: '):
                    value = value.replace(prefix + workspace + '/' + name + '\n',
                                          prefix + '<WORKSPACE>/' + name + '\n')
    if path == ('system', 1, 'text'):
        # Only the installation root; suffix/skill names and all prose survive.
        value = re.sub(r'(?m)^(    <location>)(?:/[^\n<>]+|~/[^\n<>]+)/node_modules/openclaw/((?:custodian-skills|skills)/[^\n<>]+/SKILL\.md</location>)$',
                       r'\1<PACKAGE>/\2', value)
        value = re.sub(r'(?m)^Docs: (?:/[^\n]+|~/[^\n]+)/node_modules/openclaw/docs$',
                       'Docs: <PACKAGE>/docs', value)
    if path == ('system', 2, 'text'):
        # Exact labelled metadata on the Runtime line, never versions in prose.
        for field in ('session', 'repo', 'os', 'node'):
            value = re.sub(r'(?m)(^Runtime: [^\n]*?\| ' + field + r'=)[^|\n]+(?= \| )',
                           lambda m: m[1] + '<' + field.upper() + '>', value)
    # Only user-message content/text, not the canned assistant or other fields.
    is_user_text = (len(path) >= 3 and path[0] == 'messages' and
                    (path[2:] == ('content',) or
                     (len(path) == 5 and path[2] == 'content' and path[4] == 'text')))
    if is_user_text:
        value = re.sub('^' + CLOCK + r'(?= Conversation info: ⟦openclaw:ctx⟧\n)',
                       '[<INBOUND_TIME>]', value)
        value = re.sub(r'("## Temporal Context\\nCurrent date: )\d{4}-\d{2}-\d{2}(?=\\nTime zone: UTC\\n)',
                       r'\1<DATE>', value)
    return value


def normalize(raw):
    """Walk token positions: retain ALL bytes outside whitelisted string edits.

    No JSON key sorting, whitespace normalization, key removal or array sorting.
    Duplicate keys are rejected, not collapsed by the comparison.
    """
    source = raw.decode('utf-8')
    data = json.loads(source)  # Reject invalid JSON before scanning.
    edits = []
    position = 0

    def space():
        nonlocal position
        while position < len(source) and source[position].isspace():
            position += 1

    def string():
        nonlocal position
        match = STRING.match(source, position)
        if not match:
            raise ValueError('expected JSON string')
        position = match.end()
        return match, json.loads(match[0])

    def visit(path):
        nonlocal position
        space()
        char = source[position]
        if char == '{':
            position += 1
            space()
            keys = set()
            if source[position] != '}':
                while True:
                    _, key = string()
                    if key in keys:
                        raise ValueError('duplicate JSON key')
                    keys.add(key)
                    space()
                    assert source[position] == ':'
                    position += 1
                    visit(path + (key,))
                    space()
                    if source[position] != ',':
                        break
                    position += 1
                    space()
            assert source[position] == '}'
            position += 1
        elif char == '[':
            position += 1
            space()
            index = 0
            if source[position] != ']':
                while True:
                    visit(path + (index,))
                    index += 1
                    space()
                    if source[position] != ',':
                        break
                    position += 1
            assert source[position] == ']'
            position += 1
        elif char == '"':
            match, value = string()
            user_field = not path or path[0] != 'messages' or data['messages'][path[1]].get('role') == 'user'
            normalized = normalize_scalar(path, value) if user_field else value
            if normalized != value:
                # Refuse noncanonical string encodings rather than hiding changes
                # to escaping in the surrounding, otherwise untouched content.
                if json.dumps(value, ensure_ascii=False) != match[0]:
                    raise ValueError('noncanonical encoding in volatile scalar')
                edits.append((match.start(), match.end(), json.dumps(normalized, ensure_ascii=False)))
        else:
            while position < len(source) and source[position] not in ',]} \t\r\n':
                position += 1
    visit(())
    space()
    assert position == len(source)
    for start, end, text in reversed(edits):
        source = source[:start] + text + source[end:]
    return source.encode('utf-8')


def compare_run(fixture, actual, output):
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for number in ('01', '02'):
        name = number + '-request.body'
        left = normalize((fixture / name).read_bytes())
        right = normalize((actual / name).read_bytes())
        (output / (number + '-historical.normalized')).write_bytes(left)
        (output / (number + '-fresh.normalized')).write_bytes(right)
        diff = ''.join(difflib.unified_diff(left.decode().splitlines(True), right.decode().splitlines(True),
                                          fromfile='Dec4/' + name, tofile='fresh/' + name))
        (output / (number + '-normalized.diff')).write_text(diff)
        print(f'{name} normalized diff BEGIN')
        print(diff, end='')
        print(f'{name} normalized diff END: ' + ('EMPTY' if left == right else 'DIFFERENT'))
        results.append({'request': int(number), 'normalizedEqual': left == right,
                        'diff': str(output / (number + '-normalized.diff'))})
    result = {'policy': '186434-runtime-v1', 'requests': results,
              'passed': all(r['normalizedEqual'] for r in results)}
    (output / 'comparison.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    # Verify original bytes/provenance even for standalone comparison.
    import capture
    capture.verify_rig()
    capture.fixture_files('186434')
    result = compare_run(capture.FIXTURES / '186434', args.capture,
                         args.out or args.capture / 'normalized-comparison')
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
