import tempfile, unittest
from pathlib import Path
from openpyxl import Workbook
from mesrs.import_excel import importer
from mesrs.donnees import completer, controle_inscription, csv_ecrire

class TelephoneCniTests(unittest.TestCase):
    def test_import_exact_et_contacts(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'f.xlsx'; w=Workbook(); s=w.active; s.title='M1'
            s.append(['Matricule','IP','Nom complet','Classe','celetud','CNI','Contact2'])
            vals=['+225 01 02 03 04 05','12345678',' 01-23 ','',None,1234]
            for i,v in enumerate(vals): s.append([str(i),'TEST0101000001','TEST EXEMPLE','LMACG1A',v,'AB-12','autre'])
            s['E7'].number_format='000000'; w.save(p); w.close()
            rows,_=importer(p)
            expected=vals[:3]+['0000000000','0000000000','001234']
            self.assertEqual([e.tel for e in rows],expected)
            self.assertEqual([e.contact2 for e in rows],expected)
            for e in rows:
                errs=controle_inscription(e,{'classes':{},'photos':Path(t)},'preparer')
                self.assertNotIn('TEL_INVALIDE',errs); self.assertNotIn('CONTACT2_INVALIDE',errs)
            e=rows[3]; cfg={'classes':{},'photos':Path(t)}
            self.assertIn('TELEPHONE_PROVISOIRE_A_AUTORISER',controle_inscription(e,cfg))
            self.assertNotIn('TELEPHONE_PROVISOIRE_A_AUTORISER',controle_inscription(e,cfg,'preparer'))
            cfg['regles_formulaire']={'telephone_provisoire_autorise':True}
            self.assertNotIn('TELEPHONE_PROVISOIRE_A_AUTORISER',controle_inscription(e,cfg))
    def test_cni_vide_non_completable_csv(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'f.xlsx';w=Workbook();s=w.active;s.title='M2'
            s.append(['Matricule','IP','Nom complet','Classe','celetud','CNI']);s.append(['A','TEST0101000001','TEST EXEMPLE','SMAE2A','123','']);w.save(p);w.close()
            rows,_=importer(p); e=rows[0]
            c=Path(t)/'c.csv';csv_ecrire(c,['niveau','matricule','cni','contact2'],[['M2','A','AB12','999']]);completer(rows,c)
            self.assertEqual(e.cni,'');self.assertEqual(e.contact2,'123')
            for mode in ('preparer','inscrire'):
                self.assertIn('PIECE_A_CONTROLER',controle_inscription(e,{'classes':{},'photos':Path(t)},mode))
