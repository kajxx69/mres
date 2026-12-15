import unittest
from unittest.mock import Mock
from mesrs.resume import lire_resume, resume_conforme
from mesrs.site import Plateforme

T="""Resume d'inscription
Identifiant permanent
TEST0101000001
N de dossier
TEST123456
Date de validation
15/12/2026 13:34:43
Etat du dossier
VALIDE
Informations sur l'inscription
ETABLISSEMENT
PIGIER ABIDJAN
FILIERE
BTS FINANCES COMPTABILITE ET GESTION DES
ENTREPRISES
NIVEAU
Master 1 (M1)
CONTACTS
0000000000 / 0000000000
EMAIL
exemple@example.org
Version 1.0
Copyright
"""
M={'parc_libelle':'BTS FINANCES COMPTABILITE ET GESTION DES ENTREPRISES','niv_libelle':'Master 1 (M1)'}
class ResumeTests(unittest.TestCase):
    def test_resume(self):
        self.assertTrue(resume_conforme(T,M))
        self.assertEqual(lire_resume(T)['numero'],'TEST123456')
    def test_divergence(self):
        for v in (T.replace('PIGIER ABIDJAN','AUTRE'),T.replace('Master 1 (M1)','Master 2 (M2)'),T.replace('ENTREPRISES','AUTRE')):
            self.assertFalse(resume_conforme(v,M))
    def test_non_valide(self):
        self.assertFalse(resume_conforme(T.replace('VALIDE','INCOMPLET'),M))
    def test_ambigu(self):
        self.assertFalse(resume_conforme(T+'\nNIVEAU\nMaster 1 (M1)',M))
    def test_campagne_toujours_requise(self):
        p=Plateforme(Mock(),{}); p.garde=Mock(); p.page.locator.return_value.inner_text.return_value=T
        self.assertFalse(p.fiche_conforme(M))
