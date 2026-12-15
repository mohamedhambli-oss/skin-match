#!/usr/bin/env python3
"""Statut de commercialisation des produits d'après VIDAL (fiches parapharmacie publiques).

Chaque fiche VIDAL liste ses présentations avec leur code EAN (ou « Code 13 ») et leur statut :
« Commercialisé » ou « Supprimé » (avec « Arrêt de commercialisation (date) » en tête de fiche).

  python3 tools/statut_vidal.py lire <liste d'URL> <sortie.jsonl>     # reprend là où il s'est arrêté
  python3 tools/statut_vidal.py export <sortie.jsonl> [...]             # → data/statut_vidal.tsv

robots.txt de vidal.fr : les fiches /parapharmacie/*.html sont autorisées ; 1,5 s entre deux pages.
"""
import html, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collecte_marques import lire

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def analyse(page):
    t = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' | ', page)))
    t = re.sub(r'(\s*\|\s*)+', ' | ', t.replace('\xa0', ' '))
    arret = re.search(r'Arrêt de commercialisation(?: \|)? \((\d{2}/\d{2}/\d{4})\)', t)
    i = t.find('Données administratives')
    bloc = t[i:t.find('Espace produit', i)] if i >= 0 else ''
    pres = []
    # « <libellé> | Commercialisé|Supprimé | … Code EAN | 3338… » ou « Code 13 | 3401… »
    for m in re.finditer(r'\| ([^|]{3,120}) \| (Commercialisé|Supprimé|Non commercialisé)[^|]*\|(.*?)(?=\| [^|]{3,120} \| (?:Commercialisé|Supprimé|Non commercialisé)|$)', bloc):
        eans = re.findall(r'Code (?:EAN|13) \| (\d{8,14})', m.group(3))
        pres.append({'libelle': m.group(1).strip(), 'statut': m.group(2), 'ean': eans})
    return {'arret': arret.group(1) if arret else '', 'presentations': pres}


def crawl(liste, out):
    faits = set()
    if os.path.exists(out):
        faits = {json.loads(l)['url'] for l in open(out) if l.endswith('\n')}
    urls = [u for u in open(liste).read().split() if u not in faits]
    with open(out, 'a') as f:
        for k, u in enumerate(urls):
            try:
                p = lire(u)
            except Exception as e:
                p = ''
                print('erreur', u, e, file=sys.stderr)
            d = {'url': u, **analyse(p or '')}
            f.write(json.dumps(d, ensure_ascii=False) + '\n')
            f.flush()
            if k % 200 == 0:
                print(k, '/', len(urls), file=sys.stderr, flush=True)
            time.sleep(float(os.environ.get('DELAI', 1.5)))


def export(*fichiers):
    statut = {}
    for fi in fichiers:
        for l in open(fi):
            if not l.endswith('\n'):
                continue
            d = json.loads(l)
            for p in d['presentations']:
                for e in p['ean']:
                    statut[e.zfill(13)] = (p['statut'], d['arret'] if p['statut'] != 'Commercialisé' else '', p['libelle'], d['url'])
    with open(os.path.join(ROOT, 'data', 'statut_vidal.tsv'), 'w', encoding='utf-8') as f:
        f.write('Code-barres\tStatut VIDAL\tArrêt de commercialisation\tPrésentation\tPage\n')
        for e, v in sorted(statut.items()):
            f.write('\t'.join([e, *v]) + '\n')
    print(len(statut), 'codes-barres avec un statut VIDAL')


if __name__ == '__main__':
    {'lire': crawl, 'export': export}[sys.argv[1]](*sys.argv[2:])
