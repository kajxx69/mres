import unittest
from unittest.mock import Mock
from contextlib import redirect_stdout
from io import StringIO
from mesrs.site import Plateforme, ArretSecurise, contact_numerique

class ContactNumeriqueTests(unittest.TestCase):
    def test_conservation_chiffres(self):
        for brut, attendu in [('+225 07 12 34 56 78','2250712345678'),('07-12-34-56-78','0712345678'),('0102030405','0102030405'),('12345678','12345678'),('0000000000','0000000000'),('07\u202f12\u00a034 56 78','0712345678')]:
            with self.subTest(brut=brut): self.assertEqual(contact_numerique(brut),attendu)
    def test_ambigu(self):
        for brut in ('0123456789 / 0987654321','0123456789 0987654321','0123456789-0987654321','+225 0123456789 +225 0987654321','tel 0123456789','1e10','12.34',''):
            with self.subTest(brut=brut), self.assertRaises(ArretSecurise): contact_numerique(brut)
    def test_meme_valeur_types_differents(self):
        p=Plateforme(Mock(),{}); p.champ=Mock(); p.champ.return_value.evaluate.side_effect=['number','tel']
        out=StringIO()
        with redirect_stdout(out): result=p.contacts_formulaire(Mock(),'+225 0123456789','+225 0123456789',simulation=True)
        self.assertEqual(result,'2250123456789'); self.assertNotIn(result,out.getvalue())
    def test_texte_conserve(self):
        p=Plateforme(Mock(),{}); p.champ=Mock(); p.champ.return_value.evaluate.side_effect=['tel','text']
        self.assertEqual(p.contacts_formulaire(Mock(),'+225 0123456789','+225 0123456789'),'+225 0123456789')
    def test_divergence(self):
        p=Plateforme(Mock(),{}); p.champ=Mock()
        with self.assertRaises(ArretSecurise): p.contacts_formulaire(Mock(),'0123456789','0987654321')
        p.champ.assert_not_called()
