#!/usr/bin/env python3
"""Prépare le classeur de validation humaine des rapprochements par nom (rien n'est appliqué).

Onglet 1 « Compositions à compléter » : produits recommandés de l'app dont la composition est trop
  courte (moins de 5 ingrédients) → la fiche Massyl la plus proche (même marque) + une 2e proposition.
Onglet 2 « Codes-barres pour Massyl » : fiches Massyl sans code-barres → le produit le plus proche de
  la liste parapharmacie (même marque), pour leur attribuer un code-barres.
Chaque ligne porte une colonne « Décision » (OUI / NON) à remplir. Seules les lignes OUI seront importées.

Usage :
  python3 tools/preparer_validation.py MASSYL.xlsx LISTE_PARAPHARMACIE.xlsx SORTIE.xlsx
"""
import re, sys, unicodedata, collections, os
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
VIDES = set('de du des la le les et a au aux pour peau peaux ml fl tb pot tube flacon x avec sans en the of and'.split())


def s(v):
    return '' if v is None else str(v).strip()


def norm(code):
    return re.sub(r'\D', '', s(code)).lstrip('0')


def plat(t):
    t = unicodedata.normalize('NFD', s(t).lower())
    return ''.join(c for c in t if unicodedata.category(c) != 'Mn')


def mots(t, marque=''):
    m = set(re.findall(r'[a-z0-9+]+', plat(marque)))
    out = []
    for w in re.findall(r'[a-z0-9+]+', plat(t)):
        if w in VIDES or w in m or re.fullmatch(r'\d+(ml|g|gr|mg|l)?', w) or len(w) < 2:
            continue
        out.append(w)
    return out


def proche(a, b):
    """Un mot abrégé (« gele », « mic », « dmq ») correspond au début d'un mot complet, ou l'inverse."""
    return a == b or (len(a) >= 3 and b.startswith(a)) or (len(b) >= 3 and a.startswith(b))


def score(ma, mb):
    if not ma or not mb:
        return 0.0
    ra = sum(any(proche(x, y) for y in mb) for x in ma) / len(ma)
    rb = sum(any(proche(y, x) for x in ma) for y in mb) / len(mb)
    return round((ra + rb) / 2, 2)


ALIAS = {'roche p': 'la roche posay', 'roche posay': 'la roche posay', 'anthelios': 'la roche posay',
         'esthederm': 'institut esthederm', 'skinceuticals': 'skinceuticals', 'a derma': 'a derma',
         'cerave': 'cerave', 'avene': 'avene', 'etat pur': 'etat pur'}


def cle_marque(m):
    k = re.sub(r'[^a-z0-9]+', ' ', plat(m)).strip()
    return ALIAS.get(k, k)


def main(massyl_xlsx, pharma_xlsx, sortie):
    r = list(load_workbook(massyl_xlsx, read_only=True)['Catalogue complet'].iter_rows(values_only=True))
    h = r[0]; MA = [dict(zip(h, x)) for x in r[1:]]
    for m in MA:
        m['_mots'] = mots(m['Nom officiel'], m['Marque'])
    r = list(load_workbook(pharma_xlsx, read_only=True)['CATALOGUE COMPLET'].iter_rows(values_only=True))
    PH = {norm(x[0]): dict(code=s(x[0]), marque=s(x[1]), nom=s(x[2]), type=s(x[4])) for x in r[3:] if x[0]}

    # Code-barres porté par plusieurs fiches différentes = erreur de collecte : traité comme absent
    compte = collections.Counter(norm(m['EAN/GTIN']) for m in MA if norm(m['EAN/GTIN']))
    for m in MA:
        if compte.get(norm(m['EAN/GTIN']), 0) > 1:
            m['EAN/GTIN'] = ''
    # Marque de la liste pharmacie pour chaque marque Massyl : déduite des codes-barres communs
    pm = collections.defaultdict(collections.Counter)
    eans_massyl = set()
    for m in MA:
        for e in re.split(r'[;,/\s]+', s(m['EAN/GTIN'])):
            e = norm(e)
            if e:
                eans_massyl.add(e)
                if e in PH:
                    pm[s(m['Marque'])][PH[e]['marque']] += 1
    marque_ph = {k: v.most_common(1)[0][0] for k, v in pm.items()}
    par_marque_ph = collections.defaultdict(list)
    for e, p in PH.items():
        if e not in eans_massyl:
            p['_mots'] = mots(p['nom'], p['marque'])
            par_marque_ph[p['marque']].append(p)

    wb = Workbook()
    entete_fill = PatternFill('solid', fgColor='F6E9E6')
    decision = lambda ws, n: (ws.add_data_validation(dv := DataValidation(type='list', formula1='"OUI,NON"', allow_blank=True)),
                              dv.add(f'{n}2:{n}5000'))

    # ── Onglet 1 : produits recommandés à composition courte ──
    ws = wb.active; ws.title = 'Compositions à compléter'
    cols = ['ID app', 'Marque', 'Nom dans l\'app', 'Type', 'Code-barres app', 'Ingrédients actuels',
            'Proposition Massyl', 'ID Massyl', 'Statut Massyl', 'Ressemblance', '2e proposition', 'ID 2e',
            'Décision (OUI = même produit)', 'Si 2e proposition : écrire son ID ici']
    ws.append(cols)
    pr = list(load_workbook(os.path.join(ROOT, 'data', 'produits.xlsx'), read_only=True)['Produits'].iter_rows(values_only=True))
    ph = pr[0]
    par_marque_ma = collections.defaultdict(list)
    for m in MA:
        if s(m['Statut qualité']) in ('VÉRIFIÉ', 'PARTIEL'):
            par_marque_ma[cle_marque(m['Marque'])].append(m)
    lignes = []
    for x in pr[1:]:
        d = dict(zip(ph, x))
        if not d['id']:
            continue
        comp = [c for c in s(d['composition_inci']).split(' ; ') if c.strip()]
        cands = par_marque_ma.get(cle_marque(d['marque']))
        if len(comp) >= 5 or not cands:
            continue
        ma = mots(d['nom'], d['marque'])
        tri = sorted(cands, key=lambda m: -score(ma, m['_mots']))
        a, b = tri[0], (tri[1] if len(tri) > 1 else None)
        lignes.append([s(d['id']), s(d['marque']), s(d['nom']), s(d['type_produit']), s(d['code_barres']), ' ; '.join(comp),
                   s(a['Nom officiel']), s(a['ID produit']), s(a['Statut qualité']), score(ma, a['_mots']),
                   s(b['Nom officiel']) if b else '', s(b['ID produit']) if b else '', '', ''])
    for l in sorted(lignes, key=lambda l: -l[9]):
        ws.append(l)
    n1 = len(lignes)
    decision(ws, 'M')

    # ── Onglet 2 : codes-barres pour les fiches Massyl qui n'en ont pas ──
    ws2 = wb.create_sheet('Codes-barres pour Massyl')
    ws2.append(['ID Massyl', 'Marque', 'Nom officiel', 'Catégorie', 'Proposition pharmacie', 'Code-barres proposé',
                'Ressemblance', '2e proposition', 'Code 2e', 'Décision (OUI = même produit)',
                'Si 2e proposition : écrire son code ici'])
    lignes = []
    for m in MA:
        if norm(m['EAN/GTIN']):
            continue
        cands = par_marque_ph.get(marque_ph.get(s(m['Marque'])), [])
        tri = sorted(cands, key=lambda p: -score(m['_mots'], p['_mots']))[:2]
        if not tri or score(m['_mots'], tri[0]['_mots']) < 0.5:
            continue
        a, b = tri[0], (tri[1] if len(tri) > 1 else None)
        lignes.append([s(m['ID produit']), s(m['Marque']), s(m['Nom officiel']), s(m['Catégorie']), a['nom'], a['code'],
                    score(m['_mots'], a['_mots']), b['nom'] if b else '', b['code'] if b else '', '', ''])
    for l in sorted(lignes, key=lambda l: -l[6]):
        ws2.append(l)
    n2 = len(lignes)
    decision(ws2, 'J')

    for w in (ws, ws2):
        for c in w[1]:
            c.font = Font(bold=True); c.fill = entete_fill; c.alignment = Alignment(wrap_text=True, vertical='top')
        w.freeze_panes = 'A2'
        for col in w.columns:
            w.column_dimensions[col[0].column_letter].width = min(48, max(10, max(len(s(c.value)) for c in col[:200]) * 0.9))
        w.auto_filter.ref = w.dimensions
    aide = wb.create_sheet('Mode d\'emploi', 0)
    for ligne in [
        'Validation des rapprochements par nom — rien n\'est appliqué sans un OUI.',
        '',
        'Pour chaque ligne : comparer les deux noms. Même produit (même gamme, même texture, même SPF) → OUI. Sinon → NON.',
        'Si la 2e proposition est la bonne : laisser Décision vide et recopier son ID (ou son code) dans la dernière colonne.',
        'En cas de doute → NON. Une erreur ici ferait recommander un produit avec la composition d\'un autre.',
        '',
        f'Onglet « Compositions à compléter » : {n1} produits recommandés dont la composition est trop courte pour filtrer les allergies.',
        f'Onglet « Codes-barres pour Massyl » : {n2} fiches Massyl sans code-barres, avec le produit le plus proche de la liste parapharmacie.',
        'Colonne Ressemblance : de 0 à 1, calculée sur les mots du nom. Les lignes sont triées de la plus ressemblante à la moins ressemblante.',
        'Elle aide à trier, elle ne prouve rien : même à 1, vérifier que ce n\'est pas une autre version (texture, SPF, teinté, recharge).',
    ]:
        aide.append([ligne])
    aide.column_dimensions['A'].width = 130
    aide['A1'].font = Font(bold=True, size=13)
    wb.save(sortie)
    print(f'{sortie} : {n1} produits recommandés à valider, {n2} codes-barres proposés pour Massyl')
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 4:
        print(__doc__); sys.exit(1)
    sys.exit(main(*sys.argv[1:]))
