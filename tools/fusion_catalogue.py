#!/usr/bin/env python3
"""Construit LE fichier unique du catalogue SkinMatch : le maximum de produits, un produit par ligne.

Sources, par ordre de priorité :
  1. Catalogue de Massyl (fiches vérifiées ou partielles, composition relevée) ;
  2. Liste parapharmacie (code-barres, marque, libellé, type de soin, SPF ; pas de composition) ;
  3. Catalogue actuel de l'app (data/produits.xlsx) : produits recommandés et produits du scan
     (compositions Open Beauty Facts, non vérifiées).
Un même code-barres n'apparaît qu'une fois. Les fiches Massyl sans code-barres reçoivent un
code-barres PROPOSÉ (colonne à part, « à confirmer ») : il n'est jamais recopié dans la colonne
officielle sans validation humaine.

Le fichier est refait à chaque nouveau lot de Massyl (ne pas le modifier à la main : ses ajouts
seraient perdus) :
  python3 tools/fusion_catalogue.py MASSYL.xlsx LISTE_PARAPHARMACIE.xlsx [SORTIE.xlsx]
"""
import unicodedata, collections, datetime, os, re, sys
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.cell import WriteOnlyCell

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyse_inci import analyser, pays_code  # mêmes listes que l'app
from codes_barres_par_composition import ingr, ressemblance, controles
from preparer_validation import mots, score, proche, norm, s, cle_marque  # mêmes règles de rapprochement

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SORTIE = os.path.join(ROOT, 'data', 'SKIN_MATCH_CATALOGUE_UNIFIE.xlsx')
EXTRA = ['Origine', 'Libellé parapharmacie', 'SPF', 'Code-barres proposé (à confirmer)', 'Ressemblance',
         'Composition proposée (même produit, autre format)', 'Composition proposée depuis',
         'Alerte', 'Grossesse / allaitement : actifs déconseillés (déduit)', "Substances interdites dans l'UE",
         'Pays (préfixe GS1 du code-barres)']
CAT = {  # type de soin de la liste parapharmacie → catégorie du catalogue Massyl
    'Crème / baume / fluide': 'Crèmes hydratantes', 'Sérum / concentré': 'Sérums',
    'Nettoyant / démaquillant': 'Nettoyants', 'Masque': 'Masques', 'Lèvres': 'Soins des lèvres',
    'Contour des yeux': 'Contour des yeux', 'Gommage / peeling': 'Exfoliants',
    'Lotion / tonique / eau': 'Toniques et essences', 'Solaire / après-soleil': 'Soins solaires',
}


def ean13(code):
    c = re.sub(r'\D', '', s(code))
    return c.zfill(13) if 8 <= len(c) <= 13 else c


# Libellés abrégés de la parapharmacie → mots complets (« A-PIG SOIN NT FL50ML » = anti-pigment soin nuit)
ABREV = {'jr': 'jour', 'j': 'jour', 'nt': 'nuit', 'n': 'nuit', 'yx': 'yeux', 'contour': 'yeux', 'cr': 'creme',
         'ser': 'serum', 'huil': 'huile', 'hle': 'huile', 'baum': 'baume', 'spr': 'spray', 'sp': 'spray',
         'brum': 'brume', 'fld': 'fluide', 'flde': 'fluide', 'gomm': 'gommage', 'teint': 'teinte', 'vis': 'visage',
         'main': 'mains', 'pied': 'pieds', 'lev': 'levres', 'levre': 'levres', 'douche': 'corps', 'masq': 'masque',
         'rec': 'recharge', 'rech': 'recharge', 'eco': 'recharge', 'hf': 'hyaluron',
         'epigenetiq': 'longevity', 'epigenetique': 'longevity', 'pn': 'normale', 'ps': 'seche',
         'enf': 'enfant', 'kids': 'enfant', 'pnm': 'normale', 'leg': 'legere', 'light': 'legere',
         'rich': 'riche', 'ric': 'riche', 'after': 'apres', 'cof': 'coffret', 'kit': 'coffret'}
# Mots qui distinguent deux produits : présents des deux côtés mais différents → pas le même produit.
CONTRAIRES = [{'jour', 'nuit', 'yeux'},
              {'creme', 'serum', 'huile', 'baume', 'spray', 'brume', 'fluide', 'gel', 'lait', 'mousse', 'masque',
               'lotion', 'gommage', 'emollient', 'peeling', 'soin'},
              {'visage', 'corps', 'mains', 'pieds', 'levres'},
              {'longevity', 'elasticity', '3x', 'volume', 'extra'},          # sous-gammes Hyaluron-Filler
              {'pigment', 'oil', 'sensitive', 'photoaging', 'hydro', 'leb', 'rougeurs'},
              {'normale', 'seche'}]
# Présents d'un seul côté → autre produit (teinté ou non, recharge ou non, gamme absente du libellé).
OBLIGATOIRES = [{'teinte'}, {'recharge'}, {'enfant'}, {'apres'}, {'coffret'}, {'legere'}, {'riche'}, {'foundation', 'fdt', 'teint'},
                {'atopicontrol', 'aquaphor', 'urearepair', 'ph5', 'dermopure', 'hyaluron', 'dermatoclean'}]


def _termes(nom):
    t = re.sub(r'[^a-z0-9]+', ' ', unicodedata.normalize('NFD', s(nom).lower()).encode('ascii', 'ignore').decode())
    out = {ABREV.get(w, w) for w in t.split()}
    if re.search(r'\d\+?\s*\+\s*[a-z]{3,}', s(nom).lower()):   # « SPF50+HUILE LAVANTE » : 2e produit offert
        out.add('coffret')
    if re.search(r'\d\s*(ml|m|g)\s*\+\s*[a-z]', s(nom).lower()):   # « 50ML+EAU MICE » : coffret avec un 2e produit
        out.add('coffret')
    return out


def _dans(termes, groupe):
    """Mots du groupe présents, abréviations comprises (« elas » = elasticity, « pig » = pigment)."""
    return {w for w in groupe for t in termes
            if t == w or (len(t) >= 3 and w.startswith(t)) or (len(w) >= 3 and t.startswith(w))}


def compatible(nom_a, nom_b):
    """Faux si les deux noms se contredisent (jour/nuit, gel/huile, visage/corps, gamme, SPF, teinté…)."""
    a, b = _termes(nom_a), _termes(nom_b)
    for g in CONTRAIRES:
        ga, gb = _dans(a, g), _dans(b, g)
        if ga and gb and not ga & gb:
            return False
    for g in OBLIGATOIRES:
        ga, gb = _dans(a, g), _dans(b, g)
        if (ga or gb) and not ga & gb:
            return False
    sa = set(re.findall(r'spf\s*(\d+)', ' '.join(a) + ' ' + s(nom_a).lower()))
    sb = set(re.findall(r'spf\s*(\d+)', s(nom_b).lower()))
    if sa and sb and not sa & sb:
        return False
    # Produit solaire d'un côté seulement (« ENF50+ », « FLD50+ ») : pas le même produit
    return bool(sa) or not re.search(r'spf\s*\d+|\d+\+', s(nom_b).lower())


def main(massyl_xlsx, pharma_xlsx, sortie=SORTIE):
    # ── 1. Massyl ──
    r = list(load_workbook(massyl_xlsx, read_only=True)['Catalogue complet'].iter_rows(values_only=True))
    H = [s(c) for c in r[0]]
    MA = [dict(zip(H, x)) for x in r[1:]]
    # ── 2. Parapharmacie ──
    r = list(load_workbook(pharma_xlsx, read_only=True)['CATALOGUE COMPLET'].iter_rows(values_only=True))
    PH = {}
    for x in r[3:]:
        if x[0] and norm(x[0]):
            PH[norm(x[0])] = dict(code=ean13(x[0]), marque=s(x[1]), nom=s(x[2]), cat=s(x[3]), type=s(x[4]), spf=s(x[5]))

    # Code-barres porté par plusieurs fiches Massyl différentes : erreur de collecte, jamais considéré comme sûr
    compte = collections.Counter(norm(e) for m in MA for e in set(re.split(r'[;,/\s]+', s(m['EAN/GTIN']))) if norm(e))
    partages = {e for e, n in compte.items() if n > 1}
    ean_sur = lambda m: [norm(e) for e in re.split(r'[;,/\s]+', s(m['EAN/GTIN'])) if norm(e) and norm(e) not in partages]

    vus = set()
    eans_massyl = {}
    marque_ph = collections.defaultdict(collections.Counter)
    for m in MA:
        m['_mots'] = mots(m['Nom officiel'], m['Marque'])
        for e in ean_sur(m):
            if e:
                eans_massyl[e] = m
                if e in PH:
                    marque_ph[s(m['Marque'])][PH[e]['marque']] += 1
    ph_vers_marque = {}
    for marque, c in marque_ph.items():
        ph_vers_marque[c.most_common(1)[0][0]] = marque           # « ROCHE P » → « La Roche-Posay »

    # Codes-barres proposés pour les fiches Massyl qui n'en ont pas (même marque, meilleur nom)
    candidats = collections.defaultdict(list)
    for e, p in PH.items():
        if e not in eans_massyl:
            p['_mots'] = mots(p['nom'], p['marque'])
            candidats[p['marque']].append((e, p))
    inverse = {v: k for k, v in ph_vers_marque.items()}
    propose = {}                                                  # ID Massyl → (ean, libellé, score)
    doublon = {}                                                  # ean pharmacie → ID Massyl
    for m in MA:
        if ean_sur(m):
            continue
        cands = candidats.get(inverse.get(s(m['Marque'])), [])
        if not cands:
            continue
        cands = [c for c in cands if compatible(m['Nom officiel'], c[1]['nom'])]
        if not cands:
            continue
        e, p = max(cands, key=lambda c: score(m['_mots'], c[1]['_mots']))
        sc = score(m['_mots'], p['_mots'])
        if sc >= 0.5:
            propose[s(m['ID produit'])] = (p['code'], p['nom'], sc)
            doublon.setdefault(e, s(m['ID produit']))

    # Un même code proposé à plusieurs fiches de noms différents : seule la plus ressemblante le garde
    # (égalité → personne : trop incertain). Deux fiches au nom identique (doublon Massyl) le gardent toutes.
    par_code = collections.defaultdict(list)
    for i, (code, _, sc) in propose.items():
        par_code[code].append((sc, i))
    nom_de = {s(m['ID produit']): s(m['Nom officiel']).lower() for m in MA}
    for code, l in par_code.items():
        if len({nom_de[i] for _, i in l}) < 2:
            continue
        l.sort(reverse=True)
        haut = [i for sc, i in l if sc == l[0][0]]
        garde = {i for _, i in l if nom_de[i] == nom_de[haut[0]]} if len({nom_de[i] for i in haut}) == 1 else set()
        for _, i in l:
            if i not in garde:
                del propose[i]

    # Codes-barres trouvés à la main sur le web (Vidal, pharmacies en ligne) : priorité sur le rapprochement par nom
    web = os.path.join(ROOT, 'data', 'codes_barres_massyl_web.tsv')
    if os.path.exists(web):
        for ligne in open(web, encoding='utf-8').read().splitlines()[1:]:
            i, code, fiab, sources = (ligne.split('\t') + ['', '', '', ''])[:4]
            if code:
                propose[i] = (code, f'Web ({fiab}) : {sources}', fiab)
            else:
                propose.pop(i, None)

    # ── 3. App ──
    wb = load_workbook(os.path.join(ROOT, 'data', 'produits.xlsx'), read_only=True)
    pr = list(wb['Produits'].iter_rows(values_only=True)); phd = pr[0]
    APP_P = [dict(zip(phd, x)) for x in pr[1:] if x[0]]
    cr = list(wb['Catalogue'].iter_rows(values_only=True)); chd = cr[0]
    APP_C = [dict(zip(chd, x)) for x in cr[1:]]

    lignes = []
    vide = lambda: {h: '' for h in H}

    # Massyl d'abord
    for m in MA:
        d = {h: m.get(h) for h in H}
        surs = ean_sur(m)
        e = surs[0] if surs else ''
        if norm(m['EAN/GTIN']) in partages:
            d['EAN/GTIN'] = ''          # code faux retiré de la colonne officielle (conservé dans « Alerte »)
        p = PH.get(e) if e else None
        pro = propose.get(s(m['ID produit']))
        d.update({'Origine': 'Massyl', 'Libellé parapharmacie': p['nom'] if p else '', 'SPF': p['spf'] if p else '',
                  'Code-barres proposé (à confirmer)': pro[0] if pro else '',
                  'Ressemblance': pro[2] if pro else '',
                  'Alerte': ('Code-barres ' + s(m['EAN/GTIN']) + f' porté par {compte[norm(m["EAN/GTIN"])]} fiches : '
                             'erreur de collecte probable, à corriger') if norm(m['EAN/GTIN']) in partages else ''})
        if pro:
            d['Libellé parapharmacie'] = pro[1] if pro[1].startswith('Web (') else pro[1] + ' (proposé)'
        lignes.append(d)
        vus.update(surs)

    # Produits recommandés de l'app (fiches complètes de l'app, composition souvent partielle)
    for a in APP_P:
        e = norm(a['code_barres'])
        if e and e in vus:
            continue
        p = PH.get(e) if e else None
        d = vide()
        d.update({'ID produit': 'APP-' + s(a['id']), 'Marque': s(a['marque']), 'Nom officiel': s(a['nom']),
                  'Catégorie': s(a['categorie']), 'Sous-catégorie': s(a['type_produit']),
                  'Liste INCI complète (ordre officiel)': ', '.join(x.strip() for x in s(a['composition_inci']).split(' ; ') if x.strip()),
                  'Source INCI': 'App SkinMatch (' + (s(a['source']) or 'saisie manuelle') + ')',
                  'Prix observé': s(a['prix']), 'EAN/GTIN': ean13(a['code_barres']) if e else '',
                  'Statut qualité': 'APP – COMPOSITION À VÉRIFIER', 'Origine': 'App (produit recommandé)',
                  'Libellé parapharmacie': p['nom'] if p else '', 'SPF': p['spf'] if p else '',
                  'Alerte': ('Doublon possible de ' + doublon[e]) if e in doublon else ''})
        lignes.append(d)
        if e:
            vus.add(e)

    # Compositions de l'export Open Beauty Facts pour des produits de la liste parapharmacie
    obf_dump = {}
    f_obf = os.path.join(ROOT, 'data', 'compositions_obf.tsv')
    if os.path.exists(f_obf):
        for ligne in open(f_obf, encoding='utf-8').read().splitlines()[1:]:
            code, comp = (ligne.split('\t') + ['', ''])[:2]
            if norm(code) and comp:
                obf_dump[norm(code)] = comp
    # Compositions relevées sur les sites officiels des marques (même code-barres, page produit de la marque)
    marques_dump = {}
    f_marques = os.path.join(ROOT, 'data', 'compositions_marques.tsv')
    if os.path.exists(f_marques):
        for ligne in open(f_marques, encoding='utf-8').read().splitlines()[1:]:
            code, comp, _nom, url = (ligne.split('\t') + ['', '', '', ''])[:4]
            if norm(code) and comp:
                marques_dump[norm(code)] = (comp, url)

    # Compositions trouvées par le nom (tools/compositions_par_nom.py) : même marque, même nom, sans contradiction
    par_nom = {}
    f_nom = os.path.join(ROOT, 'data', 'compositions_par_nom.tsv')
    if os.path.exists(f_nom):
        for ligne in open(f_nom, encoding='utf-8').read().splitlines()[1:]:
            c = ligne.split('\t')
            if len(c) >= 8 and c[7]:
                par_nom[c[0]] = (c[7], c[3], c[4])

    # Parapharmacie (le gros du volume) : code-barres sûr, pas encore de composition
    app_c = {norm(c['code_barres']): c for c in APP_C if norm(c['code_barres'])}
    for e, p in PH.items():
        if e in vus:
            continue
        c = app_c.get(e, {})
        inci = s(c.get('composition_inci'))
        source = 'Open Beauty Facts (non vérifiée)' if inci else ''
        statut = 'COMPOSITION NON VÉRIFIÉE' if inci else 'À COMPLÉTER'
        if not inci and e in marques_dump:
            inci, url = marques_dump[e]
            if re.search(r'pharma-gdd|pharmashopi|atida|cocooncenter|illicopharma|1001pharmacies|easyparapharmacie|parapharmanet|mapara|parashop|pharmavie|universpharmacie|lookfantastic|lasante|parapharmacie-et-medicament|1000farmacie|farmacosmo|redcare|beautysuccess|ecco-verde|jevaismieuxmerci|amicafarmacia', url):
                source, statut = 'Parapharmacie en ligne (même code-barres) : ' + url, 'COMPOSITION PARAPHARMACIE EN LIGNE'
            else:
                source, statut = 'Site officiel de la marque : ' + url, 'COMPOSITION SITE OFFICIEL'
        elif not inci and e in obf_dump:
            inci, source, statut = obf_dump[e], 'Open Beauty Facts (non vérifiée)', 'COMPOSITION NON VÉRIFIÉE'
        elif not inci and 'PHA-' + p['code'] in par_nom:
            inci, nom_src, ou = par_nom['PHA-' + p['code']]
            source = f'Même produit trouvé par le nom (« {nom_src[:80]} ») : ' + (ou if ou.startswith('http') else 'ligne ' + ou.replace('catalogue ', ''))
            statut = 'COMPOSITION RAPPROCHÉE PAR LE NOM'
        d = vide()
        d.update({'ID produit': 'PHA-' + p['code'], 'Marque': ph_vers_marque.get(p['marque'], p['marque']),
                  'Nom officiel': p['nom'], 'Catégorie': ('Soins du corps' if p['cat'].startswith('Corps') else 'Soins solaires' if p['cat'] == 'Solaire'
                               else CAT.get(p['type'], 'Autres catégories')),
                  'Sous-catégorie': p['type'], 'Pays de commercialisation': 'France',
                  'Liste INCI complète (ordre officiel)': inci,
                  'Source INCI': source,
                  'EAN/GTIN': p['code'], 'Disponibilité France': 'Oui (liste parapharmacie 17/08/2026)',
                  'Statut qualité': statut,
                  'Origine': 'Liste parapharmacie', 'Libellé parapharmacie': p['nom'], 'SPF': p['spf'],
                  'Alerte': ('Doublon possible de ' + doublon[e]) if e in doublon else ''})
        lignes.append(d)
        vus.add(e)

    # « Composition INCI non vérifiée » (texte d'attente de la base Massyl) n'est pas une composition :
    # la case est vidée pour que le produit soit cherché comme les autres
    for l in lignes:
        if s(l.get('Liste INCI complète (ordre officiel)')).lower().startswith('composition inci non v'):
            l['Liste INCI complète (ordre officiel)'] = ''
        # fiche Massyl sans composition : celle relevée en ligne pour le même code-barres
        e = norm(s(l.get('EAN/GTIN')))
        if l.get('Origine') == 'Massyl' and not s(l.get('Liste INCI complète (ordre officiel)')) and e in marques_dump:
            inci, url = marques_dump[e]
            para = re.search(r'pharma|atida|cocooncenter|illico|parashop|lookfantastic|lasante|1000farmacie|farmacosmo|redcare|beautysuccess|ecco-verde|jevaismieuxmerci|amicafarmacia', url)
            l['Liste INCI complète (ordre officiel)'] = inci
            for c in analyser(inci):      # « Indéterminé (INCI absente) » de la fiche d'origine : refait plus bas
                l[c] = ''
            l['Source INCI'] = ('Parapharmacie en ligne (même code-barres) : ' if para else 'Site officiel de la marque : ') + url
            l['Statut qualité'] = 'COMPOSITION PARAPHARMACIE EN LIGNE' if para else 'COMPOSITION SITE OFFICIEL'

    # Produits parapharmacie sans composition : celle d'une fiche Massyl / app du MÊME produit dans un autre format
    # (même marque, noms compatibles, ressemblance ≥ 0,75, meilleure proposition unique). Proposée, jamais recopiée
    # dans la colonne officielle : à valider avant usage pour les allergies.
    COL = 'Liste INCI complète (ordre officiel)'
    sources = collections.defaultdict(list)
    for l in lignes:
        if l['Origine'] in ('Massyl', 'App (produit recommandé)') and len(re.split(r'[,;](?!\d)', s(l[COL]))) >= 5:
            sources[cle_marque(l['Marque'])].append((mots(l['Nom officiel'], l['Marque']), l))
    # Pages produit des sites de marques qui n'affichent pas de code-barres (Bioderma, Uriage…) : rapprochées par le nom
    f_sans = os.path.join(ROOT, 'data', 'compositions_marques_sans_code.tsv')
    if os.path.exists(f_sans):
        for ligne in open(f_sans, encoding='utf-8').read().splitlines()[1:]:
            marque, nom, comp, url = (ligne.split('\t') + ['', '', '', ''])[:4]
            if marque and nom and len(re.split(r'[,;](?!\d)', comp)) >= 5:
                l = {'Marque': marque, 'Nom officiel': nom, COL: comp, 'ID produit': 'Site de la marque ' + url, '_site': True}
                sources[cle_marque(marque)].append((mots(nom, marque), l))
    n_comp = 0
    for d in lignes:
        if d['Origine'] != 'Liste parapharmacie' or s(d[COL]):
            continue
        cands = sources.get(cle_marque(d['Marque'])) or sources.get(cle_marque(d['Libellé parapharmacie'].split(' ')[0]))
        if not cands:
            continue
        pm = mots(d['Libellé parapharmacie'], d['Marque'])
        # Page de marque sans code-barres : tous les mots de son nom doivent se retrouver dans le libellé
        sc = sorted(((score(pm, m), l) for m, l in cands if compatible(l['Nom officiel'], d['Libellé parapharmacie'])
                     and (not l.get('_site') or all(any(proche(x, y) for y in pm) for x in m))),
                    key=lambda x: -x[0])
        if not sc or sc[0][0] < (0.8 if sc[0][1].get('_site') else 0.75):
            continue
        if len(sc) > 1 and sc[1][0] == sc[0][0] and s(sc[1][1][COL]).lower() != s(sc[0][1][COL]).lower():
            continue                                    # deux fiches aussi proches, compositions différentes
        src = sc[0][1]
        d['Composition proposée (même produit, autre format)'] = s(src[COL])
        d['Composition proposée depuis'] = f"{src['ID produit']} « {src['Nom officiel']} » (ressemblance {sc[0][0]})"
        n_comp += 1

    # Reste du catalogue du scan (Open Beauty Facts)
    for e, c in app_c.items():
        if e in vus:
            continue
        inci = s(c.get('composition_inci'))
        d = vide()
        d.update({'ID produit': 'OBF-' + ean13(c['code_barres']), 'Marque': s(c.get('marque')),
                  'Nom officiel': s(c.get('nom')), 'Sous-catégorie': s(c.get('type_produit')),
                  'Liste INCI complète (ordre officiel)': inci,
                  'Source INCI': 'Open Beauty Facts (non vérifiée)' if inci else '',
                  'EAN/GTIN': ean13(c['code_barres']),
                  'Statut qualité': 'COMPOSITION NON VÉRIFIÉE' if inci else 'À COMPLÉTER',
                  'Origine': 'Open Beauty Facts'})
        lignes.append(d)
        vus.add(e)

    # ── Analyse de chaque composition (allergènes, parfum, conservateurs…) et pays du code-barres ──
    # On ne remplit que les cases vides : une analyse déjà présente dans une fiche est conservée.
    n_analyse = 0
    # Codes-barres trouvés par la composition (tools/codes_barres_par_composition.py) : plus sûrs qu'un
    # rapprochement par le nom seul ; seuls les codes relevés à la main sur le web passent avant.
    par_compo = {}
    f_compo = os.path.join(ROOT, 'data', 'codes_barres_par_composition.tsv')
    if os.path.exists(f_compo):
        for ligne in open(f_compo, encoding='utf-8').read().splitlines()[1:]:
            c = ligne.split('\t')
            par_compo[c[0]] = c
    # Code « sûr » (marque, nom et composition identiques) : il passe dans la colonne officielle
    # (accord de l'utilisateur). S'il est déjà porté par une autre ligne, c'est le même produit :
    # les deux lignes sont fusionnées (aucune information perdue, la ligne gardée complète l'autre).
    n_compo = n_valide = n_fusion = 0
    # Code validé dans le catalogue précédent (CATALOGUE_PRECEDENT) : il reste le code officiel de la fiche ;
    # l'ordre des codes trouvés change d'un lot à l'autre selon les pages lues (sinon les codes oscillent).
    code_avant = {}
    if os.environ.get('CATALOGUE_PRECEDENT') and os.path.exists(os.environ['CATALOGUE_PRECEDENT']):
        _r = load_workbook(os.environ['CATALOGUE_PRECEDENT'], read_only=True)['Catalogue'].iter_rows(values_only=True)
        _h = list(next(_r))
        for _x in _r:
            if _x[_h.index('ID produit')] and _x[_h.index('EAN/GTIN')] and \
                    str(_x[_h.index('Ressemblance')] or '').startswith('code validé'):
                code_avant[str(_x[_h.index('ID produit')])] = norm(str(_x[_h.index('EAN/GTIN')]))
    ean_de = {norm(l['EAN/GTIN']): l for l in lignes if s(l.get('EAN/GTIN'))}
    fusionnees = set()
    for l in lignes:
        c = par_compo.get(s(l.get('ID produit')))
        if not c or s(l.get('EAN/GTIN')) or s(l.get('Libellé parapharmacie')).startswith('Web ('):
            continue
        n_compo += 1
        codes = c[1].split(';')
        av = code_avant.get(s(l.get('ID produit')))
        if c[2] == 'sûr' and av and av != norm(codes[0]):
            codes = [av] + [x for x in codes if norm(x) != av]
        autre = ean_de.get(norm(codes[0]))
        conflit = ''
        if c[2] == 'sûr' and autre is not None and autre is not l:
            # la ligne qui porte déjà ce code doit être le même produit : même composition (si elle en a une)
            # et pas de variante contradictoire dans les noms ; sinon on ne valide rien
            ia, ib = ingr(s(l.get(COL))), ingr(s(autre.get(COL)))
            if s(autre.get('Origine')) == 'Massyl' and s(l.get('Origine')) == 'Massyl':
                conflit = f"code déjà porté par la fiche Massyl {s(autre.get('ID produit'))} (autre teinte ou format ?)"
            elif ib and ressemblance(ia, ib) < 0.9:
                conflit = f"code déjà porté par {s(autre.get('ID produit'))} dont la composition diffère"
            else:
                conflit = controles(f"{s(l.get('Gamme'))} {s(l.get('Nom officiel'))}",
                                    s(autre.get('Nom officiel')) or s(autre.get('Libellé parapharmacie')), codes[0], None)
        if c[2] == 'sûr' and not conflit:
            l['EAN/GTIN'] = codes[0]
            l['Code-barres proposé (à confirmer)'] = ';'.join(codes[1:])
            l['Ressemblance'] = 'code validé : même marque, même nom, même composition' + \
                                (' (autres formats proposés à côté)' if codes[1:] else '')
            l['Libellé parapharmacie'] = s(l.get('Libellé parapharmacie')) or c[3][:250]
            n_valide += 1
            if autre is not None and autre is not l and id(autre) not in fusionnees:
                for k, v in autre.items():
                    if s(v) and not s(l.get(k)):
                        l[k] = v
                l['Alerte'] = (s(l.get('Alerte')) + ' · ' if s(l.get('Alerte')) else '') + \
                    f"Fusionné avec {s(autre.get('ID produit'))} ({s(autre.get('Origine'))}) : même produit"
                fusionnees.add(id(autre))
                n_fusion += 1
            ean_de[norm(codes[0])] = l
        else:
            l['Code-barres proposé (à confirmer)'] = c[1]
            l['Ressemblance'] = f'même composition ({c[2]})' + (f' — À VÉRIFIER : {conflit}' if conflit else '')
            l['Libellé parapharmacie'] = c[3][:250]
    lignes = [l for l in lignes if id(l) not in fusionnees]
    # Statut de commercialisation d'après VIDAL (tools/statut_vidal.py), par code-barres : un produit
    # « Supprimé » chez VIDAL est marqué plus commercialisé (on ne cherche plus sa composition).
    vidal = {}
    f_vidal = os.path.join(ROOT, 'data', 'statut_vidal.tsv')
    if os.path.exists(f_vidal):
        for ligne in open(f_vidal, encoding='utf-8').read().splitlines()[1:]:
            c = (ligne.split('\t') + [''] * 5)[:5]
            vidal[norm(c[0])] = c
    n_arret = n_arret_sans = n_vidal = 0
    for l in lignes:
        v = vidal.get(norm(l.get('EAN/GTIN')))
        if not v:
            continue
        n_vidal += 1
        avant = s(l.get('Statut commercial'))
        if v[1] == 'Commercialisé':
            if not avant:
                l['Statut commercial'] = 'Commercialisé (VIDAL)'
            continue
        n_arret += 1
        n_arret_sans += not s(l.get('Liste INCI complète (ordre officiel)'))
        l['Statut commercial'] = ('Plus commercialisé — VIDAL : présentation « ' + v[3][:80] + ' » ' + v[1].lower()
                                  + (f', arrêt de commercialisation le {v[2]}' if v[2] else '') + ' (' + v[4] + ')'
                                  + (f' [statut d\'origine : {avant}]' if avant and 'VIDAL' not in avant else ''))
    for l in lignes:
        l['Pays (préfixe GS1 du code-barres)'] = pays_code(l.get('EAN/GTIN'))
        a = analyser(s(l.get('Liste INCI complète (ordre officiel)')))
        if a:
            n_analyse += 1
        for c, v in a.items():
            if not s(l.get(c)):
                l[c] = v

    # ── Écriture ──
    out = Workbook(write_only=True)
    cols = H + EXTRA
    gras = Font(bold=True); fond = PatternFill('solid', fgColor='F6E9E6')
    syn = out.create_sheet('Synthèse')
    origine = collections.Counter(l['Origine'] for l in lignes)
    statut = collections.Counter(s(l['Statut qualité']) for l in lignes)
    avec_inci = sum(1 for l in lignes if s(l['Liste INCI complète (ordre officiel)']))
    avec_ean = sum(1 for l in lignes if s(l['EAN/GTIN']))
    for row in [
        ['Catalogue unifié SkinMatch', f'généré le {datetime.date.today().isoformat()}'],
        ['Ne pas modifier à la main : refait à chaque lot de Massyl avec tools/fusion_catalogue.py', ''],
        [],
        ['Produits au total', len(lignes)],
        ['Avec code-barres', avec_ean],
        ['Avec une composition', avec_inci],
        ['   dont analysées (allergènes, parfum, conservateurs, grossesse…)', n_analyse],
        ['   dont relevées sur le site officiel de la marque (même code-barres)',
         sum(1 for l in lignes if l['Statut qualité'] == 'COMPOSITION SITE OFFICIEL')],
        ['   dont relevées sur une parapharmacie en ligne (même code-barres)',
         sum(1 for l in lignes if l['Statut qualité'] == 'COMPOSITION PARAPHARMACIE EN LIGNE')],
        ['   dont trouvées par le nom du produit (même marque, même nom, autre format ou page sans code-barres)',
         sum(1 for l in lignes if l['Statut qualité'] == 'COMPOSITION RAPPROCHÉE PAR LE NOM')],
        ['Produits retrouvés dans VIDAL (même code-barres)', n_vidal],
        ['   dont plus commercialisés (présentation supprimée chez VIDAL)', n_arret],
        ['      dont sans composition (inutile de la chercher)', n_arret_sans],
        ['Codes-barres proposés aux fiches Massyl (à confirmer)', len(propose)],
        ['Codes-barres trouvés par la composition (marque, nom et composition identiques)', n_compo],
        ['   dont validés (sûrs) et passés dans EAN/GTIN', n_valide],
        ['   dont lignes en double fusionnées (même produit présent deux fois)', n_fusion],
        ['Produits sans code-barres ni code proposé',
         sum(1 for l in lignes if not s(l.get('EAN/GTIN')) and not s(l.get('Code-barres proposé (à confirmer)')))],
        ['Produits parapharmacie avec une composition proposée (même produit, autre format, à valider)', n_comp],
        ['Fiches Massyl dont le code-barres est partagé avec d\'autres fiches (erreur de collecte)',
         sum(1 for m in MA if norm(m['EAN/GTIN']) in partages)],
        [],
        ['Par origine', ''], *[[f'   {k}', v] for k, v in origine.most_common()],
        [],
        ['Par statut', ''], *[[f'   {k}', v] for k, v in statut.most_common()],
        [],
        ['Règle', 'Un code-barres « proposé » vient d\'un rapprochement par nom : il ne passe dans EAN/GTIN '
                  'qu\'après validation (classeur validation_rapprochements.xlsx).'],
        ['Règle', 'Seules les fiches VÉRIFIÉ ou PARTIEL servent au filtre allergies et grossesse ; les autres '
                  'compositions sont indicatives.'],
    ]:
        syn.append(row)
    ws = out.create_sheet('Catalogue')
    ws.freeze_panes = 'D2'
    entete = []
    for c in cols:
        cell = WriteOnlyCell(ws, value=c); cell.font = gras; cell.fill = fond; entete.append(cell)
    ws.append(entete)
    for l in lignes:
        ws.append([l.get(c, '') if not hasattr(l.get(c), 'date') else l.get(c).date().isoformat() for c in cols])
    out.save(sortie)
    print(f'{sortie} : {len(lignes)} produits · {avec_ean} avec code-barres · {avec_inci} avec composition')
    for k, v in origine.most_common():
        print(f'   {k} : {v}')
    print(f'   codes-barres proposés aux fiches Massyl : {len(propose)}')
    print(f'   compositions proposées (même produit, autre format) : {n_comp}')
    print(f'   fiches Massyl à code-barres partagé : {sum(1 for m in MA if norm(m["EAN/GTIN"]) in partages)} '
          f'({len(partages)} codes)')
    return 0


if __name__ == '__main__':
    if len(sys.argv) not in (3, 4):
        print(__doc__); sys.exit(1)
    sys.exit(main(*sys.argv[1:]))
