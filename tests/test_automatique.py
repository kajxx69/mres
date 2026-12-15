import json, sys, tempfile, unittest
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from main import travail, sources_auto
from mesrs.site import ArretSecurise, ArretGlobal, SessionExpiree

CFG={'annee':'2026-2027','pause_secondes':0}
INSCRIRE=SimpleNamespace(mode='inscrire')
OK=lambda s,p: True


def etudiants(n):
    return [SimpleNamespace(niveau='M1',ligne=i,matricule=f'T{i}',ip=f'IP{i}',classe='C') for i in range(n)]


def lancer(site, n, **kw):
    journal=Mock(); journal.etat.return_value=None
    with patch('sys.stdout',new_callable=StringIO), patch('builtins.input',side_effect=AssertionError('aucune saisie attendue')):
        total,rapport=travail(CFG,INSCRIRE,etudiants(n),journal,site,continuer=True,**kw)
    return total,rapport,journal


class TravailAutomatiqueTests(unittest.TestCase):
    def test_erreur_individuelle_passe_au_suivant(self):
        site=Mock(); site.consulter.side_effect=[ArretSecurise('Champ absent'),SimpleNamespace(etat='INCONNU'),SimpleNamespace(etat='INCONNU')]
        total,rapport,_=lancer(site,3)
        self.assertEqual(site.consulter.call_count,3)
        self.assertEqual(total['ARRET_SECURITE'],1); self.assertEqual(total['DOSSIER_NON_RECONNU'],2)
        self.assertEqual(len(rapport),3)

    def test_erreur_globale_arrete(self):
        site=Mock(); site.consulter.side_effect=ArretGlobal('Controle anti-robot')
        total,_,_=lancer(site,5)
        self.assertEqual(site.consulter.call_count,1)

    def test_navigateur_ferme_arrete(self):
        site=Mock(); site.consulter.side_effect=RuntimeError('Target page, context or browser has been closed')
        lancer(site,5)
        self.assertEqual(site.consulter.call_count,1)

    def test_trois_erreurs_consecutives(self):
        site=Mock(); site.consulter.side_effect=ArretSecurise('x')
        lancer(site,10)
        self.assertEqual(site.consulter.call_count,3)

    def test_compteur_remis_a_zero_apres_succes(self):
        ok=SimpleNamespace(etat='INCONNU'); err=ArretSecurise('x')
        site=Mock(); site.consulter.side_effect=[err,err,ok,err,err,ok]
        lancer(site,6)
        self.assertEqual(site.consulter.call_count,6)

    def test_session_expiree_reconnexion(self):
        site=Mock(); site.consulter.side_effect=[SessionExpiree('s'),SimpleNamespace(etat='INCONNU')]
        reco=Mock()
        lancer(site,2,reconnecter=reco)
        reco.assert_called_once(); self.assertEqual(site.consulter.call_count,2)

    def test_envoi_incertain_jamais_rejoue_et_limite(self):
        e_ok=SimpleNamespace(etat='A_INSCRIRE')
        site=Mock(); site.consulter.return_value=e_ok; site.envoyer.side_effect=RuntimeError('reseau')
        with patch('main.identite_ok',return_value=True), patch('main.completer_formulaire',side_effect=lambda e,*a: e), \
             patch('main.controle_inscription',return_value=[]), patch('main.mapping',return_value={}), patch('main.photo_formulaire',return_value='p.png'):
            total,_,journal=lancer(site,5)
        self.assertEqual(site.envoyer.call_count,2)          # arret apres 2 envois incertains
        self.assertEqual(journal.reserver.call_count,2)      # chaque dossier reserve une seule fois
        self.assertEqual(total['ENVOI_INCERTAIN_A_CONTROLER'],2)
        journal.confirmer.assert_not_called()

    def test_mode_classique_inchange(self):
        site=Mock(); site.consulter.side_effect=ArretSecurise('x')
        journal=Mock(); journal.etat.return_value=None
        with patch('sys.stdout',new_callable=StringIO):
            travail(CFG,INSCRIRE,etudiants(3),journal,site)
        self.assertEqual(site.consulter.call_count,1)


class SourcesAutoTests(unittest.TestCase):
    def test_choix_une_fois_puis_enregistre(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); xl=d/'masters.xlsx'; xl.write_bytes(b'x')
            conf=d/'config.json'
            brut={'autre':1,'automatique':{'sources':[{'nom':'Masters','classeur':''},{'nom':'L3','classeur':''}]}}
            conf.write_text(json.dumps(brut),encoding='utf-8')
            choix=Mock(side_effect=[xl.resolve(),None])
            with patch('sys.stdout',new_callable=StringIO):
                actives=sources_auto(json.loads(conf.read_text()),conf,choisir=choix,valider=OK)
            self.assertEqual([s['nom'] for s in actives],['Masters'])
            self.assertEqual(choix.call_args_list[1].args[2],[xl.resolve()])   # deja choisi : exclu pour L3
            sauve=json.loads(conf.read_text(encoding='utf-8'))
            self.assertEqual(sauve['autre'],1)
            self.assertEqual(sauve['automatique']['sources'][0]['classeur'],str(xl.resolve()))
            self.assertIs(sauve['automatique']['sources'][1]['actif'],False)
            with patch('sys.stdout',new_callable=StringIO):
                self.assertEqual(len(sources_auto(sauve,conf,choisir=Mock(side_effect=AssertionError('plus de question')),valider=OK)),1)
                # --classeurs : nouvelle selection de toutes les sources
                autre=Mock(side_effect=[xl.resolve(),xl.resolve()])
                self.assertEqual(len(sources_auto(sauve,conf,True,choisir=autre,valider=OK)),2)

    def test_fichier_deplace_nouvelle_recherche(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); xl=d/'nouveau.xlsx'; xl.write_bytes(b'x'); conf=d/'config.json'
            brut={'automatique':{'sources':[{'nom':'Masters','classeur':str(d/'disparu.xlsx')}]}}
            conf.write_text(json.dumps(brut),encoding='utf-8')
            with patch('sys.stdout',new_callable=StringIO):
                actives=sources_auto(brut,conf,choisir=Mock(return_value=xl),valider=OK)
            self.assertEqual(actives[0]['classeur'],xl)


    def test_choix_enregistre_non_importable_refait(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); mauvais=d/'mauvais.xlsx'; bon=d/'bon.xlsx'
            for p in (mauvais,bon): p.write_bytes(b'x')
            conf=d/'config.json'
            brut={'automatique':{'sources':[{'nom':'L3','classeur':str(mauvais)}]}}
            conf.write_text(json.dumps(brut),encoding='utf-8')
            with patch('sys.stdout',new_callable=StringIO):
                actives=sources_auto(brut,conf,choisir=Mock(return_value=bon),valider=lambda s,p: p.name=='bon.xlsx')
            self.assertEqual(actives[0]['classeur'],bon)
            self.assertEqual(json.loads(conf.read_text(encoding='utf-8'))['automatique']['sources'][0]['classeur'],str(bon))


class CompatibiliteTests(unittest.TestCase):
    def test_feuille_sans_ip_refusee(self):
        from openpyxl import Workbook
        from main import classeur_compatible
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.xlsx'; w=Workbook(); ws=w.active; ws.title='L3'
            ws.append(['Matri_Elev','Nom_Elev','Datenais_Elev','Code_Detcla']); ws.append(['1','A B','01/01/2000','LPCF3']); w.save(p)
            self.assertFalse(classeur_compatible({'classes':{}},{'nom':'L3'},p))
            w=Workbook(); ws=w.active; ws.title='L3'
            ws.append(['Matri_Elev','Idperm','Nom_Elev','Datenais_Elev','Code_Detcla']); ws.append(['1','ABCD0101000000','A B','01/01/2000','LPCF3']); w.save(p)
            self.assertTrue(classeur_compatible({'classes':{}},{'nom':'L3'},p))


class SelectionClasseurTests(unittest.TestCase):
    def setUp(self):
        from openpyxl import Workbook
        self.tmp=tempfile.TemporaryDirectory(); d=Path(self.tmp.name)
        def classeur(nom,feuilles):
            w=Workbook(); w.active.title=feuilles[0]
            for f in feuilles[1:]: w.create_sheet(f)
            w.save(d/nom); return d/nom
        self.masters=classeur('Etudiants_MASTER_2026.xlsx',['M1','M2','Recap'])
        self.l3=classeur('Liste_L3.xlsx',['Feuil1'])
        self.autre=classeur('budget.xlsx',['Feuil1'])
        self.fichiers=[self.masters,self.l3,self.autre]
    def tearDown(self): self.tmp.cleanup()
    def choisir(self,source,reponses=(),exclus=(),parcourir=None):
        from mesrs.selection_classeur import choisir_classeur
        saisir=Mock(side_effect=list(reponses))
        with patch('sys.stdout',new_callable=StringIO):
            r=choisir_classeur(source,Path(self.tmp.name),exclus,saisir=saisir,parcourir=parcourir or Mock(),fichiers=self.fichiers)
        return r,saisir
    def test_masters_reconnu_sans_question(self):
        r,saisir=self.choisir({'nom':'Masters','feuilles':['M1','M2'],'mots_cles':['MASTER']})
        self.assertEqual(r,self.masters.resolve()); saisir.assert_not_called()
    def test_l3_reconnu_par_le_nom(self):
        r,saisir=self.choisir({'nom':'L3','feuilles':[],'mots_cles':['L3','LICENCE']})
        self.assertEqual(r,self.l3.resolve()); saisir.assert_not_called()
    def test_liste_si_aucune_reconnaissance(self):
        src={'nom':'Autre','feuilles':[],'mots_cles':['INTROUVABLE']}
        r,_=self.choisir(src,['3'])
        self.assertIn(r,[p.resolve() for p in self.fichiers])
        r,_=self.choisir(src,['0']); self.assertIsNone(r)
    def test_parcourir(self):
        nav=Mock(return_value=self.autre)
        r,_=self.choisir({'nom':'Autre','feuilles':[],'mots_cles':['X']},['P'],parcourir=nav)
        self.assertEqual(r,self.autre.resolve()); nav.assert_called_once()
    def test_masters_sans_feuilles_attendues_jamais_propose(self):
        r,_=self.choisir({'nom':'Masters','feuilles':['M1','M2'],'mots_cles':['MASTER']},['0'],exclus=[self.masters])
        self.assertIsNone(r)


@unittest.skipUnless(sys.platform=='win32','DPAPI Windows')
class IdentifiantsTests(unittest.TestCase):
    def test_chiffrement_aller_retour(self):
        from mesrs import identifiants
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ',{},clear=False):
            import os; os.environ.pop('MESRS_UTILISATEUR',None); os.environ.pop('MESRS_MOT_DE_PASSE',None)
            p=Path(d)/'id.dat'
            identifiants.enregistrer(p,'compte','S3cret!é')
            self.assertNotIn(b'S3cret',p.read_bytes())
            self.assertEqual(identifiants.lire(p),('compte','S3cret!é'))

    def test_variables_environnement_prioritaires(self):
        from mesrs import identifiants
        with patch.dict('os.environ',{'MESRS_UTILISATEUR':'u','MESRS_MOT_DE_PASSE':'m'}):
            self.assertEqual(identifiants.lire(Path('absent.dat')),('u','m'))


if __name__=='__main__': unittest.main()
