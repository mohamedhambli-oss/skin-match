#!/usr/bin/env python3
"""Trouve un code-barres aux produits du catalogue qui n'en ont pas, en comparant leur composition
avec celle des produits dont on connaît le code-barres (pages lues sur les sites des marques et
des parapharmacies, Open Beauty Facts, lignes du catalogue).

  python3 tools/codes_barres_par_composition.py <dossier de pages> [<dossier>…]

Un code-barres n'est retenu que si la MARQUE correspond, que la COMPOSITION est quasi identique
(mêmes ingrédients, même ordre en tête de liste) et que le NOM se ressemble. Résultat :
  data/codes_barres_par_composition.tsv  (ID produit, code(s)-barres, fiabilité, preuve)
lu ensuite par fusion_catalogue.py, qui le met dans « Code-barres proposé (à confirmer) ».
"""
import collections, glob, json, os, re, sys
import openpyxl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from preparer_validation import mots, score, plat, cle_marque
from analyse_inci import norm as inorm, nettoie_inci

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SORTIE = os.path.join(ROOT, 'data', 'codes_barres_par_composition.tsv')


def ingr(inci):
    # renvois de note (« Glycerin [2] », « Glycerin** », « ° ») et mots collés (« Cetearylalcohol ») :
    # simple écriture différente d'une même liste, ignorée pour comparer deux compositions
    inci = re.sub(r'\[[^\]]{0,6}\]|[*°¹²³]+', '', inci or '')
    t = [inorm(x) for x in re.split(r'[,;\n•·]+|\.\s+|\s[-–]\s', inci)]
    t = [re.sub(r'^(aqua water|water aqua|aqua|water|eau)( eau| water| aqua)*$', 'aqua', x) for x in t if len(x) > 1]
    t = [x.replace(' ', '').replace('-', '') for x in t]
    return [x for x in t if not re.match(r'^fil\d', x)]   # code formule Pierre Fabre « FIL.1754.V00 »


def ressemblance(a, b):
    """Part des ingrédients communs (sur les 20 premiers) et tête de liste identique."""
    if len(a) < 4 or len(b) < 4:
        return 0.0
    A, B = a[:20], b[:20]
    commun = len(set(A) & set(B)) / max(len(set(A)), len(set(B)))
    tete = sum(1 for x, y in zip(A[:5], B[:5]) if x == y) / 5
    return round(0.6 * commun + 0.4 * tete, 2)


GROUPES = [  # mots qui distinguent deux produits voisins de la même gamme
    (r'\b(jour|day)\b', r'\b(nuit|night)\b'),
    (r'\b(riche|rich|nutri\w*)\b', r'\b(legere?|light|fluide|fluid)\b'),
    (r'\b(yeux|eyes?|regard)\b', r'\b(levres?|lips?)\b', r'\b(mains?|hands?)\b', r'\b(corps|body)\b',
     r'\b(pieds?|feet|foot)\b'),
]
PRESENCE = [r'\b(teintee?s?|tinted|colou?r\w*|bb|cc|fond de teint|fdt)\b|(?<!\ble )(?<!\bdu )(?<!\bvotre )(?<!\bvotre )(?<!\bl )\b(teinte|teint|tein)\b(?!\s+(?:terne|eclat\w*|lumineux|unifi\w*|frais|fatigue|brouille|irregulier|mat|lisse|eclatant|plus|et))', r'\b(enfants?|kids?|bebes?|baby|pediatri\w*|ped)\b',
            r'\b(hommes?|men)\b', r'\b(mineral\w*)\b', r'\b(sans parfum|non parfume\w*|fragrance free)\b']


NOMS = dict(zip(PRESENCE, ['teinté', 'enfant / bébé', 'homme', 'minéral', 'sans parfum']))


def controles(nom_a, nom_b, code, pref):
    """Raisons de douter d'un rapprochement (chaîne vide si aucune)."""
    a, b = plat(nom_a), plat(nom_b)
    r = []
    spf = lambda n: {int(x) for x in re.findall(r'spf\s*(\d{1,2})|(?<!\d)(\d{2})\s*\+', n) for x in x if x}
    sa, sb = spf(a), spf(b)
    if sa and sb and not sa & sb:          # un libellé abrégé sans indice n'est pas une contradiction
        r.append('indice SPF différent')
    for g in GROUPES:
        ia = {k for k, m in enumerate(g) if re.search(m, a)}
        ib = {k for k, m in enumerate(g) if re.search(m, b)}
        if ia and ib and not ia & ib:
            r.append('variante différente (' + re.sub(r'[\\b()?]', '', g[min(ia)]).split('|')[0] + ' / ' +
                     re.sub(r'[\\b()?]', '', g[min(ib)]).split('|')[0] + ')')
    for m in PRESENCE:
        if bool(re.search(m, a)) != bool(re.search(m, b)):
            r.append('variante différente (' + NOMS.get(m, '?') + ')')
    if pref and sum(pref.values()) >= 3 and code.zfill(13)[:7] not in pref:
        r.append('code-barres hors des préfixes habituels de la marque')
    return ', '.join(r)


def main(*dossiers):
    ws = openpyxl.load_workbook(os.path.join(ROOT, 'data', 'SKIN_MATCH_CATALOGUE_UNIFIE.xlsx'), read_only=True)['Catalogue']
    r = ws.iter_rows(values_only=True)
    h = list(next(r))
    ix = {c: h.index(c) for c in ('ID produit', 'EAN/GTIN', 'Nom officiel', 'Marque', 'Gamme', 'Libellé parapharmacie',
                                  'Liste INCI complète (ordre officiel)', 'Formats / contenances', 'Ressemblance')}
    rows = list(r)

    # produits de référence : (code-barres, nom, composition, source)
    ref = []
    for x in rows:
        if x[ix['EAN/GTIN']] and x[ix['Liste INCI complète (ordre officiel)']] and \
                not str(x[ix['Ressemblance']] or '').startswith('code validé'):   # pas de preuve circulaire
            ref.append((str(x[ix['EAN/GTIN']]).zfill(13), f"{x[ix['Marque']] or ''} {x[ix['Nom officiel']] or x[ix['Libellé parapharmacie']] or ''}",
                        x[ix['Liste INCI complète (ordre officiel)']], 'catalogue'))
    for f in [f for d in dossiers for f in glob.glob(os.path.join(d, 'out_*.jsonl'))]:
        site = os.path.basename(f)[4:-6]
        for l in open(f):
            if not l.endswith('\n'):
                continue  # ligne en cours d'écriture
            d = json.loads(l)
            inc = nettoie_inci(d.get('inci') or '')     # description, liste coupée, coffret → écarté
            for e in d.get('ean', []):
                if inc:
                    ref.append((e.zfill(13)[-13:], d.get('nom', ''), inc, site))
    obf = os.path.join(ROOT, 'data', 'compositions_obf.tsv')
    if os.path.exists(obf):
        for ligne in open(obf, encoding='utf-8').read().splitlines()[1:]:
            c = (ligne.split('\t') + ['', '', ''])[:3]
            if c[0] and c[1]:
                ref.append((c[0].zfill(13), c[2], c[1], 'Open Beauty Facts'))
    # préfixes d'entreprise GS1 (7 premiers chiffres) connus pour chaque marque
    prefixes = collections.defaultdict(collections.Counter)
    for x in rows:
        if x[ix['EAN/GTIN']] and x[ix['Marque']] and not str(x[ix['Ressemblance']] or '').startswith('code validé'):
            prefixes[cle_marque(x[ix['Marque']])][str(x[ix['EAN/GTIN']]).zfill(13)[:7]] += 1
    # index par mot de marque
    par_mot = collections.defaultdict(list)
    for i, (e, n, c, src) in enumerate(ref):
        for m in set(re.findall(r'[a-z0-9]{3,}', plat(n))):
            par_mot[m].append(i)
    ing_ref = {}

    out = []
    for x in rows:
        valide = str(x[ix['Ressemblance']] or '').startswith('code validé')   # code venu d'ici : on le refait
        if (x[ix['EAN/GTIN']] and not valide) or not x[ix['Liste INCI complète (ordre officiel)']]:
            continue
        marque = cle_marque(x[ix['Marque']] or '')
        mm = [m for m in re.findall(r'[a-z0-9]{3,}', marque)]
        if not mm:
            continue
        cands = set(par_mot.get(mm[0], []))
        for m in mm[1:]:
            cands &= set(par_mot.get(m, []))
        a = ingr(x[ix['Liste INCI complète (ordre officiel)']])
        nom = f"{x[ix['Gamme']] or ''} {x[ix['Nom officiel']] or ''}"
        mn = mots(nom, x[ix['Marque']] or '')
        bons = collections.defaultdict(list)
        for i in cands:
            e, n, c, src = ref[i]
            if i not in ing_ref:
                ing_ref[i] = ingr(c)
            ri = ressemblance(a, ing_ref[i])
            if ri < 0.85:
                continue
            rn = score(mn, mots(n, x[ix['Marque']] or ''))
            if rn < 0.4:
                continue
            bons[e].append((ri, rn, src, n))
        if not bons:
            continue
        # par code-barres : meilleure preuve
        res = sorted(((max(v)[0], max(v)[1], e, v) for e, v in bons.items()), reverse=True)
        meilleurs = [t for t in res if t[0] >= res[0][0] - 0.05 and t[1] >= res[0][1] - 0.15]
        ri, rn = res[0][0], res[0][1]
        fiab = 'sûr' if ri >= 0.95 and rn >= 0.6 else 'probable'
        codes = [t[2] for t in meilleurs][:4]
        doute = controles(nom, res[0][3][0][3], codes[0], prefixes.get(marque))
        if fiab == 'sûr' and doute:
            fiab = 'probable'
        preuve = ' | '.join(f"{t[3][0][3][:60]} ({t[3][0][2]}, compo {t[0]:.2f}, nom {t[1]:.2f})" for t in meilleurs[:3])
        if doute:
            preuve = 'À VÉRIFIER : ' + doute + ' — ' + preuve
        out.append([x[ix['ID produit']], ';'.join(codes), fiab, preuve, x[ix['Marque']], x[ix['Nom officiel']]])

    # un même code « sûr » donné à deux produits de noms différents : aucun des deux n'est sûr
    par_code = collections.defaultdict(list)
    for o in out:
        par_code[o[1].split(';')[0]].append(o)
    for code, l in par_code.items():
        if len({plat(o[5] or '') for o in l}) > 1:
            for o in l:
                if o[2] == 'sûr':
                    o[2] = 'probable'
                    o[3] = f'À VÉRIFIER : code aussi trouvé pour {len(l) - 1} autre(s) produit(s) — ' + o[3]

    with open(SORTIE, 'w', encoding='utf-8') as f:
        f.write('ID produit\tCode-barres\tFiabilité\tPreuve\tMarque\tProduit\n')
        for o in out:
            f.write('\t'.join(str(c or '').replace('\t', ' ') for c in o) + '\n')
    c = collections.Counter(o[2] for o in out)
    print(f'{len(out)} produits sans code-barres rapprochés par la composition : {dict(c)} (sur '
          f'{sum(1 for x in rows if not x[ix["EAN/GTIN"]] or str(x[ix["Ressemblance"]] or "").startswith("code validé"))} sans code-barres d\'origine)')


if __name__ == '__main__':
    main(*sys.argv[1:])
