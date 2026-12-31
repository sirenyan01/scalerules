import copy
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import cn_release
import cn_translate


class ReleaseTests(unittest.TestCase):
    def test_versions_remain_newer_than_installed_and_track_major_upstream_releases(self):
        self.assertEqual(cn_release.next_version('1.0.2', 'v1.0.1'), '1.0.3')
        self.assertEqual(cn_release.next_version('1.0.2', 'v1.1.0'), '1.1.0')
        for value in ['v1.0.0-rc.1', 'v1.0', 'v01.0.0', 'v1.0.0\nmalicious']:
            with self.assertRaises(ValueError):
                cn_release.version_tuple(value)


class TranslationTests(unittest.TestCase):
    def test_format_arguments_brands_and_newlines_survive_translation(self):
        source = r'Connect %1$s through Tailscale.\nWait %2$d seconds (100%%).'
        seen = []
        def engine(text):
            seen.append(text)
            return '中文'
        target = cn_translate.translate_text(source, engine)
        self.assertIn('%1$s', target)
        self.assertIn('%2$d', target)
        self.assertIn('%%', target)
        self.assertIn('Tailscale', target)
        self.assertIn(r'\n', target)
        self.assertFalse(any('Tailscale' in text or '%1$s' in text for text in seen))

    def test_failed_translation_never_becomes_a_silent_english_fallback(self):
        for result in ['', 'Connect']:
            with self.assertRaises(ValueError):
                cn_translate.translate_text('Connect', lambda _: result)

    def test_inline_tags_and_plural_quantities_are_preserved(self):
        source = ET.fromstring('<plurals name="files"><item quantity="one">One <b>file</b></item><item quantity="other">%d files</item></plurals>')
        target = cn_translate.translate_node(source, lambda _: '文件')
        self.assertEqual([n.get('quantity') for n in source], [n.get('quantity') for n in target])
        self.assertIsNotNone(target.find('item/b'))
        self.assertIn('%d', ''.join(target.itertext()))

    def test_only_changed_sources_are_retranslated_and_deleted_keys_are_removed(self):
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                root = Path('android/src/main/res')
                (root / 'values').mkdir(parents=True)
                (root / 'values-zh-rCN').mkdir()
                (root / 'xml').mkdir()
                (root / 'xml/locale_config.xml').write_text('<locale-config xmlns:android="http://schemas.android.com/apk/res/android"><locale android:name="zh-CN" /></locale-config>')
                source = root / 'values/strings.xml'
                target = root / 'values-zh-rCN/strings.xml'
                source.write_text('<resources><string name="keep">Keep</string><string name="edit">Old</string><string name="remove">Remove</string></resources>')
                target.write_text('<resources><string name="keep">人工译文</string><string name="edit">旧文字</string><string name="remove">移除</string></resources>', encoding='utf-8')
                cn_translate.bootstrap()
                source.write_text('<resources><string name="keep">Keep</string><string name="edit">Changed %s</string><string name="new">New</string></resources>')
                with self.assertRaises(ValueError):
                    cn_translate.check()
                seen = []
                def engine(text):
                    seen.append(text)
                    return '自动翻译'
                report = cn_translate.update(lambda: engine)
                cn_translate.check()
                targets = cn_translate.read_targets(target)
                self.assertEqual(targets['keep'].text, '人工译文')
                self.assertIn('%s', targets['edit'].text)
                self.assertNotIn('remove', targets)
                self.assertEqual(len(report['machine_translated']), 2)
                self.assertEqual(report['removed'], ['strings.xml/remove'])
                self.assertNotIn('Keep', seen)
                # A second update must use the saved translations without invoking a model.
                cn_translate.update(lambda: self.fail('Unchanged text was sent for translation'))
            finally:
                os.chdir(previous)


if __name__ == '__main__':
    unittest.main()
