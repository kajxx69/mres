"""Import generique, sans dependance au nom du classeur ni aux positions."""
from collections import defaultdict
from pathlib import Path
import re
from openpyxl import load_workbook
from .donnees import Etudiant, texte, normaliser, naissance, matricule, texte_piece, telephone_excel
from .parcours import identifier

ALIASES = {
    'matricule': ['Matri_Elev','Matricule','Matricule interne','Matricule étudiant','ID étudiant'],
    'ip': ['Idperm','IP','IP permanent','Identifiant permanent','Matricule permanent'],
    'nom': ['Nom_Elev','Nom et prénoms','Nom prénoms','Nom complet','Identité'],
    'nom_famille': ['Nom','Nom de famille','Patronyme'],
    'prenoms': ['Prénom','Prénoms','Prenom(s)'],
    'date': ['Datenais_Elev','Date de naissance','Date naissance','Né le'],
    'niveau': ['Niveau','Niveau études','Année d études'],
    'classe': ['Code_Detcla','Classe','Filière','Code classe','Parcours'],
    'mail': ['univmetiers','Mail','Email','E-mail','Adresse électronique'],
    'tel': ['celetud','Téléphone','Téléphone étudiant','Contact1','Contact 1'],
    'cni': ['NUMERO_PIECE','CNI','Numéro de pièce','Pièce identité'],
    'contact2': ['Contact2','Contact 2','Second contact'],
    'situation': ['SITUATION_ETUDIANT','Situation','Situation matrimoniale'],
    'decision': ['Décision','Décision administrative'],
    'sexe': ['Sexe'], 'civilite': ['Civilité'], 'validation': ['Validation','Validation dossier'],
}
CORE = ('matricule','ip','nom','date','classe')
STRUCTURE = ('matricule','ip','nom','classe')
ADMIN = ('mail','tel','cni','contact2','situation','decision','sexe','civilite','validation')
NIVEAUX = {**{f'L{i}':f'L{i}' for i in range(1,4)},**{f'LICENCE {i}':f'L{i}' for i in range(1,4)},**{f'M{i}':f'M{i}' for i in range(1,3)},**{f'MASTER {i}':f'M{i}' for i in range(1,3)},'BTS 1':'BTS1','BTS 2':'BTS2','BTS1':'BTS1','BTS2':'BTS2'}

def niveau(v, options):
    s=normaliser(v)
    d={**NIVEAUX,**{normaliser(k):texte(val).upper() for k,val in options.get('alias_niveaux',{}).items()}}
    n=d.get(s,'')
    return n if re.fullmatch(r'[A-Z0-9_-]+',n) else ''

def correspondances(headers, options, local):
    aliases={k:[*v,*options.get('alias',{}).get(k,[])] for k,v in ALIASES.items()}
    overrides={**options.get('colonnes',{}),**local.get('colonnes',{})}
    if options.get('colonne_cni_explicite') is not None:
        overrides['cni']=options['colonne_cni_explicite']
    norm=[normaliser(v) for v in headers]
    indexes={}; errors=[]
    for k,vals in aliases.items():
        if k in overrides:
            # Explicit name only; no guess based on position.
            targets={normaliser(overrides[k])}
            if '' in targets: raise ValueError('Intitule de colonne vide : '+k)
        else: targets={normaliser(v) for v in vals}
        matches=[i for i,v in enumerate(norm) if v and v in targets]
        if len(matches)>1: errors.append(k+' : plusieurs colonnes')
        elif matches: indexes[k]=matches[0]
        elif k in overrides: errors.append(k+' : colonne configuree absente')
    by_col=defaultdict(list)
    for k,i in indexes.items(): by_col[i].append(k)
    for keys in by_col.values():
        if len(keys)>1: errors.append('Colonne attribuee a plusieurs champs : '+','.join(keys))
    return indexes,errors

def manque(indexes, champs):
    return [k for k in champs if k not in indexes and not (k=='nom' and {'nom_famille','prenoms'}<=indexes.keys())]

def detecter(ws, options):
    local=options.get('feuilles',{}).get(ws.title,{})
    fixed=local.get('ligne_entete',options.get('ligne_entete'))
    limit=int(options.get('recherche_entete',30))
    if not 1<=limit<=200: raise ValueError('recherche_entete : 1 a 200')
    if fixed is not None and (not isinstance(fixed,int) or not 1<=fixed<=10000): raise ValueError('ligne_entete invalide')
    candidates=[]
    for n,row in enumerate(ws.iter_rows(min_row=1,max_row=fixed or limit,values_only=True),1):
        if fixed and n!=fixed: continue
        idx,err=correspondances(row,options,local)
        score=len(CORE)-len(manque(idx,CORE))
        if score>=2 or fixed: candidates.append((score,n,idx,err,row))
    if not candidates: return None
    best=max(x[0] for x in candidates); winners=[x for x in candidates if x[0]==best]
    if len(winners)>1: raise ValueError(f'{ws.title} : plusieurs lignes d entete possibles, configurez ligne_entete')
    return winners[0]

def importer(path, options=None, feuilles=None, classes=None, schema_seul=False, regles_classes=None):
    options=options or {}; classes=classes or {}; reports=[]; result=[]; failures=[]
    width=int(options.get('largeur_matricule',0))
    if not 0<=width<=30: raise ValueError('largeur_matricule : 0 a 30')
    path=Path(path)
    if path.suffix.lower()!='.xlsx': raise ValueError('Format attendu : .xlsx')
    w=load_workbook(path,read_only=True,data_only=True)
    try:
        if feuilles:
            unknown=set(feuilles)-set(w.sheetnames)
            if unknown: raise ValueError('Feuilles introuvables : '+', '.join(sorted(unknown)))
        for ws in w:
            if feuilles and ws.title not in feuilles: continue
            ws.reset_dimensions()
            local=options.get('feuilles',{}).get(ws.title,{})
            if local.get('ignorer') and not feuilles: continue
            try: d=detecter(ws,options)
            except ValueError as exc:
                failures.append(str(exc)); reports.append({'feuille':ws.title,'etat':'AMBIGU','erreurs':[str(exc)]}); continue
            if not d:
                reports.append({'feuille':ws.title,'etat':'IGNORE_SANS_ENTETE','erreurs':[]})
                if feuilles: failures.append(ws.title+' : aucune entete reconnue')
                continue
            _,line,idx,err,headers=d
            missing=manque(idx,STRUCTURE)
            missing_identity=manque(idx,CORE)
            report={'feuille':ws.title,'ligne_entete':line,'colonnes':{k:str(headers[i]) for k,i in idx.items()},'absents_identite':missing,'identite_a_completer': [k for k in missing_identity if k not in missing],'absents_inscription':manque(idx,ADMIN),'erreurs':err,'etat':'BLOQUE' if missing or err else 'A_COMPLETER' if missing_identity else 'OK'}
            reports.append(report)
            if missing or err:
                failures.append(ws.title+' : '+', '.join(missing+err)); continue
            if schema_seul: continue
            for no,cells in enumerate(ws.iter_rows(min_row=line+1),line+1):
                def cell(k):
                    i=idx.get(k); return cells[i] if i is not None and i<len(cells) else None
                def get(k):
                    c=cell(k); return c.value if c else None
                if not any(texte(get(k)) for k in (*CORE,'nom_famille','prenoms')): continue
                data={k:texte(get(k)) for k in ('ip','nom','classe',*ADMIN)}
                data['cni']=texte_piece(get('cni'),getattr(cell('cni'),'number_format',''))
                data['tel']=telephone_excel(get('tel'),getattr(cell('tel'),'number_format',''))
                data['contact2']=data['tel']
                if {'nom_famille','prenoms'}<=idx.keys():
                    assembled=' '.join(texte(get(k)) for k in ('nom_famille','prenoms')).strip()
                    if data['nom'] and normaliser(data['nom'])!=normaliser(assembled): data['nom']='' # blocked, no silent choice
                    elif not data['nom']: data['nom']=assembled if all(texte(get(k)) for k in ('nom_famille','prenoms')) else ''
                data['classe']=data['classe'].upper(); data['ip']=data['ip'].upper(); data['date']=naissance(get('date'))
                c=cell('matricule'); mat=texte(get('matricule'))
                # Respect explicit Excel display format consisting solely of zeros.
                fmt=getattr(c,'number_format','') or ''
                padding=width or (len(fmt) if re.fullmatch(r'0+',fmt) and isinstance(get('matricule'),(int,float)) else 0)
                data['matricule']=matricule(mat,padding)
                sources=[]; invalid=False
                for raw in (get('niveau'),local.get('niveau'),classes.get(data['classe'],{}).get('niveau'),identifier(data['classe'],regles_classes or {}).get('niveau')):
                    if texte(raw):
                        n=niveau(raw,options)
                        if not n: invalid=True
                        else: sources.append(n)
                # An explicit level column/setting wins over a generic sheet title, but contradictions block.
                sheet_level=niveau(ws.title,options)
                if sheet_level: sources.append(sheet_level)
                fallback=niveau(options.get('niveau_source'),options)
                niv=(sources[0] if len(set(sources))==1 else fallback if not sources and fallback else 'NON_DETERMINE') if not invalid else 'NON_DETERMINE'
                result.append(Etudiant(niv,no,**data,feuille=ws.title))
    finally: w.close()
    if not schema_seul and (failures or not result): raise ValueError('Import bloque : '+('; '.join(failures) if failures else 'aucune ligne exploitable')+' ; utilisez le mode schema ou --feuille')
    return result,reports
