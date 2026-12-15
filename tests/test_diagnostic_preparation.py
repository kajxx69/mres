import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
from io import StringIO
from main import travail

class DiagnosticTests(unittest.TestCase):
    def test_arret_sans_donnees_ni_envoi(self):
        e=SimpleNamespace(niveau='M1',ligne=2,matricule='TEST',ip='TEST')
        journal=Mock(); journal.etat.return_value=None
        site=Mock(); site.consulter.side_effect=RuntimeError('Execution context was destroyed SECRET_TEST')
        with patch('sys.stdout',new_callable=StringIO) as output, patch('builtins.input',return_value=''):
            travail({'annee':'2025-2026','pause_secondes':0},SimpleNamespace(mode='preparer'),[e],journal,site)
        text=output.getvalue()
        self.assertIn('recherche du dossier sur le portail',text)
        self.assertIn('Contexte de navigation detruit',text)
        self.assertIn('main.py:',text)
        self.assertNotIn('SECRET_TEST',text)
        site.envoyer.assert_not_called(); journal.reserver.assert_not_called()
