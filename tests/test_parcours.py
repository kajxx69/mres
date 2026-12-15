import json
from copy import deepcopy
import tempfile
import unittest
from pathlib import Path
from openpyxl import Workbook
from mesrs.parcours import identifier, resoudre, etat
from mesrs.import_excel import importer

CFG = json.loads((Path(__file__).resolve().parents[1]/'config.exemple.json').read_text(encoding='utf-8'))
R = CFG['regles_classes']

class ParcoursTests(unittest.TestCase):
    def test_mae(self):
        for code,n in [('LMAE1A','M1'),('SMAE2A','M2'),('MAE2_St*','M2'),('MAE2*','M2')]:
            m=identifier(code,R)
            self.assertEqual((m['niveau'],m['filiere'],m['parc_id_historique']), (n,'MAE','59'))
            self.assertTrue(m['association_confirmee'])
            self.assertEqual(etat(m),'CONFIGURE')
    def test_mafida(self):
        for code in ('LMAFIDA1A','SMAFIDA1*','SMAFIDA2A'):
            m=identifier(code,R)
            self.assertEqual(m['filiere'],'MAFIDA')
            self.assertEqual(m['parc_id_historique'],'42')
            self.assertTrue(m['association_confirmee'])
    def test_masters_confirmes(self):
        for code in ('SMACG2A','LMAGIR1*','LMMA1A','SMAFIC1A'):
            self.assertEqual(etat(identifier(code,R)), 'CONFIGURE')
    def test_unknown(self):
        for code in ('ABANDONA','XMAE2','MAE3','MAE2OTHER','', 'MAFIDA11'):
            self.assertEqual(identifier(code,R),{})
    def test_l3(self):
        for code in ('SLPRGL3A','FLPCF3*','LPGE3_St*'):
            self.assertEqual(identifier(code,R)['niveau'],'L3')
    def test_exact_conflict(self):
        cfg={**CFG,'classes':{'SMAE2A':{'niveau':'M1'}}}
        self.assertEqual(resoudre('SMAE2A',cfg),{})
    def test_exact_custom(self):
        custom={'niveau':'M2','parc_id':'7','parc_libelle':'TEST','niv_id':'9','niv_libelle':'Master 2'}
        self.assertEqual(resoudre('AUTRE',{**CFG,'classes':{'AUTRE':custom}}),custom)
    def test_import_inference_and_conflict(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'liste.xlsx'; w=Workbook(); s=w.active; s.title='Liste libre'
            s.append(['Matricule','IP','Nom complet','Classe','Niveau'])
            s.append(['A','TEST0101000001','TEST EXEMPLE','SMAE2A',None])
            s.append(['B','TEST0201000001','AUTRE EXEMPLE','SMAE2A','M1'])
            w.save(p); w.close()
            e,_=importer(p,regles_classes=R)
            self.assertEqual([x.niveau for x in e],['M2','NON_DETERMINE'])
    def test_no_id_historique_used(self):
        regles=deepcopy(R)
        regles['filieres']['MAE']['parc_id']=''
        regles['niveaux']['M2']['id']=''
        m=identifier('SMAE2A',regles)
        self.assertEqual((m['parc_id'],m['niv_id']),('',''))
        self.assertEqual(etat(m),'IDS_PORTAIL_A_RELEVER')
        m.update(parc_id='59',niv_id='123')
        self.assertEqual(etat(m),'CONFIGURE')

if __name__=='__main__': unittest.main()
