"""Optional Playwright checks for system-aware themes and color contrast."""

import argparse
import json
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

KEY = 'lotto-lab-color-mode'
PAGES = ['generate', 'frequency', 'combinations', 'yearly', 'monthly', 'events', 'finance', 'about']
CONTRAST = r"""() => {
  const parse = value => { const c = value.match(/[\d.]+/g).map(Number); return [...c.slice(0,3), c[3] ?? 1]; };
  const background = node => {
    const chain = [];
    for (let n = node; n; n = n.parentElement) chain.unshift(n);
    return chain.reduce((color, n) => {
      const bg = parse(getComputedStyle(n).backgroundColor);
      return color.map((v, i) => bg[i] * bg[3] + v * (1-bg[3]));
    }, [255,255,255]);
  };
  const luminance = rgb => rgb.slice(0,3).map(c => {
    const v = c/255; return v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4;
  }).reduce((sum,v,i) => sum+v*[.2126,.7152,.0722][i],0);
  const selector = '.ball, .primary:not(:disabled), .quantity.active, .nav-item.active, .theme[aria-pressed="true"] strong, .theme[aria-pressed="true"] small, .color-mode-switch button, .number-tile .num, .number-tile .freq, .heat-cell, .secondary, .warning, .basis, .page-heading p, .snapshot, .muted, .chart-axis';
  return [...document.querySelectorAll(selector)].filter(n => n.getClientRects().length && n.textContent.trim()).map(n => {
    const style = getComputedStyle(n), fg = parse(n instanceof SVGElement ? style.fill : style.color);
    const a = luminance(fg), b = luminance(background(n));
    return {selector:n.className.baseVal ?? n.className, text:n.textContent.trim().slice(0,40), contrast:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};
  });
}"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8000')
    parser.add_argument('--output', default='/tmp/lottery-theme-check')
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    errors, checks = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={'width':1440, 'height':1000}, color_scheme='dark')
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(args.url, wait_until='networkidle')
        bootstrap = page.evaluate("""async () => (await fetch(new URL(
          document.querySelector('meta[name="lotto-runtime"]').content === 'static' ? './data/bootstrap.json' : './api/data', location.href))).json()""")
        empty_event = next((g for g in ['presidential', 'assembly', 'local']
                            if not bootstrap['events']['scopes']['year']['events'][g]['event_count']), None)
        expect(page.locator('html')).to_have_attribute('data-color-mode', 'system')
        expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
        assert page.evaluate('getComputedStyle(document.documentElement).colorScheme') == 'dark'
        assert page.evaluate(f'localStorage.getItem("{KEY}")') is None
        page.emulate_media(color_scheme='light')
        expect(page.locator('html')).to_have_attribute('data-theme', 'light')
        page.locator('button[data-color-mode="dark"]').click()
        page.reload(wait_until='networkidle')
        expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
        expect(page.locator('button[data-color-mode="dark"]')).to_have_attribute('aria-pressed', 'true')
        page.emulate_media(color_scheme='dark')
        page.emulate_media(color_scheme='light')
        expect(page.locator('html')).to_have_attribute('data-theme', 'dark')

        # Cross-tab synchronization, automatic reset and live system changes.
        other = context.new_page()
        other.goto(args.url, wait_until='networkidle')
        other.locator('button[data-color-mode="light"]').click()
        expect(page.locator('html')).to_have_attribute('data-theme', 'light')
        page.emulate_media(color_scheme='dark')
        expect(page.locator('html')).to_have_attribute('data-theme', 'light')
        other.locator('button[data-color-mode="system"]').click()
        expect(page.locator('html')).to_have_attribute('data-color-mode', 'system')
        expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
        assert page.evaluate(f'localStorage.getItem("{KEY}")') is None
        other.close()

        # Appearance changes preserve generated sets, filters, selection and scroll.
        page.locator('#generate-button').click()
        expect(page.locator('.ticket')).to_have_count(5)
        sets = page.locator('.ticket .balls').all_text_contents()
        for mode in ['light', 'dark', 'system']:
            page.locator(f'button[data-color-mode="{mode}"]').click()
            assert page.locator('.ticket .balls').all_text_contents() == sets
        page.locator('[data-page="monthly"]').click()
        cell = page.locator('[data-heat-key="6"][data-heat-number="1"]')
        cell.click()
        original_detail = page.locator('#monthly-detail').inner_text()
        original_rates = page.locator('[data-rate]').evaluate_all('nodes => nodes.map(n => n.dataset.rate)')
        original_scale = page.locator('[data-color-min]').get_attribute('data-color-max')
        page.locator('.heat-wrap').evaluate('n => n.scrollTop = 180')
        previous_color = cell.evaluate('n => getComputedStyle(n).backgroundColor')
        page.locator('button[data-color-mode="light"]').click()
        assert cell.evaluate('n => getComputedStyle(n).backgroundColor') != previous_color
        assert page.locator('.heat-wrap').evaluate('n => n.scrollTop') == 180
        assert page.locator('#monthly-detail').inner_text() == original_detail
        assert page.locator('[data-rate]').evaluate_all('nodes => nodes.map(n => n.dataset.rate)') == original_rates
        assert page.locator('[data-color-min]').get_attribute('data-color-max') == original_scale
        expect(cell).to_have_attribute('aria-pressed', 'true')

        for mode in ['light', 'dark']:
            page.locator(f'button[data-color-mode="{mode}"]').click()
            for section in PAGES:
                page.locator(f'[data-page="{section}"]').click()
                if section == 'combinations': expect(page.locator('[data-partner]')).to_have_count(44)
                if section == 'finance': expect(page.locator('.chart-line')).to_be_visible()
                if section == 'generate': expect(page.locator('#generate-button')).to_be_enabled()
                contrasts = page.evaluate(CONTRAST)
                low = [c for c in contrasts if c['contrast'] < 4.5]
                assert not low, (mode, section, low)
                checks.append({'theme':mode, 'page':section, 'text_samples':len(contrasts), 'minimum_text_contrast':round(min(c['contrast'] for c in contrasts),3)})
                if mode == 'dark' and section in ['generate', 'monthly', 'finance']:
                    page.evaluate('document.fonts.ready')
                    page.screenshot(path=str(output / f'dark-{section}.png'), full_page=True)
                for width in [768, 390, 320]:
                    page.set_viewport_size({'width':width, 'height':900})
                    assert not page.evaluate('document.documentElement.scrollWidth > innerWidth + 1'), (mode,section,width)
                    for button in page.locator('.color-mode-switch button').all(): expect(button).to_be_visible()
                if section == 'generate' and mode == 'dark':
                    page.screenshot(path=str(output / 'dark-mobile.png'), full_page=True)
                page.set_viewport_size({'width':1440, 'height':1000})

        page.locator('[data-page="events"]').click()
        page.locator('#global-scope').select_option('year')
        if empty_event:
            page.locator('#event-group').select_option(empty_event)
            for mode in ['light', 'dark']:
                page.locator(f'button[data-color-mode="{mode}"]').click()
                expect(page.locator('.empty-cell')).to_have_count(90)
                assert page.locator('.empty-cell').first.inner_text() == '—'
                assert 'repeating-linear-gradient' in page.locator('.empty-cell').first.evaluate('n => getComputedStyle(n).backgroundImage')
                assert not [c for c in page.evaluate(CONTRAST) if c['contrast'] < 4.5]
        page.locator('button[data-color-mode="dark"]').focus()
        page.keyboard.press('Enter')
        expect(page.locator('html')).to_have_attribute('data-theme', 'dark')

        # Storage-restricted browsers retain working controls; invalid values use the browser default.
        restricted = browser.new_context(color_scheme='dark')
        restricted.add_init_script("for (const name of ['getItem','setItem','removeItem']) Object.defineProperty(Storage.prototype, name, {value() { throw new DOMException('blocked', 'SecurityError'); }});")
        blocked = restricted.new_page()
        blocked.on('pageerror', lambda error: errors.append(str(error)))
        blocked.goto(args.url, wait_until='networkidle')
        expect(blocked.locator('html')).to_have_attribute('data-theme', 'dark')
        blocked.locator('button[data-color-mode="light"]').click()
        expect(blocked.locator('html')).to_have_attribute('data-theme', 'light')
        blocked.locator('button[data-color-mode="system"]').click()
        expect(blocked.locator('html')).to_have_attribute('data-theme', 'dark')
        restricted.close()
        invalid = browser.new_context(color_scheme='light')
        invalid.add_init_script(f'localStorage.setItem("{KEY}", "invalid");')
        invalid_page = invalid.new_page()
        invalid_page.goto(args.url, wait_until='networkidle')
        expect(invalid_page.locator('html')).to_have_attribute('data-theme', 'light')
        expect(invalid_page.locator('html')).to_have_attribute('data-color-mode', 'system')
        invalid.close()
        assert not errors, errors
        report = {'status':'passed', 'theme_views':checks, 'responsive_checks':len(checks)*3, 'persistence_system_and_storage_checks':'passed', 'javascript_errors':errors}
        (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
        print(json.dumps({'status':'passed', 'theme_views':len(checks), 'responsive_checks':len(checks)*3, 'minimum_text_contrast':min(c['minimum_text_contrast'] for c in checks)}, ensure_ascii=False))
        browser.close()


if __name__ == '__main__':
    main()
