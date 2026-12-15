import unittest
from unittest.mock import Mock
from contextlib import redirect_stdout
from io import StringIO
from mesrs.site import Plateforme, ArretSecurise

class SaisieTests(unittest.TestCase):
    def setUp(self):
        self.p=Plateforme(Mock(),{})
        self.el=Mock(); self.p.champ=Mock(return_value=self.el)
        self.el.evaluate.return_value={'tag':'INPUT','type':'tel','readonly':False,'disabled':False}
    def test_exact(self):
        val='+225 00 00 00 00 00'
        self.el.input_value.return_value=val
        out=StringIO()
        with redirect_stdout(out): self.p.saisir_texte(Mock(),'contact1',val,simulation=True)
        self.el.fill.assert_called_once_with(val,timeout=15000)
        self.assertIn('contact1',out.getvalue()); self.assertNotIn(val,out.getvalue())
    def test_numeric_rejection(self):
        self.el.evaluate.return_value['type']='number'
        self.el.fill.side_effect=RuntimeError('Cannot type text into input[type=number] SECRET')
        with self.assertRaisesRegex(ArretSecurise,'contact1 .*format refuse') as err:
            self.p.saisir_texte(Mock(),'contact1','+225 0000000000')
        self.assertNotIn('SECRET',str(err.exception))
    def test_modified(self):
        self.el.input_value.return_value='changed'
        with self.assertRaisesRegex(ArretSecurise,'valeur modifiee'):
            self.p.saisir_texte(Mock(),'cni','original')
    def test_readonly(self):
        self.el.evaluate.return_value['readonly']=True
        with self.assertRaisesRegex(ArretSecurise,'non modifiable'):
            self.p.saisir_texte(Mock(),'contact2','123')
        self.el.fill.assert_not_called()
