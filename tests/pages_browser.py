"""Compare the real static browser adapter with Python, including subpath hosting."""

import argparse
import json
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.build_pages import preview_options
from webapp.server import LotteryData
from webapp.hybrid import generate_sets, score_set
from test_hybrid import DeterministicRandom


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', required=True, help='Serve the build below /lottery-kor/ for path checks')
    args = parser.parse_args()
    data = LotteryData()
    requests, errors = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda request: requests.append(request.url))
        page.goto(args.url, wait_until='networkidle')
        page.evaluate("""async () => { window.testApi = (await import(new URL('./static-api.js', location.href))).staticApi; }""")
        actual = page.evaluate("() => testApi('/api/data')")
        assert actual == data.bootstrap()
        count = 0
        for options in preview_options(data):
            from urllib.parse import urlencode
            expected = data.cohort(options)[0]
            actual = page.evaluate('(path) => testApi(path)', '/api/generator-preview?' + urlencode(options))
            assert actual == expected, options
            if not expected['can_generate']:
                rejected = page.evaluate("""async (o) => { try { await testApi('/api/generate', {body:JSON.stringify(o)}); return false; } catch { return true; } }""", options)
                assert rejected, options
            count += 1
        for scope in ['all', 'year']:
            for size in [2, 3, 4]:
                for minimum in [1, 2, len(data.draws)]:
                    options = {'scope': scope, 'size': size, 'min_count': minimum, 'limit': 100}
                    actual = page.evaluate('(path) => testApi(path)', '/api/combinations?' + urlencode(options))
                    expected = json.loads(json.dumps(data.combination_result(options)))
                    assert actual == expected, options
            for theme in data.bootstrap()['themes']:
                options = {'scope': scope, 'theme': theme, 'count': 100}
                if not data.cohort(options)[0]['can_generate']:
                    continue
                actual = page.evaluate("o => testApi('/api/generate', {body:JSON.stringify(o)})", options)
                assert actual['basis'] == data.cohort(options)[0]
                sets = [tuple(r['numbers']) for r in actual['sets']]
                assert len(sets) == len(set(sets)) == 100
                for row in actual['sets']:
                    assert len(row['numbers']) == len(set(row['numbers'])) == 6
                    assert row['numbers'] == sorted(row['numbers'])
                    assert all(1 <= n <= 45 for n in row['numbers'])
                    assert set(row['anchor']) <= set(row['numbers'])
                    if theme == 'hybrid':
                        scored = score_set(data.hybrid_recipe(scope), row['numbers'])
                        assert row['score'] == scored['score']
                        assert row['contributions'] == scored['contributions']
                    if theme in ['pair', 'triple']:
                        size = 2 if theme == 'pair' else 3
                        assert len(row['anchor']) == size
                        assert data.combination_counts(scope, size)[tuple(row['anchor'])] >= 2
            actual = page.evaluate("""async (scope) => {
              const {generateHybrid} = await import(new URL('./hybrid.js', location.href));
              const recipe = await (await fetch(new URL(`./data/hybrid-${scope}.json`, location.href))).json();
              let state = 2026;
              return generateHybrid(recipe, 15, maximum => {
                state = (Math.imul(1664525, state) + 1013904223) >>> 0;
                return state % maximum;
              });
            }""", scope)
            expected = json.loads(json.dumps(generate_sets(data.hybrid_recipe(scope), 15, DeterministicRandom())))
            assert actual == expected, 'Hybrid Python/JavaScript sampling mismatch'
        for options in [{'count': 0}, {'count': 101}, {'count': True}, {'count': 1.2},
                        {'scope': 'invalid'}, {'theme': 'event', 'event': 'elections', 'phase': 'during'}]:
            assert page.evaluate("""async o => { try { await testApi('/api/generate', {body:JSON.stringify(o)}); return false; } catch { return true; } }""", options)
        for name in ['lotto_draws.csv', 'monthly_number_statistics.csv', 'event_number_statistics.csv', 'event_draw_memberships.csv']:
            response = page.request.get(args.url.rstrip('/') + '/downloads/' + name)
            assert response.status == 200
            assert ',' in response.text().splitlines()[0]
        assert not errors, errors
        assert all('/api/' not in url for url in requests), requests
        assert all(url.startswith(args.url) for url in requests), requests
        print(json.dumps({'status': 'passed', 'previews_compared': count, 'combination_queries': 18,
                          'generation': '100 unique sets per available theme and scope',
                          'api_requests': 0, 'javascript_errors': errors}))
        browser.close()


if __name__ == '__main__':
    main()
