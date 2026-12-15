"""Test en lecture seule du controle de resume integre en V1.6.8."""
import json
from pathlib import Path
from mesrs.fiches import trouver_formulaire
from mesrs.resume import lire_resume, resume_conforme


def verifier(context, cfg):
    page, _, _, ip, numero = trouver_formulaire(context)
    texte = page.locator('body').inner_text()
    r = lire_resume(texte)
    if (r['ip'], r['numero']) != (ip, numero):
        raise ValueError('Identifiants divergents')
    # Dossier deja valide utilise pour le test precedent : M1, parcours finance.
    m = {'parc_libelle': 'BTS FINANCES COMPTABILITE ET GESTION DES ENTREPRISES',
         'niv_libelle': 'Master 1 (M1)'}
    if not resume_conforme(texte, m):
        raise ValueError('Resume non conforme au dossier M1 finance attendu')
    print('RESUME_CONFORME : identite, dossier VALIDE, date, etablissement, parcours et niveau.')
    # Uniquement un constat : aucun changement de configuration ni validation.
    from mesrs.donnees import normaliser
    annee = normaliser(cfg['annee_libelle'])
    print('Campagne visible dans le resume :', 'OUI' if annee in normaliser(texte) else 'NON')
    print('Aucune inscription ni modification effectuee.')


def main():
    from playwright.sync_api import sync_playwright
    cfg = json.loads(Path(__file__).with_name('config.json').read_text(encoding='utf-8-sig'))
    if input('Autorisation de consulter un dossier existant (OUI) : ').strip() != 'OUI':
        return
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=False)
        try:
            context = browser.new_context()
            page = context.new_page()
            page.goto('https://inscription.mesrs-ci.net/web/login', wait_until='domcontentloaded', timeout=60000)
            print('Connectez-vous et ouvrez le resume deja valide du dossier M1 finance utilise precedemment.')
            print('Ne validez aucune inscription et ne cliquez pas sur Imprimer.')
            input('Entree quand le resume complet est visible : ')
            try:
                verifier(context, cfg)
            except ValueError as e:
                print('ARRET :', e)
            input('Entree pour fermer : ')
        finally:
            browser.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('ARRET :', type(e).__name__, '- aucune inscription effectuee.')
