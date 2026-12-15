import tempfile, unittest, sqlite3
from pathlib import Path
from datetime import date
from openpyxl import Workbook
from mesrs.donnees import Etudiant,charger_excel,controle_identite,controle_inscription,doublons,completer,photo,csv_ecrire
from mesrs.site import parser_dossier,identite_ok,ArretSecurise,Dossier
from mesrs.journal import Journal

def e(**kw):
    d=dict(niveau='M1',ligne=2,matricule='0000001',ip='TEST0101000001',nom='TEST EXEMPLE',date=date(2000,1,1),classe='MTEST1A',mail='exemple@example.invalid',tel='0102030405');d.update(kw);return Etudiant(**d)

class TestCore(unittest.TestCase):
    def test_valid_identity(self): self.assertEqual(controle_identite(e(),set()),[])
    def test_wrong_date(self): self.assertIn('IP_DATE_DIVERGENTE',controle_identite(e(date=date(1999,1,1)),set()))
    def test_abandon(self): self.assertEqual(controle_identite(e(classe='ABANDONA'),set()),['ABANDON_EXCLU'])
    def test_duplicate(self): self.assertIn('DOUBLON',controle_identite(e(),doublons([e(),e(niveau='M2')])))
    def test_matching(self): self.assertTrue(identite_ok(e(),Dossier('A_INSCRIRE','Test Exemple',date(2000,1,1),'TEST0101000001')))
    def test_wrong_name(self): self.assertFalse(identite_ok(e(),Dossier('A_INSCRIRE','Test Autre',date(2000,1,1))))
    def test_wrong_ip(self): self.assertFalse(identite_ok(e(),Dossier('A_INSCRIRE','Test Exemple',date(2000,1,1),'TEST0101000002')))
    def test_missing_date(self): self.assertFalse(identite_ok(e(),Dossier('A_INSCRIRE','Test Exemple')))
    def test_parse(self):
        d=parser_dossier([('Nom','TEST'),('Prénoms','EXEMPLE'),('Date de naissance','01/01/2000 à ABIDJAN'),('Matricule permanent','TEST0101000001')],'','A_INSCRIRE','123');self.assertTrue(identite_ok(e(),d))
    def test_parse_conflict(self):
        with self.assertRaises(ArretSecurise): parser_dossier([('Nom','TEST'),('Nom','AUTRE')],'','A_INSCRIRE')
    def test_missing_admin(self):
        with tempfile.TemporaryDirectory() as t:
            errs=controle_inscription(e(),{'classes':{},'photos':Path(t)});self.assertIn('PIECE_A_CONTROLER',errs);self.assertIn('VALIDATION_ABSENTE',errs)
    def test_piece_sans_format_impose(self):
        with tempfile.TemporaryDirectory() as t:
            cfg={'classes':{},'photos':Path(t)}
            for val in ('123','0000123','AB-123/45','Passeport 0001','  ab 12  '):
                with self.subTest(val=val):
                    self.assertNotIn('PIECE_A_CONTROLER',controle_inscription(e(cni=val),cfg))
            for val in ('','   '):
                self.assertIn('PIECE_A_CONTROLER',controle_inscription(e(cni=val),cfg))
    def test_photo(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'0000001.jpg').write_bytes(b'invalid');self.assertIsNone(photo(e(),p));(p/'0000001.jpg').write_bytes(b'\xff\xd8\xffdummy');self.assertIsNotNone(photo(e(),p));(p/'0000001.png').write_bytes(b'\x89PNG\r\n\x1a\n');self.assertIsNone(photo(e(),p))
    def test_excel(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'data.xlsx';w=Workbook();s=w.active;s.title='M1';s.append(['Matri_Elev','Idperm','Nom_Elev','Datenais_Elev','Code_Detcla','univmetiers','celetud']);s.append([1,'TEST0101000001','TEST EXEMPLE',date(2000,1,1),'MTEST1A','exemple@example.invalid','0102030405']);s.append([None]*7);w.save(p);a=charger_excel(p,('M1',),{'largeur_matricule':7});self.assertEqual(len(a),1);self.assertEqual(a[0].matricule,'0000001');self.assertEqual(a[0].date,date(2000,1,1))
    def test_journal_restart(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'journal.sqlite3';j=Journal(p);j.reserver('2025-2026',e());j.close();j=Journal(p)
            self.assertEqual(j.etat('2025-2026',e()),'ENVOI_INCERTAIN')
            with self.assertRaises(sqlite3.IntegrityError): j.reserver('2025-2026',e())
            self.assertEqual(j.etat('2025-2026',e(ip='TEST0101000002')),'CONFLIT_HISTORIQUE');j.confirmer('2025-2026',e());self.assertTrue(j.a_reussi('2025-2026'));j.close()
    def test_complements_conflict(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'c.csv';csv_ecrire(p,['niveau','matricule','cni'],[['M1','0000001','CI000000002']]);
            with self.assertRaises(ValueError): completer([e(cni='CI000000001')],p)

    def test_complement_date(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'c.csv';csv_ecrire(p,['niveau','matricule','date'],[['M1','0000001','01/01/2000']])
            student=e(date=None);completer([student],p)
            self.assertEqual(student.date,date(2000,1,1))
            self.assertFalse(controle_identite(student,set()))
            with self.assertRaises(ValueError): completer([e(date=date(1999,1,1))],p)
    def test_date_invalide_complement(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'c.csv';csv_ecrire(p,['niveau','matricule','date'],[['M1','0000001','inconnue']])
            with self.assertRaises(ValueError): completer([e(date=None)],p)

if __name__=='__main__': unittest.main()
