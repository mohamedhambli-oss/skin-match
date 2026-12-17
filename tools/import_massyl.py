#!/usr/bin/env python3
"""Corrige data/produits.xlsx avec le catalogue vérifié de Massyl (SKIN_MATCH_CATALOGUE_COMPLET_PRODUITS.xlsx).

Règle : on ne touche qu'aux produits retrouvés avec certitude, c'est-à-dire par le MÊME code-barres,
et seulement avec une fiche Massyl au statut VÉRIFIÉ ou PARTIEL qui a une composition.
  - onglet « Produits » (produits recommandés) : composition, source, date, remarque ;
    les drapeaux contient_… passent à OUI si la nouvelle composition contient l'ingrédient,
    mais ne repassent JAMAIS à NON automatiquement (une allergie doit toujours être bloquée) ;
  - onglet « Catalogue » (produits reconnus au scan) : composition, source, date, et marque / nom /
    type quand le catalogue n'en avait pas de valable.
Aucun produit n'est ajouté ni supprimé.

Usage :
  python3 tools/import_massyl.py CHEMIN/SKIN_MATCH_CATALOGUE_COMPLET_PRODUITS.xlsx           (essai : rapport seul)
  python3 tools/import_massyl.py CHEMIN/SKIN_MATCH_CATALOGUE_COMPLET_PRODUITS.xlsx --ecrire  (applique)
puis : python3 tools/build_data.py
"""
import datetime, os, re, sys
from urllib.parse import urlparse
from openpyxl import load_workbook

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_data import FLAG_RX, FLAGS  # mêmes règles que l'app

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
XLSX = os.path.join(ROOT, 'data', 'produits.xlsx')
STATUTS_OK = ('VÉRIFIÉ', 'PARTIEL')
AUJOURDHUI = datetime.date.today().isoformat()
# Codes-barres attribués à deux produits différents selon la source : jamais corrigés automatiquement.
# (vérifiés à la main le 02/12/2026)
EXCLUS = {
    '635494328202',   # SkinCeuticals : « Advanced Pigment Corrector » dans l'app, « Phloretin CF » chez Massyl
}


def s(v):
    return '' if v is None else str(v).strip()


def norm(code):
    return re.sub(r'\D', '', s(code)).lstrip('0')


def inci_liste(txt):
    """« AQUA / WATER, GLYCERIN, 1,2-HEXANEDIOL. » → liste (la virgule d'un nom chimique est conservée)."""
    txt = re.sub(r'[.\s]+$', '', s(txt))
    return [x.strip() for x in re.split(r',(?!\d)', txt) if x.strip()]


def lire_massyl(chemin):
    ws = load_workbook(chemin, read_only=True)['Catalogue complet']
    rows = ws.iter_rows(values_only=True)
    h = [s(c) for c in next(rows)]
    par_ean, ambigus = {}, set()
    for r in rows:
        d = dict(zip(h, r))
        if s(d.get('Statut qualité')) not in STATUTS_OK:
            continue
        comp = inci_liste(d.get('Liste INCI complète (ordre officiel)'))
        if len(comp) < 3:
            continue
        d['_comp'] = comp
        for e in re.split(r'[;,/\s]+', s(d.get('EAN/GTIN'))):
            e = norm(e)
            if not 8 <= len(e) <= 14:
                continue
            if e in par_ean and par_ean[e]['_comp'] != comp:
                ambigus.add(e)
            par_ean[e] = d
    for e in ambigus | EXCLUS:
        par_ean.pop(e, None)
    return par_ean, ambigus


def provenance(d):
    hote = urlparse(s(d.get('Source principale'))).netloc.replace('www.', '')
    return f"massyl-lot7 ({s(d.get('Statut qualité'))}{', ' + hote if hote else ''})"


def date_massyl(d):
    v = d.get('Date vérification INCI') or d.get('Date de vérification')
    return v.date().isoformat() if hasattr(v, 'date') else s(v)[:10]


def main():
    if len(sys.argv) < 2:
        print(__doc__); return 1
    ecrire = '--ecrire' in sys.argv
    massyl, ambigus = lire_massyl(sys.argv[1])
    wb = load_workbook(XLSX)
    rapport, eans_produits = [], set()

    # ── Produits recommandés ──
    ws = wb['Produits']
    h = [s(c.value) for c in ws[1]]
    col = {n: i + 1 for i, n in enumerate(h)}
    for r in range(2, ws.max_row + 1):
        val = lambda n: ws.cell(r, col[n]).value if n in col else None
        if not s(val('id')):
            continue
        codes = [norm(val('code_barres'))] + [norm(x) for x in s(val('autres_codes')).split(';')]
        codes = [c for c in codes if c]
        eans_produits.update(codes)
        d = next((massyl[c] for c in codes if c in massyl), None)
        if not d:
            continue
        ancienne = s(val('composition_inci'))
        nouvelle = ' ; '.join(d['_comp'])
        txt = nouvelle.lower()
        ajoutes = [f for f in FLAGS if re.search(FLAG_RX[f], txt) and s(val('contient_' + f)).upper() != 'OUI'
                   and 'contient_' + f in col]
        gardes = [f for f in FLAGS if s(val('contient_' + f)).upper() == 'OUI' and not re.search(FLAG_RX[f], txt)]
        rapport.append(('Produits', s(val('id')), s(val('marque')), s(val('nom')), s(d.get('Nom officiel')),
                        s(d.get('Statut qualité')), ancienne != nouvelle, ajoutes, gardes))
        if ecrire:
            ws.cell(r, col['composition_inci']).value = nouvelle
            ws.cell(r, col['source']).value = provenance(d)
            if 'date_verification' in col:
                ws.cell(r, col['date_verification']).value = date_massyl(d)
            for f in ajoutes:
                ws.cell(r, col['contient_' + f]).value = 'OUI'
            if 'remarque' in col:
                note = f"Composition remplacée le {AUJOURDHUI} par la fiche Massyl « {s(d.get('Nom officiel'))} »"
                if gardes:
                    note += ' ; drapeaux conservés par prudence : ' + ', '.join(gardes)
                ancien = s(val('remarque'))
                ws.cell(r, col['remarque']).value = (ancien + ' | ' if ancien else '') + note

    # ── Catalogue du scan ──
    ws = wb['Catalogue']
    h = [s(c.value) for c in ws[1]]
    col = {n: i + 1 for i, n in enumerate(h)}
    for r in range(2, ws.max_row + 1):
        e = norm(ws.cell(r, col['code_barres']).value)
        if not e or e in eans_produits or e not in massyl:
            continue
        d = massyl[e]
        get = lambda n: s(ws.cell(r, col[n]).value)
        nom_ok = len(get('nom')) > 3 and not get('nom').isdigit()
        nouvelle = ', '.join(d['_comp'])
        rapport.append(('Catalogue', e, get('marque') or '—', get('nom') or '—', s(d.get('Nom officiel')),
                        s(d.get('Statut qualité')), get('composition_inci') != nouvelle, [], []))
        if ecrire:
            ws.cell(r, col['composition_inci']).value = nouvelle
            ws.cell(r, col['source']).value = provenance(d)
            if 'date_source' in col:
                ws.cell(r, col['date_source']).value = date_massyl(d)
            if not get('marque'):
                ws.cell(r, col['marque']).value = s(d.get('Marque'))
            if not nom_ok:
                ws.cell(r, col['nom']).value = s(d.get('Nom officiel'))
            if not get('type_produit') and 'type_produit' in col:
                ws.cell(r, col['type_produit']).value = s(d.get('Sous-catégorie')) or s(d.get('Catégorie'))

    p = [x for x in rapport if x[0] == 'Produits']
    c = [x for x in rapport if x[0] == 'Catalogue']
    print(f'Fiches Massyl utilisables (VÉRIFIÉ/PARTIEL, avec composition et code-barres) : {len(massyl)}'
          f'  · codes-barres ambigus ou en conflit écartés : {len(ambigus) + len(EXCLUS)}')
    print(f'Produits recommandés corrigés : {len(p)} (composition modifiée : {sum(x[6] for x in p)})')
    for x in p:
        print(f'  {x[2]} · {x[3][:45]}  ←  « {x[4][:55]} » [{x[5]}]'
              + (f'  + drapeaux : {", ".join(x[7])}' if x[7] else '')
              + (f'  (conservés : {", ".join(x[8])})' if x[8] else ''))
    print(f'Produits du scan corrigés : {len(c)} (composition modifiée : {sum(x[6] for x in c)})')
    if ecrire:
        wb.save(XLSX)
        print('data/produits.xlsx enregistré. Relancer : python3 tools/build_data.py')
    else:
        print('Essai seulement : rien n’a été écrit (ajouter --ecrire pour appliquer).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
