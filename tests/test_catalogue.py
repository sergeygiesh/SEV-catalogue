import copy, json, os, subprocess, sys, tempfile, unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fallback


def sev(n, ex='31/12/2099'):
    return {'n': n, 'mc': 'X', 'v': '', 'vd': '', 'ex': ex, 'cr': '', 'br': ''}


def card(mk, md, b, num, sevs):
    return {'mk': mk, 'md': md, 'b': b, 'sevs': sevs,
            'mres': [{'num': num, 'h': '', 'mn': '', 'cn': '', 'sv': [s['n'] for s in sevs]}]}


BASE = {'built': '22/12/2026', 'cards': [
    card('NISSAN', 'ARIYA', '1/2022 - 2/2025', 'MRE-000362', [sev('SEV-000962', '02/10/2028')]),
    card('Toyota', 'Estima Campervan', '1/2006 - 12/2019', 'MRE-000855', [sev('SEV-000599'), sev('SEV-000912')]),
    card('BMW', '8 Series', '11/2018 to current', 'MRE-000500', [sev('SEV-000572', '23/01/2027')]),
]}
OV = json.loads((ROOT / 'overrides.json').read_text(encoding='utf-8'))


class Fallback(unittest.TestCase):
    def run_(self, day=date(2027, 1, 2), ov=OV):
        return fallback.apply(copy.deepcopy(BASE), copy.deepcopy(ov), day)

    def names(self, r):
        return [c['mk'] + ' ' + c['md'] for c in r['cards']]

    def test_removed_entry_goes_although_its_expiry_is_2028(self):
        self.assertNotIn('NISSAN ARIYA', self.names(self.run_()))

    def test_new_model_is_added_with_its_entry(self):
        c = next(c for c in self.run_()['cards'] if c['md'] == 'Roadster')
        self.assertEqual([s['n'] for s in c['sevs']], ['SEV-001106'])
        self.assertEqual(c['mres'][0]['num'], 'MRE-001037')

    def test_second_report_joins_the_existing_card(self):
        cs = [c for c in self.run_()['cards'] if c['md'] == 'Estima Campervan']
        self.assertEqual(len(cs), 1)
        self.assertEqual([m['num'] for m in cs[0]['mres']], ['MRE-000855', 'MRE-001038'])

    def test_expiry_day_itself_still_counts_next_day_does_not(self):
        self.assertIn('BMW 8 Series', self.names(self.run_(date(2027, 1, 23))))
        self.assertNotIn('BMW 8 Series', self.names(self.run_(date(2027, 1, 24))))

    def test_second_run_on_its_own_result_changes_nothing(self):
        once = self.run_()
        self.assertEqual(fallback.apply(copy.deepcopy(once), copy.deepcopy(OV), date(2027, 1, 2)), once)

    def test_date_of_the_last_full_scrape_is_kept(self):
        self.assertEqual(self.run_()['built'], '22/12/2026')

    def test_overrides_older_than_the_last_full_scrape_are_ignored(self):
        fresh = {**copy.deepcopy(BASE), 'built': '03/01/2027'}
        r = fallback.apply(fresh, copy.deepcopy(OV), date(2027, 1, 4))
        self.assertEqual(self.names(r), ['BMW 8 Series', 'NISSAN ARIYA', 'Toyota Estima Campervan'])

    def test_report_without_entry_data_stops_the_build(self):
        with self.assertRaises(SystemExit):
            self.run_(ov={**OV, 'addSevs': []})

    def test_reads_the_page_build_html_writes(self):
        with tempfile.TemporaryDirectory() as t:
            tricky = copy.deepcopy(BASE)
            tricky['cards'][0]['mres'][0]['cn'] = 'a </script> b'
            Path(t, 'groups.json').write_text(json.dumps(tricky), encoding='utf-8')
            subprocess.run([sys.executable, str(ROOT / 'build_html.py')], cwd=t, check=True, capture_output=True)
            self.assertEqual(fallback.read_published(Path(t, 'index.html').read_text(encoding='utf-8')), tricky)


class Groups(unittest.TestCase):
    def test_only_entries_on_the_in_force_list_are_published(self):
        m = lambda md, sv: {'mk': 'M', 'md': md, 'h': '', 'b': '1/2020', 'mn': -1, 'cn': -1, 'sv': sv}
        s = lambda: {'mc': '', 'v': '', 'vd': '', 'ex': '31/12/2099', 'mk': 'M', 'md': '', 'br': '', 'cr': ''}
        data = {'notes': [], 'mre': {'MRE-1': m('Gone', ['SEV-1']), 'MRE-2': m('Here', ['SEV-2'])},
                'sev': {'SEV-1': s(), 'SEV-2': s()}, 'inForce': ['SEV-2']}
        with tempfile.TemporaryDirectory() as t:
            Path(t, 'payload.json').write_text(json.dumps(data), encoding='utf-8')
            subprocess.run([sys.executable, str(ROOT / 'build_groups.py')], cwd=t, check=True, capture_output=True)
            got = json.loads(Path(t, 'groups.json').read_text(encoding='utf-8'))
        self.assertEqual([c['md'] for c in got['cards']], ['Here'])


if __name__ == '__main__':
    unittest.main()
