#!/usr/bin/env python3
"""Analyse d'une liste INCI : allergènes, parfum, huiles essentielles, alcool, conservateurs,
actifs, précautions, grossesse, pays du code-barres.

Les allergènes parfumants et les substances interdites sont lus dans l'app elle-même
(src/skinmatch.html : ANNEXE_III_2026, INTERDITS_UE), pour que le catalogue et les filtres
de l'app disent exactement la même chose.

Utilisé par fusion_catalogue.py : seules les cases vides sont remplies (une analyse déjà
présente dans une fiche n'est jamais écrasée).
"""
import os, re, unicodedata

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


def norm(x):
    x = unicodedata.normalize('NFD', str(x).lower())
    x = ''.join(c for c in x if unicodedata.category(c) != 'Mn')
    x = re.sub(r'\([^)]*\)', ' ', x)
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9\- ]', ' ', x)).strip()


def _liste_app(nom):
    """Lit une liste [{l:"…", v:["…"]}] de l'app."""
    h = open(os.path.join(ROOT, 'src', 'skinmatch.html'), encoding='utf-8').read()
    bloc = re.search(r'var ' + nom + r' = \[(.*?)\n\];', h, re.S).group(1)
    return [(m.group(1), re.findall(r'"([^"]+)"', m.group(2)))
            for m in re.finditer(r'\{\s*l:"([^"]+)",\s*v:\[([^\]]*)\]', bloc)]


ALLERGENES = _liste_app('ANNEXE_III_2026')
INTERDITS = _liste_app('INTERDITS_UE')

CONSERVATEURS = [
    'phenoxyethanol', 'methylparaben', 'ethylparaben', 'propylparaben', 'butylparaben', 'isobutylparaben',
    'sodium methylparaben', 'sodium benzoate', 'benzoic acid', 'potassium sorbate', 'sorbic acid',
    'dehydroacetic acid', 'sodium dehydroacetate', 'chlorphenesin', 'methylisothiazolinone',
    'methylchloroisothiazolinone', 'benzyl alcohol', 'dmdm hydantoin', 'imidazolidinyl urea',
    'diazolidinyl urea', 'sodium hydroxymethylglycinate', '2-bromo-2-nitropropane-1 3-diol', 'triclosan',
    'chlorhexidine', 'benzalkonium chloride', 'iodopropynyl butylcarbamate', 'quaternium-15',
    'formaldehyde', 'benzethonium chloride', 'phenethyl alcohol', 'sodium anisate', 'sodium levulinate',
    'levulinic acid', 'anisic acid', 'piroctone olamine', 'hexamidine', 'methylchloroisothiazolinone']
ACTIFS = [
    'niacinamide', 'sodium hyaluronate', 'hyaluronic acid', 'hydrolyzed hyaluronic acid', 'retinol',
    'retinal', 'retinyl palmitate', 'retinyl retinoate', 'hydroxypinacolone retinoate', 'ascorbic acid',
    'ascorbyl glucoside', 'sodium ascorbyl phosphate', 'magnesium ascorbyl phosphate',
    '3-o-ethyl ascorbic acid', 'ascorbyl tetraisopalmitate', 'salicylic acid', 'glycolic acid',
    'lactic acid', 'mandelic acid', 'gluconolactone', 'lactobionic acid', 'azelaic acid', 'panthenol',
    'allantoin', 'urea', 'squalane', 'bakuchiol', 'tocopherol', 'ceramide np', 'ceramide ap',
    'ceramide eop', 'madecassoside', 'centella asiatica', 'zinc pca', 'zinc oxide', 'titanium dioxide',
    'caffeine', 'adenosine', 'tranexamic acid', 'alpha-arbutin', 'arbutin', 'resveratrol',
    'palmitoyl tripeptide', 'palmitoyl pentapeptide', 'acetyl hexapeptide', 'copper tripeptide',
    'peptide', 'collagen', 'thermal water', 'thermal spring water', 'dexpanthenol', 'bisabolol',
    'glycerin', 'shea butter', 'butyrospermum parkii']
ACIDES = ['salicylic acid', 'glycolic acid', 'lactic acid', 'mandelic acid', 'gluconolactone',
          'lactobionic acid', 'malic acid', 'tartaric acid', 'azelaic acid', 'capryloyl salicylic acid',
          'betaine salicylate', 'phytic acid', 'pyruvic acid']
RETINOIDES = ['retinol', 'retinal', 'retinaldehyde', 'retinyl', 'hydroxypinacolone retinoate',
              'tretinoin', 'adapalene']
SULFATES = ['sodium lauryl sulfate', 'sodium laureth sulfate', 'ammonium lauryl sulfate',
            'ammonium laureth sulfate', 'sodium coco-sulfate', 'sodium coco sulfate']
# huiles essentielles : genres botaniques dont l'« oil » est une essence (pas une huile végétale)
GENRES_HE = ['lavandula', 'citrus', 'mentha', 'eucalyptus', 'rosmarinus', 'melaleuca', 'cymbopogon',
             'pelargonium', 'cananga', 'santalum', 'pogostemon', 'cedrus', 'juniperus', 'cupressus',
             'thymus', 'origanum', 'salvia', 'eugenia', 'syzygium', 'cinnamomum', 'pinus', 'abies',
             'boswellia', 'commiphora', 'vetiveria', 'chrysopogon', 'litsea', 'ravensara', 'cistus',
             'helichrysum', 'matricaria', 'chamomilla', 'anthemis', 'ocimum', 'leptospermum',
             'rosa damascena flower oil', 'jasminum', 'aniba', 'myrtus', 'laurus', 'daucus carota seed oil',
             'coriandrum', 'foeniculum', 'illicium', 'zingiber', 'elettaria', 'piper nigrum', 'cuminum']
PAS_HE = ['seed oil', 'kernel oil', 'fruit oil', 'nut oil', 'germ oil', 'butter']

# préfixes GS1 (3 premiers chiffres du code-barres EAN-13) → pays de l'organisation qui a attribué le code
GS1 = [(0, 139, 'États-Unis / Canada'), (300, 379, 'France'), (380, 380, 'Bulgarie'), (383, 383, 'Slovénie'),
       (385, 385, 'Croatie'), (387, 387, 'Bosnie-Herzégovine'), (389, 389, 'Monténégro'),
       (400, 440, 'Allemagne'), (450, 459, 'Japon'), (460, 469, 'Russie'), (470, 470, 'Kirghizistan'),
       (471, 471, 'Taïwan'), (474, 474, 'Estonie'), (475, 475, 'Lettonie'), (476, 476, 'Azerbaïdjan'),
       (477, 477, 'Lituanie'), (478, 478, 'Ouzbékistan'), (479, 479, 'Sri Lanka'), (480, 480, 'Philippines'),
       (481, 481, 'Biélorussie'), (482, 482, 'Ukraine'), (484, 484, 'Moldavie'), (485, 485, 'Arménie'),
       (486, 486, 'Géorgie'), (487, 487, 'Kazakhstan'), (489, 489, 'Hong Kong'), (490, 499, 'Japon'),
       (500, 509, 'Royaume-Uni'), (520, 521, 'Grèce'), (528, 528, 'Liban'), (529, 529, 'Chypre'),
       (530, 530, 'Albanie'), (531, 531, 'Macédoine du Nord'), (535, 535, 'Malte'), (539, 539, 'Irlande'),
       (540, 549, 'Belgique / Luxembourg'), (560, 560, 'Portugal'), (569, 569, 'Islande'),
       (570, 579, 'Danemark'), (590, 590, 'Pologne'), (594, 594, 'Roumanie'), (599, 599, 'Hongrie'),
       (600, 601, 'Afrique du Sud'), (603, 603, 'Ghana'), (608, 608, 'Bahreïn'), (609, 609, 'Maurice'),
       (611, 611, 'Maroc'), (613, 613, 'Algérie'), (615, 615, 'Nigeria'), (616, 616, 'Kenya'),
       (619, 619, 'Tunisie'), (621, 621, 'Syrie'), (622, 622, 'Égypte'), (625, 625, 'Jordanie'),
       (626, 626, 'Iran'), (627, 627, 'Koweït'), (628, 628, 'Arabie saoudite'), (629, 629, 'Émirats arabes unis'),
       (640, 649, 'Finlande'), (690, 699, 'Chine'), (700, 709, 'Norvège'), (729, 729, 'Israël'),
       (730, 739, 'Suède'), (740, 745, 'Amérique centrale'), (750, 750, 'Mexique'), (754, 755, 'Canada'),
       (759, 759, 'Venezuela'), (760, 769, 'Suisse'), (770, 771, 'Colombie'), (773, 773, 'Uruguay'),
       (775, 775, 'Pérou'), (778, 779, 'Argentine'), (780, 780, 'Chili'), (784, 784, 'Paraguay'),
       (786, 786, 'Équateur'), (789, 790, 'Brésil'), (800, 839, 'Italie'), (840, 849, 'Espagne'),
       (850, 850, 'Cuba'), (858, 858, 'Slovaquie'), (859, 859, 'République tchèque'), (860, 860, 'Serbie'),
       (865, 865, 'Mongolie'), (867, 867, 'Corée du Nord'), (868, 869, 'Turquie'), (870, 879, 'Pays-Bas'),
       (880, 880, 'Corée du Sud'), (884, 884, 'Cambodge'), (885, 885, 'Thaïlande'), (888, 888, 'Singapour'),
       (890, 890, 'Inde'), (893, 893, 'Viêt Nam'), (896, 896, 'Pakistan'), (899, 899, 'Indonésie'),
       (900, 919, 'Autriche'), (930, 939, 'Australie'), (940, 949, 'Nouvelle-Zélande'),
       (955, 955, 'Malaisie'), (958, 958, 'Macao')]


def pays_code(ean):
    e = re.sub(r'\D', '', str(ean or ''))
    if not e:
        return ''
    e = e.zfill(13)[-13:]
    p = int(e[:3])
    if 200 <= p <= 299:
        return 'Code interne au magasin'
    for a, b, n in GS1:
        if a <= p <= b:
            return n
    return ''


def _ingredients(inci):
    return [t for t in (norm(x) for x in re.split(r'[,;\n•·]+|\.\s+|\s[-–]\s', inci or '')) if len(t) > 1]


def _a(tok, mot):
    return re.search(r'(?<![a-z0-9])' + re.escape(mot) + r'(?![a-z0-9])', tok) is not None


def analyser(inci):
    """Renvoie {colonne: valeur} pour une liste INCI non vide."""
    ing = _ingredients(inci)
    if not ing:
        return {}
    tout = ' , '.join(ing)
    allerg = []
    for l, v in ALLERGENES:
        if any(norm(x) in t for t in ing for x in v) and l not in allerg:
            allerg.append(l)
    interdits = [l for l, v in INTERDITS if any(norm(x) in t for t in ing for x in v)]
    parfum = any(_a(t, 'parfum') or _a(t, 'fragrance') or t == 'aroma' or t.startswith('aroma ') for t in ing)
    he = [t for t in ing if ('essential oil' in t or 'huile essentielle' in t) or
          (' oil' in t + ' ' and any(g in t for g in GENRES_HE) and not any(x in t for x in PAS_HE))]
    alcool = any(re.search(r'alcohol denat|alcool denat|sd alcohol|denatured alcohol', t) or t in ('alcohol', 'alcool', 'ethanol')
                 for t in ing)
    cons = []
    for c in CONSERVATEURS:
        if any(_a(t, c) for t in ing) and c not in cons:
            cons.append(c)
    actifs = [a for a in ACTIFS if any(_a(t, a) for t in ing)]
    acides = [a for a in ACIDES if any(_a(t, a) for t in ing)]
    retino = [r for r in RETINOIDES if any(r in t for t in ing)]
    vitc = any(t in ('ascorbic acid', 'l-ascorbic acid') for t in ing)
    hydroq = any('hydroquinone' in t for t in ing)
    sulf = [x for x in SULFATES if any(_a(t, x) for t in ing)]

    prec = []
    if acides:
        prec.append('Acides exfoliants (AHA/BHA/PHA)')
    if vitc:
        prec.append('Vitamine C pure')
    if retino:
        prec.append('Rétinoïde')
    if hydroq:
        prec.append('Hydroquinone')

    autres = [c.upper() + ' [Conservateur]' for c in cons]
    if parfum:
        autres.append('PARFUM / FRAGRANCE [Parfum]')
    if alcool:
        autres.append('ALCOHOL DENAT. [Alcool]')
    autres += [x.upper() + ' [Sulfate]' for x in sulf]
    autres += [l + ' [Interdit UE]' for l in interdits]

    sensible = []
    if acides or retino:
        sensible.append('contient actifs exfoliants/rétinoïde')
    if alcool:
        sensible.append('contient alcool dénaturé')
    if parfum or allerg:
        sensible.append('contient parfum ou allergènes parfumants')
    if he:
        sensible.append('contient huiles essentielles')

    grossesse = []
    if retino:
        grossesse.append('Rétinol / rétinoïdes')
    if hydroq:
        grossesse.append('Hydroquinone')
    if 'salicylic acid' in acides:
        grossesse.append('Acide salicylique (vérifier la dose)')
    if he:
        grossesse.append('Huiles essentielles')

    return {
        'Ingrédients actifs identifiés': '; '.join(a.upper() for a in actifs) or 'Aucun actif repéré dans la liste',
        'Allergènes parfumants identifiés': '; '.join(allerg) or "Aucun identifié dans l'INCI",
        'Autres substances à surveiller': '; '.join(autres) or 'Aucune relevée',
        'Parfum': 'Oui' if parfum else 'Non',
        'Huiles essentielles': 'Oui' if he else 'Non',
        'Alcool dénaturé': 'Oui' if alcool else 'Non',
        'Conservateurs identifiés': '; '.join(c.upper() for c in cons) or 'Aucun identifié',
        'Actifs nécessitant des précautions': '; '.join(prec) or 'Aucun actif à précaution particulière identifié',
        'Compatibilité peau sensible (indicatif, déduit)':
            ('À évaluer : ' + ', '.join(sensible)) if sensible else
            "Pas d'élément défavorable identifié dans l'INCI (n'est pas une garantie de tolérance)",
        'Grossesse / allaitement : actifs déconseillés (déduit)':
            '; '.join(grossesse) or 'Aucun actif déconseillé identifié dans l\'INCI',
        'Substances interdites dans l\'UE': '; '.join(interdits),
    }


if __name__ == '__main__':
    import sys
    for k, v in analyser(sys.argv[1] if len(sys.argv) > 1 else
                         'Aqua, Glycerin, Alcohol Denat., Parfum, Limonene, Linalool, Salicylic Acid, '
                         'Retinol, Phenoxyethanol, Lavandula Angustifolia Oil, Helianthus Annuus Seed Oil').items():
        print(f'{k} : {v}')
    print(pays_code('3337875909280'), '|', pays_code('8710604763189'))


# ── Contrôle qu'un texte relevé sur une page est bien une liste d'ingrédients ──
# (et pas une description, un mode d'emploi, une liste coupée par « … » ou le contenu d'un coffret)
_PROSE = re.compile(r"(?i)\b(visage|cuir chevelu|nourrissons?|enfants?|adultes?|appliquer|application|utilisation|"
                    r"exposition|pollens?|biod[ée]gradable|adapt[ée]e?s?|peaux? (?:s[èe]ches?|sensibles?|irrit[ée]es?|grasses?)|"
                    r"zones? intimes?|se r[ée]f[ée]rer|voir (?:la|l')|liste (?:compl[èe]te|sur)|emballage|packaging|"
                    r"r[ée]sultats?|test[ée]e? sous|efficacit[ée]|texture|parfum d[ée]licat|"
                    r"è composto|contiene|ideale per|indicato|uso|applicare|pelle|"
                    r"apply|suitable|skin type|directions)\b")
_VOLUME = re.compile(r"(?i)\b\d+(?:[.,]\d+)?\s?(?:ml|g|gr)\b")


_PHRASE = re.compile(r"(?i)\b(cette|cet|ces|est|sont|a été|ont été|figure|lisez|liste|reste|selon|merci|"
                     r"conditionnement|contient|composition|ingr[ée]dients?|the|this|is|are|may|please)\b")


def nettoie_inci(t):
    """Liste INCI débarrassée d'une phrase ajoutée par le site à la fin (« Cette liste… », « Lisez l'emballage… »),
    ou '' si le texte n'est pas une vraie liste INCI complète."""
    t = (t or '').strip()
    # titre repris en tête de liste (« Ingrédients (INCI), Helianthus… », « Composition (INCI) : … »)
    t = re.sub(r"(?i)^(?:ingr[ée]dients?|composition|inci)(?:\s*\(inci\))?\s*[:,.]\s*", '', t)
    # mention légale de fin de liste COMPLÈTE (« Nos formules pouvant évoluer, reportez-vous aussi à l'emballage… »),
    # précédée parfois du code formule « [V2504A] » : on la retire (≠ « La liste complète figure sur l'emballage »)
    t = re.sub(r"(?is)[\s,.;]*(\[[A-Z0-9/.-]{3,12}\])?\s*\*?\s*(nos formules|les formules|formules? susceptibles?|"
               r"liste d.ingr[ée]dients susceptible|les listes d.ingr[ée]dients|please refer|"
               r"ingredients? (?:list )?(?:are|is) subject|our formulas?)\b.*$", '', t).strip()
    # phrase finale du site : après le dernier ingrédient, « . » puis une phrase (≥ 5 mots, mots courants)
    m = re.search(r'\.\s+(?=[A-ZÀ-Ü][^,;]{25,}$)', t)
    if m:
        queue = t[m.end():]
        if len(queue.split()) >= 5 and _PHRASE.search(queue):
            if len(_VOLUME.findall(queue)) >= 2:
                return ''                              # « Conditionnement : crème 200 ml, crème 75 ml… » : un coffret
            t = t[:m.start()].strip()
    # texte de la fiche collé après la liste (« … Tocopherol. Tube de 50 ml », « Flacon pompe », « Sans paraben »)
    t = re.sub(r"(?is)[\s,.;]*\b(?:(?:tube|flacon|pot)\s+(?:de\b|pompe|airless|\d)|sans parab[eè]nes?\b|contenance\b).*$", '', t).strip()
    # liste qui commence par une phrase de la fiche (« eau claire, Une à deux utilisations par semaine… ») : écartée
    tete = ' '.join(re.split(r'[,;•·⚫]|\.\s', t)[:2])[:120]
    if _PROSE.search(tete) or re.search(r"(?i)\b(une|par|recommand[ée]e?s?|semaine|vous|votre)\b|^(?:de|du|des|d')\s|^d'|^actifs? cl", tete):
        return ''
    return t if inci_valide(t) else ''


def inci_valide(t):
    """True si le texte ressemble à une vraie liste INCI complète (sinon : on ne la prend pas)."""
    t = (t or '').strip()
    if not t or re.search(r'(\.\.\.|…)\s*$', t) or re.search(r'(\.\.\.|…)\s*[,;]', t):
        return False                                   # liste coupée par le site
    items = [x.strip() for x in re.split(r'[,;•·]|\s[-–]\s|\s\.\s|\.\s+(?=[A-Za-z])', t) if x.strip()]
    if len(items) < 5:
        return False
    if re.search(r"(?i)se r[ée]f[ée]rer|voir (?:la|l')? ?(?:liste|emballage|étui|boîte)|sur l'emballage|sur la boîte|liste compl[èe]te|lisez l'emballage", t):
        return False                                   # renvoi vers l'emballage : liste incomplète
    if len(_PROSE.findall(t)) >= 2:
        return False                                   # description / mode d'emploi
    if len(_VOLUME.findall(t)) >= 2:
        return False                                   # contenu d'un coffret (« Baume 15g, Crème 50ml… »)
    longs = sum(1 for x in items if len(re.sub(r'\([^)]*\)', '', x).split('/')[0].split()) > 7)
    if longs / len(items) > 0.25:
        return False                                   # des phrases, pas des noms d'ingrédients
    return True
