"""Releve MESRS local en lecture seule. Aucun formulaire n'est soumis."""
from pathlib import Path
from datetime import datetime
from urllib.parse import urlsplit
import json
import re
import unicodedata

ORIGINE = 'https://inscription.mesrs-ci.net'
CHAMPS = {
    'parc_id': ('parc_id', 'parcours_id', 'parcours', 'parcours de formation'),
    'niv_id': ('niv_id', 'niveau_id', 'niveau', 'niveau d etudes', 'niveau de formation'),
    'civilite': ('civilite', 'titre civilite'),
    'sexe': ('sexe', 'genre'),
    'situation_etudiant': ('situation_etudiant', 'situation_matrimoniale', 'situation matrimoniale'),
    'decision': ('decision', 'decision administrative', 'decision de fin d annee precedente'),
}

def norm(s):
    s = unicodedata.normalize('NFKD', s or '')
    return re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in s if not unicodedata.combining(c)).lower()).strip()

ALIASES = {k: {norm(x) for x in v} for k, v in CHAMPS.items()}

def officiel(url):
    u = urlsplit(url)
    return u.scheme == 'https' and u.netloc == 'inscription.mesrs-ci.net'

# The page text is consulted only inside the browser; no identity data is returned.
SCAN = r'''() => {
 const roots = [document];
 for (let i=0; i<roots.length; i++) {
   for (const e of roots[i].querySelectorAll('*')) if (e.shadowRoot) roots.push(e.shadowRoot);
 }
 const all = q => roots.flatMap(r => [...r.querySelectorAll(q)]);
 const norm = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
 const text = norm(document.body?.innerText || '');
 const labels = s => {
   const r=s.getRootNode();
   const l=[...Array.from(s.labels || []).map(x=>x.textContent.trim()),s.getAttribute('aria-label') || ''];
   for(const id of (s.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean)) {
     const e=r.getElementById?.(id) || document.getElementById(id); if(e) l.push(e.textContent.trim());
   }
   for(let p=s.parentElement,i=0;p && i<3;p=p.parentElement,i++) {
     const ls=p.querySelectorAll('label'); if(ls.length===1) {l.push(ls[0].textContent.trim());break;}
   }
   return l;
 };
 const selects=all('select').map(s=>({name:s.name || '',id:s.id || '',labels:labels(s),
   options:Array.from(s.options).map(o=>({id:o.value,libelle:o.textContent.trim(),desactive:o.disabled || !!o.closest('optgroup[disabled]')}))}));
 const custom=all('[role="combobox"], .select2-container, .chosen-container, [aria-haspopup="listbox"]');
 return {selects, custom:custom.length, listbox:all('[role="listbox"]').length,
   forms:all('form').length, ready:document.readyState,
   marqueurs:{parcours:text.includes('parcours'),niveau:text.includes('niveau'),
      infos:text.includes('informations complementaires'),validation:text.includes('valider l\u2019inscription') || text.includes("valider l'inscription"),
      connexion:!!document.querySelector('input[type=password]')}};
}'''

def analyser(data):
    found = {k: [] for k in CHAMPS}
    for s in data['selects']:
        tokens = {norm(x) for x in [s['name'], s['id'], *s['labels']]}
        keys = [k for k, aliases in ALIASES.items() if tokens & aliases]
        if len(keys) == 1:
            found[keys[0]].append(s['options'])
    result = {k: v[0] for k,v in found.items() if len(v)==1}
    ambigus = [k for k,v in found.items() if len(v)>1]
    diag = {'listes_natives':len(data['selects']), 'listes_personnalisees':data['custom'],
            'listbox':data['listbox'], 'formulaires':data['forms'], 'etat_page':data['ready'],
            'marqueurs':data['marqueurs'], 'champs_reconnus':list(result), 'champs_ambigus':ambigus}
    if not {'parc_id','niv_id'} <= result.keys() or ambigus:
        return None, diag
    return result, diag

def relever(context):
    candidats=[]; diagnostics=[]
    for i,page in enumerate(context.pages,1):
        if page.is_closed(): continue
        # Synchronize the Playwright event loop after the terminal input.
        try: page.wait_for_timeout(500)
        except Exception: continue
        if not officiel(page.url):
            diagnostics.append({'onglet':i,'site_officiel':False}); continue
        for j,frame in enumerate(page.frames,1):
            if not officiel(frame.url):
                diagnostics.append({'onglet':i,'cadre':j,'site_officiel':False}); continue
            try:
                result,diag=analyser(frame.evaluate(SCAN))
                diagnostics.append({'onglet':i,'cadre':j,'site_officiel':True,**diag})
                if result is not None: candidats.append((page,result))
            except Exception as e:
                diagnostics.append({'onglet':i,'cadre':j,'erreur':type(e).__name__})
    return candidats, diagnostics

def main():
    from playwright.sync_api import sync_playwright
    if input('Autorisation institutionnelle de consulter le portail (OUI) : ').strip()!='OUI': return
    dossier=Path(__file__).resolve().parent/'sorties'; dossier.mkdir(exist_ok=True)
    cible=dossier/('releve_options_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
    diagnostic=dossier/'diagnostic_releve_options_v4.json'; releves=[]
    with sync_playwright() as p:
        print('[1/3] Demarrage de Microsoft Edge...', flush=True)
        try:
            browser=p.chromium.launch(channel='msedge',headless=False)
        except Exception as exc:
            print('ECHEC DEMARRAGE EDGE :', type(exc).__name__, str(exc))
            return
        try:
            print('[2/3] Creation du contexte et de l onglet...', flush=True)
            try:
                context=browser.new_context(); page=context.new_page()
            except Exception as exc:
                print('ECHEC CREATION ONGLET :', type(exc).__name__, str(exc))
                return
            print('[3/3] Ouverture du portail...', flush=True)
            try:
                page.goto(ORIGINE+'/web/login',wait_until='domcontentloaded',timeout=60000)
            except Exception as exc:
                print('ECHEC OUVERTURE PORTAIL :', type(exc).__name__, str(exc))
                if page.is_closed():
                    try: page=context.new_page()
                    except Exception:
                        print('Le navigateur ne permet plus d ouvrir un onglet.'); return
                print('Le navigateur reste ouvert. Saisissez manuellement cette adresse :')
                print(ORIGINE+'/web/login')
                try: page.bring_to_front()
                except Exception: pass
            print('V4 - utilisez UNIQUEMENT cette nouvelle fenetre Edge.')
            print('Connectez-vous, ouvrez un dossier par IP. Ne validez pas le formulaire.')
            while True:
                choix=input('Entree = relever ; F = afficher la fenetre pilotee ; Q = quitter : ').strip().upper()
                if choix=='Q': break
                if choix=='F':
                    pages=[x for x in context.pages if not x.is_closed()]
                    if pages: pages[-1].bring_to_front()
                    print('Verifiez la page qui vient de passer au premier plan.'); continue
                if choix: continue
                candidats,diags=relever(context)
                diagnostic.write_text(json.dumps(diags,ensure_ascii=False,indent=2),encoding='utf-8')
                print(f'Onglets : {len(context.pages)} ; candidats : {len(candidats)}')
                for d in diags:
                    print('  '+json.dumps(d,ensure_ascii=False))
                if len(candidats)!=1:
                    pages=[x for x in context.pages if not x.is_closed()]
                    if pages: pages[-1].bring_to_front()
                    print('La fenetre pilotee a ete remise au premier plan. Verifiez son contenu.')
                    print('Diagnostic :',diagnostic)
                    if len(candidats)>1: print('Fermez les autres formulaires ouverts, puis recommencez.')
                    elif any(d.get('listes_personnalisees',0)>0 for d in diags):
                        print('Controles personnalises detectes. Aucun identifiant technique ne sera devine.')
                    continue
                _,options=candidats[0]; releves.append(options)
                cible.write_text(json.dumps(releves,ensure_ascii=False,indent=2),encoding='utf-8')
                for k,opts in options.items():
                    print('\n'+k)
                    for o in opts:
                        if o['id'] and not o['desactive']: print('  '+o['id']+' : '+o['libelle'])
                print('\nFichier :',cible)
                print('Si les niveaux dependent du parcours, choisissez un parcours manuellement et relevez encore. Q pour quitter.')
        finally:
            try: browser.close()
            except Exception as exc: print('Fermeture du navigateur :', type(exc).__name__)

if __name__=='__main__':
    try: main()
    except KeyboardInterrupt: print('\nReleve interrompu.')
    except Exception as e:
        print('Arret :',type(e).__name__)
        print('Le detail est masque hors des etapes de demarrage pour proteger les donnees du dossier.')
