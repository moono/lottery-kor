import copy
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import bootstrap_lotto_data as bootstrap
from scripts.update_lotto_data import update, expected_round
from webapp.server import ROOT, LotteryData


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        shutil.copytree(ROOT / 'data', self.root / 'data')
        self.documents = {name: json.loads((ROOT / f'data/raw/{name}.json').read_text())
                          for name in bootstrap.SOURCES}
        self.last = date.fromisoformat(self.documents['project_l']['latestDrawDate'])
        self.as_of = self.last + timedelta(days=1)

    def fetch(self, item):
        name, url = item
        doc = self.documents[name]
        raw = bootstrap.json_bytes(doc)
        return name, raw, doc, {'url': url, 'sha256': hashlib.sha256(raw).hexdigest()}

    def digest(self):
        return {str(p.relative_to(self.root)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob('*') if p.is_file()}

    def append_draw(self, reference=True):
        primary = copy.deepcopy(self.documents['lotto_data'][-1])
        primary['draw_no'] += 1
        next_date = self.last + timedelta(days=7)
        primary['date'] = next_date.isoformat()
        self.documents['lotto_data'].append(primary)
        if reference:
            ref = self.documents['project_l']
            row = copy.deepcopy(ref['draws'][-1])
            row.update(draw=primary['draw_no'], date=next_date.isoformat())
            ref['draws'].append(row)
            ref.update(latestDraw=row['draw'], latestDrawDate=row['date'])
        self.as_of = next_date + timedelta(days=1)

    def run_update(self, **kwargs):
        return update(self.root, self.as_of, self.fetch, **kwargs)

    def assert_preserved_on_failure(self, **kwargs):
        before = self.digest()
        with self.assertRaises((ValueError, OSError)):
            self.run_update(**kwargs)
        self.assertEqual(before, self.digest())

    def test_new_draw_rebuilds_every_dependent_artifact(self):
        previous = len(self.documents['lotto_data'])
        self.append_draw()
        result = self.run_update()
        self.assertTrue(result['changed'])
        data = LotteryData(self.root)
        self.assertEqual(len(data.draws), previous + 1)
        self.assertEqual(len(data.scope('all')), previous + 1)
        self.assertEqual(data.events['as_of'], self.as_of.isoformat())
        self.assertIn('analysis/monthly_number_statistics.csv', result['files'])
        for name, spec in data.metadata['files'].items():
            self.assertEqual(hashlib.sha256((self.root / 'data' / name).read_bytes()).hexdigest(), spec['sha256'])
        before = self.digest()
        self.assertFalse(self.run_update()['changed'])
        self.assertEqual(before, self.digest())

    def test_one_source_lag_does_not_publish_partial_data(self):
        self.append_draw(reference=False)
        self.assert_preserved_on_failure()

    def test_existing_bootstrap_update_rebuilds_stale_statistics(self):
        self.append_draw()
        rows, artifacts = bootstrap.build_artifacts([self.fetch(item) for item in bootstrap.SOURCES.items()])
        for name, body in artifacts.items():
            (self.root / 'data' / name).write_bytes(body)
        self.assertTrue(self.run_update()['changed'])
        self.assertEqual(len(LotteryData(self.root).scope('all')), len(rows))

    def test_stale_sources_are_reported_as_failure(self):
        self.as_of += timedelta(days=7)
        self.assert_preserved_on_failure()

    def test_regression_and_invalid_money_are_rejected(self):
        original = copy.deepcopy(self.documents)
        self.documents['lotto_data'].pop()
        ref = self.documents['project_l']
        ref['draws'].pop()
        ref.update(latestDraw=ref['draws'][-1]['draw'], latestDrawDate=ref['draws'][-1]['date'])
        self.assert_preserved_on_failure()
        self.documents = original
        self.documents['lotto_data'][-1]['total_sales_amount'] = -1
        self.assert_preserved_on_failure()

    def test_expired_calendar_is_rejected(self):
        path = self.root / 'data/events/calendar_metadata.json'
        metadata = json.loads(path.read_text())
        metadata['calendar_years'][1] = self.as_of.year - 1
        path.write_text(json.dumps(metadata))
        self.assert_preserved_on_failure()

    def test_interrupted_publication_rolls_back_replaced_files(self):
        self.append_draw()
        original = Path.replace
        calls = []
        def fail_second(source, target):
            calls.append(source)
            if len(calls) == 2:
                raise OSError('simulated publication failure')
            return original(source, target)
        with patch.object(Path, 'replace', fail_second):
            self.assert_preserved_on_failure()

    def test_failed_statistics_keep_all_previous_files(self):
        self.append_draw()
        def fail(*args):
            raise ValueError('simulated failed statistics validation')
        self.assert_preserved_on_failure(rebuild=fail)

    def test_historical_number_change_requires_review(self):
        for name in self.documents:
            row = self.documents[name][0] if name == 'lotto_data' else self.documents[name]['draws'][0]
            row['numbers'] = [1, 2, 3, 4, 5, 6]
            row['bonus_no' if name == 'lotto_data' else 'bonus'] = 7
        self.assert_preserved_on_failure()

    def test_late_monetary_corrections_are_published(self):
        self.documents['lotto_data'][-1]['total_sales_amount'] += 1000
        result = self.run_update()
        self.assertTrue(result['changed'])
        data = LotteryData(self.root)
        self.assertEqual(data.draws[-1]['sales_amount_krw'], self.documents['lotto_data'][-1]['total_sales_amount'])

    def test_download_failure_preserves_snapshot(self):
        before = self.digest()
        def fail(item):
            raise OSError('simulated download failure')
        with self.assertRaises(OSError):
            update(self.root, self.as_of, fail)
        self.assertEqual(before, self.digest())

    def test_expected_round_waits_until_day_after_draw(self):
        self.assertEqual(expected_round(self.last), len(self.documents['lotto_data']) - 1)
        self.assertEqual(expected_round(self.last + timedelta(days=1)), len(self.documents['lotto_data']))


if __name__ == '__main__':
    unittest.main()
