"""Rebuild groups.json without ROVER: last published catalogue + overrides.json.

Runs only when the scrape failed. It never contacts ROVER.
Usage: python fallback.py <published index.html>
"""
import json, re, sys
from datetime import date, datetime

MIN_CARDS = 50


def norm(s):
    return re.sub(r'\s+', ' ', (s or '').strip()).upper()


def read_published(html):
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        raise SystemExit('Published page has no data block. Not publishing.')
    return json.loads(m.group(1))


def day(s):
    return datetime.strptime(s, '%d/%m/%Y').date()


def apply(groups, ov, today):
    # A full scrape made after the check already knows everything the overrides say.
    if ov.get('checked') and day(groups['built']) > day(ov['checked']):
        ov = {'checked': groups.get('checked')}
    removed = set(ov.get('removedSevs', []))
    extra = {s['n']: s for s in ov.get('addSevs', [])}
    cards = groups['cards']
    known = {s['n']: s for c in cards for s in c['sevs']}
    known.update(extra)

    def active(n):
        if n in removed or n not in known:
            return False
        ex = known[n].get('ex')
        return not ex or day(ex) >= today

    have = {m['num'] for c in cards for m in c['mres']}
    for m in ov.get('addMres', []):
        if m['num'] in have:
            continue
        missing = [n for n in m['sv'] if n not in known]
        if missing:
            raise SystemExit(f"{m['num']}: no data for {missing}. Not publishing.")
        key = (norm(m['mk']), norm(m['md']), norm(m['b']))
        card = next((c for c in cards if (norm(c['mk']), norm(c['md']), norm(c['b'])) == key), None)
        if card is None:
            card = {'mk': m['mk'], 'md': m['md'], 'b': m['b'], 'sevs': [], 'mres': []}
            cards.append(card)
        card['mres'].append({k: m[k] for k in ('num', 'h', 'mn', 'cn', 'sv')})

    out = []
    for c in cards:
        mres = []
        for m in c['mres']:
            sv = [n for n in m['sv'] if active(n)]
            if sv:
                mres.append({**m, 'sv': sv})
        if not mres:
            continue
        ns = sorted({n for m in mres for n in m['sv']})
        out.append({**c, 'sevs': [known[n] for n in ns], 'mres': sorted(mres, key=lambda m: m['num'])})
    out.sort(key=lambda c: (norm(c['mk']), norm(c['md']), norm(c['b'])))
    # 'built' stays the date of the last full scrape: clients must not see a fresher date than the data has.
    return {'built': groups['built'], 'checked': ov.get('checked'), 'cards': out}


if __name__ == '__main__':
    base = read_published(open(sys.argv[1], encoding='utf-8').read())
    ov = json.load(open('overrides.json', encoding='utf-8'))
    res = apply(base, ov, date.today())
    if len(res['cards']) < MIN_CARDS:
        raise SystemExit(f"Only {len(res['cards'])} cards left. Not publishing.")
    json.dump(res, open('groups.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('fallback: cards', len(base['cards']), '->', len(res['cards']))
