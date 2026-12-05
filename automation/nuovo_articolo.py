#!/usr/bin/env python3
"""NUOVO ARTICOLO AL VOLO (valido per ogni sito del template, nessun nome sito scritto a mano).

COSA FA: crea un articolo in _posts/ (o <lingua>/_posts/) con il front matter giusto: layout, titolo, data,
permalink /blog/<categoria>/<slug>/ (calcolato con la stessa funzione di permalink_articoli.py), ref, excerpt,
categoria, immagine di copertina (header.teaser), seo_title, seo_description.
L'immagine si SCEGLIE tra quelle gia' presenti nel sito (assets/images/blog, assets/images/posts): se il nome non c'e'
lo script lo dice e propone i piu' simili. Mai immagini inventate.
COSA LEGGE: _data/categorie.json (e _data/i18n/<lingua>/categorie.json), _config.yml (brand, solo per il seo_title).
COSA NON FA: non scrive il testo (lo passi tu con --corpo file.md o --testo), non genera foto, non tocca altri articoli.
Se la categoria non esiste si ferma e mostra l'elenco (le categorie nuove si creano da admin o in _data/categorie.json).

USO (dalla radice della repo):
  python automation/nuovo_articolo.py --immagini matrimonio          # elenca le immagini del sito che contengono la parola
  python automation/nuovo_articolo.py --titolo "Titolo" --categoria Feste --corpo testo.md --immagine blog-xxx.webp --prova
  python automation/nuovo_articolo.py --titolo "Titolo" --categoria Feste --corpo testo.md --immagine blog-xxx.webp
  python automation/nuovo_articolo.py --lista articoli.json          # piu' articoli in un colpo (vedi sotto)
  Opzioni: --slug, --alt, --excerpt, --seo-title, --seo-desc, --data AAAA-MM-GG (default oggi), --lang (default it),
           --ref, --forza (sovrascrive lo stesso slug), --prova (stampa senza scrivere), --pubblica (poi lancia sviluppa.py:
           permalink, hash lingue, controlli, git add -A, commit e push).
  --lista: file JSON con un elenco di oggetti con le stesse chiavi (titolo, slug, categoria, corpo (percorso file) oppure testo,
           immagine, alt, excerpt, seo_title, seo_desc, data, lang, ref).
NOTE: un articolo con data futura NON viene pubblicato da Jekyll (e sviluppa.py lo segnala). Dopo la creazione:
  python automation/sviluppa.py -m "Nuovo articolo" oppure usa --pubblica. Il testo va scritto con dati verificati.
"""
import argparse, datetime, difflib, io, json, pathlib, re, subprocess, sys, unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent
IMG_DIRS = ["assets/images/blog", "assets/images/posts", "assets/images"]
EXT = (".webp", ".jpg", ".jpeg", ".png")


def slug(t):
    t = t.replace("\u2019", " ").replace("'", " ")  # d'oro -> d-oro (come gli slug gia' presenti)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def errore(msg):
    print("ERRORE:", msg)
    sys.exit(1)


def leggi_json(p):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def categorie(lang):
    """Nomi delle categorie nella lingua (IT = _data/categorie.json, altre = _data/i18n/<lang>/categorie.json)."""
    f = ROOT / "_data" / "categorie.json"
    if lang != "it":
        f = ROOT / "_data" / "i18n" / lang / "categorie.json"
    dati = leggi_json(f) or []
    return [c.get("nome", "") for c in dati if c.get("nome")]


def brand():
    cfg = ROOT / "_config.yml"
    if cfg.exists():
        m = re.search(r"^brand:\s*[\"']?(.+?)[\"']?\s*$", cfg.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1).strip()
    return ""


def immagini_sito():
    out = []
    for d in IMG_DIRS[:2]:
        p = ROOT / d
        if p.is_dir():
            out += [f for f in sorted(p.iterdir()) if f.suffix.lower() in EXT]
    return out


def elenco_immagini(parola):
    trovate = [f for f in immagini_sito() if parola.lower() in f.name.lower()]
    for f in trovate:
        print("%7d KB  /%s" % (f.stat().st_size // 1024, f.relative_to(ROOT).as_posix()))
    print("%d immagini%s" % (len(trovate), (" con '%s'" % parola) if parola else ""))


def risolvi_immagine(v):
    """Accetta nome file, percorso relativo o /assets/...; restituisce l'URL con la barra iniziale. Deve esistere."""
    v = v.strip()
    rel = v.lstrip("/")
    if (ROOT / rel).is_file():
        return "/" + rel.replace("\\", "/")
    for d in IMG_DIRS:
        for cand in (v, v + ".webp"):
            if (ROOT / d / cand).is_file():
                return "/%s/%s" % (d, cand)
    vicini = difflib.get_close_matches(v, [f.name for f in immagini_sito()], n=5, cutoff=0.3)
    errore("immagine non trovata: %s%s" % (v, ("\n  forse: " + "\n         ".join(vicini)) if vicini else
                                           "\n  usa --immagini <parola> per cercarla"))


def calcola_permalink(cat, nome, lang):
    # stessa logica di permalink_articoli.py (se il file c'e'), altrimenti copia della regola
    try:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import permalink_articoli as pa
        return pa.permalink_articolo(cat, nome, lang)
    except Exception:
        pre = "/blog/" if lang == "it" else "/%s/blog/" % lang
        return "%s%s/" % (pre, nome) if slug(cat) == "blog" else "%s%s/%s/" % (pre, slug(cat), nome)


def q(s):
    return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')


def excerpt_da(corpo):
    for riga in corpo.split("\n\n"):
        r = riga.strip()
        if not r or r.startswith(("#", "|", "-", "*", "1.", "<")):
            continue
        r = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", r)
        r = re.sub(r"[*_`]", "", r).replace("\n", " ")
        if len(r) <= 155:
            return r
        return r[:155].rsplit(" ", 1)[0].rstrip(",;:") + "..."
    return ""


def crea(d, forza=False, prova=False):
    titolo = (d.get("titolo") or "").strip()
    if not titolo:
        errore("manca il titolo (--titolo)")
    lang = d.get("lang") or "it"
    nome = slug(d.get("slug") or titolo)
    cats = categorie(lang)
    cat = d.get("categoria") or (cats[0] if cats else "Blog")
    if cats:
        mappa = {slug(c): c for c in cats}
        if slug(cat) not in mappa:
            errore("categoria '%s' inesistente. Categorie (%s): %s" % (cat, lang, ", ".join(cats)))
        cat = mappa[slug(cat)]
    corpo = d.get("testo")
    if corpo is None and d.get("corpo"):
        corpo = pathlib.Path(d["corpo"]).read_text(encoding="utf-8")
    if corpo is None and not sys.stdin.isatty():
        corpo = sys.stdin.read()
    if not corpo or not corpo.strip():
        errore("manca il testo (--corpo file.md, --testo, oppure da stdin)")
    corpo = corpo.replace("\r\n", "\n").strip()
    if corpo.startswith("---"):
        errore("il testo non deve avere front matter: lo scrive lo script")
    data = d.get("data") or datetime.date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data):
        errore("data non valida (AAAA-MM-GG): " + data)
    if data > datetime.date.today().isoformat():
        print("ATTENZIONE: data futura (%s): Jekyll non pubblica l'articolo finche' non arriva." % data)
    cartella = ROOT / ("_posts" if lang == "it" else "%s/_posts" % lang)
    esistenti = sorted(cartella.glob("*-%s.md" % nome)) if cartella.is_dir() else []
    if esistenti and not forza:
        errore("esiste gia' %s (usa --forza per sostituirlo o cambia --slug)" % esistenti[0].relative_to(ROOT).as_posix())
    percorso = esistenti[0] if esistenti else cartella / ("%s-%s.md" % (data, nome))
    teaser = risolvi_immagine(d["immagine"]) if d.get("immagine") else ""
    exc = d.get("excerpt") or excerpt_da(corpo)
    b = brand()
    seo_t = d.get("seo_title") or ("%s - %s" % (titolo, b) if b else titolo)
    seo_d = d.get("seo_desc") or exc
    perm = calcola_permalink(cat, nome, lang)
    fm = ["---", "layout: single", "title: " + q(titolo), "date: " + data]
    if lang != "it":
        fm += ["lang: " + lang, "locale: " + lang]
    fm += ["permalink: " + perm, "ref: " + (d.get("ref") or nome), "excerpt: " + q(exc), "categories:", "  - " + cat]
    if teaser:
        fm += ["header:", "  teaser: " + q(teaser), "  teaser_alt: " + q(d.get("alt") or titolo)]
    fm += ["seo_title: " + q(seo_t), "seo_title_exact: true", "seo_description: " + q(seo_d), "---", ""]
    testo = "\n".join(fm) + "\n" + corpo + "\n"
    print("%s %s" % ("PROVA" if prova else "CREATO", percorso.relative_to(ROOT).as_posix()))
    print("  permalink: %s | categoria: %s | immagine: %s | %d parole" % (perm, cat, teaser or "(nessuna)", len(corpo.split())))
    if not teaser:
        print("  ATTENZIONE: nessuna immagine di copertina (--immagine)")
    if prova:
        print(testo[:700] + ("..." if len(testo) > 700 else ""))
        return percorso
    cartella.mkdir(parents=True, exist_ok=True)
    percorso.write_bytes(testo.encode("utf-8"))
    return percorso


def main():
    ap = argparse.ArgumentParser(description="Crea un articolo del blog al volo (vedi la guida in cima al file).")
    ap.add_argument("--titolo"); ap.add_argument("--slug"); ap.add_argument("--categoria")
    ap.add_argument("--corpo", help="file .md con il solo testo (senza front matter)"); ap.add_argument("--testo")
    ap.add_argument("--immagine"); ap.add_argument("--alt"); ap.add_argument("--excerpt")
    ap.add_argument("--seo-title", dest="seo_title"); ap.add_argument("--seo-desc", dest="seo_desc")
    ap.add_argument("--data"); ap.add_argument("--lang", default="it"); ap.add_argument("--ref")
    ap.add_argument("--lista", help="file JSON con piu' articoli"); ap.add_argument("--immagini", nargs="?", const="")
    ap.add_argument("--forza", action="store_true"); ap.add_argument("--prova", action="store_true")
    ap.add_argument("--pubblica", action="store_true", help="dopo la creazione lancia sviluppa.py (commit + push)")
    a = ap.parse_args()
    if a.immagini is not None:
        return elenco_immagini(a.immagini)
    articoli = json.loads(pathlib.Path(a.lista).read_text(encoding="utf-8")) if a.lista else [vars(a)]
    creati = [crea(d, a.forza, a.prova) for d in articoli]
    if a.pubblica and not a.prova and creati:
        msg = "Nuovo articolo: %s" % (articoli[0].get("titolo") if len(articoli) == 1 else "%d articoli" % len(articoli))
        sys.exit(subprocess.run([sys.executable, str(ROOT / "automation" / "sviluppa.py"), "-m", msg]).returncode)
    if not a.prova:
        print("Fatto. Pubblica con: python automation/sviluppa.py -m \"Nuovo articolo\"")


if __name__ == "__main__":
    main()
