from __future__ import annotations
import csv, json, re, unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from openpyxl import load_workbook

IP = re.compile(r'[A-Z]{4}\d{10}')
ORIGINE = 'https://inscription.mesrs-ci.net'
TELEPHONE_PROVISOIRE = '0000000000'

def texte(v):
    if v is None: return ''
    if isinstance(v, float) and v.is_integer(): return str(int(v))
    return str(v).strip()

def texte_piece(v, format_excel=''):
    """Conserve le texte de la piece, sans normalisation ni format impose."""
    if v is None: return ''
    if isinstance(v, str): return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        s=texte(v)
        if s.isdigit() and re.fullmatch(r'0+', format_excel or ''):
            return s.zfill(len(format_excel))
        return s
    return str(v)

def telephone_excel(v, format_excel=''):
    s=texte_piece(v, format_excel)
    return s if s.strip() else TELEPHONE_PROVISOIRE

def normaliser(v):
    s = unicodedata.normalize('NFKD', texte(v)).upper()
    return ' '.join(re.findall(r'[A-Z0-9]+', ''.join(c for c in s if not unicodedata.combining(c))))

def naissance(v):
    if isinstance(v, datetime): return v.date()
    if isinstance(v, date): return v
    s=texte(v)
    for fmt in ('%d/%m/%Y','%Y-%m-%d','%d-%m-%Y'):
        try: return datetime.strptime(s,fmt).date()
        except ValueError: pass
    return None

def matricule(v, largeur=0):
    s=texte(v)
    return s.zfill(largeur) if s.isdigit() else s

@dataclass
class Etudiant:
    niveau: str
    ligne: int
    matricule: str
    ip: str
    nom: str
    date: date | None
    classe: str
    mail: str
    tel: str
    cni: str = ''
    contact2: str = ''
    situation: str = ''
    decision: str = ''
    sexe: str = ''
    civilite: str = ''
    validation: str = ''
    feuille: str = ''
    @property
    def cle(self): return (self.niveau,self.matricule)

CHAMPS_COMPLEMENTS=('date','cni','contact2','situation','decision','sexe','civilite','validation')

def charger_excel(path, niveaux=None, options=None, classes=None, regles_classes=None):
    from .import_excel import importer
    return importer(path, options, niveaux, classes, regles_classes=regles_classes)[0]

def completer(etudiants, path, largeur=0):
    if not path.exists(): return
    index={};
    with path.open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f,delimiter=';'):
            key=(texte(row.get('niveau')).upper(),matricule(row.get('matricule'),largeur))
            if key in index: raise ValueError('Doublon dans complements.csv')
            index[key]=row
    for e in etudiants:
        for k in CHAMPS_COMPLEMENTS:
            raw=index.get(e.cle,{}).get(k)
            if k=='date':
                if not texte(raw): continue
                dt=naissance(raw)
                if not dt: raise ValueError(f'Date complementaire invalide : {e.niveau} ligne {e.ligne}')
                if e.date and e.date!=dt: raise ValueError(f'Conflit Excel/complements : {e.niveau} ligne {e.ligne}, date')
                e.date=dt
                continue
            # La CNI doit venir du classeur; le CSV ne peut pas combler une CNI vide.
            if k=='cni' and not e.cni.strip(): continue
            # Les deux contacts viennent exclusivement du telephone Excel.
            if k=='contact2': continue
            v=texte_piece(raw) if k=='cni' else texte(raw)
            if v.strip():
                if getattr(e,k).strip() and getattr(e,k)!=v: raise ValueError(f'Conflit Excel/complements : {e.niveau} ligne {e.ligne}, {k}')
                setattr(e,k,v)

def photo(e, folder):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',e.matricule): return None
    found=[folder / (e.matricule+'.'+ext) for ext in ('jpg','jpeg','png','JPG','JPEG','PNG') if (folder / (e.matricule+'.'+ext)).is_file()]
    # Windows est insensible a la casse.
    unique=list({str(p.resolve()).casefold():p for p in found}.values())
    if len(unique)!=1: return None
    p=unique[0]
    with p.open('rb') as f: head=f.read(8)
    if not (head.startswith(b'\xff\xd8\xff') if p.suffix.lower() in ('.jpg','.jpeg') else head==b'\x89PNG\r\n\x1a\n'): return None
    return p

def mapping(e,cfg):
    from .parcours import resoudre
    return resoudre(e.classe,cfg)

def date_obligatoire(cfg):
    """False : la date de naissance peut manquer dans Excel ; l'identite est alors controlee sur le portail (IP + nom + date du portail coherente avec l'IP)."""
    return (cfg or {}).get('controles',{}).get('date_naissance_obligatoire',True) is not False

def validation_requise(cfg):
    """False : le lancement vaut validation ; plus de OUI individuel exige."""
    return (cfg or {}).get('controles',{}).get('validation_individuelle',True) is not False

def controle_identite(e, doublons, date_requise=True):
    errors=[]
    if 'ABANDON' in e.classe: return ['ABANDON_EXCLU']
    if not re.fullmatch(r'[A-Za-z0-9_-]+',e.matricule): errors.append('MATRICULE_INVALIDE')
    if not e.nom: errors.append('NOM_ABSENT_OU_CONTRADICTOIRE')
    if e.niveau=='NON_DETERMINE': errors.append('NIVEAU_ABSENT_OU_CONTRADICTOIRE')
    if not e.classe: errors.append('CLASSE_ABSENTE')
    if not IP.fullmatch(e.ip): errors.append('IP_INVALIDE')
    if not e.date and not date_requise: pass
    elif not e.date or e.date>=date.today() or (date.today().year-e.date.year)<15: errors.append('NAISSANCE_A_CONTROLER')
    elif IP.fullmatch(e.ip) and e.ip[4:10]!=e.date.strftime('%d%m%y'): errors.append('IP_DATE_DIVERGENTE')
    if ('mat',e.matricule) in doublons or ('ip',e.ip) in doublons: errors.append('DOUBLON')
    return errors

def doublons(etudiants):
    c=Counter((k,v) for e in etudiants for k,v in (('mat',e.matricule),('ip',e.ip)) if v and (k!='ip' or IP.fullmatch(v)))
    return {k for k,n in c.items() if n>1}

def photo_formulaire(e,cfg,mode):
    p=photo(e,cfg['photos'])
    if p: return p
    r=cfg.get('regles_formulaire',{})
    if not r.get('actif') or not r.get('photo_commune'): return None
    if mode!='preparer' and not r.get('photo_commune_autorisee'): return None
    name=r['photo_commune']
    if Path(name).name!=name or Path(name).suffix.lower()!='.png': return None
    p=cfg['photos']/name
    if not p.is_file(): return None
    with p.open('rb') as f: return p if f.read(8)==b'\x89PNG\r\n\x1a\n' else None

def controle_inscription(e,cfg,mode='inscrire'):
    errors=[]; m=mapping(e,cfg)
    from .parcours import etat
    statut=etat(m)
    if m.get('niveau')!=e.niveau: errors.append('CLASSE_NON_CONFIGUREE')
    elif statut!='CONFIGURE': errors.append(statut)
    if not e.cni.strip(): errors.append('PIECE_A_CONTROLER')
    for k,v in [('TEL',e.tel),('CONTACT2',e.contact2)]:
        if not v.strip(): errors.append(k+'_INVALIDE')
    if mode!='preparer' and e.tel==TELEPHONE_PROVISOIRE and not cfg.get('regles_formulaire',{}).get('telephone_provisoire_autorise',False):
        errors.append('TELEPHONE_PROVISOIRE_A_AUTORISER')
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',e.mail): errors.append('MAIL_INVALIDE')
    for k in ('situation','decision','sexe','civilite'):
        if not getattr(e,k): errors.append(k.upper()+'_ABSENT')
    if mode!='preparer' and validation_requise(cfg) and e.validation.upper()!='OUI': errors.append('VALIDATION_ABSENTE')
    if not photo_formulaire(e,cfg,mode): errors.append('PHOTO_ABSENTE_OU_INVALIDE')
    return errors

def charger_config(path):
    path=Path(path).resolve(); c=json.loads(path.read_text(encoding='utf-8-sig'))
    for k in ('classeur','photos','sorties','complements'):
        if k=='classeur' and not c.get(k): c[k]=None; continue
        p=Path(c[k]).expanduser(); c[k]=p if p.is_absolute() else path.parent/p
    if c.get('url')!=ORIGINE: raise ValueError('URL institutionnelle inattendue')
    if not re.fullmatch(r'\d{4}-\d{4}',c['annee']) or int(c['annee'][5:])!=int(c['annee'][:4])+1: raise ValueError('Annee academique invalide')
    if not 2<=float(c['pause_secondes'])<=120: raise ValueError('Pause attendue entre 2 et 120 secondes')
    return c

def csv_ecrire(path, headers, rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    # Evite l'interpretation en formule lors de l'ouverture dans Excel.
    def safe(v):
        s=texte(v); return "'"+s if s.startswith(('=','+','-','@','\t','\r')) else s
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';'); w.writerow(headers); w.writerows([safe(v) for v in r] for r in rows)
