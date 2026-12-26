import collections
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

PREP = 'DocumentMarkdownPreparationTests'
NEW = {
    PREP + '.testFormulaPlaceholderSequenceAndCountLimit',
    PREP + '.testFormulaSourceBudgetCountsUTF16AcrossModes',
}
CLASSES = {
    PREP: 11,
    'DocumentMarkdownReaderTests': 7,
    'DocumentMarkdownScannerTests': 12,
    'DocumentPortableHTMLTests': 4,
    'DocumentHTMLParserCoverageTests': 6,
    'DocumentRTFParserTests': 17,
    'DocumentTextCoreTests': 41,
}

def require(condition, message):
    if not condition:
        raise SystemExit(message)

def class_counts(ids):
    return dict(collections.Counter(i.rsplit('.', 1)[0] for i in ids))

def digest(ids):
    return hashlib.sha256(('\n'.join(sorted(ids)) + '\n').encode()).hexdigest()

def roster(count, dest):
    root = Path('packages/DocumentXPC/Tests/DocumentTextCoreTests')
    ids = []
    for path in sorted(root.rglob('*.swift')):
        owner = None
        for line in path.read_text(encoding='utf-8').splitlines():
            m = re.match(r'^(?:(?:public|internal|private|fileprivate|final)\s+)*(?:class|extension)\s+(\w+)\b', line)
            if m:
                owner = m.group(1)
            m = re.search(r'\bfunc\s+(test\w+)\s*\(', line)
            if m:
                require(owner is not None, f'Unrecognized test declaration in {path}: {line}')
                ids.append(owner + '.' + m.group(1))
    expected_classes = dict(CLASSES)
    if count == 100:
        expected_classes[PREP] += 2
    require(count in (98, 100), f'Unexpected expected count: {count}')
    require(len(ids) == len(set(ids)) == count, f'Source roster count/duplicate failure: {len(ids)} vs {count}')
    require(class_counts(ids) == expected_classes, f'Unexpected source class counts: {class_counts(ids)}')
    require((set(ids) & NEW) == (NEW if count == 100 else set()), 'Source added-test roster mismatch')
    require(digest(ids) == {98:'45d3723d045ad2a9601c44b4da44f5ff767917b7b1ceeb56e2bb35716135e623',100:'629a97ca3e88fe3c434bf3adb49411988ec74225872b250aabfb56c59e68c794'}[count], 'Exact independent source roster SHA mismatch')
    dest.write_text(json.dumps(sorted(ids), indent=2) + '\n', encoding='utf-8')
    print('source roster', count, class_counts(ids), digest(ids))

def overlay(phase, original_path, tested_path):
    original = set(json.loads(original_path.read_text(encoding='utf-8')))
    tested = set(json.loads(tested_path.read_text(encoding='utf-8')))
    if phase == 'baseline':
        require(len(original) == 98 and len(tested) == 100 and tested - original == NEW and not original - tested,
                'Overlay does not preserve all 98 original tests and add exactly the two new tests')
    else:
        require(phase == 'candidate' and original == tested and len(tested) == 100, 'Candidate roster changed')
    print('Verified unchanged original test IDs and exact candidate additions')

def report(expected_path, directory):
    expected = set(json.loads(expected_path.read_text(encoding='utf-8')))
    require(len(expected) == 100, 'Expected exact 100-test roster')
    files = sorted(directory.glob('DocumentTextCoreTests*.xml'))
    require((directory / 'DocumentTextCoreTests.xml').is_file(), 'No primary xUnit report')
    ids = []
    raw_rows = []
    for path in files:
        root = ET.parse(path).getroot()
        for suite in root.iter():
            if suite.tag in ('testsuite', 'testsuites'):
                for key in ('failures', 'errors', 'skipped', 'disabled'):
                    require(int(suite.get(key, '0')) == 0, f'{path}: {key}={suite.get(key)}')
        for case in root.iter('testcase'):
            require(not any(case.find(tag) is not None for tag in ('failure', 'error', 'skipped')), f'Nonpassing case: {case.attrib}')
            raw_class = case.get('classname', '')
            raw_name = case.get('name', '')
            klass = raw_class.rsplit('.', 1)[-1]
            method = raw_name.removesuffix('()')
            require(re.fullmatch(r'\w+', klass) and re.fullmatch(r'test\w+', method), f'Unknown xUnit case format: {case.attrib}')
            ident = klass + '.' + method
            ids.append(ident)
            raw_rows.append((ident, raw_class, raw_name, path.name))
    require(len(ids) == len(set(ids)) == 100, f'Report count/duplicate failure: {len(ids)}')
    require(set(ids) == expected, f'Report ID mismatch: missing={sorted(expected - set(ids))}, extra={sorted(set(ids) - expected)}')
    for ident, raw_class, raw_name, path in sorted(raw_rows):
        print(f'PASS {ident} [{path}: {raw_class}/{raw_name}]')
    print('Exact native passing roster:', len(ids), class_counts(ids), digest(ids))

mode, *args = sys.argv[1:]
if mode == 'roster':
    roster(int(args[0]), Path(args[1]))
elif mode == 'overlay':
    overlay(args[0], Path(args[1]), Path(args[2]))
elif mode == 'report':
    report(Path(args[0]), Path(args[1]))
else:
    raise SystemExit('Unknown check mode')
