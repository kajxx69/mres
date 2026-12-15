import unittest,tempfile
from pathlib import Path
from openpyxl import Workbook
from mesrs.import_excel import importer
from mesrs.donnees import controle_identite

class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'nom_arbitraire.xlsx'
    def make(self,rows,title='Promotion libre'):
        w=Workbook();s=w.active;s.title=title
        for r in rows:s.append(r)
        w.save(self.path)
    def test_reordered_split_names(self):
        self.make([['Rapport'],[],['Filière','Prénoms','Identifiant permanent','Date de naissance','Nom','Niveau','Matricule étudiant'],['F1','EXEMPLE','TEST0101000001','01/01/2000','TEST','Master 1','AB012']])
        e,r=importer(self.path);self.assertEqual((e[0].nom,e[0].niveau,e[0].matricule),('TEST EXEMPLE','M1','AB012'));self.assertEqual(r[0]['ligne_entete'],3)
    def test_missing_core(self):
        self.make([['Matricule','Nom complet','Classe','Date de naissance'],['A','TEST EXEMPLE','F1','01/01/2000']])
        _,r=importer(self.path,schema_seul=True);self.assertIn('ip',r[0]['absents_identite']);self.assertRaises(ValueError,importer,self.path)
    def test_blank_cell(self):
        self.make([['Matricule','IP','Nom complet','Classe','Date de naissance','Niveau'],['A',None,'TEST EXEMPLE','F1','01/01/2000','M1'],['B','TEST0101000001','TEST EXEMPLE','F1','01/01/2000','M1']]);e,r=importer(self.path);self.assertIn('IP_INVALIDE',controle_identite(e[0],set()));self.assertFalse(controle_identite(e[1],set()))
    def test_ambiguous_header(self):
        self.make([['Matricule','IP','Identifiant permanent','Nom complet','Classe','Date de naissance','Niveau']]);self.assertRaises(ValueError,importer,self.path)
    def test_custom_mapping(self):
        self.make([['Ref','IP','Nom complet','Classe','Date de naissance'],['A','TEST0101000001','TEST EXEMPLE','F1','01/01/2000']]);e,_=importer(self.path,{'colonnes':{'matricule':'Ref'},'feuilles':{'Promotion libre':{'niveau':'L2'}}});self.assertEqual(e[0].niveau,'L2')
    def test_level_conflict(self):
        self.make([['Matricule','IP','Nom complet','Classe','Date de naissance','Niveau'],['A','TEST0101000001','TEST EXEMPLE','F1','01/01/2000','M2']],title='M1');e,_=importer(self.path);self.assertEqual(e[0].niveau,'NON_DETERMINE')
    def test_no_fixed_padding(self):
        self.make([['Matricule','IP','Nom complet','Classe','Date de naissance'],[123,'TEST0101000001','TEST EXEMPLE','F1','01/01/2000']],title='M1');e,_=importer(self.path);self.assertEqual(e[0].matricule,'123')
    def test_no_positional_guess(self):
        self.make([['Matricule',None,'Nom complet','Classe','Date de naissance'],['A','TEST0101000001','TEST EXEMPLE','F1','01/01/2000']],title='L3');self.assertRaises(ValueError,importer,self.path)
    def test_piece_texte_exact(self):
        header=['Matricule','IP','Nom complet','Classe','Date de naissance','CNI']
        vals=['000123',' ab-123 / 45 ', '123456789012345678901',None,123]
        self.make([header]+[[str(i),'TEST0101000001','TEST EXEMPLE','F1','01/01/2000',v] for i,v in enumerate(vals)],title='M1')
        from openpyxl import load_workbook
        w=load_workbook(self.path);w.active['F6'].number_format='000000';w.save(self.path);w.close()
        rows,_=importer(self.path)
        self.assertEqual([e.cni for e in rows],['000123',' ab-123 / 45 ','123456789012345678901','','000123'])
    def test_extra_sheets(self):
        self.make([['Matricule','IP','Nom complet','Classe','Date de naissance'],['A','TEST0101000001','TEST EXEMPLE','F1','01/01/2000']],title='M1')
        from openpyxl import load_workbook
        w=load_workbook(self.path);w.create_sheet('Instructions').append(['Guide']);w.save(self.path);w.close();e,r=importer(self.path);self.assertEqual(len(e),1);self.assertEqual(r[1]['etat'],'IGNORE_SANS_ENTETE')
    def test_date_absente_audit_autorise(self):
        self.make([['Matricule','IP','Nom complet','Classe'],['A','TEST0101000001','TEST EXEMPLE','F1']],title='Liste libre')
        e,r=importer(self.path,{'niveau_source':'L3'})
        self.assertEqual(r[0]['etat'],'A_COMPLETER')
        self.assertEqual(r[0]['identite_a_completer'],['date'])
        self.assertEqual(e[0].niveau,'L3')
        self.assertIn('NAISSANCE_A_CONTROLER',controle_identite(e[0],set()))
    def test_niveau_source_ne_remplace_pas_niveau_reel(self):
        self.make([['Matricule','IP','Nom complet','Classe','Niveau'],['A','TEST0101000001','TEST EXEMPLE','F1','M1']])
        e,_=importer(self.path,{'niveau_source':'L3'})
        self.assertEqual(e[0].niveau,'M1')
    def test_niveau_source_ne_masque_pas_conflit(self):
        self.make([['Matricule','IP','Nom complet','Classe','Niveau'],['A','TEST0101000001','TEST EXEMPLE','F1','M2']],title='M1')
        e,_=importer(self.path,{'niveau_source':'L3'})
        self.assertEqual(e[0].niveau,'NON_DETERMINE')
if __name__=='__main__':unittest.main()
