import json
import random
import threading
import unittest
from unittest.mock import patch
from collections import Counter
from http.server import ThreadingHTTPServer
from itertools import combinations
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from webapp.server import InputError, LotteryData, THEMES, handler_factory


class GeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = LotteryData()

    def test_every_theme_in_both_scopes(self):
        for scope in ['all', 'year']:
            for theme in THEMES:
                with self.subTest(scope=scope, theme=theme):
                    result = self.data.generate({'scope': scope, 'theme': theme, 'count': 15}, random.Random(2026))
                    sets = [tuple(row['numbers']) for row in result['sets']]
                    self.assertEqual(len(set(sets)), 15)
                    for row in result['sets']:
                        self.assertEqual(row['numbers'], tuple(sorted(set(row['numbers']))))
                        self.assertEqual(len(row['numbers']), 6)
                        self.assertTrue(all(1 <= n <= 45 for n in row['numbers']))
                        self.assertTrue(set(row['anchor']) <= set(row['numbers']))
                        if theme in ['pair', 'triple']:
                            size = 2 if theme == 'pair' else 3
                            self.assertEqual(len(row['anchor']), size)
                            self.assertGreaterEqual(self.data.combination_counts(scope, size)[row['anchor']], 2)

    def test_maximum_and_invalid_set_counts(self):
        self.assertEqual(len(self.data.generate({'count': 100}, random.Random(1))['sets']), 100)
        for value in [0, -1, 101, 1.5, True, None, [], '1.0', 'invalid']:
            with self.subTest(value=value), self.assertRaises(InputError):
                self.data.generate({'count': value})

    def test_empty_event_does_not_fall_back_to_random(self):
        options = {'scope': 'year', 'theme': 'event', 'event': 'presidential', 'phase': 'before'}
        cohort = self.data.events['scopes']['year']['events']['presidential']['phases']['before']
        with patch.dict(cohort, {'draw_numbers': []}):
            preview, counts, _ = self.data.cohort(options)
            self.assertFalse(preview['can_generate'])
            self.assertEqual(preview['draw_count'], 0)
            with self.assertRaises(InputError) as context:
                self.data.generate(options)
        self.assertEqual(context.exception.status, 422)

    def test_invalid_event_and_scope_options(self):
        for options in [{'theme': 'unknown'}, {'scope': 'unknown'}, {'theme': 'monthly', 'month': 13},
                        {'theme': 'event', 'event': 'invalid'}, {'theme': 'event', 'phase': 'invalid'},
                        {'theme': 'event', 'event': 'elections', 'phase': 'during'}]:
            with self.subTest(options=options), self.assertRaises(InputError):
                self.data.cohort(options)

    def test_month_counts_and_event_denominators(self):
        for scope in ['all', 'year']:
            for month in range(1, 13):
                preview, counts, _ = self.data.cohort({'scope': scope, 'theme': 'monthly', 'month': month})
                rows = [r for r in self.data.scope(scope) if int(r['draw_date'][5:7]) == month]
                self.assertEqual(preview['draw_count'], len(rows))
                self.assertEqual(counts, Counter(n for r in rows for n in r['numbers']))
            for group, event in self.data.events['scopes'][scope]['events'].items():
                for phase, expected in event['phases'].items():
                    if phase == 'baseline':
                        continue
                    preview, _, _ = self.data.cohort({'scope': scope, 'theme': 'event', 'event': group, 'phase': phase})
                    self.assertEqual(preview['draw_count'], expected['draw_count'])
                    self.assertEqual(preview['counts'], expected['number_counts'])

    def test_recent_theme_uses_saved_one_year_period(self):
        preview, _, _ = self.data.cohort({'scope': 'all', 'theme': 'recent'})
        self.assertEqual(preview['draw_count'], self.data.events['scopes']['year']['baseline']['draw_count'])

    def test_financial_quartile_includes_boundary_ties_and_omits_nulls(self):
        for theme, field in [('sales', 'sold_games_derived'), ('prize', 'rank_1_prize_krw')]:
            rows = [r for r in self.data.draws if r[field] is not None]
            values = sorted([r[field] for r in rows], reverse=True)
            threshold = values[(len(values) + 3) // 4 - 1]
            expected = [r for r in rows if r[field] >= threshold]
            preview, counts, _ = self.data.cohort({'theme': theme})
            self.assertEqual(preview['draw_count'], len(expected))
            self.assertEqual(counts, Counter(n for r in expected for n in r['numbers']))

    def test_combination_filter_matches_independent_draw_scan(self):
        for size in [2, 3, 4]:
            result = self.data.combination_result({'scope': 'year', 'size': size, 'min_count': 2, 'limit': 20})
            for row in result['rows']:
                actual = sum(set(row['numbers']) <= set(draw['numbers']) for draw in self.data.scope('year'))
                self.assertEqual(row['count'], actual)
                self.assertEqual(row['rate'], actual / result['draw_count'])
            self.assertEqual(result['rows'], sorted(result['rows'], key=lambda r: (-r['count'], r['numbers'])))


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = handler_factory(LotteryData())
        handler.log_message = lambda *args: None
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, path, body=None):
        request = Request(self.base + path, data=body, headers={'Content-Type': 'application/json'})
        try:
            response = urlopen(request)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, response.headers, response.read()

    def test_bootstrap_and_generation(self):
        status, _, body = self.request('/api/data')
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload['draws'][-1]['numbers'], LotteryData().draws[-1]['numbers'])
        status, _, body = self.request('/api/generate', b'{"theme":"random","count":5}')
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)['sets']), 5)

    def test_errors_return_actionable_json(self):
        for body in [b'{', b'null', b'[]', b'{"count":101}', b'{"theme":[]}']:
            status, headers, result = self.request('/api/generate', body)
            self.assertEqual(status, 400)
            self.assertIn('application/json', headers['Content-Type'])
            self.assertTrue(json.loads(result)['error'])
        for group, event in LotteryData().events['scopes']['year']['events'].items():
            if event['phases']['before']['draw_count'] == 0:
                body = json.dumps({'scope': 'year', 'theme': 'event', 'event': group}).encode()
                self.assertEqual(self.request('/api/generate', body)[0], 422)

    def test_static_and_download_allowlist(self):
        for path in ['/../README.md', '/.git/config', '/downloads/../metadata.json', '/not-found']:
            self.assertEqual(self.request(path)[0], 404)
        status, headers, body = self.request('/downloads/lotto_draws.csv')
        self.assertEqual(status, 200)
        self.assertIn('attachment', headers['Content-Disposition'])
        self.assertIn(b'draw_no', body[:100])
        self.assertEqual(self.request('/')[0], 200)


if __name__ == '__main__':
    unittest.main()
