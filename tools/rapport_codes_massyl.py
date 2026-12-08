#!/usr/bin/env python3
"""Fichier à transmettre à Massyl : fiches dont le code-barres est faux (même code sur plusieurs fiches).

Lit data/SKIN_MATCH_CATALOGUE_UNIFIE.xlsx (relancer d'abord tools/fusion_catalogue.py)
et data/codes_barres_massyl_web.tsv (codes retrouvés sur le web, avec fiabilité et sources).
Usage : python3 tools/rapport_codes_massyl.py   → data/MASSYL_codes_barres_a_corriger.xlsx
"""
import os, re
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
ORDRE = {'sûr': 0, 'probable': 1, 'à vérifier': 2}


def main():
    sh = load_workbook(os.path.join(ROOT, 'data', 'SKIN_MATCH_CATALOGUE_UNIFIE.xlsx'), read_only=True)['Catalogue']
    r = list(sh.iter_rows(values_only=True)); h = r[0]
    part = [d for d in (dict(zip(h, x)) for x in r[1:]) if 'porté par' in str(d.get('Alerte') or '')]
    web = {}
    for l in open(os.path.join(ROOT, 'data', 'codes_barres_massyl_web.tsv'), encoding='utf-8').read().splitlines()[1:]:
        i, code, fiab, src = (l.split('\t') + [''] * 4)[:4]
        web[i] = (code, fiab, src)
    faux = lambda d: re.search(r'Code-barres (\S+)', d['Alerte']).group(1)

    lignes = []
    for d in part:
        i = d['ID produit']; code = d.get('Code-barres proposé (à confirmer)') or ''
        if i in web:
            fiab, src = web[i][1], web[i][2]
        elif code:
            fiab, src = 'à vérifier', 'liste parapharmacie, rapprochement par nom : ' + \
                (d.get('Libellé parapharmacie') or '').replace(' (proposé)', '')
        else:
            fiab, src = 'introuvable', ''
        lignes.append([i, d['Marque'], d['Nom officiel'], faux(d), int(re.search(r'porté par (\d+)', d['Alerte']).group(1)),
                       code, fiab, src, ''])
    lignes.sort(key=lambda l: (ORDRE.get(l[6], 3), l[0]))

    wb = Workbook(); ws = wb.active; ws.title = 'Codes-barres à corriger'
    ws.append(['ID produit', 'Marque', 'Nom officiel', 'Code-barres actuel (faux, partagé)', 'Nb fiches avec ce code',
               'Code-barres trouvé', 'Fiabilité', 'Sources', 'Correct ? (OUI / NON)'])
    couleur = {'sûr': 'E3F2E1', 'probable': 'FFF6DA', 'à vérifier': 'FDE7D9', 'introuvable': 'EEEEEE'}
    for l in lignes:
        ws.append(l)
        ws.cell(ws.max_row, 7).fill = PatternFill('solid', fgColor=couleur.get(l[6], 'FFFFFF'))
    dv = DataValidation(type='list', formula1='"OUI,NON"', allow_blank=True); ws.add_data_validation(dv); dv.add('I2:I500')
    for c in ws[1]:
        c.font = Font(bold=True); c.fill = PatternFill('solid', fgColor='F6E9E6'); c.alignment = Alignment(wrap_text=True, vertical='top')
    for col, w in zip('ABCDEFGHI', [13, 10, 55, 18, 9, 17, 12, 70, 13]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = 'A2'; ws.auto_filter.ref = ws.dimensions

    n = lambda f: sum(1 for l in lignes if l[6] == f)
    a = wb.create_sheet('À lire', 0)
    for t in [
        'Fiches dont le code-barres est faux : le même code a été attribué à plusieurs produits différents.',
        '',
        f'{len(lignes)} fiches concernées ({sum(l[1] == "Eucerin" for l in lignes)} Eucerin, {sum(l[1] == "Vichy" for l in lignes)} Vichy), '
        f'sur {len(set(l[3] for l in lignes))} codes-barres.',
        "Cause probable : l'outil de collecte reprend le code-barres d'une page de gamme (ou du premier produit) pour tous les produits de la gamme.",
        'Pour 5 de ces codes, une seule des fiches est la bonne : elle retrouve son code ci-dessous, les autres en reçoivent un nouveau.',
        '',
        'Colonne Fiabilité :',
        f'  sûr ({n("sûr")}) : au moins deux sources concordantes (Vidal, pharmacies en ligne, liste parapharmacie), même format.',
        f'  probable ({n("probable")}) : une source sérieuse (souvent Vidal ou Redcare), ou plusieurs avec un doute sur le format.',
        f'  à vérifier ({n("à vérifier")}) : sources en désaccord ou rapprochement par nom seulement.',
        f'  introuvable ({n("introuvable")}) : aucun code publié (format absent en France, produit récent).',
        "Vérifier sur l'emballage ou la fiche officielle, puis mettre OUI ou NON en colonne I. Format à respecter : celui de l'URL de la fiche.",
        '',
        "Pour le prochain lot : un même code-barres ne doit jamais apparaître sur deux fiches de noms différents (contrôle à ajouter à l'outil).",
        'Doublon repéré : PRD-000560 (« Lait hydratant intense 10 % 200 ml ») est le même produit que PRD-000557 (Émollient 10 % 250 ml).',
    ]:
        a.append([t])
    a.column_dimensions['A'].width = 130; a['A1'].font = Font(bold=True, size=12)
    sortie = os.path.join(ROOT, 'data', 'MASSYL_codes_barres_a_corriger.xlsx')
    wb.save(sortie)
    print(f'{sortie} : {len(lignes)} fiches · sûr {n("sûr")} · probable {n("probable")} · à vérifier {n("à vérifier")} · introuvable {n("introuvable")}')


if __name__ == '__main__':
    main()
