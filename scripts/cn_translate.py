#!/usr/bin/env python3
"""Incrementally translate Android UI resources; never silently use English."""
import argparse
import copy
import hashlib
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

RES = Path('android/src/main/res')
MEMORY = Path('automation/translation-sources.json')
MODEL_URL = 'https://argos-net.com/v1/translate-en_zh-1_9.argosmodel'
MODEL_MIRROR = ('https://huggingface.co/TiberiuCristianLeon/Argostranslate/resolve/'
                '5943ac1866209da4a4d265445285a934b31d392b/translate-en_zh-1_9.argosmodel')
MODEL_SHA256 = '433e7c4f034d87fbe2353161e05f18646d7999452f801a4e1f0378522b9850ab'
FORMAT = re.compile(r'%(?:\d+\$)?[-#+ 0,(]*\d*(?:\.\d+)?[a-zA-Z%]')
PROTECTED = re.compile(
    r'%(?:\d+\$)?[-#+ 0,(]*\d*(?:\.\d+)?[a-zA-Z%]'
    r'|https?://[^\s<>]+' r'|\\[ntr]'
    r'|\b(?:ScaleRules|Tailscale|Headscale|Taildrop|WireGuard|Mullvad|MagicDNS|'
    r'Android|One UI|Obtainium|GitHub|Wi-Fi|VPN|DNS|SSID|GPS|TLS|UDP|TCP|IPv4|IPv6|CIDR|IP|SD)\b'
)


def signature(node):
    item = copy.deepcopy(node)
    item.tail = None
    return hashlib.sha256(ET.tostring(item, encoding='utf-8')).hexdigest()


def resources(root=RES):
    result = {}
    for path in sorted((root / 'values').glob('*.xml')):
        nodes = [n for n in ET.parse(path).getroot()
                 if n.tag in ('string', 'string-array', 'plurals') and n.get('translatable') != 'false']
        if nodes:
            result[path.name] = nodes
    return result


def write_xml(path, nodes):
    root = ET.Element('resources')
    for node in nodes:
        root.append(copy.deepcopy(node))
    ET.indent(root, space='    ')
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)


def read_targets(path):
    if not path.exists():
        return {}
    nodes = list(ET.parse(path).getroot())
    names = [n.get('name') for n in nodes]
    if len(names) != len(set(names)):
        raise ValueError(f'Duplicate resource names: {path}')
    return {n.get('name'): n for n in nodes}


def bootstrap():
    if MEMORY.exists():
        raise ValueError('Translation baseline already exists; do not overwrite it.')
    memory = {}
    for file, nodes in resources().items():
        targets = read_targets(RES / 'values-zh-rCN' / file)
        for node in nodes:
            name = node.get('name')
            if name not in targets:
                raise ValueError(f'Missing existing human translation: {file}/{name}')
            memory[f'{file}/{name}'] = signature(node)
    MEMORY.parent.mkdir(exist_ok=True)
    MEMORY.write_text(json.dumps(memory, indent=2, sort_keys=True) + '\n', encoding='utf-8')


class ArgosTranslator:
    def __init__(self):
        # The translation package's legacy Stanza weights are incompatible with
        # modern PyTorch. Use Argos' supported ONNX sentence splitter instead.
        os.environ['ARGOS_CHUNK_TYPE'] = 'MINISBD'
        import argostranslate.package as package
        import argostranslate.translate as translate
        installed = package.get_installed_packages()
        if not any(p.from_code == 'en' and p.to_code == 'zh' and p.package_version == '1.9' for p in installed):
            target = Path.home() / '.cache/scalerules/translate-en_zh-1_9.argosmodel'
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != MODEL_SHA256:
                errors = []
                for url in (MODEL_URL, MODEL_MIRROR):
                    try:
                        request = urllib.request.Request(url, headers={'User-Agent': 'ScaleRules-CN-release/1.0'})
                        with urllib.request.urlopen(request, timeout=120) as response, target.open('wb') as out:
                            while chunk := response.read(1024 * 1024):
                                out.write(chunk)
                        if hashlib.sha256(target.read_bytes()).hexdigest() != MODEL_SHA256:
                            raise ValueError('Translation model checksum mismatch')
                        break
                    except (OSError, ValueError) as error:
                        target.unlink(missing_ok=True)
                        errors.append(str(error))
                else:
                    raise RuntimeError('Cannot download the verified translation model: ' + '; '.join(errors))
            package.install_from_path(target)
        self.translate = lambda text: translate.translate(text, 'en', 'zh')

    def __call__(self, text):
        return self.translate(text)


def translate_text(text, engine):
    if not text:
        return text
    pieces, position = [], 0
    for match in PROTECTED.finditer(text):
        pieces.append((False, text[position:match.start()]))
        pieces.append((True, match.group()))
        position = match.end()
    pieces.append((False, text[position:]))
    result = []
    for protected, piece in pieces:
        if protected or not re.search(r'[A-Za-z]', piece):
            result.append(piece)
            continue
        left = piece[:len(piece) - len(piece.lstrip())]
        right = piece[len(piece.rstrip()):]
        source = piece.strip().replace("\\'", "'").replace('\\"', '"')
        translated = engine(source).strip()
        if not translated or not re.search(r'[\u3400-\u9fff]', translated):
            raise ValueError(f'Translation produced no Chinese: {source!r}')
        translated = translated.replace("'", "\\'").replace('"', '\\"')
        result.append(left + translated + right)
    output = ''.join(result)
    if sorted(FORMAT.findall(text)) != sorted(FORMAT.findall(output)):
        raise ValueError('Translation changed Android format arguments')
    return output


def translate_node(source, engine):
    target = copy.deepcopy(source)
    for node in target.iter():
        node.text = translate_text(node.text, engine)
        # The resource's own tail is layout whitespace, not visible text.
        if node is not target:
            node.tail = translate_text(node.tail, engine)
    return target


def update(engine_factory=ArgosTranslator):
    memory = json.loads(MEMORY.read_text(encoding='utf-8'))
    next_memory, changed, removed = {}, [], []
    engine = None
    for file, nodes in resources().items():
        targets = read_targets(RES / 'values-zh-rCN' / file)
        output = []
        for node in nodes:
            key = f'{file}/{node.get("name")}'
            digest = signature(node)
            if key in memory and memory[key] == digest and node.get('name') in targets:
                output.append(targets[node.get('name')])
            else:
                if engine is None:
                    engine = engine_factory()
                output.append(translate_node(node, engine))
                changed.append(key)
            next_memory[key] = digest
        # Do not churn human translations when nothing in this file changed.
        if any(k.startswith(file + '/') for k in changed) or set(targets) != {n.get('name') for n in nodes}:
            write_xml(RES / 'values-zh-rCN' / file, output)
    removed = sorted(set(memory) - set(next_memory))
    for path in (RES / 'values-zh-rCN').glob('*.xml'):
        if path.name not in resources():
            path.unlink()
    MEMORY.write_text(json.dumps(next_memory, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    report = {'machine_translated': changed, 'removed': removed, 'total_resources': len(next_memory)}
    Path('automation/translation-report.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


def check():
    current = resources()
    memory = json.loads(MEMORY.read_text(encoding='utf-8'))
    expected = {}
    for file, nodes in current.items():
        targets = read_targets(RES / 'values-zh-rCN' / file)
        if set(targets) != {n.get('name') for n in nodes}:
            raise ValueError(f'Chinese coverage mismatch: {file}')
        for source in nodes:
            name = source.get('name')
            target = targets[name]
            expected[f'{file}/{name}'] = signature(source)
            if source.tag != target.tag:
                raise ValueError(f'Resource type mismatch: {name}')
            s, t = ''.join(source.itertext()), ''.join(target.itertext())
            if not t.strip() or sorted(FORMAT.findall(s)) != sorted(FORMAT.findall(t)):
                raise ValueError(f'Empty translation or format mismatch: {name}')
            if source.tag in ('plurals', 'string-array'):
                if len(source) != len(target):
                    raise ValueError(f'Item count mismatch: {name}')
                if [n.get('quantity') for n in source] != [n.get('quantity') for n in target]:
                    raise ValueError(f'Plural quantities changed: {name}')
            if [(n.tag, sorted(n.attrib.items())) for n in source.iter()][1:] != [(n.tag, sorted(n.attrib.items())) for n in target.iter()][1:]:
                raise ValueError(f'Inline markup changed: {name}')
    if memory != expected:
        raise ValueError('Source text changed without refreshing the Chinese translation')
    locales = ET.parse(RES / 'xml/locale_config.xml').getroot()
    if not any(n.get('{http://schemas.android.com/apk/res/android}name') == 'zh-CN' for n in locales):
        raise ValueError('Chinese is missing from the app language selector')
    print(f'Validated {len(expected)} Chinese UI resources, placeholders, markup and source hashes.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['bootstrap', 'update', 'check', 'smoke'])
    command = parser.parse_args().command
    if command == 'bootstrap':
        bootstrap()
    elif command == 'update':
        print(json.dumps(update(), ensure_ascii=False))
    elif command == 'smoke':
        result = translate_text('Connect to %1$s using Tailscale.', ArgosTranslator())
        assert '%1$s' in result and 'Tailscale' in result
        print('Offline English-to-Chinese translation smoke test passed:', result)
    else:
        check()
