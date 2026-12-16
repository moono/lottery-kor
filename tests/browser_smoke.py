"""Optional browser checks: start the app, then run with Playwright installed."""

import argparse
import csv
import json
from pathlib import Path
from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8000')
    parser.add_argument('--output', default='/tmp/lottery-web-check')
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    errors, failures = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1440, 'height': 1080}, permissions=['clipboard-read', 'clipboard-write'])
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('response', lambda response: failures.append(f'{response.status} {response.url}') if response.status >= 400 else None)
        page.goto(args.url, wait_until='networkidle')
        static = page.locator('meta[name="lotto-runtime"]').get_attribute('content') == 'static'
        bootstrap = page.evaluate("""async () => (await fetch(new URL(
          document.querySelector('meta[name="lotto-runtime"]').content === 'static' ? './data/bootstrap.json' : './api/data', location.href))).json()""")
        year = bootstrap['events']['scopes']['year']
        empty_event = next((g for g, e in year['events'].items() if not e['phases']['before']['draw_count']), None)
        page.evaluate('document.fonts.ready')
        assert page.evaluate('document.fonts.check("16px Pretendard", "한글")')
        expect(page.locator('#generate-button')).to_be_enabled()
        page.locator('[data-count="15"]').click()
        page.locator('#generate-button').click()
        expect(page.locator('.ticket')).to_have_count(15)
        numbers = page.locator('.ticket .balls').evaluate_all('(nodes) => nodes.map(n => [...n.querySelectorAll(".ball")].map(b => Number(b.textContent)))')
        assert len({tuple(row) for row in numbers}) == 15
        assert all(len(set(row)) == 6 and min(row) >= 1 and max(row) <= 45 for row in numbers)
        with page.expect_download() as pending:
            page.locator('#download-sets').click()
        pending.value.save_as(output / 'generated.csv')
        with (output / 'generated.csv').open(encoding='utf-8-sig') as handle:
            assert len(list(csv.DictReader(handle))) == 15
        page.locator('#copy-all').click()
        assert len(page.evaluate('navigator.clipboard.readText()').splitlines()) == 15
        page.locator('#custom-count').fill('0')
        expect(page.locator('#generate-button')).to_be_disabled()
        page.locator('[data-count="5"]').click()
        for theme in ['hybrid', 'random', 'frequent', 'rare', 'recent', 'pair', 'triple', 'monthly', 'event', 'sales', 'prize']:
            page.locator(f'[data-theme="{theme}"]').click()
            expect(page.locator('#generate-button')).to_be_enabled()
            if static:
                page.locator('#custom-count').fill('6')
                page.locator('#generate-button').click()
                expect(page.locator('.ticket')).to_have_count(6)
                page.locator('[data-count="5"]').click()
                page.locator('#generate-button').click()
            else:
                with page.expect_response(lambda response: response.url.endswith('/api/generate') and response.request.method == 'POST') as response:
                    page.locator('#generate-button').click()
                assert response.value.status == 200
                assert response.value.json()['basis']['theme'] == theme
            expect(page.locator('.ticket')).to_have_count(5)
        page.locator('[data-theme="hybrid"]').click()
        expect(page.locator('[data-theme="hybrid"]')).to_contain_text("I'm feeling lucky")
        expect(page.locator('#generate-button')).to_contain_text("I'm feeling lucky")
        expect(page.locator('#generate-button')).to_be_enabled()
        page.locator('#generate-button').click()
        expect(page.locator('.ticket .lucky-breakdown')).to_have_count(5)
        page.locator('#generator-basis summary').click()
        expect(page.locator('#generator-basis .lucky-breakdown li')).to_have_count(10)
        page.locator('.ticket .lucky-breakdown summary').first.click()
        expect(page.locator('.ticket .lucky-breakdown').first).to_contain_text('당첨 확률이 아닙니다')
        page.locator('[data-theme="event"]').click()
        page.locator('#global-scope').select_option('year')
        if empty_event:
            page.locator('#generator-event').select_option(empty_event)
            expect(page.locator('#generator-basis')).to_contain_text('추첨이 없습니다')
            expect(page.locator('#generate-button')).to_be_disabled()
        page.locator('[data-page="frequency"]').click()
        expect(page.locator('[data-number]')).to_have_count(45)
        page.locator('[data-number="18"]').click()
        expect(page.locator('#frequency-detail')).to_contain_text(f"18번 · {year['baseline']['number_counts'][17]}회")
        page.locator('#global-scope').select_option('all')
        page.locator('[data-page="combinations"]').click()
        expect(page.locator('[data-combo]')).to_have_count(20)
        for size in ['3', '4', '2']:
            page.locator('#combo-size').select_option(size)
            expect(page.locator('[data-combo]')).to_have_count(20)
            page.locator('[data-combo]').nth(1).click()
            expect(page.locator('#combo-detail .draw-line')).not_to_have_count(0)
        page.locator('#pair-number').select_option('45')
        page.locator('[data-partner="1"]').click()
        expect(page.locator('#pair-detail')).to_contain_text('45 · 1 조합')
        page.locator('[data-page="yearly"]').click()
        expect(page.locator('[data-draw]')).to_have_count(year['baseline']['draw_count'])
        page.locator('[data-draw]').first.click()
        expect(page.locator('#year-detail')).to_contain_text(f"{year['baseline']['draw_numbers'][0]}회")
        page.locator('#calendar-year').select_option('2002')
        expect(page.locator('[data-draw]')).to_have_count(4)
        page.locator('#year-number').select_option('10')
        expect(page.locator('.timeline-dot.highlight')).not_to_have_count(0)
        page.locator('[data-page="monthly"]').click()
        expect(page.locator('[data-heat-key]')).to_have_count(540)
        page.locator('[data-heat-key="1"][data-heat-number="1"]').click()
        expect(page.locator('#monthly-detail')).to_contain_text('1월의 1번')
        page.locator('#monthly-generate').click()
        expect(page.locator('#generator-month')).to_have_value('1')
        expect(page.locator('#generator-basis')).to_contain_text('1월 번호')
        page.locator('[data-page="events"]').click()
        page.locator('#event-group').select_option('elections')
        expect(page.locator('[data-heat-key]')).to_have_count(135)
        page.locator('#event-phase').select_option('after')
        page.locator('#event-generate').click()
        expect(page.locator('#generator-event')).to_have_value('elections')
        expect(page.locator('#generator-phase')).to_have_value('after')
        page.locator('[data-page="finance"]').click()
        expect(page.locator('#finance-chart svg')).to_be_visible()
        page.locator('#finance-metric').select_option('rank_1_prize_krw')
        page.locator('#finance-slider').fill('0')
        expect(page.locator('#finance-detail')).to_contain_text('자료 없음')
        page.locator('[data-page="about"]').click()
        expect(page.locator('.methodology')).to_contain_text('1 / 8,145,060')
        page.locator('[data-page="generate"]').click()
        page.locator('[data-theme="triple"]').click()
        page.locator('#explore-theme').click()
        expect(page.locator('#combo-size')).to_have_value('3')
        page.locator('[data-page="generate"]').click()
        page.locator('[data-theme="recent"]').click()
        page.locator('#explore-theme').click()
        expect(page.locator('#calendar-year')).to_have_value('rolling')
        page.locator('[data-page="generate"]').click()
        page.locator('[data-theme="prize"]').click()
        page.locator('#explore-theme').click()
        expect(page.locator('#finance-metric')).to_have_value('rank_1_prize_krw')
        page_checks = []
        for width in [1440, 768, 390, 320]:
            page.set_viewport_size({'width': width, 'height': 1000})
            for section in ['generate', 'frequency', 'combinations', 'yearly', 'monthly', 'events', 'finance', 'about']:
                page.locator(f'[data-page="{section}"]').click()
                assert page.evaluate('scrollY') == 0, f'Navigation did not reset scroll on {section}'
                if section == 'generate':
                    expect(page.locator('#generate-button')).to_be_enabled()
                elif section == 'combinations':
                    expect(page.locator('[data-combo]')).to_have_count(20)
                page.wait_for_timeout(60)
                overflow = page.evaluate('document.documentElement.scrollWidth > innerWidth + 1')
                assert not overflow, f'Horizontal page overflow at {width}px on {section}'
                page_checks.append({'width': width, 'page': section, 'overflow': False})
            if width in [1440, 390]:
                page.locator('[data-page="generate"]').click()
                page.locator('[data-theme="frequent"]').click()
                expect(page.locator('#generate-button')).to_be_enabled()
                page.locator('#generate-button').click()
                expect(page.locator('.ticket')).to_have_count(5)
                page.evaluate('document.fonts.ready')
                page.evaluate('window.scrollTo(0, 0)')
                expect(page.locator('#toast')).to_be_hidden(timeout=5000)
                page.screenshot(path=str(output / f'webapp-{width}.png'), full_page=True)
        assert not errors, errors
        assert not failures, failures
        report = {'status': 'passed', 'functional_checks': ['11 generator themes', '15 unique sets', 'CSV export', 'clipboard copy', 'invalid count', 'empty event cohort', 'frequency selection', '2/3/4-number combinations', 'pair selection', 'year/date selection', 'monthly-to-generator handoff', 'event-to-generator handoff', 'financial missing values', 'bundled Korean font'], 'responsive_checks': page_checks, 'javascript_errors': errors, 'http_errors': failures}
        (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps({'status':'passed', 'functional_checks':len(report['functional_checks']), 'responsive_checks':len(page_checks), 'javascript_errors':errors}, ensure_ascii=False))
        browser.close()


if __name__ == '__main__':
    main()
