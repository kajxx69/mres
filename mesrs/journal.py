import sqlite3
from datetime import datetime
from contextlib import closing

class Journal:
    def __init__(self,path):
        path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(path,timeout=5)
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS essais (annee TEXT, ip TEXT, matricule TEXT, niveau TEXT, classe TEXT, etat TEXT, date TEXT, PRIMARY KEY(annee,ip), UNIQUE(annee,matricule));
        CREATE TABLE IF NOT EXISTS evenements (date TEXT, annee TEXT, niveau TEXT, ligne INTEGER, matricule TEXT, etat TEXT, detail TEXT);''')
        self.db.commit()
    def close(self): self.db.close()
    def trace(self,annee,e,etat,detail=''):
        with self.db: self.db.execute('INSERT INTO evenements VALUES(?,?,?,?,?,?,?)',(datetime.now().isoformat(timespec='seconds'),annee,e.niveau,e.ligne,e.matricule,etat,detail))
    def etat(self,annee,e):
        row=self.db.execute('SELECT etat,ip,matricule,niveau,classe FROM essais WHERE annee=? AND (ip=? OR matricule=?)',(annee,e.ip,e.matricule)).fetchall()
        if not row: return None
        if len(row)!=1 or tuple(row[0][1:])!=(e.ip,e.matricule,e.niveau,e.classe): return 'CONFLIT_HISTORIQUE'
        return row[0][0]
    def reserver(self,annee,e):
        # Commit avant clic. Un second processus ne peut pas reserver le meme dossier.
        with self.db: self.db.execute('INSERT INTO essais VALUES(?,?,?,?,?,?,?)',(annee,e.ip,e.matricule,e.niveau,e.classe,'ENVOI_INCERTAIN',datetime.now().isoformat(timespec='seconds')))
    def confirmer(self,annee,e):
        with self.db:
            cur=self.db.execute('UPDATE essais SET etat=?,date=? WHERE annee=? AND ip=? AND matricule=? AND niveau=? AND classe=? AND etat=?',('INSCRIT',datetime.now().isoformat(timespec='seconds'),annee,e.ip,e.matricule,e.niveau,e.classe,'ENVOI_INCERTAIN'))
            if cur.rowcount!=1: raise RuntimeError('Confirmation impossible : historique divergent')
    def a_reussi(self,annee):
        return bool(self.db.execute('SELECT 1 FROM essais WHERE annee=? AND etat=? LIMIT 1',(annee,'INSCRIT')).fetchone())
    def export(self,path):
        from .donnees import csv_ecrire
        rows=self.db.execute('SELECT date,annee,niveau,ligne,matricule,etat,detail FROM evenements ORDER BY rowid')
        csv_ecrire(path,['date','annee','niveau','ligne','matricule','etat','detail'],rows)
