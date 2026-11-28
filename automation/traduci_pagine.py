#!/usr/bin/env python3
"""Crea le pagine inglesi in en/ partendo da _pages/*.md (markdown semplice) usando il motore di traduci_lingua.py.
USO: python automation/traduci_pagine.py en [slug ...]     (senza slug = tutte quelle della tabella PAGINE)
Titolo SEO e description inglesi si leggono dal vecchio sito (OLD), se la cartella esiste. Non fa commit."""
import html, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import traduci_lingua as T

ROOT = T.ROOT
OLD = ROOT.parent / 'villatrecolli2' / 'en'
# slug italiano: (slug inglese = stesso del vecchio sito, cartella vecchia per title/description)
PAGINE = {
    'la-villa': 'the-villa', 'le-sale': 'villa-tre-collis-halls', 'spazio-esterno': 'outdoor-space',
    'tunnel-dellamore': 'the-tunnel-of-love', 'cucina-interna': 'the-kitchen', 'catering-banqueting': 'catering-banqueting',
    'matrimonio': 'wedding-at-villa-tre-colli', 'matrimonio-civile': 'civil-wedding-in-villa-tre-colli',
    'battesimo-comunione-cresima': 'baptisms-communions-and-confirmations-in-villa-tre-colli',
    'compleanni-feste-a-tema': 'birthdays-and-themed-parties', 'meeting-aziendali': 'corporate-meetings',
    'servizi': 'services', 'servizi-inclusi': 'included-services', 'animazione-musica': 'animation-and-music',
}
URLMAP = {'/' + k + '/': '/en/' + v + '/' for k, v in PAGINE.items()}
URLMAP.update({'/contatti/': '/en/contact/', '/chi-siamo/': '/en/about-us/', '/blog/': '/blog/', '/': '/en/'})
TOK = re.compile(r'(\*\*|\*|\]\([^)]*\)(?:\{:[^}]*\})?|\[|\{\{.*?\}\}|\{%.*?%\}|\{:[^}]*\})')


def mappa_url(t):
    return re.sub(r"(['\"(])(/[a-z0-9-]*/)(['\")])", lambda m: m.group(1) + URLMAP.get(m.group(2), m.group(2)) + m.group(3), t)


def riga(testo, lg):
    parti = TOK.split(testo)
    segn = [(p, i % 2 == 1) for i, p in enumerate(parti) if p != '']
    ph = ''.join('[%d]' % k if s else p for k, (p, s) in enumerate(segn))
    if not re.search(r'[A-Za-z]', re.sub(r'\[\d+\]', '', ph)):
        return mappa_url(testo)
    sx, dx = ph[:len(ph) - len(ph.lstrip())], ph[len(ph.rstrip()):]
    out = re.sub(r'\[\s*(\d+)\s*\]', r'[\1]', T.traduci(ph, lg))
    idx = [k for k, (p, s) in enumerate(segn) if s]
    if all(out.count('[%d]' % k) == 1 for k in idx):
        return sx + re.sub(r'\[(\d+)\]', lambda m: mappa_url(segn[int(m.group(1))][0]), out).strip() + dx
    return ''.join(mappa_url(p) if s else (T.traduci(p, lg) if p.strip() else p) for p, s in segn)


def corpo(body, lg):
    out = []
    for ln in body.split('\n'):
        s = ln.strip()
        if not s or s.startswith(('{%', '{{', '<!--', '---')) and not re.match(r'^\{\{.*\}\}\s*\S', s):
            out.append(ln)
            continue
        m = re.match(r'^(\s*(?:#{1,6}\s+|[-*+]\s+|\d+\.\s+|>\s*))?(.*)$', ln)
        out.append((m.group(1) or '') + riga(m.group(2), lg))
    return '\n'.join(out)


POST = [('Write us for dates and quote', 'Contact us for dates and a quote'), ('Write to us for dates and quote', 'Contact us for dates and a quote')]


def pulisci(t):
    t = re.sub(r'\*\*[ \t]+([^*\n]*?)[ \t]+\*\*', r'**\1**', t)
    t = re.sub(r'\*\*[ \t]+([^*\n]*?)\*\*', r'**\1**', t)
    t = re.sub(r'\*\*([^*\n]*?)[ \t]+\*\*', r'**\1**', t)
    for a, b in POST:
        t = t.replace(a, b)
    return t


def vecchio(slug):
    p = OLD / slug / 'index.html'
    if not p.exists():
        return None, None
    h = p.read_text(encoding='utf-8', errors='replace')
    t = re.search(r'<title>(.*?)</title>', h, re.S)
    d = re.search(r'<meta name="description" content="(.*?)"', h, re.S)
    return (html.unescape(t.group(1)).strip() if t else None), (html.unescape(d.group(1)).strip() if d else None)


def q(v):
    return '"' + v.replace('\\', '\\\\').replace('"', '\\"') + '"'


def main():
    a = sys.argv[1:]
    lg = a[0] if a else 'en'
    scelte = a[1:] or list(PAGINE)
    T.carica_cache()
    (ROOT / lg).mkdir(exist_ok=True)
    for it in scelte:
        en = PAGINE[it]
        src = (ROOT / '_pages' / (it + '.md')).read_text(encoding='utf-8')
        m = re.match(r'^---\r?\n([\s\S]*?)\r?\n---\r?\n?([\s\S]*)$', src)
        fm, body = m.group(1), m.group(2).replace('\r\n', '\n')
        g = lambda k: (re.search(r'^' + k + r':\s*"?(.*?)"?\s*$', fm, re.M) or [None, ''])[1]
        ref = g('ref') or it
        ot, od = vecchio(en)
        titolo = T.traduci(g('title'), lg)
        seo_t = ot or (titolo + ' - Villa Tre Colli \u00ae')
        seo_d = od or T.traduci(g('seo_description'), lg)
        out = ['---', 'layout: single', 'title: ' + q(titolo), 'permalink: /%s/%s/' % (lg, en), 'ref: ' + ref]
        if 'author_profile' in fm:
            out.append('author_profile: ' + g('author_profile'))
        out += ['seo_title: ' + q(seo_t), 'seo_description: ' + q(seo_d), 'seo_title_exact: true', 'tr: tradotto', '---', '']
        txt = pulisci('\n'.join(out) + corpo(body, lg))
        (ROOT / lg / (en + '.md')).write_text(txt, encoding='utf-8', newline='\n')
        T.salva_cache()
        print('OK', it, '->', lg + '/' + en + '.md', flush=True)


if __name__ == '__main__':
    main()
