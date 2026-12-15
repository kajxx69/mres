"""Adaptateur du formulaire de reinscription de l'ancien projet.
Aucune ecriture directe en dehors du formulaire officiel.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
import re, time
from urllib.parse import urlsplit, urljoin
from .donnees import ORIGINE, normaliser, naissance

RECHERCHE='/nouvelle/reinscription/etudiant'
INSCRIPTION='/ajout/reinscription/etudiant'
PDF='/etablissement-imprime-fiche-inscription.pdf'

class ArretSecurise(RuntimeError): pass
class ArretGlobal(ArretSecurise):
    """Probleme qui concerne toute la session (portail, campagne, captcha) : arret du lot."""
class SessionExpiree(ArretGlobal):
    """Session deconnectee : une reconnexion automatique est possible."""


def contact_numerique(valeur):
    """Enlever uniquement les separateurs de presentation d'un seul numero."""
    v=valeur.strip()
    if not re.fullmatch(r'\+?[0-9]+(?:[ \u00a0\u202f-]+[0-9]+)*',v):
        raise ArretSecurise('Contact : format ambigu ou caracteres non numeriques ; controle manuel')
    groupes=re.findall(r'[0-9]+',v)
    if sum(len(g)>=8 for g in groupes)>1:
        raise ArretSecurise('Contact : plusieurs numeros possibles ; controle manuel')
    return ''.join(groupes)

@dataclass
class Dossier:
    etat: str
    nom: str=''
    date: date | None=None
    ip: str=''
    identifiant: str=''
    numero: str=''
    sexe: str=''


def identite_ok(e,d,date_requise=True):
    nom_ok=normaliser(e.nom)==normaliser(d.nom) and (not d.ip or d.ip==e.ip)
    if e.date or date_requise:
        return bool(e.date and d.date==e.date and nom_ok)
    # Sans date Excel : dossier trouve par IP, nom identique, et date du portail coherente avec l'IP.
    return bool(nom_ok and normaliser(e.nom) and d.date and len(e.ip)>=10 and e.ip[4:10]==d.date.strftime('%d%m%y'))


def parser_dossier(lignes, texte, etat, identifiant='', numero=''):
    # Les libelles proviennent du formulaire historique; jamais de date deduite de l'IP.
    alias={'NOM':'nom','PRENOMS':'prenoms','PRENOM S':'prenoms','PRENOM':'prenoms','DATE DE NAISSANCE':'date','NE E LE':'date','NE LE':'date','NEE LE':'date','MATRICULE PERMANENT':'ip','IDENTIFIANT PERMANENT':'ip','IP PERMANENT':'ip','SEXE':'sexe','N DE DOSSIER':'numero','NO DE DOSSIER':'numero','NUMERO DE DOSSIER':'numero'}
    values={}
    for label,value in lignes:
        k=alias.get(normaliser(label))
        if k:
            if k in values and values[k]!=value.strip(): raise ArretSecurise('Fiche avec valeurs contradictoires')
            values[k]=value.strip()
    if not ('nom' in values and 'prenoms' in values):
        m=re.search(r'\bNom\s+(.+?)\s+Pr[ée]nom\(s\)\s+(.+?)\s+(?:N[ée]\(e\) le|Date de naissance)\s+(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})',texte,re.I)
        if m:
            values.setdefault('nom',m[1]); values.setdefault('prenoms',m[2]); values.setdefault('date',m[3])
    # La fiche actuelle presente aussi des libelles et valeurs sur des lignes distinctes.
    parts=[]
    for x in texte.splitlines():
        x=x.strip()
        if normaliser(x)=='INFORMATIONS COMPLEMENTAIRES': break
        if x: parts.append(x)
    for i,line in enumerate(parts[:-1]):
        k=alias.get(normaliser(line))
        if not k or k in values: continue
        following=parts[i+1]
        if normaliser(following) in alias or normaliser(following) in ('VOTRE CHOIX','INFORMATIONS COMPLEMENTAIRES'): continue
        if k=='sexe' and normaliser(following) not in ('F','M','FEMININ','MASCULIN'): continue
        values[k]=following
    dt=re.search(r'\b(?:\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})\b',values.get('date',''))
    return Dossier(etat, ' '.join((values.get('nom',''),values.get('prenoms',''))).strip(), naissance(dt[0]) if dt else None,values.get('ip','').upper(),identifiant,values.get('numero',numero),values.get('sexe',''))

class Plateforme:
    def __init__(self, page, cfg): self.page=page; self.cfg=cfg
    def origine(self):
        u=urlsplit(self.page.url)
        if f'{u.scheme}://{u.netloc}'!=ORIGINE: raise ArretGlobal('Navigation hors portail officiel')
    def garde(self):
        self.origine()
        if self.page.locator('input[type=password]').count(): raise SessionExpiree('Session non connectee ou expiree')
        if self.page.locator('iframe[src*="captcha"], [class*="captcha"], [id*="captcha"]').count(): raise ArretGlobal('Controle anti-robot : arret, aucune tentative de contournement')
    def annee(self):
        """Controle independant sur le tableau de bord, sans toucher a la fiche."""
        from .campagne import verifier_tableau_bord
        self.garde()
        if not self.cfg.get('annee'):
            raise ArretGlobal('Campagne configuree absente')
        onglet=self.page.context.new_page()
        try:
            r=onglet.goto(ORIGINE+'/index',wait_until='domcontentloaded',timeout=60000)
            if r is None or r.status>=400:
                raise ArretGlobal('Tableau de bord indisponible')
            chemin=urlsplit(onglet.url).path.rstrip('/')
            if chemin=='/web/login':
                raise SessionExpiree('Session non connectee ou expiree')
            if chemin!='/index':
                raise ArretGlobal('Tableau de bord non accessible')
            Plateforme(onglet,self.cfg).garde()
            try:
                return verifier_tableau_bord(onglet.locator('body').inner_text(),self.cfg['annee'])
            except ValueError as exc:
                raise ArretGlobal(str(exc)) from None
        finally:
            onglet.close()
    def fiche_conforme(self, m):
        """Verifier le resume officiel et la campagne active du tableau de bord."""
        self.garde()
        from .resume import resume_conforme
        if not resume_conforme(self.page.locator('body').inner_text(),m): return False
        if not self.cfg.get('annee'): return False
        self.annee()
        return True
    def formulaire(self, action, obligatoire=True):
        forms=self.page.locator('form'); matches=[]
        for i in range(forms.count()):
            f=forms.nth(i); raw=f.get_attribute('action') or ''
            u=urlsplit(urljoin(self.page.url,raw));
            if f'{u.scheme}://{u.netloc}'==ORIGINE and u.path.rstrip('/')==action and f.is_visible(): matches.append(f)
        if len(matches)==1: return matches[0]
        if not matches and not obligatoire: return None
        raise ArretSecurise('Formulaire absent ou ambigu : '+action)
    def champ(self,f,nom,visible=True):
        if not re.fullmatch(r'[a-zA-Z0-9_]+',nom): raise ArretSecurise('Nom de champ invalide')
        loc=f.locator(f'[name="{nom}"]'); matches=[loc.nth(i) for i in range(loc.count()) if not visible or loc.nth(i).is_visible()]
        if len(matches)!=1: raise ArretSecurise('Champ absent ou ambigu : '+nom)
        return matches[0]
    def bouton(self,f):
        loc=f.locator('button, input[type=submit]'); matches=[]
        for i in range(loc.count()):
            x=loc.nth(i)
            if x.is_visible() and x.is_enabled() and x.evaluate('e => e.type === "submit"'):
                if x.get_attribute('formaction'): raise ArretSecurise('Bouton avec destination alternative')
                matches.append(x)
        if len(matches)!=1: raise ArretSecurise('Bouton de validation absent ou ambigu dans le formulaire')
        return matches[0]
    def _goto(self,path):
        r=self.page.goto(ORIGINE+path,wait_until='domcontentloaded',timeout=60000)
        if r is None or r.status>=400: raise ArretSecurise('Page indisponible')
        self.garde()
    def _clic(self, bouton):
        bouton.click(timeout=15000)
        self.page.wait_for_load_state('domcontentloaded',timeout=60000)
        self.garde()
    def consulter(self, ip):
        self._goto('/reinscription')
        f=self.formulaire(RECHERCHE); self.champ(f,'matricule').fill(ip); self._clic(self.bouton(f))
        # Ancien projet : le resultat est une nouvelle page contenant le formulaire ou une fiche existante.
        self.page.wait_for_timeout(600)
        self.garde()
        f=self.formulaire(INSCRIPTION,False)
        pdf=self.page.locator('[href*="etablissement-imprime-fiche-inscription"], [action*="etablissement-imprime-fiche-inscription"]')
        if f is not None and pdf.count(): raise ArretSecurise('Etat du dossier contradictoire')
        if f is not None:
            ident=self.champ(f,'etudiant_id',False).input_value(); etat='A_INSCRIRE'
        elif pdf.count():
            ids=self.page.locator('input[name=dossier_id]'); ident=ids.first.input_value() if ids.count()==1 else ''; etat='DEJA_INSCRIT'
        else:
            return Dossier('INCONNU')
        lignes=self.page.locator('tr').evaluate_all('rs => rs.map(r=>Array.from(r.querySelectorAll(":scope > th, :scope > td")).map(c=>c.innerText.trim())).filter(x=>x.length===2)')
        d=parser_dossier(lignes,self.page.locator('body').inner_text(),etat,ident)
        if not d.identifiant: raise ArretSecurise('Identifiant interne non lisible')
        return d
    def relever(self):
        """Inventaire des options, pas de noms ni d'IP ou de valeurs personnelles."""
        f=self.formulaire(INSCRIPTION)
        return f.locator('select').evaluate_all('ss=>ss.map(s=>({champ:s.name, options:Array.from(s.options).map(o=>({id:o.value,libelle:o.textContent.trim()}))}))')
    def choisir(self,f,nom,val,libelle=None):
        el=self.champ(f,nom)
        if el.evaluate('e=>e.tagName')!='SELECT': raise ArretSecurise('Select attendu : '+nom)
        opts=el.locator('option').evaluate_all('os=>os.map(o=>({value:o.value,label:o.textContent.trim(),disabled:o.disabled}))')
        match=[o for o in opts if o['value'] and not o['disabled'] and ((o['value']==str(val) and (libelle is None or normaliser(o['label'])==normaliser(libelle))) or (libelle is None and normaliser(o['label'])==normaliser(val)))]
        if len(match)!=1: raise ArretSecurise('Option non disponible ou libelle different : '+nom)
        selected=match[0]['value']
        el.select_option(value=selected)
        if el.input_value()!=selected: raise ArretSecurise('Option non selectionnee : '+nom)
    def saisir_texte(self,f,nom,valeur,*,simulation=False):
        # Ne jamais journaliser la valeur ni le message brut de Playwright.
        if simulation: print('  Saisie du champ : '+nom, flush=True)
        el=self.champ(f,nom)
        try:
            meta=el.evaluate('e => ({tag:e.tagName, type:e.type || "", readonly:!!e.readOnly, disabled:!!e.disabled})')
        except Exception:
            raise ArretSecurise('Impossible de lire le type du champ : '+nom) from None
        types={'text','tel','email','number','search','url','password','date','datetime-local','month','week','time','color','range'}
        typ=meta.get('type','')
        typ=typ if typ in types else 'autre'
        if simulation: print('    Type HTML : '+typ, flush=True)
        if meta.get('readonly') or meta.get('disabled'):
            raise ArretSecurise('Champ non modifiable : '+nom+' (type '+typ+')')
        if meta.get('tag') not in ('INPUT','TEXTAREA') or typ not in ('text','tel','email','number','search','url','autre'):
            raise ArretSecurise('Type de saisie non pris en charge : '+nom+' ('+typ+')')
        try:
            el.fill(valeur,timeout=15000)
            actuel=el.input_value()
        except Exception as exc:
            msg=str(exc).lower()
            if 'cannot type text into input[type=number]' in msg or 'malformed value' in msg or 'cannot type text into input type number' in msg:
                cause='format refuse par le champ numerique'
            elif 'timeout' in msg: cause='delai depasse'
            elif 'not editable' in msg: cause='champ non modifiable'
            elif 'not visible' in msg: cause='champ non visible'
            elif 'execution context was destroyed' in msg: cause='navigation pendant la saisie'
            else: cause='saisie refusee par le navigateur'
            raise ArretSecurise('Champ '+nom+' (type '+typ+') : '+cause) from None
        if actuel!=valeur:
            raise ArretSecurise('Champ '+nom+' (type '+typ+') : valeur modifiee par le portail ; aucune conversion automatique')
        if simulation: print('    OK : valeur attendue conservee', flush=True)

    def contacts_formulaire(self,f,contact1,contact2,*,simulation=False):
        # Les deux champs doivent recevoir la meme representation si l'un est numerique.
        if contact1!=contact2:
            raise ArretSecurise('Contacts divergents ; controle manuel')
        types=[self.champ(f,k).evaluate('e=>e.type') for k in ('contact1','contact2')]
        val=contact_numerique(contact1) if 'number' in types else contact1
        if simulation and val!=contact1:
            print('  Contacts : separateurs de presentation retires ; chiffres conserves',flush=True)
        return val

    def preparer(self,e,d,m,photo,*,simulation=False):
        self.garde()
        if not simulation: self.annee()
        from .donnees import date_obligatoire
        if d.etat!='A_INSCRIRE' or not identite_ok(e,d,date_obligatoire(self.cfg)): raise ArretSecurise('Identite non confirmee')
        f=self.formulaire(INSCRIPTION)
        if self.champ(f,'etudiant_id',False).input_value()!=d.identifiant: raise ArretSecurise('Dossier change')
        # Ne pas inventer la civilite, le sexe, la decision ou les contacts.
        if d.sexe and normaliser(d.sexe) not in ({'F','FEMININ'} if normaliser(e.sexe) in {'F','FEMININ'} else {'M','MASCULIN'} if normaliser(e.sexe) in {'M','MASCULIN'} else {normaliser(e.sexe)}): raise ArretSecurise('Sexe divergent')
        if self.cfg.get('ordre_parcours_niveau','parcours_niveau')=='parcours_niveau':
            self.choisir(f,'parc_id',m['parc_id'],m['parc_libelle'])
            self.choisir(f,'niv_id',m['niv_id'],m['niv_libelle'])
        else:
            self.choisir(f,'niv_id',m['niv_id'],m['niv_libelle'])
            self.choisir(f,'parc_id',m['parc_id'],m['parc_libelle'])
        for k,v in {'civilite':e.civilite,'sexe':e.sexe,'decision':e.decision,'situation_etudiant':e.situation}.items():
            el=self.champ(f,k)
            if el.evaluate('x=>x.tagName')=='SELECT': self.choisir(f,k,v)
            else: raise ArretSecurise('Type de champ non pris en charge : '+k)
        contact=self.contacts_formulaire(f,e.tel,e.contact2,simulation=simulation)
        for k,v in {'email_etudiant':e.mail,'contact1':contact,'contact2':contact,'cni':e.cni}.items():
            self.saisir_texte(f,k,v,simulation=simulation)
        self.champ(f,'photo',False).set_input_files(str(photo))
        # Les champs historiques de double graduation ne sont pas supposes ni forces.
        if not simulation: self.annee()
        self.garde()
        if self.champ(f,'niv_id').input_value()!=str(m['niv_id']) or self.champ(f,'parc_id').input_value()!=str(m['parc_id']): raise ArretSecurise('Niveau ou parcours change apres saisie')
        if not f.evaluate('e=>e.checkValidity()'): raise ArretSecurise('Formulaire incomplet selon les controles du portail')
        if self.champ(f,'etudiant_id',False).input_value()!=d.identifiant: raise ArretSecurise('Dossier change')
        return self.bouton(f)
    def envoyer(self,bouton):
        self.garde(); self.annee(); self._clic(bouton)
    def fiche(self,d,ip_attendu):
        self.garde(); self.annee()
        from .fiches import recuperer_pdf
        try:
            return recuperer_pdf(self.page,d,ip_attendu,self.cfg['annee'])
        except ValueError as e:
            raise ArretSecurise(str(e)) from None
