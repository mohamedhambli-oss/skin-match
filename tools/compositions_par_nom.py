#!/usr/bin/env python3
"""Compositions trouvées par le NOM du produit (même marque), pour les produits de la liste parapharmacie
qui n'en ont pas : pages produit lues (sites des marques et parapharmacies en ligne) et lignes du catalogue
qui ont une composition (souvent le même produit dans un autre format).

  python3 tools/compositions_par_nom.py <dossier de pages> [<dossier>…]   →  data/compositions_par_nom.tsv

Règles (toutes obligatoires) : même marque ; tous les mots du libellé retrouvés dans le nom de la source
(abréviations développées, types de peau exceptés) ; pas de contradiction de variante (jour/nuit, SPF, teinté,
solaire, coffret/duo, numéro de teinte ou d'indice…) ; si plusieurs sources sont aussi proches, elles doivent
donner la même composition. Lu par fusion_catalogue.py (statut « COMPOSITION RAPPROCHÉE PAR LE NOM »).
"""
import sys,os,glob,json,re,collections,random
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import openpyxl
from preparer_validation import plat,cle_marque,proche
from analyse_inci import nettoie_inci
from fusion_catalogue import compatible
from codes_barres_par_composition import ingr,ressemblance,controles
DOSSIERS=sys.argv[1:]
ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')
PAR_NOM='COMPOSITION RAPPROCHÉE PAR LE NOM'
AB={'cr':'creme','crm':'creme','lt':'lait','spr':'spray','nett':'nettoyant','net':'nettoyant','vis':'visage','dmq':'demaquillant',
'masq':'masque','msq':'masque','ser':'serum','hle':'huile','hui':'huile','baum':'baume','lev':'levres','yx':'yeux','corp':'corps',
'micel':'micellaire','micell':'micellaire','hyd':'hydratant','hydra':'hydratant','apais':'apaisant','ric':'riche','leg':'legere',
'sol':'solaire','prot':'protection','gom':'gommage','gomm':'gommage','dche':'douche','dch':'douche','shp':'shampooing','cont':'contour',
'reg':'regard','fl':'','tb':'','pot':'','flac':'','emuls':'emulsion','emul':'emulsion','conc':'concentre','reparat':'reparateur',
'rep':'reparateur','nuit':'nuit','jr':'jour','j':'jour','n':'nuit','mat':'matifiant','ant':'anti','a':'anti','lot':'lotion','lav':'lavant','repar':'reparateur','px':'peaux','pl':'','eau':'eau'}
VIDES=set('de du des la le les et au aux pour peau peaux ml fl tb pot tube flacon x avec sans en the of and a l d un une g gr mg ref new nouveau offre format prix'.split())
GAMMES=[(r'\brdm\b','reve de miel'),(r'\bpur t\b','purete thermale'),(r'\bcapital s\b','capital soleil'),(r'\bip\s*(\d)',r'spf\1'),(r'\bpns\b','peaux normales sensibles')]
def mots(t,marque=''):
    t=plat(t)
    for a,b in GAMMES: t=re.sub(a,b,t)
    mq=set(re.findall(r'[a-z0-9]+',plat(marque)))
    out=[]
    for w in re.findall(r'[a-z0-9+]+',plat(t)):
        w=AB.get(w,w)
        if not w or w in VIDES or w in mq or re.fullmatch(r'\d+(ml|g|gr|mg|l|x)?',w) or len(w)<2: continue
        out.append(w)
    return out
TYPES=set('creme lait gel huile serum masque baume spray mousse lotion eau stick fluide emulsion shampooing savon gommage mascara toner cleanser tonique nettoyant demaquillant poudre compact fond crayon gelee brume concentre patch roll'.split())
KIT=set('trio duo coffret kit set routine'.split())
def proche(a,b):
    if a==b: return True
    k=min(len(a),len(b))
    return k>=4 and (a.startswith(b) or b.startswith(a))
def kit(t):
    t=plat(t); return bool(re.search(r'\+\s*(mini|cr|creme|gel|lait|eau|tb|offert|\d)|\d\s*[x*]\s*\d|\b(duo|trio|coffret|kit|set)\b',t))
def nums(t):
    t=plat(t)
    return {n for n in re.findall(r'(?<![\d.,])(\d+(?:[.,]\d+)?)(?![\d.,])(?!\s*(?:ml|m\b|g\b|gr|l\b|x|%|cl|mg|fl|ml1))',t)}
def couvre(a,b):  # part des mots de a retrouvés dans b
    return sum(any(proche(x,y) for y in b) for x in a)/len(a) if a else 0
wb=openpyxl.load_workbook(os.path.join(ROOT,'data','SKIN_MATCH_CATALOGUE_UNIFIE.xlsx'),read_only=True)['Catalogue'];r=wb.iter_rows(values_only=True);h=list(next(r));rows=list(r)
c={k:h.index(k) for k in h};CI=c['Liste INCI complète (ordre officiel)']
SITE={'www.ahava.com':'Ahava','fr.caudalie.com':'Caudalie','fr.lierac.com':'Lierac','www.lierac.com':'Lierac','fr.nuxe.com':'Nuxe','www.bioderma.fr':'Bioderma','www.cattier-paris.com':'Cattier','www.clarins.fr':'Clarins','www.eau-thermale-avene.fr':'Avene','www.klorane.com':'Klorane','www.korres.com':'Korres','www.neutrogena.fr':'Neutrogena','www.sanoflore.fr':'Sanoflore','www.uriage.com':'Uriage','www.vichy.fr':'Vichy','www.sisley-paris.com':'Sisley','www.weleda.fr':'Weleda','www.weleda.be':'Weleda','www.weleda.ch':'Weleda','int.filorga.com':'Filorga','patyka.com':'Patyka','www.orlane.com':'Orlane','www.avril-beaute.fr':'Avril'}
DESC=set('sensible sensibles sensib sens seche seches sech normale normales mixte mixtes grasse grasses tous types peaux bio visage'.split())
src=[]  # (nom, inci, origine)
for x in rows:
    if x[CI] and len(ingr(x[CI]))>=5 and 'Open Beauty' not in str(x[c['Source INCI']] or '') and x[c['Statut qualité']]!=PAR_NOM:
        src.append((f"{x[c['Marque']] or ''} {x[c['Libellé parapharmacie']] or x[c['Nom officiel']] or ''}",x[CI],'catalogue '+str(x[c['ID produit']])))
for f in [f for d in DOSSIERS for f in glob.glob(os.path.join(d,'out_*.jsonl'))]:
    s=f.split('out_')[1][:-6]
    for l in open(f):
        if not l.endswith('\n'): continue  # ligne en cours d'écriture
        d=json.loads(l)
        inc=nettoie_inci(d.get('inci') or '')   # description, liste coupée, coffret → écarté
        if inc and len(ingr(inc))>=5:
            pre=SITE.get(s,'')
            if s=='www.beautysuccess.fr':   # le nom de la page n'a pas la marque : elle est dans l'adresse
                pre=re.sub(r'^(soin|solaire|corps|bain)-|-[0-9a-z]{9,10}$','',d['url'].rsplit('/',1)[1]).replace('-',' ')
            src.append((pre+' '+d.get('nom',''),inc,d['url']))
par=collections.defaultdict(list)
for i,(n,_,_) in enumerate(src):
    for w in set(re.findall(r'[a-z0-9]{3,}',plat(n))): par[w].append(i)
I={}
res=[];stats=collections.Counter()
cibles=[x for x in rows if x[c['Origine']]=='Liste parapharmacie' and (not x[CI] or x[c['Statut qualité']]==PAR_NOM)]
for x in cibles:
    lib=x[c['Libellé parapharmacie']] or x[c['Nom officiel']] or ''
    mq=cle_marque(x[c['Marque']] or (lib.split() or [''])[0])
    mm=re.findall(r'[a-z0-9]{3,}',mq)
    if not mm: stats['sans marque']+=1;continue
    cand=set(par.get(mm[0],[]))
    for w in mm[1:]: cand&=set(par.get(w,[]))
    pm=mots(lib,x[c['Marque']] or '')
    if len(pm)<2: stats['libellé trop court']+=1;continue
    bons=[]
    for i in cand:
        n,inci,o=src[i]
        sm=mots(n,x[c['Marque']] or '')
        if not sm: continue
        pf=[w for w in pm if len(w)>2 and not any(proche(w,z) for z in DESC)] or pm
        a=couvre(pf,sm); b=couvre(sm,pm)
        if any(not any(proche(w,y) for y in sm) for w in pm if len(w)>3 and not any(proche(w,z) for z in DESC)) or a<0.85 or b<0.7: continue
        if kit(n)!=kit(lib): continue
        sol=lambda t: bool(re.search(r'\b(uv|spf|ip)\b|\d\s*\+|solaire|sun\b',plat(t)))
        if sol(n)!=sol(lib): continue
        if o.startswith('catalogue') and any(not any(proche(w,y) for y in pm) for w in sm if len(w)>3): continue
        ta,tb={w for w in pm if w in TYPES},{w for w in sm if w in TYPES}
        if ta^tb and not (ta and tb and ta&tb and len(ta^tb)==0): 
            if any(not any(proche(w,y) for y in sm) for w in ta) or any(not any(proche(w,y) for y in pm) for w in tb): continue
        if (set(sm)&KIT)!=(set(pm)&KIT): continue
        na,nb=nums(lib),nums(n)
        if na and nb and na!=nb: continue
        if na and not nb and any(len(v)>=2 for v in na): continue
        if not compatible(n,lib) or not compatible(lib,n) or controles(lib,n,'',None): continue
        bons.append((a+b,i))
    if not bons: stats['aucun']+=1;continue
    bons.sort(reverse=True);top=[i for s_,i in bons if s_>=bons[0][0]-0.05]
    for i in top: I.setdefault(i,ingr(src[i][1]))
    # toutes les meilleures sources doivent donner la même composition
    if any(ressemblance(I[top[0]],I[j])<0.9 for j in top[1:]): stats['sources en désaccord']+=1;continue
    stats['trouvé']+=1
    res.append((x[c['ID produit']],x[c['Marque']],lib,src[top[0]][0],src[top[0]][2],round(bons[0][0],2),len(top),src[top[0]][1]))
print(stats)
with open(os.path.join(ROOT,'data','compositions_par_nom.tsv'),'w',encoding='utf-8') as f:
    f.write('ID produit\tMarque\tLibellé\tSource (nom)\tSource (page ou ligne)\tScore\tSources concordantes\tComposition\n')
    for t in res: f.write('\t'.join(str(v).replace('\t',' ').replace('\n',' ') for v in t)+'\n')
print(len(res),'compositions trouvées par le nom')
