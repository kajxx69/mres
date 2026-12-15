"""Connexion au portail MESRS.

Saisie automatique des identifiants sur la page officielle uniquement.
Aucun contournement de captcha : s'il y en a un, ou si la page n'est pas reconnue,
le programme attend qu'une personne se connecte dans la fenetre, puis reprend seul.
Une seule tentative automatique, pour ne pas bloquer le compte.
"""
import time
from urllib.parse import urlsplit
from .donnees import ORIGINE
from .site import ArretGlobal

LOGIN = '/web/login'
CAPTCHA = 'iframe[src*="captcha"], [class*="captcha"], [id*="captcha"]'


def _sur_portail(page):
    u = urlsplit(page.url)
    return f'{u.scheme}://{u.netloc}' == ORIGINE


def _visibles(loc):
    return [loc.nth(i) for i in range(loc.count()) if loc.nth(i).is_visible()]


def est_connecte(page):
    try:
        return (_sur_portail(page) and urlsplit(page.url).path.rstrip('/') != LOGIN
                and page.locator('input[type=password]').count() == 0)
    except Exception:
        return False


def attendre_connexion(page, delai):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if est_connecte(page):
            return True
        page.wait_for_timeout(1000)
    return False


def saisie_automatique(page, utilisateur, mot_de_passe):
    """Renvoie False sans rien saisir si la page n'est pas reconnue sans ambiguite."""
    if not _sur_portail(page) or page.locator(CAPTCHA).count():
        return False
    mdp = _visibles(page.locator('input[type=password]'))
    if len(mdp) != 1:
        return False
    form = mdp[0].locator('xpath=ancestor::form[1]')
    if form.count() != 1:
        return False
    ids = _visibles(form.locator('input:not([type]), input[type=text], input[type=email]'))
    if len(ids) != 1:
        return False
    boutons = [b for b in _visibles(form.locator('button, input[type=submit]'))
               if b.is_enabled() and b.evaluate('e => e.type === "submit"')]
    if len(boutons) != 1:
        return False
    ids[0].fill(utilisateur)
    mdp[0].fill(mot_de_passe)
    boutons[0].click(timeout=15000)
    try:
        page.wait_for_load_state('domcontentloaded', timeout=60000)
    except Exception:
        pass
    return True


def connecter(page, identifiants, *, delai_auto=30, delai_manuel=300):
    page.goto(ORIGINE + LOGIN, wait_until='domcontentloaded', timeout=60000)
    if est_connecte(page):
        return 'DEJA_CONNECTE'
    if identifiants and saisie_automatique(page, *identifiants):
        if attendre_connexion(page, delai_auto):
            return 'CONNEXION_AUTOMATIQUE'
        print('Connexion automatique non aboutie (identifiants refuses, captcha ou etape supplementaire).')
        print('Aucune nouvelle tentative automatique. Si le mot de passe a change : relancer avec --identifiants')
    else:
        print('Page de connexion non reconnue ou captcha present : connexion manuelle necessaire.')
    print(f'Connectez-vous dans la fenetre Edge : le programme reprend seul des la connexion detectee ({delai_manuel // 60} min max).')
    if attendre_connexion(page, delai_manuel):
        return 'CONNEXION_MANUELLE'
    raise ArretGlobal('Connexion au portail non obtenue')
