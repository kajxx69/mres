from __future__ import annotations
import argparse, json, os, re, sys, time, traceback
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from contextlib import closing, contextmanager
from mesrs.donnees import (date_obligatoire,charger_config,charger_excel,completer,doublons,controle_identite,controle_inscription, mapping, photo,photo_formulaire,csv_ecrire,CHAMPS_COMPLEMENTS,ORIGINE)
from mesrs.journal import Journal
from mesrs.import_excel import importer, niveau
from mesrs.site import Plateforme, ArretSecurise, ArretGlobal, SessionExpiree, identite_ok
from mesrs.regles_formulaire import completer_formulaire
from mesrs.parcours import etat as etat_parcours

ROOT=Path(__file__).resolve().parent
# Champs remplis apres consultation du portail : non bloquants avant l'ouverture du navigateur.
CHAMPS_DYNAMIQUES={'SEXE_ABSENT','CIVILITE_ABSENT','CONTACT2_INVALIDE','SITUATION_ABSENT','DECISION_ABSENT'}

def args_cli():
    p=argparse.ArgumentParser(description='MESRS : audit, releve, consultation, preparation et reinscription controlee')
    p.add_argument('mode',nargs='?',default='audit',choices=['schema','classes','audit','releve','verifier','preparer','inscrire','auto'])
    p.add_argument('--config',type=Path,default=ROOT/'config.json')
    p.add_argument('--classeur',type=Path)
    p.add_argument('--niveau',default='TOUS',help='TOUS ou niveau configure, ex M1, M2, L3, M1-M2')
    p.add_argument('--niveau-source',help='Niveau explicitement confirme pour les lignes sans niveau identifiable, ex L3')
    p.add_argument('--feuille',action='append',help='Nom de feuille exact, option repetable')
    p.add_argument('--colonne-cni',help='Intitule exact de la colonne de piece, confirme pour ce classeur uniquement')
    p.add_argument('--classe'); p.add_argument('--matricule'); p.add_argument('--limite',type=int,default=5)
    p.add_argument('--navigateur',choices=['msedge','chrome','chromium'],default='msedge')
    p.add_argument('--identifiants',action='store_true',help='Mode auto : ressaisir et enregistrer les identifiants du portail')
    p.add_argument('--classeurs',action='store_true',help='Mode auto : choisir de nouveau les classeurs Excel')
    a=p.parse_args()
    if not 1<=a.limite<=50: p.error('limite : 1 a 50')
    return a

def charger_source(cfg,chemin,*,feuilles=None,niveau_txt='TOUS',niveau_source=None,colonne_cni=None,mode='audit',classe=None,matr=None,rapport='structure_excel.json'):
    p=Path(chemin).expanduser().resolve()
    if not p.is_file(): raise ValueError('Classeur introuvable : '+str(p))
    opts=dict(cfg.get('import_excel',{}))
    if colonne_cni is not None:
        if not colonne_cni.strip(): raise ValueError('Intitule CNI vide')
        opts['colonne_cni_explicite']=colonne_cni
        print('Colonne CNI explicitement selectionnee :',colonne_cni)
    if niveau_source:
        if not niveau(niveau_source,opts): raise ValueError('Niveau source inconnu')
        opts['niveau_source']=niveau_source
    _, reports=importer(p,opts,feuilles,cfg['classes'],schema_seul=True,regles_classes=cfg.get('regles_classes'))
    report_path=cfg['sorties']/rapport
    report_path.write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf-8')
    for r in reports:
        print(f"Feuille {r['feuille']} : {r['etat']}")
        if r.get('absents_identite'): print('  Colonnes indispensables absentes :',', '.join(r['absents_identite']))
        if r.get('identite_a_completer'): print('  Identite a completer avant inscription :',', '.join(r['identite_a_completer']))
        if r.get('absents_inscription'): print('  Complements administratifs absents :',', '.join(r['absents_inscription']))
        if r.get('erreurs'): print('  Ambiguites :',', '.join(r['erreurs']))
    print('Rapport structure :',report_path)
    if mode=='schema': return [],set()
    all_e,_=importer(p,opts,feuilles,cfg['classes'],regles_classes=cfg.get('regles_classes'))
    if mode!='classes': completer(all_e,cfg['complements'],opts.get('largeur_matricule',0))
    dup=doublons(all_e)
    niv=niveau_txt.upper()
    allowed=None if niv=='TOUS' else {'M1','M2'} if niv=='M1-M2' else {niveau(niv,opts)}
    if allowed=={''}: raise ValueError('Niveau inconnu : configurez alias_niveaux')
    from mesrs.donnees import matricule
    selection=[e for e in all_e if (allowed is None or e.niveau in allowed or e.niveau=='NON_DETERMINE') and (not classe or e.classe==classe.upper()) and (not matr or e.matricule==matricule(matr,opts.get('largeur_matricule',0)))]
    if not selection: raise ValueError('Aucun dossier selectionne')
    return selection,dup

def source(cfg,args):
    p=args.classeur or cfg.get('classeur')
    if not p: p=Path(input('Chemin du classeur Excel (.xlsx) : ').strip().strip('"'))
    cfg['classeur']=Path(p).expanduser().resolve()
    return charger_source(cfg,cfg['classeur'],feuilles=args.feuille,niveau_txt=args.niveau,niveau_source=args.niveau_source,colonne_cni=args.colonne_cni,mode=args.mode,classe=args.classe,matr=args.matricule)

def rapport_classes(cfg,etudiants):
    compte=Counter((e.niveau,e.classe) for e in etudiants)
    lignes=[]
    from mesrs.parcours import resoudre
    for (niv,classe),effectif in sorted(compte.items()):
        m=resoudre(classe,cfg)
        statut='ABANDON_EXCLU' if 'ABANDON' in classe else 'NIVEAU_CONTRADICTOIRE' if m and m.get('niveau')!=niv else etat_parcours(m)
        lignes.append([classe,niv,effectif,m.get('filiere',''),m.get('parc_libelle',''),m.get('parc_id_historique',''),m.get('parc_id',''),m.get('niv_id',''),statut])
        print(classe,niv,effectif,statut)
    cible=cfg['sorties']/'classes.csv'
    csv_ecrire(cible,['classe','niveau','effectif','filiere','parcours','id_parcours_historique','id_parcours_valide','id_niveau_valide','etat'],lignes)
    print('Rapport classes :',cible)


def audit(cfg,etudiants,dup,fichier='audit.csv'):
    rows=[]; stats=Counter(); eligible=[]
    for e in etudiants:
        i=controle_identite(e,dup,date_obligatoire(cfg)); b=controle_inscription(e,cfg) if 'ABANDON_EXCLU' not in i else []
        etat='EXCLU' if 'ABANDON_EXCLU' in i else 'BLOQUE' if i or b else 'PRET_LOCAL'
        stats[etat]+=1; rows.append([e.feuille,e.niveau,e.ligne,e.matricule,e.classe,etat,', '.join(i+b)])
        if not i: eligible.append(e)
    csv_ecrire(cfg['sorties']/fichier,['feuille','niveau','ligne','matricule','classe','etat','motifs'],rows)
    if not cfg['complements'].exists():
        csv_ecrire(cfg['sorties']/'complements_a_remplir.csv',['niveau','matricule',*CHAMPS_COMPLEMENTS],([e.niveau,e.matricule,*[getattr(e,k) for k in CHAMPS_COMPLEMENTS]] for e in etudiants if 'ABANDON' not in e.classe))
    print('Audit :',dict(stats),'|',cfg['sorties']/fichier)
    return eligible

def admissibles(cfg,candidats,mode):
    dyn=CHAMPS_DYNAMIQUES if cfg.get('regles_formulaire',{}).get('actif') else set()
    return [e for e in candidats if not (set(controle_inscription(e,cfg,mode))-dyn)]

def sauver_fiche(cfg,site,e,d):
    from hashlib import sha256
    slug=re.sub(r'[^A-Z0-9_-]+','_',e.classe).strip('_')[:60] or 'CLASSE'
    slug+='_'+sha256(e.classe.encode()).hexdigest()[:10]
    cible=cfg['sorties']/'fiches'/cfg['annee']/e.niveau/slug/(e.matricule+'.pdf')
    from mesrs.fiches import enregistrer_pdf
    b=site.fiche(d,e.ip)
    return enregistrer_pdf(cible,b)

def confirmer_lot(cfg,args,etudiants):
    campagne = "Preparation sans envoi" if args.mode == "preparer" else f'Annee : {cfg["annee"]}'
    print(f'{campagne} | niveau : {args.niveau} | mode : {args.mode} | lot : {len(etudiants)}')
    if input('Autorisation institutionnelle ET autorisation de ce mode sur le portail (OUI) : ').strip()!='OUI': return False
    if args.mode=='inscrire':
        for e in etudiants: print(f'  {e.niveau} ligne {e.ligne} {e.matricule} {e.classe}')
        return input(f'Tapez INSCRIRE {len(etudiants)} pour autoriser au plus ce nombre de soumissions : ').strip()==f'INSCRIRE {len(etudiants)}'
    return True

def diagnostic_preparation(exc, phase):
    # Ne jamais afficher le message brut Playwright, les variables, URL ou valeurs de formulaire.
    positions=[]
    for cadre in traceback.extract_tb(exc.__traceback__):
        fichier=Path(cadre.filename).resolve()
        if fichier==ROOT/'main.py' or fichier.parent==ROOT/'mesrs':
            positions.append(f'{fichier.relative_to(ROOT).as_posix()}:{cadre.lineno} ({cadre.name})')
    msg=str(exc).lower()
    causes=(('execution context was destroyed','Contexte de navigation detruit'),
            ('target page, context or browser has been closed','Page ou navigateur ferme'),
            ('strict mode violation','Selecteur ambigu'),
            ('timeout','Delai depasse'),
            ('net::err_','Erreur de navigation'),
            ('element is not visible','Element non visible'),
            ('element is not attached','Element detache'),
            ('not an input','Type de champ incompatible'))
    categorie=next((libelle for motif,libelle in causes if motif in msg),'Cause non classee')
    print('Diagnostic preparation :',phase, '|',type(exc).__name__,'|',categorie)
    for pos in positions: print('  ',pos)

def erreur_globale(exc):
    """Erreur qui empeche de continuer avec les dossiers suivants."""
    return isinstance(exc,ArretGlobal) or 'has been closed' in str(exc).lower()

def travail(cfg,args,etudiants,journal,site,*,continuer=False,reconnecter=None,max_consecutives=3,max_incertains=2):
    """continuer=True : une erreur propre a un dossier n'arrete pas le lot.
    Arret si erreur globale (captcha, campagne, navigateur ferme), apres max_consecutives
    erreurs d'affilee ou max_incertains envois non confirmes. Un envoi reserve n'est jamais rejoue."""
    total=Counter(); rapport=[]; consecutives=0; incertains=0; reconnexions=0
    for n,e in enumerate(etudiants,1):
        print(f'[{n}/{len(etudiants)}] {e.niveau} ligne {e.ligne} | {e.matricule}')
        def log(etat,detail=''):
            total[etat]+=1; rapport.append([e.niveau,e.ligne,e.matricule,getattr(e,'classe',''),etat,detail])
            journal.trace('PREPARATION_SANS_CAMPAGNE' if args.mode=='preparer' else cfg['annee'],e,etat,detail); print(' ',etat,detail)
        phase='verification du journal'; reserve=False; erreur=False; arreter=False
        try:
            historique=journal.etat(cfg['annee'],e)
            if historique=='CONFLIT_HISTORIQUE': log(historique); continue
            phase="recherche du dossier sur le portail"
            d=site.consulter(e.ip)
            if d.etat=='INCONNU': log('DOSSIER_NON_RECONNU'); continue
            phase='verification identite'
            if not identite_ok(e,d,date_obligatoire(cfg)): log('IDENTITE_NON_CONCORDANTE'); continue
            if args.mode=='releve':
                if d.etat!='A_INSCRIRE': log('RELEVE_IMPOSSIBLE_DEJA_INSCRIT'); continue
                (cfg['sorties']/'options_portail.json').write_text(json.dumps(site.relever(),ensure_ascii=False,indent=2),encoding='utf-8')
                print('Options sauvegardees :',cfg['sorties']/'options_portail.json')
                print('Reperez dans le navigateur le libelle et le selecteur CSS de l annee active. Ne soumettez pas le formulaire.')
                while input('Modifiez uniquement le niveau dans le navigateur, puis R pour relever encore ou Entree pour terminer : ').strip().upper()=='R':
                    site.garde()
                    suffix=time.strftime('%Y%m%d_%H%M%S')
                    (cfg['sorties']/f'options_portail_{suffix}.json').write_text(json.dumps(site.relever(),ensure_ascii=False,indent=2),encoding='utf-8')
                break
            if args.mode != 'preparer': site.annee()
            if d.etat=='DEJA_INSCRIT':
                if args.mode=='preparer':
                    log('DEJA_INSCRIT_A_CONTROLER'); continue
                if not site.fiche_conforme(mapping(e,cfg)):
                    log('DEJA_INSCRIT_A_CONTROLER'); continue
                if historique=='ENVOI_INCERTAIN':
                    journal.confirmer(cfg['annee'],e); log('INSCRIPTION_RECUPEREE_CONFIRME')
                else: log('DEJA_INSCRIT_CONFIRME')
                if cfg.get('telecharger_fiches') and args.mode in ('verifier','inscrire'):
                    try: log(sauver_fiche(cfg,site,e,d))
                    except Exception: log('PDF_A_RECUPERER')
                continue
            if historique: log('ENVOI_VERROUILLE',historique); continue
            phase='complements du formulaire'
            try:
                e=completer_formulaire(e,d,cfg,args.mode)
            except ValueError as exc:
                log('BLOQUE',str(exc)); continue
            phase='controle avant preparation'
            blocs=controle_inscription(e,cfg,args.mode)
            if blocs: log('BLOQUE',', '.join(blocs)); continue
            if args.mode=='verifier': log('A_INSCRIRE_CONTROLE_LOCAL'); continue
            phase='remplissage du formulaire'
            bouton=site.preparer(e,d,mapping(e,cfg),photo_formulaire(e,cfg,args.mode),simulation=args.mode=='preparer')
            if args.mode=='preparer':
                log('FORMULAIRE_PREPARE_NON_ENVOYE')
                print('Controlez visuellement la fiche, sans cliquer sur le bouton de validation.')
                input('Entree pour fermer cette preparation : '); break
            journal.reserver(cfg['annee'],e); reserve=True
            # Toute erreur apres reservation conserve le verrou; pas de repetition automatique.
            phase='envoi du formulaire'
            site.envoyer(bouton)
            time.sleep(cfg['pause_secondes'])
            phase='controle apres envoi'
            apres=site.consulter(e.ip); site.annee()
            if apres.etat!='DEJA_INSCRIT' or not identite_ok(e,apres,date_obligatoire(cfg)) or not site.fiche_conforme(mapping(e,cfg)): raise ArretSecurise('Envoi non confirme : controle manuel obligatoire')
            journal.confirmer(cfg['annee'],e); log('INSCRIT')
            if cfg.get('telecharger_fiches'):
                try: log(sauver_fiche(cfg,site,e,apres))
                except Exception: log('PDF_A_RECUPERER')
        except KeyboardInterrupt: raise
        except Exception as exc:
            erreur=True
            # Les exceptions du navigateur peuvent contenir des informations d'identite : pas de dump.
            detail=str(exc) if isinstance(exc,ArretSecurise) else type(exc).__name__
            log('ENVOI_INCERTAIN_A_CONTROLER' if reserve else 'ARRET_SECURITE',detail)
            if reserve: incertains+=1
            if args.mode=='preparer':
                print('Verifier le portail et le journal avant reprise.')
                diagnostic_preparation(exc,phase)
                input('Examinez uniquement la page ouverte, sans soumettre le formulaire. Entree pour fermer : ')
                break
            if not continuer:
                print('Verifier le portail et le journal avant reprise.'); break
            if isinstance(exc,SessionExpiree) and reconnecter and reconnexions<2:
                reconnexions+=1; print('  Session expiree : reconnexion automatique')
                try: reconnecter(); erreur=False
                except Exception as exc2:
                    print('  Reconnexion impossible :',str(exc2) if isinstance(exc2,ArretSecurise) else type(exc2).__name__); arreter=True
            elif erreur_globale(exc):
                print('  Arret du lot : probleme general du portail ou de la session (phase : '+phase+')'); arreter=True
            if incertains>=max_incertains:
                print(f'  Arret du lot : {incertains} envois non confirmes, controle manuel du portail necessaire'); arreter=True
            if erreur and consecutives+1>=max_consecutives:
                print(f'  Arret du lot : {max_consecutives} erreurs consecutives'); arreter=True
            if not arreter: print('  Dossier suivant (ce dossier pourra etre repris au prochain lancement'+(' apres controle manuel)' if reserve else ')'))
        finally:
            consecutives=consecutives+1 if erreur else 0
            time.sleep(cfg['pause_secondes'])
        if arreter: break
    print('Bilan du lot :',dict(total))
    return total,rapport

@contextmanager
def navigateur(args):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=False,**({} if args.navigateur=='chromium' else {'channel':args.navigateur}))
        try:
            contexte=browser.new_context(accept_downloads=False)
            yield contexte.new_page()
        finally: browser.close()

# ---------------------------------------------------------------- mode automatique

def _chemin_relatif(base,v):
    p=Path(v).expanduser()
    return p if p.is_absolute() else base/p

def options_source(cfg,s):
    opts=dict(cfg.get('import_excel',{}))
    if s.get('colonne_cni'): opts['colonne_cni_explicite']=s['colonne_cni']
    if s.get('niveau_source'): opts['niveau_source']=s['niveau_source']
    return opts

def classeur_compatible(cfg,s,path):
    """Vrai si le classeur s'importe sans erreur de structure pour cette source (lecture des entetes seulement)."""
    try:
        _,rep=importer(path,options_source(cfg,s),s.get('feuilles') or None,cfg.get('classes',{}),schema_seul=True,regles_classes=cfg.get('regles_classes'))
    except Exception:
        return False
    return any(r['etat'] in ('OK','A_COMPLETER') for r in rep) and not any(r['etat'] in ('BLOQUE','AMBIGU') for r in rep)

def sources_auto(cfg,chemin_config,reselection=False,choisir=None,valider=None):
    """Sources Excel du mode auto. Classeur reconnu automatiquement ou choisi dans une liste,
    puis enregistre : plus de question tant que le fichier existe et reste importable."""
    from mesrs.selection_classeur import choisir_classeur
    valider=valider or (lambda s,p: classeur_compatible(cfg,s,p))
    choisir=choisir or (lambda s,base,deja: choisir_classeur(s,base,deja,valider=lambda p: valider(s,p)))
    a=cfg.get('automatique') or {}
    sources=a.get('sources') or []
    if not sources: raise ValueError('Aucune source dans config.json > automatique > sources')
    base=Path(chemin_config).resolve().parent; modifie=False
    if reselection:
        for s in sources: s['actif']=True; s['classeur']=''
    for s in sources:
        if not s.get('actif',True): continue
        if s.get('classeur'):
            p=_chemin_relatif(base,s['classeur'])
            if not p.is_file(): print(f'Classeur "{s.get("nom","?")}" introuvable a l emplacement enregistre : nouvelle recherche')
            elif not valider(s,p): print(f'Classeur "{s.get("nom","?")}" enregistre non importable ({p.name}) : nouvelle recherche')
            else: continue
        deja=[_chemin_relatif(base,x['classeur']) for x in sources if x is not s and x.get('actif',True) and x.get('classeur')]
        p=choisir(s,base,deja)
        if p: s['classeur']=str(p)
        else: s['actif']=False; s['classeur']=''
        modifie=True
    if modifie:
        brut=json.loads(Path(chemin_config).read_text(encoding='utf-8-sig'))
        brut.setdefault('automatique',{})['sources']=sources
        tmp=Path(chemin_config).with_name(Path(chemin_config).name+'.tmp')
        tmp.write_text(json.dumps(brut,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        os.replace(tmp,chemin_config)
        print('Classeurs enregistres dans',Path(chemin_config).name,'(pour changer : main.py auto --classeurs)')
    actives=[dict(s,classeur=_chemin_relatif(base,s['classeur'])) for s in sources if s.get('actif',True)]
    if not actives: raise ValueError('Aucune source Excel active dans config.json > automatique > sources')
    return actives

def motifs_reels(cfg,etudiants,dup):
    """Motifs qui empechent vraiment l'envoi (les champs completes depuis le portail sont exclus)."""
    dyn=CHAMPS_DYNAMIQUES if cfg.get('regles_formulaire',{}).get('actif') else set()
    c=Counter()
    for e in etudiants:
        i=controle_identite(e,dup,date_obligatoire(cfg))
        if 'ABANDON_EXCLU' in i: continue
        c.update(set(i+controle_inscription(e,cfg,'inscrire'))-dyn)
    return c

def compte_a_rebours(secondes):
    for i in range(int(secondes),0,-1):
        print(f'\rDemarrage automatique dans {i:2d} s  (Ctrl+C pour annuler) ',end='',flush=True)
        time.sleep(1)
    print()

def automatique(cfg,args):
    if not cfg.get('autoriser_inscription'): raise ValueError('Mode reel desactive dans config.json (autoriser_inscription)')
    a=cfg.get('automatique') or {}
    base=Path(args.config).resolve().parent
    debut=time.strftime('%Y%m%d_%H%M%S')
    print('=== MESRS : reinscription automatique | campagne',cfg['annee'],'===')
    candidats=[]; sources_en_erreur=[]
    for s in sources_auto(cfg,args.config,args.classeurs):
        nom=s.get('nom','source'); slug=re.sub(r'[^A-Za-z0-9_-]+','_',nom)
        print(f'\n--- Source {nom} : {Path(s["classeur"]).name} ---')
        try:
            etu,dup=charger_source(cfg,s['classeur'],feuilles=s.get('feuilles') or None,niveau_txt=s.get('niveau','TOUS'),niveau_source=s.get('niveau_source'),colonne_cni=s.get('colonne_cni'),mode='inscrire',rapport=f'structure_{slug}.json')
        except ValueError as exc:
            # Une source illisible n'empeche pas de traiter les autres.
            print(f'SOURCE IGNOREE ({nom}) : {exc}'); sources_en_erreur.append(nom); continue
        ok=admissibles(cfg,audit(cfg,etu,dup,fichier=f'audit_{slug}.csv'),'inscrire')
        motifs=motifs_reels(cfg,etu,dup)
        if motifs: print('Blocages reels (hors champs lus sur le portail) :',', '.join(f'{k} {v}' for k,v in motifs.most_common()))
        print(f'Admissibles {nom} : {len(ok)} / {len(etu)}')
        candidats+=ok
    if sources_en_erreur: print('\nSources ignorees :',', '.join(sources_en_erreur),'(pour choisir d autres classeurs : --classeurs)')
    # Un meme etudiant present dans deux classeurs : bloque, jamais de choix silencieux.
    c_ip=Counter(e.ip for e in candidats); c_mat=Counter(e.matricule for e in candidats)
    doubles=[e for e in candidats if c_ip[e.ip]>1 or c_mat[e.matricule]>1]
    if doubles: print(f'\nDoublons entre classeurs exclus : {len(doubles)} lignes (voir rapport)')
    candidats=[e for e in candidats if e not in doubles]
    with closing(Journal(cfg['sorties']/'journal.sqlite3')) as journal:
        historiques={id(e):journal.etat(cfg['annee'],e) for e in candidats}
        deja=sum(h=='INSCRIT' for h in historiques.values())
        conflits=[e for e in candidats if historiques[id(e)] not in (None,'INSCRIT','ENVOI_INCERTAIN')]
        # ENVOI_INCERTAIN : seulement controle et recupere si deja inscrit, jamais renvoye.
        lot=[e for e in candidats if historiques[id(e)] in (None,'ENVOI_INCERTAIN')]
        incertains=sum(historiques[id(e)]=='ENVOI_INCERTAIN' for e in lot)
        print(f'\nDeja inscrits (journal) : {deja} | a traiter : {len(lot)}'+(f' dont {incertains} envoi(s) incertain(s) a controler, sans renvoi' if incertains else '')+(f' | conflits journal exclus : {len(conflits)}' if conflits else ''))
        for niv,nb in sorted(Counter(e.niveau for e in lot).items()): print(f'  {niv} : {nb}')
        resultats=[[e.niveau,e.ligne,e.matricule,e.classe,'DOUBLON_ENTRE_CLASSEURS',''] for e in doubles]+[[e.niveau,e.ligne,e.matricule,e.classe,'CONFLIT_HISTORIQUE',''] for e in conflits]
        try:
            if lot:
                from mesrs.identifiants import obtenir
                ident=obtenir(_chemin_relatif(base,a.get('identifiants','donnees/identifiants.dat')),args.identifiants)
                compte_a_rebours(a.get('delai_annulation_secondes',10))
                from mesrs.connexion import connecter
                with navigateur(args) as page:
                    print('Connexion :',connecter(page,ident,delai_manuel=int(a.get('delai_connexion_manuelle_secondes',300))))
                    site=Plateforme(page,cfg)
                    print('CAMPAGNE_TABLEAU_BORD_CONFIRMEE :',site.annee())
                    def reconnecter():
                        connecter(page,ident,delai_manuel=int(a.get('delai_connexion_manuelle_secondes',300))); site.annee()
                    _,r=travail(cfg,SimpleNamespace(mode='inscrire'),lot,journal,site,continuer=True,reconnecter=reconnecter,
                                max_consecutives=int(a.get('erreurs_consecutives_max',3)),max_incertains=int(a.get('envois_incertains_max',2)))
                    resultats+=r
            else: print('Aucun nouveau dossier a inscrire.')
        finally:
            journal.export(cfg['sorties']/'journal.csv')
            cible=cfg['sorties']/'rapports'/f'auto_{debut}.csv'
            csv_ecrire(cible,['niveau','ligne','matricule','classe','etat','detail'],resultats)
            bilan=Counter(r[4] for r in resultats)
            print('\n=== RAPPORT FINAL ===')
            for k,v in sorted(bilan.items()): print(f'  {k} : {v}')
            print('Rapport :',cible)
            a_voir=sum(v for k,v in bilan.items() if k in ('ENVOI_INCERTAIN_A_CONTROLER','DEJA_INSCRIT_A_CONTROLER','IDENTITE_NON_CONCORDANTE','CONFLIT_HISTORIQUE','DOUBLON_ENTRE_CLASSEURS','ENVOI_VERROUILLE','PDF_A_RECUPERER'))
            if a_voir: print(f'Dossiers a examiner manuellement : {a_voir}')

def main():
    args=args_cli(); cfg=charger_config(args.config); cfg['sorties'].mkdir(parents=True,exist_ok=True)
    if args.mode=='auto': return automatique(cfg,args)
    etudiants,dup=source(cfg,args)
    if args.mode=='schema': return
    if args.mode=='classes':
        rapport_classes(cfg,etudiants); return
    candidats=audit(cfg,etudiants,dup)
    if args.mode=='audit': return
    if args.mode=='inscrire':
        if not cfg.get('autoriser_inscription'): raise ValueError('Mode reel desactive dans config.json : configurer et tester avant activation')
    # Les champs recuperes sur le portail sont controles apres consultation.
    if args.mode in ('inscrire','preparer'):
        candidats=admissibles(cfg,candidats,args.mode)
    if not candidats: print('Aucun candidat admissible pour ce mode.'); return
    with closing(Journal(cfg['sorties']/'journal.sqlite3')) as journal:
        if args.mode=='inscrire':
            candidats=[e for e in candidats if journal.etat(cfg['annee'],e) is None]
            limite=args.limite if journal.a_reussi(cfg['annee']) else 1
        else: limite=1 if args.mode in ('preparer','releve') else args.limite
        candidats=candidats[:limite]
        if not candidats: print('Aucun nouveau dossier non verrouille.'); return
        if not confirmer_lot(cfg,args,candidats): print('Annule.'); return
        try:
            with navigateur(args) as page:
                page.goto(ORIGINE+'/web/login',wait_until='domcontentloaded',timeout=60000)
                print('Connectez-vous manuellement avec le compte etablissement autorise. Aucun mot de passe enregistre.')
                input('Une fois connecte, appuyez sur Entree : ')
                site=Plateforme(page,cfg)
                if args.mode in ('verifier','inscrire'):
                    print('CAMPAGNE_TABLEAU_BORD_CONFIRMEE :',site.annee())
                travail(cfg,args,candidats,journal,site)
        finally: journal.export(cfg['sorties']/'journal.csv')

if __name__=='__main__':
    try: main()
    except KeyboardInterrupt: print('\nInterrompu. Les envois reserves restent verrouilles.'); sys.exit(130)
    except Exception as e:
        print('ERREUR :',str(e) if isinstance(e,(ValueError,ArretSecurise,FileNotFoundError)) else type(e).__name__); sys.exit(1)
