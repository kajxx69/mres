import unittest
from unittest.mock import Mock
from mesrs.campagne import verifier_tableau_bord
from mesrs.site import Plateforme, ArretSecurise

T='Espace établissement privé\nEP0312 · PIGIER ABIDJAN — 2026-2027\nTableau de bord'

class CampagneTests(unittest.TestCase):
    def test_capture(self):
        self.assertEqual(verifier_tableau_bord(T,'2026-2027'),'2026-2027')
    def test_mauvaise_campagne(self):
        with self.assertRaises(ValueError): verifier_tableau_bord(T,'2025-2026')
    def test_mauvais_etablissement(self):
        with self.assertRaises(ValueError): verifier_tableau_bord(T.replace('EP0312','EP0313'),'2026-2027')
    def test_ambiguite(self):
        with self.assertRaises(ValueError): verifier_tableau_bord(T+'\n'+T,'2026-2027')
    def test_titre_absent(self):
        with self.assertRaises(ValueError): verifier_tableau_bord(T.replace('Tableau de bord','Autre'),'2026-2027')
    def test_onglet_independant(self):
        page=Mock(); p=Plateforme(page,{'annee':'2026-2027'}); p.garde=Mock()
        onglet=page.context.new_page.return_value
        onglet.url='https://inscription.mesrs-ci.net/index'
        onglet.goto.return_value.status=200
        onglet.locator.return_value.count.return_value=0
        onglet.locator.return_value.inner_text.return_value=T
        self.assertEqual(p.annee(),'2026-2027')
        onglet.close.assert_called_once(); page.goto.assert_not_called()
        page.context.new_page.assert_called_once()
    def test_redirection(self):
        page=Mock(); p=Plateforme(page,{'annee':'2026-2027'}); p.garde=Mock()
        onglet=page.context.new_page.return_value; onglet.url='https://inscription.mesrs-ci.net/web/login'; onglet.goto.return_value.status=200
        with self.assertRaises(ArretSecurise): p.annee()
        onglet.close.assert_called_once()
