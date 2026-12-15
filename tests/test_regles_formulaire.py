import unittest,tempfile
from pathlib import Path
from datetime import date
from mesrs.donnees import Etudiant,photo_formulaire
from mesrs.site import Dossier,parser_dossier
from mesrs.regles_formulaire import completer_formulaire

class ReglesTests(unittest.TestCase):
    def setUp(self):
        self.e=Etudiant('L3',2,'X01','TEST0101000001','TEST EXEMPLE',date(2000,1,1),'CLASSE','test@example.invalid','0102030405',cni=' AB-12 ')
        self.d=Dossier('A_INSCRIRE','TEST EXEMPLE',date(2000,1,1),sexe='Féminin')
        self.cfg={'regles_formulaire':{'actif':True,'civilites':{'feminin':'mademoiselle','masculin':'monsieur'},'dupliquer_contact':True,'situation':'Celibataire','decision':'admis','valeurs_administratives_confirmees':False,'photo_commune':'photo_commune.png','photo_commune_autorisee':False}}
    def test_preview(self):
        e=completer_formulaire(self.e,self.d,self.cfg,'preparer')
        self.assertEqual((e.sexe,e.civilite,e.contact2,e.situation,e.decision,e.cni),('feminin','mademoiselle',self.e.tel,'Celibataire','admis',' AB-12 '))
        self.assertEqual(self.e.situation,'')
    def test_real_defaults_guard(self):
        e=completer_formulaire(self.e,self.d,self.cfg,'inscrire')
        self.assertEqual((e.situation,e.decision),('',''))
        self.cfg['regles_formulaire']['valeurs_administratives_confirmees']=True
        e=completer_formulaire(self.e,self.d,self.cfg,'inscrire')
        self.assertEqual((e.situation,e.decision),('Celibataire','admis'))
    def test_sexe_conflict(self):
        self.e.sexe='M'; self.assertRaises(ValueError,completer_formulaire,self.e,self.d,self.cfg,'preparer')
    def test_sexe_missing(self):
        self.d.sexe=''; self.assertRaises(ValueError,completer_formulaire,self.e,self.d,self.cfg,'preparer')
    def test_photo_guard(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);self.cfg['photos']=p
            (p/'photo_commune.png').write_bytes(b'\x89PNG\r\n\x1a\n')
            self.assertIsNotNone(photo_formulaire(self.e,self.cfg,'preparer'))
            self.assertIsNone(photo_formulaire(self.e,self.cfg,'inscrire'))
            self.cfg['regles_formulaire']['photo_commune_autorisee']=True
            self.assertIsNotNone(photo_formulaire(self.e,self.cfg,'inscrire'))
    def test_card(self):
        d=parser_dossier([], 'NOM\nTEST\nPRÉNOM(S)\nEXEMPLE\nDATE DE NAISSANCE\n01/01/2000\nSEXE\nFéminin\nInformations complémentaires\nSexe\n--Votre choix--','A_INSCRIRE','123')
        self.assertEqual((d.nom,d.date,d.sexe),('TEST EXEMPLE',date(2000,1,1),'Féminin'))
    def test_does_not_use_lower_sex(self):
        d=parser_dossier([], 'NOM\nTEST\nPRÉNOM(S)\nEXEMPLE\nDATE DE NAISSANCE\n01/01/2000\nInformations complémentaires\nSexe\nFéminin','A_INSCRIRE','123')
        self.assertEqual(d.sexe,'')
