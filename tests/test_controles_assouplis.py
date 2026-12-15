import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from mesrs.donnees import Etudiant, controle_identite, controle_inscription, date_obligatoire, validation_requise
from mesrs.site import identite_ok

IP = 'ABCD1503990001'   # date incluse dans l'IP : 15/03/99


def etu(**kw):
    v = dict(niveau='L3', ligne=2, matricule='123', ip=IP, nom='KOFFI Ama', date=None, classe='LPCF3',
             mail='a@b.ci', tel='0700000000', cni='C1', contact2='0700000000')
    v.update(kw)
    return Etudiant(**v)


class ReglagesTests(unittest.TestCase):
    def test_valeurs_par_defaut_strictes(self):
        self.assertTrue(date_obligatoire({})); self.assertTrue(validation_requise({}))
        self.assertFalse(date_obligatoire({'controles': {'date_naissance_obligatoire': False}}))
        self.assertFalse(validation_requise({'controles': {'validation_individuelle': False}}))


class DateFacultativeTests(unittest.TestCase):
    def test_audit_sans_date(self):
        self.assertIn('NAISSANCE_A_CONTROLER', controle_identite(etu(), set()))
        self.assertEqual(controle_identite(etu(), set(), False), [])

    def test_date_presente_toujours_controlee(self):
        e = etu(date=date(1999, 3, 16))
        self.assertIn('IP_DATE_DIVERGENTE', controle_identite(e, set(), False))

    def test_identite_portail_sans_date_excel(self):
        d = SimpleNamespace(nom='Koffi Ama', ip=IP, date=date(1999, 3, 15))
        self.assertFalse(identite_ok(etu(), d))                    # mode strict : refuse
        self.assertTrue(identite_ok(etu(), d, False))
        self.assertFalse(identite_ok(etu(nom='AUTRE Nom'), d, False))       # nom different
        self.assertFalse(identite_ok(etu(), SimpleNamespace(nom='Koffi Ama', ip=IP, date=date(1999, 3, 16)), False))  # date portail != IP
        self.assertFalse(identite_ok(etu(), SimpleNamespace(nom='Koffi Ama', ip=IP, date=None), False))
        self.assertFalse(identite_ok(etu(), SimpleNamespace(nom='Koffi Ama', ip='ZZZZ1503990001', date=date(1999, 3, 15)), False))

    def test_date_excel_presente_reste_prioritaire(self):
        d = SimpleNamespace(nom='Koffi Ama', ip=IP, date=date(1999, 3, 15))
        self.assertFalse(identite_ok(etu(date=date(2000, 1, 1)), d, False))


class ValidationTests(unittest.TestCase):
    def test_validation_facultative(self):
        with patch('mesrs.donnees.photo_formulaire', return_value=Path('p.png')), patch('mesrs.donnees.mapping', return_value={}):
            strict = controle_inscription(etu(), {})
            libre = controle_inscription(etu(), {'controles': {'validation_individuelle': False}})
        self.assertIn('VALIDATION_ABSENTE', strict)
        self.assertNotIn('VALIDATION_ABSENTE', libre)


if __name__ == '__main__':
    unittest.main()
