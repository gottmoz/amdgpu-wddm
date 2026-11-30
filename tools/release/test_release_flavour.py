"""Release and lab packages must never borrow each other's payload pins."""
import copy
import unittest
from release_flavour import FLAVOURS, build_parser, select_sources


class FlavourTests(unittest.TestCase):
    def source(self):
        return {'schema': 4, 'files': [
            {'path': path, 'flavour': flavour, 'sha256': flavour + path, 'source': flavour + '/' + path}
            for path in ('payload/kmd/driver.sys', 'payload/d3d11/driver.config', 'payload/control/app.exe')
            for flavour in ('release', 'lab')
        ] + [{'path': 'licenses/notice.txt', 'flavour': 'shared', 'source': 'notice.txt'}]}

    def test_each_flavour_keeps_exact_pins_and_shared_data(self):
        sources = self.source()
        original = copy.deepcopy(sources)
        for flavour in ('release', 'lab'):
            result = select_sources(sources, flavour)
            self.assertEqual(result['flavour'], flavour)
            self.assertEqual(len(result['files']), 4)
            for row in result['files'][:3]:
                self.assertEqual(row['sha256'], flavour + row['path'])
                self.assertEqual(row['source'], flavour + '/' + row['path'])
            self.assertEqual(select_sources(result, flavour), result)
            with self.assertRaises(ValueError):
                select_sources(result, 'lab' if flavour == 'release' else 'release')
        self.assertEqual(sources, original)

    def test_partial_duplicate_unlabelled_and_shared_executable_sets_refuse(self):
        for change in ('missing', 'duplicate', 'unlabelled', 'shared', 'unknown', 'overlap'):
            sources = self.source()
            if change == 'missing':
                del sources['files'][1]
            elif change == 'duplicate':
                sources['files'].append(copy.deepcopy(sources['files'][1]))
            elif change == 'unlabelled':
                del sources['files'][1]['flavour']
            elif change == 'shared':
                sources['files'][1]['flavour'] = 'shared'
            elif change == 'unknown':
                sources['files'][1]['flavour'] = 'debug'
            else:
                sources['files'].append({'path': 'LICENSES/NOTICE.TXT', 'flavour': 'lab'})
            with self.subTest(change=change), self.assertRaises(ValueError):
                select_sources(sources, 'lab')

    def test_legacy_pins_are_release_only(self):
        sources = {'schema': 3, 'files': [{'path': 'payload/driver.dll', 'sha256': 'old-pin'}]}
        self.assertEqual(select_sources(sources)['files'], sources['files'])
        with self.assertRaises(ValueError):
            select_sources(sources, 'lab')


class InvalidFlavourNameTests(unittest.TestCase):
    """Every rejected flavour name must fail loudly with an actionable message."""

    INVALID_NAMES = ('', ' ', 'Release', 'RELEASE', 'debug', 'nightly', 'lab ', ' lab', 'release/lab', 'rel')
    INVALID_TYPES = (None, 1, 0, True, False, ['release'], ('lab',), {'flavour': 'lab'}, b'lab')

    def test_default_flavour_is_release(self):
        sources = {'schema': 4, 'files': [{'path': 'payload/a.sys', 'flavour': 'release'}]}
        self.assertEqual(select_sources(sources)['flavour'], 'release')

    def test_bad_flavour_names_are_rejected_not_silently_defaulted(self):
        sources = self_source()
        for name in self.INVALID_NAMES:
            with self.subTest(flavour=name):
                with self.assertRaises(ValueError) as caught:
                    select_sources(sources, name)
                message = str(caught.exception)
                self.assertIn(repr(name), message)
                self.assertIn('release', message)
                self.assertIn('lab', message)

    def test_non_string_flavours_are_rejected_with_type_name(self):
        sources = self_source()
        for value in self.INVALID_TYPES:
            with self.subTest(flavour=value):
                with self.assertRaises(ValueError) as caught:
                    select_sources(sources, value)
                message = str(caught.exception)
                self.assertIn('string', message)
                self.assertIn(repr(value), message)
                self.assertIn(type(value).__name__, message)

    def test_diagnostics_are_stable_across_repeats(self):
        sources = self_source()
        first = None
        for _ in range(3):
            with self.assertRaises(ValueError) as caught:
                select_sources(sources, 'Release')
            if first is None:
                first = str(caught.exception)
            self.assertEqual(str(caught.exception), first)

    def test_declared_flavour_mismatch_names_both_sides(self):
        sources = {'schema': 4, 'flavour': 'release', 'files': [{'path': 'a.sys', 'flavour': 'release'}]}
        with self.assertRaises(ValueError) as caught:
            select_sources(sources, 'lab')
        message = str(caught.exception)
        self.assertIn("'release'", message)
        self.assertIn("'lab'", message)

    def test_incomplete_set_names_the_missing_slot(self):
        sources = {'schema': 4, 'files': [
            {'path': 'payload/kmd/driver.sys', 'flavour': 'release'},
            {'path': 'LICENSES/notice.txt', 'flavour': 'shared'},
        ]}
        with self.assertRaises(ValueError) as caught:
            select_sources(sources, 'lab')
        message = str(caught.exception)
        self.assertIn('lab', message)
        self.assertIn('payload/kmd/driver.sys', message)

    def test_cli_rejects_unknown_flavour_and_accepts_known_ones(self):
        parser = build_parser()
        for name in self.INVALID_NAMES:
            with self.subTest(flavour=name):
                with self.assertRaises(SystemExit):
                    parser.parse_args(['--sources', 'in.json', '--flavour', name, '--out', 'out.json'])
        for name in FLAVOURS:
            args = parser.parse_args(['--sources', 'in.json', '--flavour', name, '--out', 'out.json'])
            self.assertEqual(args.flavour, name)

    def test_missing_files_key_is_reported_as_value_error(self):
        with self.assertRaises(ValueError) as caught:
            select_sources({'schema': 4}, 'release')
        self.assertIn('files', str(caught.exception))


def self_source():
    return {'schema': 4, 'files': [
        {'path': 'payload/kmd/driver.sys', 'flavour': 'release', 'sha256': 'release-driver'},
        {'path': 'licenses/notice.txt', 'flavour': 'shared'},
    ]}


if __name__ == '__main__':
    unittest.main()
