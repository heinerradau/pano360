import json
from pathlib import Path
import tempfile
import unittest
from archive_manifest import build, combine, write_new


class SourceMapTest(unittest.TestCase):
    def test_multiple_edits_keep_ranges_and_detect_offline_original(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'first.insv').write_bytes(b'original')
            (root / 'first.horizont.json').write_text('{}')
            project = root / 'edit.json'
            project.write_text(json.dumps({'fps': 25, 'sources': {'a': {'original': 'first.insv'}, 'b': {'original': 'offline.insv'}}, 'shots': [{'source': 'a', 'in_frame': 25, 'frames': 50}, {'source': 'b', 'in_frame': 5, 'frames': 25}]}))
            one = build(project, root / 'reel.mp4', True)
            self.assertEqual(one['shots'][0]['start_seconds'], 1)
            self.assertEqual(one['shots'][0]['end_seconds_exclusive'], 3)
            self.assertTrue(one['sources']['a']['available'])
            self.assertFalse(one['sources']['b']['available'])
            self.assertEqual(len(one['sources']['a']['existing_sidecars']), 1)
            a, b = root / 'a.json', root / 'b.json'
            write_new(a, one)
            one['output'] = str(root / 'film.mp4')
            write_new(b, one)
            union = combine([a, b])
            self.assertEqual(len(union['originals']), 2)
            self.assertEqual(len(union['originals'][0]['uses']), 2)
            self.assertEqual(union['missing_originals'], [str(root / 'offline.insv')])
            with self.assertRaises(FileExistsError):
                write_new(a, one)

    def test_unknown_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'x.json'
            p.write_text('{}')
            with self.assertRaises(ValueError):
                combine([p])

if __name__ == '__main__':
    unittest.main()
