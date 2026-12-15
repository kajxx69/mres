"""Recuperation et verification de la fiche officielle, sans modification du portail."""
from io import BytesIO
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit, urljoin

ORIGINE = 'https://inscription.mesrs-ci.net'
PDF = '/etablissement-imprime-fiche-inscription.pdf'


def normaliser(s):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD', s).upper()
                            if not unicodedata.combining(c)).split())


def contient(s, valeur):
    return bool(re.search(r'(?<![A-Z0-9])' + re.escape(valeur) + r'(?![A-Z0-9])', s))


def verifier_pdf(data, ip, numero):
    from pypdf import PdfReader
    if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-2048:] or len(data) > 20_000_000:
        raise ValueError('Reponse PDF non reconnue')
    try:
        r = PdfReader(BytesIO(data))
        if r.is_encrypted or not 1 <= len(r.pages) <= 10:
            raise ValueError('PDF illisible ou nombre de pages inattendu')
        t = normaliser(' '.join(p.extract_text() or '' for p in r.pages))
    except Exception:
        raise ValueError('Impossible de lire le contenu du PDF') from None
    if not contient(t, ip) or not contient(t, numero):
        raise ValueError('IP ou numero de dossier non concordant dans le PDF')
    annees = set(re.findall(r"FICHE D['\u2019]INSCRIPTION\s+(20\d{2})\s*[-\u2013]\s*(20\d{2})", t))
    if len(annees) != 1:
        raise ValueError('Annee non identifiable dans le PDF')
    a, b = next(iter(annees))
    if int(b) != int(a) + 1:
        raise ValueError('Annee de fiche incoherente')
    return a + '-' + b


def officiel(url):
    u = urlsplit(url)
    return u.scheme == 'https' and u.netloc == 'inscription.mesrs-ci.net'


def extraire_identifiants(texte):
    """Lire uniquement les valeurs associees aux libelles du resume."""
    t = normaliser(texte)
    if not re.search(r"RESUME D['\u2019]INSCRIPTION", t):
        raise ValueError('Resume inscription non reconnu')
    etats = re.findall(r'ETAT DU DOSSIER\s*[:#]?\s*([A-Z]+)', t)
    if etats != ['VALIDE']:
        raise ValueError('Etat VALIDE non confirme ou ambigu')
    ips = re.findall(r'IDENTIFIANT PERMANENT\s*:?\s*([A-Z]{4}[0-9]{10})(?![A-Z0-9])', t)
    numeros = re.findall(r'N(?:[°ºO]|UMERO)?\s*DE DOSSIER\s*:?\s*([A-Z0-9]{5,30})(?![A-Z0-9])', t)
    if len(ips) != 1 or len(numeros) != 1 or not any(c.isdigit() for c in numeros[0]):
        raise ValueError('IP ou numero de dossier non identifiable de facon unique')
    return ips[0], numeros[0]


def trouver_formulaire(context):
    candidats = []
    resume_detecte = False
    for page in context.pages:
        if not officiel(page.url):
            continue
        texte = page.locator('body').inner_text()
        if not re.search(r"RESUME D['\u2019]INSCRIPTION", normaliser(texte)):
            continue
        resume_detecte = True
        ip, numero = extraire_identifiants(texte)
        for f in page.locator('form').all():
            action = urljoin(page.url, f.get_attribute('action') or '')
            if action != ORIGINE + PDF or (f.get_attribute('method') or '').upper() != 'POST' or not f.is_visible():
                continue
            bouton = f.get_by_role('button', name=re.compile(r"Imprimer fiche d['\u2019]inscription", re.I))
            dossier = f.locator('input[type=hidden][name=dossier_id]')
            if bouton.count() != 1 or not bouton.is_visible() or not bouton.is_enabled() or dossier.count() != 1:
                continue
            if not re.fullmatch(r'[0-9]+', dossier.input_value()):
                continue
            if bouton.get_attribute('formaction') or bouton.get_attribute('formmethod'):
                continue
            candidats.append((page, f, dossier.input_value(), ip, numero))
    if len(candidats) != 1:
        raise ValueError('Formulaire impression absent ou ambigu' if resume_detecte else 'Resume inscription absent ; ouvrir une fiche deja validee')
    return candidats[0]



def recuperer_pdf(page, d, ip_attendu, annee_attendue):
    """Uniquement le resume du dossier courant, dans la session autorisee."""
    context = page.context
    p, f, dossier, ip, numero = trouver_formulaire(context)
    if p is not page or d.etat != 'DEJA_INSCRIT' or dossier != d.identifiant:
        raise ValueError('Dossier impression divergent')
    if ip != ip_attendu or (d.ip and d.ip != ip) or (d.numero and d.numero != numero):
        raise ValueError('Identite ou numero de dossier divergent')
    champs = f.evaluate('f => Array.from(new FormData(f).entries()).map(([k,v]) => [k, typeof v === "string" ? v : null])')
    if any(not isinstance(k,str) or not isinstance(v,str) for k,v in champs) or len({k for k,v in champs}) != len(champs):
        raise ValueError('Formulaire impression non pris en charge')
    donnees = dict(champs)
    if donnees.get('dossier_id') != dossier:
        raise ValueError('Dossier change pendant le controle')
    if extraire_identifiants(page.locator('body').inner_text()) != (ip, numero) or not officiel(page.url):
        raise ValueError('Resume change pendant le controle')
    r = context.request.post(ORIGINE + PDF, form=donnees, headers={'Origin': ORIGINE, 'Referer': page.url}, max_redirects=0, timeout=60000)
    try:
        if not r.ok or not r.headers.get('content-type','').lower().startswith('application/pdf'):
            raise ValueError('Le portail ne renvoie pas un PDF valide')
        b = r.body()
        annee = verifier_pdf(b,ip,numero)
        if annee != annee_attendue:
            raise ValueError('Campagne PDF differente de la campagne configuree')
        return b
    finally:
        r.dispose()


def enregistrer_pdf(cible, data):
    """Ne jamais remplacer une fiche existante non identique."""
    cible.parent.mkdir(parents=True,exist_ok=True)
    try:
        with cible.open('xb') as f:
            f.write(data)
    except FileExistsError:
        if cible.read_bytes() != data:
            raise ValueError('Fiche existante differente ; aucun remplacement')
        return 'PDF_DEJA_PRESENT'
    return 'PDF_VERIFIE_ENREGISTRE'
