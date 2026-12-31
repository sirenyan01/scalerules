#!/usr/bin/env python3
"""Check UI translation coverage, duplicate keys and Android format arguments."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1] / 'android/src/main/res'
FORMAT = re.compile(r'%(?:\d+\$)?[-#+ 0,(]*\d*(?:\.\d+)?[a-zA-Z%]')


def read(folder):
    entries = list(ET.parse(ROOT / folder / 'strings.xml').getroot())
    strings = [node for node in entries if node.tag == 'string']
    names = [node.attrib['name'] for node in strings]
    assert len(names) == len(set(names)), f'Duplicate names in {folder}'
    return {node.attrib['name']: node for node in strings}


def check():
    default = read('values')
    translated = {key for key, node in default.items() if node.get('translatable') != 'false'}
    for folder in ('values-de', 'values-zh-rCN'):
        localized = read(folder)
        assert set(localized) == translated, f'{folder} key mismatch: {set(localized) ^ translated}'
        for key in sorted(translated):
            source = ''.join(default[key].itertext())
            target = ''.join(localized[key].itertext())
            assert target.strip(), f'Empty translation: {folder}/{key}'
            assert sorted(FORMAT.findall(source)) == sorted(FORMAT.findall(target)), f'Format mismatch: {folder}/{key}'
        print(f'Validated {len(translated)} translations in {folder}.')
    arrays = ET.parse(ROOT / 'values/string-arrays.xml').getroot()
    expected_arrays = {node.get('name'): list(node) for node in arrays if node.get('translatable') != 'false'}
    chinese_arrays = ET.parse(ROOT / 'values-zh-rCN/string-arrays.xml').getroot()
    names = [node.get('name') for node in chinese_arrays]
    assert len(names) == len(set(names)), 'Duplicate Chinese array names'
    assert set(names) == set(expected_arrays), 'Chinese array key mismatch'
    for node in chinese_arrays:
        assert len(node) == len(expected_arrays[node.get('name')]), 'Chinese array item count mismatch'
        assert all(item.text and item.text.strip() for item in node), 'Empty Chinese array item'
    locales = ET.parse(ROOT / 'xml/locale_config.xml').getroot()
    ns = '{http://schemas.android.com/apk/res/android}'
    assert {node.get(ns + 'name') for node in locales} == {'en', 'de', 'zh-CN'}
    print('Validated Chinese UI arrays, format arguments and locale configuration.')


if __name__ == '__main__':
    check()
