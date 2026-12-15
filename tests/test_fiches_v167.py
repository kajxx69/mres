import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from mesrs.fiches import extraire_identifiants, verifier_pdf, recuperer_pdf, enregistrer_pdf
from main import sauver_fiche

IP='TEST0101000001'
NUM='TEST123456'
RESUME=f"Resume d'inscription\nEtat du dossier\nVALIDE\nIdentifiant permanent\n{IP}\nN de dossier\n{NUM}"

class FichesTests(unittest.TestCase):
    def test_resume(self):
        self.assertEqual(extraire_identifiants(RESUME),(IP,NUM))
    def test_non_valide(self):
        with self.assertRaises(ValueError): extraire_identifiants(RESUME.replace('VALIDE','INCOMPLET'))
    def test_pdf_identite(self):
        with patch('pypdf.PdfReader') as reader:
            reader.return_value.is_encrypted=False
            reader.return_value.pages=[Mock(extract_text=Mock(return_value=f"FICHE D'INSCRIPTION 2026-2027 {IP} {NUM}"))]
            self.assertEqual(verifier_pdf(b'%PDF-1.7\n%%EOF',IP,NUM),'2026-2027')
            with self.assertRaises(ValueError): verifier_pdf(b'%PDF-1.7\n%%EOF',IP,'AUTRE123')
    def mock_page(self):
        page=Mock(); page.url='https://inscription.mesrs-ci.net/ajout/reinscription/etudiant'; page.locator.return_value.inner_text.return_value=RESUME
        f=Mock(); f.evaluate.return_value=[['dossier_id','123']]
        d=SimpleNamespace(etat='DEJA_INSCRIT',identifiant='123',ip=IP,numero=NUM)
        r=page.context.request.post.return_value; r.ok=True; r.headers={'content-type':'application/pdf'}; r.body.return_value=b'pdf'
        return page,f,d,r
    def test_requete_verifiee(self):
        page,f,d,r=self.mock_page()
        with patch('mesrs.fiches.trouver_formulaire',return_value=(page,f,'123',IP,NUM)),patch('mesrs.fiches.verifier_pdf',return_value='2026-2027'):
            self.assertEqual(recuperer_pdf(page,d,IP,'2026-2027'),b'pdf')
            r.dispose.assert_called_once()
    def test_ip_divergent_sans_requete(self):
        page,f,d,r=self.mock_page()
        with patch('mesrs.fiches.trouver_formulaire',return_value=(page,f,'123',IP,NUM)):
            with self.assertRaises(ValueError): recuperer_pdf(page,d,'AUTR0101000001','2026-2027')
        page.context.request.post.assert_not_called()
    def test_campagne_divergente(self):
        page,f,d,r=self.mock_page()
        with patch('mesrs.fiches.trouver_formulaire',return_value=(page,f,'123',IP,NUM)),patch('mesrs.fiches.verifier_pdf',return_value='2026-2027'):
            with self.assertRaises(ValueError): recuperer_pdf(page,d,IP,'2025-2026')
        r.dispose.assert_called_once()
    def test_enregistrement_sans_remplacement(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'fiches'/'test.pdf'
            self.assertEqual(enregistrer_pdf(p,b'A'),'PDF_VERIFIE_ENREGISTRE')
            self.assertEqual(enregistrer_pdf(p,b'A'),'PDF_DEJA_PRESENT')
            with self.assertRaises(ValueError): enregistrer_pdf(p,b'B')
            self.assertEqual(p.read_bytes(),b'A')
    def test_classement_main(self):
        with TemporaryDirectory() as tmp:
            cfg={'sorties':Path(tmp),'annee':'2026-2027'}
            site=Mock(); site.fiche.return_value=b'pdf'; e=SimpleNamespace(classe='SMAE1A',niveau='M1',matricule='TEST',ip=IP); d=Mock()
            self.assertEqual(sauver_fiche(cfg,site,e,d),'PDF_VERIFIE_ENREGISTRE')
            site.fiche.assert_called_once_with(d,IP)
            self.assertEqual(len(list((Path(tmp)/'fiches'/'2026-2027'/'M1').glob('*/TEST.pdf'))),1)
