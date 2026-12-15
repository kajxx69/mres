import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from mesrs.site import Plateforme, ArretSecurise
from main import travail

class PreparationTests(unittest.TestCase):
    def test_site_simulation_ne_verifie_pas_annee(self):
        p=Plateforme(Mock(),{})
        p.garde=Mock(); p.annee=Mock(side_effect=ArretSecurise('annee'))
        with self.assertRaisesRegex(ArretSecurise,'Identite non confirmee'):
            p.preparer(Mock(), SimpleNamespace(etat='INCONNU'),{},None,simulation=True)
        p.annee.assert_not_called()
    def test_site_reel_conserve_annee(self):
        p=Plateforme(Mock(),{})
        p.garde=Mock(); p.annee=Mock(side_effect=ArretSecurise('annee'))
        with self.assertRaisesRegex(ArretSecurise,'annee'):
            p.preparer(Mock(),Mock(),{},None)
        p.annee.assert_called_once()
    def test_travail_simulation_sans_envoi(self):
        e=SimpleNamespace(niveau='M1',ligne=2,matricule='TEST',ip='TEST')
        cfg={'annee':'2025-2026','pause_secondes':0}
        args=SimpleNamespace(mode='preparer')
        journal=Mock(); journal.etat.return_value=None
        site=Mock(); site.consulter.return_value=SimpleNamespace(etat='A_INSCRIRE')
        with patch('main.identite_ok',return_value=True), patch('main.completer_formulaire',return_value=e), patch('main.controle_inscription',return_value=[]), patch('main.mapping',return_value={}), patch('main.photo_formulaire',return_value='photo.png'), patch('builtins.input',return_value=''):
            travail(cfg,args,[e],journal,site)
        site.annee.assert_not_called()
        site.preparer.assert_called_once_with(e,site.consulter.return_value,{},'photo.png',simulation=True)
        site.envoyer.assert_not_called(); journal.reserver.assert_not_called(); journal.confirmer.assert_not_called()
        journal.trace.assert_called_once_with('PREPARATION_SANS_CAMPAGNE',e,'FORMULAIRE_PREPARE_NON_ENVOYE','')
