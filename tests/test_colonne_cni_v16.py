import tempfile, unittest
from pathlib import Path
from openpyxl import Workbook
from mesrs.import_excel import importer
from mesrs.donnees import controle_inscription

class ColonneCniTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.path=Path(t.name)/'classeur.xlsx'
    def make(self, extra, values):
        w=Workbook(); s=w.active; s.title='M1'
        s.append(['Matricule','IP','Nom complet','Classe','Date de naissance',*extra])
        for i,v in enumerate(values): s.append([str(i),'TEST0101000001','TEST EXEMPLE','LMACG1A','01/01/2000',*v])
        w.save(self.path); w.close()
    def test_explicit_and_blank(self):
        self.make(['Actenais_Elev'],[['  AB/000-1 '],[None],['00012']])
        rows,reports=importer(self.path,{'colonne_cni_explicite':'Actenais_Elev'})
        self.assertEqual([x.cni for x in rows],['  AB/000-1 ','','00012'])
        self.assertEqual(reports[0]['colonnes']['cni'],'Actenais_Elev')
        self.assertIn('PIECE_A_CONTROLER',controle_inscription(rows[1],{'classes':{},'photos':self.path.parent}))
    def test_default_no_assumption(self):
        self.make(['Actenais_Elev'],[['AB123']]); rows,r=importer(self.path)
        self.assertEqual(rows[0].cni,'');self.assertIn('cni',r[0]['absents_inscription'])
    def test_override_priority(self):
        self.make(['Actenais_Elev','CNI'],[['A','B']]); rows,r=importer(self.path,{'colonne_cni_explicite':'Actenais_Elev','feuilles':{'M1':{'colonnes':{'cni':'CNI'}}}})
        self.assertEqual(rows[0].cni,'A'); self.assertEqual(importer(self.path)[0][0].cni,'B')
    def test_missing_or_duplicate(self):
        for headers,vals in [(['CNI'],['AB']),(['Actenais_Elev','Actenais_Elev'],['AB','CD'])]:
            self.make(headers,[vals]);self.assertRaises(ValueError,importer,self.path,{'colonne_cni_explicite':'Actenais_Elev'})
