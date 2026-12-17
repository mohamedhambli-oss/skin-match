#!/usr/bin/env python3
"""Relève les compositions (INCI) sur les sites officiels des marques.

  python3 tools/collecte_marques.py pages   <dossier> <site> <sitemap ou fichier d'adresses> <motif d'adresse produit>
  python3 tools/collecte_marques.py export  <dossier> [<dossier>…]   (sites des marques en premier)

« pages » lit le plan du site (sitemap), puis chaque page produit, une toutes les 1,5 s, et note dans
<dossier>/out_<site>.jsonl : nom, code(s)-barres, composition. Reprend là où il s'était arrêté.
« export » écrit, pour les produits de la liste parapharmacie encore sans composition :
  data/compositions_marques.tsv            même code-barres que la page de la marque (lu par fusion_catalogue.py)
  data/compositions_marques_sans_code.tsv  pages sans code-barres (Bioderma, Uriage…), rapprochées par le nom
Il faut ensuite relancer tools/fusion_catalogue.py.
"""
import collections, glob, gzip, html, json, os, re, sys, time, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
UA = {'User-Agent': 'Mozilla/5.0 (compatible; SkinMatch-catalogue/1.0)', 'Accept-Language': 'fr-FR,fr'}
# Pages sans code-barres : marque à utiliser pour le rapprochement par nom
MARQUE_SANS_CODE = {'www.bioderma.fr': 'BIODERMA', 'www.uriage.com': 'Uriage'}

# Premier ingrédient habituel d'une liste INCI : point de départ de la recherche dans le texte de la page
DEBUT = (r'(AQUA|WATER|EAU|GLYCERIN|ALCOHOL|PARAFFINUM|PETROLATUM|CAPRYLIC|DIMETHICONE|BUTYROSPERMUM|PRUNUS|OLEA|'
         r'HELIANTHUS|SODIUM|CETEARYL|ISONONYL|DICAPRYLYL|COCO|SQUALANE|ZINC OXIDE|TITANIUM|DIISOPROPYL|ARGANIA|'
         r'SIMMONDSIA|C12-15|POLYGLYCERYL|TALC|MICA|CYCLOPENTASILOXANE|LANOLIN|CERA|ISODODECANE|PROPANEDIOL|BUTYLENE)')


def lire(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read()
    if r[:2] == b'\x1f\x8b':
        r = gzip.decompress(r)
    return r.decode('utf-8', 'replace')


def adresses(sitemap, profondeur=0):
    if os.path.exists(sitemap):                 # liste d'adresses déjà triée, une par ligne
        return open(sitemap).read().split()
    t = lire(sitemap)
    L = re.findall(r'<loc>\s*(?:<!\[CDATA\[)?([^<\s\]]+)', t)
    if '<sitemapindex' in t and profondeur < 2:
        return [x for s in L for x in adresses(s, profondeur + 1)]
    return L


def texte(h):
    h = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', h)
    h = re.sub(r'(?i)<br\s*/?>|</(p|div|li|span|td|h\d)>', '\n', h)
    return html.unescape(re.sub(r'<[^>]+>', ' ', h))


def inci_de(t):
    """La plus longue suite d'au moins 5 ingrédients commençant par un premier ingrédient habituel."""
    best, etiq = '', False
    for m in re.finditer(r'(?i)(?<![A-Za-z])' + DEBUT + r'\b', t):
        # liste précédée de « Ingrédients » / « Composition » : préférée aux menus de la page
        e = bool(re.search(r'(?i)(ingr[ée]dients?|composition|inci)\W*$', t[max(0, m.start() - 120):m.start()]))
        seg = t[m.start():m.start() + 6000]
        seg = re.split(r'(?i)\n\s*\n|\b(?:conseils? d.utilisation|mode d.emploi|how to use|pr[ée]cautions?|r[ée]f[ée]rence)\b', seg)[0]
        seg = re.sub(r'\s+', ' ', seg).strip()
        parts = [p.strip() for p in re.split(r'[,.;•](?!\d)|\s[-–]\s', seg) if p.strip()]
        courts = sum(1 for p in parts[:10] if len(p) <= 60)          # des noms d'ingrédients, pas des phrases
        phrases = sum(1 for p in parts if re.search(r"(?i)\b(le|la|les|une|des|du|est|et|pour|vous|votre|son|sa|qui|dans|avec)\b", p))
        if len(parts) >= 5 and courts >= min(len(parts), 10) - 1 and phrases <= 1 and \
                (e, len(seg)) > (etiq, len(best)):
            best, etiq = seg, e
    return best[:5000]


def codes(h):
    s = set(re.findall(r'"(?:gtin13|gtin|gtin12|ean|ean13|barcode)"\s*:\s*"?(\d{12,14})', h, re.I))
    s |= set(re.findall(r'data-(?:ean|gtin)\w*="(\d{12,14})"', h, re.I))
    return sorted(x.zfill(13)[-13:] for x in s)


def nom(h):
    m = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)', h) or re.search(r'<title>([^<]+)', h)
    return html.unescape(m.group(1)).strip() if m else ''


def page(u):
    h = lire(u)
    d = {'url': u, 'nom': nom(h), 'ean': codes(h), 'inci': inci_de(texte(h))}
    if not d['inci']:                           # liste séparée par des espaces (« Composition » : Water (Aqua)  Sesamum…)
        for m in re.finditer(r'(?i)<(?:strong|b|h\d)[^>]*>\s*(?:composition|ingr[ée]dients|inci)\s*:?\s*</(?:strong|b|h\d)>(.{50,4000}?)</p>', h, re.S):
            seg = texte(m.group(1))
            seg = re.split(r'(?i)\s[1-3*]+\s*(?=issu|d.origine|from|ingr)', seg)[0]          # note « 1 issu d'huiles… »
            seg = re.sub(r'(?<=[A-Za-z)])[ \t]+[1-3*]+(?=\s|,|$)', '', seg)      # renvois « 1 » des huiles essentielles
            if seg.count(',') < 3:
                seg = re.sub(r'\s{2,}', ', ', seg.strip())
            d['inci'] = inci_de(seg)
            if d['inci']:
                break
    if not d['inci']:                           # liste rangée dans un script (thème Shopify : ingredient_list = `…`)
        m = re.search(r'(?is)ingredients?_?list\w*\s*=\s*`(.*?)`', h)
        if m:
            d['inci'] = inci_de(texte(m.group(1)))
    if '/products/' in u:                       # boutique Shopify : codes-barres exacts des variantes
        j = json.loads(lire(u.split('?')[0] + '.js'))
        d['ean'] = sorted({(v.get('barcode') or '').strip() for v in j.get('variants', [])
                           if re.fullmatch(r'\d{12,14}', (v.get('barcode') or '').strip())})
        d['nom'] = j.get('title', d['nom'])
    elif [e for e in d['ean'] if e in u]:
        d['ean'] = [e for e in d['ean'] if e in u]   # code-barres écrit dans l'adresse de la page
    elif len(d['ean']) > 3:                         # codes des produits recommandés : on ne sait pas lequel
        d['ean_douteux'], d['ean'] = d['ean'], []
    return d


def pages(dossier, site, sitemap, motif):
    os.makedirs(dossier, exist_ok=True)
    out = os.path.join(dossier, f'out_{site}.jsonl')
    urls = list(dict.fromkeys(u for u in adresses(sitemap) if re.search(motif, u)))
    faits = {json.loads(l)['url'] for l in open(out)} if os.path.exists(out) else set()
    print(site, len(urls), 'pages produit,', len(faits), 'déjà lues')
    with open(out, 'a') as f:
        for u in urls:
            if u in faits:
                continue
            for essai in range(3):
                try:
                    d = page(u)
                    break
                except Exception as e:
                    d = {'url': u, 'err': str(e)[:200]}
                    if '429' not in str(e) and '503' not in str(e):
                        break
                    time.sleep(60 * (essai + 1))         # le site demande de ralentir
            f.write(json.dumps(d, ensure_ascii=False) + '\n')
            f.flush()
            time.sleep(float(os.environ.get('DELAI', 1.5)))   # Crawl-delay du site si plus long


def propre(inci):
    tete = inci[:40]
    k = inci.find(tete, 40) if len(tete) == 40 else -1
    if k > 0:
        inci = inci[:k].rstrip(' ,.;-')                                   # liste répétée deux fois sur la page
    inci = re.split(r'(?i)[\s.,]*\*+\s*(?=ingr|issu|transform|from|certifi|organic|natur|bio|d.origine|agricult)', inci)[0]  # note « * bio »
    inci = re.sub(r'\s*[\[(][A-Z]{0,2}\d[\w/ .-]*[\])]\.?\s*$', '', inci).strip()   # code de formule final
    return re.sub(r'\.\s+(?=[A-Z0-9])|\s[-–•]\s', ', ', inci).rstrip(' .')   # séparateurs « . » / « - » → « , »


def export(*dossiers):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import openpyxl
    from fusion_catalogue import compatible
    from analyse_inci import nettoie_inci
    ws = openpyxl.load_workbook(os.path.join(ROOT, 'data', 'SKIN_MATCH_CATALOGUE_UNIFIE.xlsx'), read_only=True)['Catalogue']
    rows = ws.iter_rows(values_only=True)
    h = list(next(rows))
    iL, iE, iI, iO, iS, iSrc = (h.index(c) for c in ('Libellé parapharmacie', 'EAN/GTIN', 'Liste INCI complète (ordre officiel)',
                                                      'Origine', 'Statut qualité', 'Source INCI'))
    # Lire le catalogue DE BASE (fusion faite sans les fichiers trouvés sur le web, cf. integre) :
    # composition absente, ou seulement celle d'Open Beauty Facts (non vérifiée) → on cherche mieux.
    lib, manque = {}, set()
    for r in rows:
        if r[iO] == 'Liste parapharmacie' or (r[iO] == 'Massyl' and r[iE] and not r[iI]):
            e = str(r[iE] or '').zfill(13)
            lib[e] = r[iL] or r[h.index('Nom officiel')] or ''
            if not r[iI] or r[iS] in ('COMPOSITION SITE OFFICIEL', 'COMPOSITION PARAPHARMACIE EN LIGNE') or \
                    str(r[iSrc] or '').startswith('Open Beauty Facts'):
                manque.add(e)

    def spf(n):
        return {int(x) for x in re.findall(r'(?i)spf\s*(\d{2})', n)}

    def cle(i):
        return re.sub(r'[^a-z]', '', i.lower())[:300]

    cand, sans, rejets = collections.defaultdict(list), [], []
    # sites des marques d'abord : prioritaires sur les parapharmacies en ligne
    for f in [f for d in dossiers for f in sorted(glob.glob(os.path.join(d, 'out_*.jsonl')))]:
        site = os.path.basename(f)[4:-6]
        for l in open(f):
            if not l.endswith('\n'):
                continue  # ligne en cours d'écriture
            d = json.loads(l)
            inci = nettoie_inci(propre(d.get('inci', '')))   # description, liste coupée, coffret → écarté
            if not inci:                                      # (au moins 5 ingrédients, séparés par , ; • ou .)
                continue
            if not d.get('ean') and site in MARQUE_SANS_CODE:
                sans.append((MARQUE_SANS_CODE[site], re.sub(r'\s*\|.*$', '', d['nom']).strip('* '), inci, d['url']))
            for e in d.get('ean', []):
                e = e.zfill(13)
                if e not in manque:
                    continue
                a, b = spf(d['nom']), spf(lib[e])
                if a and b and not a & b:                          # SPF contradictoires : pas le même produit
                    rejets.append((e, lib[e], d['nom']))
                else:
                    cand[e].append((inci, d['nom'], d['url']))
    from codes_barres_par_composition import ingr, ressemblance
    PARA = r'pharma-gdd|pharmashopi|atida|cocooncenter|illicopharma|1001pharmacies|easyparapharmacie|parapharmanet|mapara|parashop|pharmavie|universpharmacie|lookfantastic|lasante|parapharmacie-et-medicament|1000farmacie|farmacosmo|redcare|beautysuccess|ecco-verde|jevaismieuxmerci|amicafarmacia'
    # Compositions retenues au lot précédent (COMPO_PRECEDENTES = ancien compositions_marques.tsv) : départage des égalités
    prec = {}
    if os.environ.get('COMPO_PRECEDENTES') and os.path.exists(os.environ['COMPO_PRECEDENTES']):
        for l in open(os.environ['COMPO_PRECEDENTES'], encoding='utf-8').read().split('\n')[1:]:
            c = l.split('\t')
            if len(c) >= 2 and c[1]:
                prec[c[0]] = ingr(c[1])
    out = {}
    for e, v in cand.items():
        if len({cle(x[0]) for x in v}) == 1:
            out[e] = v[0]
            continue
        # Compositions différentes pour un même code : on regroupe celles qui sont quasi identiques
        # (« Water (aqua) » / « Aqua », majuscules, astérisques…). Le site de la marque fait foi ;
        # sinon la version donnée par le plus de sites l'emporte ; à égalité, on écarte.
        I = [ingr(x[0]) for x in v]

        def tronquee(a, b):
            """Une liste n'est que le début ou la fin de l'autre (site qui coupe la liste) : même produit."""
            c, l = (a, b) if len(a) < len(b) else (b, a)
            return len(c) >= 5 and len(c) < len(l) and (l[:len(c)] == c or l[-len(c):] == c)

        groupes = []
        for k in range(len(v)):
            for g in groupes:
                if ressemblance(I[g[0]], I[k]) >= 0.9 or tronquee(I[g[0]], I[k]):
                    g.append(k)
                    break
            else:
                groupes.append([k])
        marque = [g for g in groupes if any(not re.search(PARA, v[k][2]) for k in g)]
        if len(marque) == 1:
            g = marque[0]
            k = next(k for k in g if not re.search(PARA, v[k][2]))
        else:
            groupes.sort(key=len, reverse=True)
            if len(groupes) > 1 and len(groupes[0]) == len(groupes[1]):
                # À égalité, la version déjà retenue au lot précédent reste (rien ne prouve qu'elle soit fausse) ;
                # sans version précédente, on écarte.
                p = [g for g in groupes if len(g) == len(groupes[0]) and e in prec
                     and any(ressemblance(I[k], prec[e]) >= 0.9 for k in g)]
                if len(p) != 1:
                    rejets.append((e, lib[e], ' / '.join(x[1] for x in v)))
                    continue
                groupes = p
            g = groupes[0]
            k = max(g, key=lambda k: len(I[k]))
        # Stabilité : si la version du lot précédent fait partie du groupe retenu, on la garde
        # (une autre page du même groupe peut être traduite, raccourcie ou mêlée de texte),
        # sauf si une page complète le début de la liste (liste précédente coupée au début).
        if e in prec:
            proches = [j for j in g if ressemblance(I[j], prec[e]) >= 0.9 or tronquee(I[j], prec[e])]
            if proches:
                n = len(prec[e])
                plus = [j for j in proches if len(I[j]) > n and I[j][-n:] == prec[e]]
                k = max(plus, key=lambda j: len(I[j])) if plus else \
                    max(proches, key=lambda j: (ressemblance(I[j], prec[e]), I[j] == prec[e]))
        out[e] = v[k]

    def ligne(*x):
        return '\t'.join(str(c).replace('\t', ' ').replace('\n', ' ') for c in x) + '\n'

    with open(os.path.join(ROOT, 'data', 'compositions_marques.tsv'), 'w', encoding='utf-8') as f:
        f.write(ligne('Code-barres', 'Composition', 'Produit (site de la marque)', 'Page'))
        for e, (i, n, u) in sorted(out.items()):
            f.write(ligne(e, i, n, u))
    with open(os.path.join(ROOT, 'data', 'compositions_marques_sans_code.tsv'), 'w', encoding='utf-8') as f:
        f.write(ligne('Marque', 'Produit (site de la marque)', 'Composition', 'Page'))
        for x in sans:
            f.write(ligne(*x))
    print(f'{len(out)} compositions par code-barres, {len(sans)} pages sans code-barres, {len(rejets)} écartées :')
    for x in rejets:
        print('   ', x)


if __name__ == '__main__':
    if len(sys.argv) == 6 and sys.argv[1] == 'pages':
        pages(*sys.argv[2:])
    elif len(sys.argv) >= 3 and sys.argv[1] == 'export':
        export(*sys.argv[2:])
    else:
        sys.exit(__doc__)
