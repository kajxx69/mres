"""Test en lecture seule. Aucune inscription ni modification distante."""
from pathlib import Path
from mesrs.donnees import charger_config, ORIGINE
from mesrs.site import Plateforme, ArretSecurise
from playwright.sync_api import sync_playwright


def main():
    cfg=charger_config(Path(__file__).resolve().parent/'config.json')
    if input('Autorisation de consulter le tableau de bord (OUI) : ').strip()!='OUI': return
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=False)
        etape="creation du contexte"
        try:
            contexte=browser.new_context(accept_downloads=False)
            page=contexte.new_page()
            etape="ouverture du portail"
            page.goto(ORIGINE+'/web/login',wait_until='domcontentloaded',timeout=60000)
            print('Connectez-vous dans cette fenetre. Aucune inscription ne sera effectuee.')
            input('Entree lorsque le tableau de bord est visible : ')
            etape='verification du tableau de bord dans un second onglet'
            print('CAMPAGNE_TABLEAU_BORD_CONFIRMEE :',Plateforme(page,cfg).annee())
            print('Etablissement : EP0312 - PIGIER ABIDJAN')
            print('Aucune inscription ni modification effectuee.')
        except (ArretSecurise,ValueError) as e:
            print('ARRET :',str(e))
        except Exception as e:
            print('ARRET :',type(e).__name__, '| Etape :',etape)
            if 'Please use browser.new_context()' in str(e):
                print('Contexte mono-onglet incompatible.')
            elif 'Timeout' in type(e).__name__:
                print('Delai de chargement depasse.')
            input('Examinez la page sans inscription ; Entree pour fermer : ')
        finally:
            browser.close()

if __name__=='__main__': main()
