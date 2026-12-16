import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.build_pages import build, preview_key, preview_options
from webapp.server import LotteryData


class PagesBuildTests(unittest.TestCase):
    def test_static_export_matches_server_and_uses_allowlist(self):
        with TemporaryDirectory() as temporary:
            output = Path(temporary)
            data = build(output)
            self.assertEqual(json.loads((output / 'data/bootstrap.json').read_text()), data.bootstrap())
            catalog = json.loads((output / 'data/previews.json').read_text())
            for options in preview_options(data):
                self.assertEqual(catalog[preview_key(options)], data.cohort(options)[0])
            for scope in ['all', 'year']:
                for size in [2, 3, 4]:
                    result = json.loads((output / f'data/combinations-{scope}-{size}.json').read_text())
                    self.assertEqual({tuple(r['numbers']): r['count'] for r in result['rows']},
                                     data.combination_counts(scope, size))
            self.assertIn('name="lotto-runtime" content="static"', (output / 'index.html').read_text())
            self.assertNotIn('src="/', (output / 'index.html').read_text())
            self.assertEqual({p.name for p in output.iterdir()},
                             {'index.html', 'styles.css', 'app.js', 'theme.js', 'static-api.js',
                              'hybrid.js', 'favicon.svg', '.nojekyll', 'fonts', 'data', 'downloads'})
            self.assertEqual(len(list((output / 'downloads').glob('*.csv'))), 4)


if __name__ == '__main__':
    unittest.main()
