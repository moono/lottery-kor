from datetime import date, timedelta
import random
import unittest

from webapp.hybrid import build_recipe, event_context, generate_sets, score_set, seasonal_distance
from webapp.server import LotteryData


class DeterministicRandom:
    """Shared test stream for exact Python/JavaScript algorithm parity."""
    def __init__(self):
        self.state = 2026

    def randrange(self, maximum):
        self.state = (1664525 * self.state + 1013904223) & 0xffffffff
        return self.state % maximum


class HybridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = LotteryData()

    def test_next_draw_and_weight_normalization(self):
        for scope in ['all', 'year']:
            recipe = self.data.hybrid_recipe(scope)
            preview = recipe['preview']
            self.assertEqual(date.fromisoformat(preview['target_date']),
                             date.fromisoformat(self.data.draws[-1]['draw_date']) + timedelta(days=7))
            self.assertEqual(sum(c['weight'] for c in recipe['components']), 10000)
            self.assertEqual(len(preview['components']), 10)
            self.assertTrue(all(weight > 0 for weight in recipe['number_weights']))
            for c in recipe['components']:
                scores = c['scores'] if c['kind'] == 'number' else c['scores'].values()
                self.assertTrue(all(isinstance(v, int) and 0 <= v <= 1000 for v in scores))

    def test_identical_recent_cohort_is_not_counted_twice(self):
        recipe = self.data.hybrid_recipe('year')
        recent = next(c for c in recipe['components'] if c['key'] == 'recent')
        self.assertEqual(recent['weight'], 0)
        self.assertIn('중복', recent['reason'])

    def test_named_holiday_does_not_add_all_overlapping_groups(self):
        contexts, reason = event_context(self.data, date(2026, 2, 14))
        self.assertFalse(reason)
        self.assertEqual([(c['group'], c['phase']) for c in contexts], [('seollal', 'during')])
        contexts, _ = event_context(self.data, date(2026, 5, 30))
        self.assertIn(('local', 'before'), [(c['group'], c['phase']) for c in contexts])

    def test_outside_calendar_is_explicitly_excluded(self):
        contexts, reason = event_context(self.data, date(2100, 1, 2))
        self.assertEqual(contexts, [])
        self.assertIn('달력 범위 밖', reason)

    def test_ordinary_week_has_no_unrelated_event(self):
        contexts, reason = event_context(self.data, date(2026, 3, 21))
        self.assertEqual(contexts, [])
        self.assertIn('해당하는 행사 전후 조건이 없어', reason)

    def test_missing_money_leaves_other_statistics_available(self):
        data = LotteryData()
        for row in data.draws:
            row['sold_games_derived'] = row['rank_1_prize_krw'] = None
        recipe = build_recipe(data, 'all')
        for c in recipe['components']:
            if c['key'] in ['sales', 'prize']:
                self.assertEqual(c['weight'], 0)
                self.assertTrue(c['reason'])
        self.assertTrue(recipe['preview']['can_generate'])
        self.assertEqual(sum(c['weight'] for c in recipe['components']), 10000)

    def test_generation_scores_and_no_duplicates(self):
        for scope in ['all', 'year']:
            recipe = self.data.hybrid_recipe(scope)
            rows = generate_sets(recipe, 100, random.Random(8))
            self.assertEqual(len({row['numbers'] for row in rows}), 100)
            for row in rows:
                self.assertEqual(len(set(row['numbers'])), 6)
                self.assertTrue(all(1 <= n <= 45 for n in row['numbers']))
                result = score_set(recipe, row['numbers'])
                self.assertEqual(row['score'], result['score'])
                self.assertEqual(row['contributions'], result['contributions'])
                self.assertTrue(0 <= row['score'] <= 100)
                self.assertAlmostEqual(row['score'], sum(c['points'] for c in row['contributions']), delta=.06)

    def test_combination_scores_change_joint_set_evaluation(self):
        recipe = self.data.hybrid_recipe('all')
        combo = next(c for c in recipe['components'] if c['key'] == 'combo2')
        key = max(combo['scores'], key=combo['scores'].get)
        selected = list(map(int, key.split(',')))
        selected += [n for n in range(1, 46) if n not in selected][:4]
        result = score_set(recipe, sorted(selected))
        self.assertGreater(next(c['points'] for c in result['contributions'] if c['key'] == 'combo2'), 0)

    def test_annual_window_wraps_year_and_handles_leap_day(self):
        self.assertEqual(seasonal_distance(date(2025, 12, 31), date(2026, 1, 1)), 1)
        self.assertEqual(seasonal_distance(date(2024, 2, 29), date(2026, 3, 1)), 1)


if __name__ == '__main__':
    unittest.main()
