"""Selection automatique des classeurs Excel du mode auto.

1. Recherche des .xlsx dans le dossier du projet, donnees/, Bureau, Documents, Telechargements (et OneDrive).
2. Reconnaissance : feuilles attendues (ex. M1 et M2) et mots-cles dans le nom (ex. MASTER, L3).
3. Un seul classeur clairement reconnu : choisi automatiquement.
   Sinon : liste numerotee, choix par defaut sur Entree, ou fenetre Windows "Parcourir".
"""
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

MAX_FICHIERS = 60
PROFONDEUR = 3


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s)).upper()
    return ' '.join(re.findall(r'[A-Z0-9]+', ''.join(c for c in s if not unicodedata.combining(c))))


def dossiers_recherche(racine):
    home = Path.home()
    d = [racine, racine / 'donnees']
    for base in filter(None, (str(home), os.environ.get('OneDrive'))):
        for sous in ('Desktop', 'Bureau', 'Documents', 'Downloads', 'Téléchargements'):
            d.append(Path(base) / sous)
    vus, res = set(), []
    for p in d:
        try:
            k = str(p.resolve()).casefold()
        except OSError:
            continue
        if k not in vus and p.is_dir():
            vus.add(k); res.append(p)
    return res


def _parcourir(dossier, profondeur):
    try:
        for x in os.scandir(dossier):
            if x.is_file() and x.name.lower().endswith('.xlsx') and not x.name.startswith('~$'):
                yield Path(x.path)
            elif x.is_dir() and profondeur > 0 and not x.name.startswith('.') and x.name not in ('.venv', 'node_modules', 'sorties', '__pycache__'):
                yield from _parcourir(x.path, profondeur - 1)
    except OSError:
        return


def trouver_classeurs(dossiers):
    vus, res = set(), []
    for d in dossiers:
        for p in _parcourir(d, PROFONDEUR):
            k = str(p.resolve()).casefold()
            if k not in vus:
                vus.add(k); res.append(p)
    res.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return res[:MAX_FICHIERS]


def feuilles_de(path):
    from openpyxl import load_workbook
    try:
        w = load_workbook(path, read_only=True)
        try:
            return list(w.sheetnames)
        finally:
            w.close()
    except Exception:
        return None


def mots_cles(source):
    if source.get('mots_cles'):
        return [_norm(m) for m in source['mots_cles']]
    return [_norm(source.get('nom', ''))]


def score(source, path, feuilles):
    """0 = ne convient pas. Plus le score est haut, plus le classeur est probable."""
    if feuilles is None:
        return 0
    attendues = {_norm(f) for f in (source.get('feuilles') or [])}
    presentes = {_norm(f) for f in feuilles}
    if attendues and not attendues <= presentes:
        return 0
    s = 2 if attendues else 0
    nom = ' ' + _norm(path.stem) + ' '
    if any(m and (' ' + m + ' ' in nom or m in nom.replace(' ', '')) for m in mots_cles(source)):
        s += 2
    if not attendues and any(m and m in presentes for m in mots_cles(source)):
        s += 1
    return s


def fenetre_parcourir(titre, dossier):
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk(); root.withdraw(); root.attributes('-topmost', True)
        try:
            p = filedialog.askopenfilename(parent=root, title=titre, initialdir=str(dossier),
                                           filetypes=[('Classeur Excel', '*.xlsx')])
        finally:
            root.destroy()
        return Path(p) if p else None
    except Exception:
        p = input('Fenetre indisponible. Collez le chemin du classeur : ').strip().strip('"')
        return Path(p) if p else None


def _libelle(p):
    return f'{p.name}  ({p.parent.name}, modifie le {datetime.fromtimestamp(p.stat().st_mtime):%d/%m/%Y %H:%M})'


def choisir_classeur(source, racine, exclus=(), *, saisir=input, parcourir=fenetre_parcourir, fichiers=None, valider=None):
    """Renvoie un Path ou None (source non utilisee).
    valider(path) -> bool : seul un classeur importable sans erreur pour cette source est propose."""
    nom = source.get('nom', '?')
    exclus = {str(Path(x).resolve()).casefold() for x in exclus}
    fichiers = trouver_classeurs(dossiers_recherche(racine)) if fichiers is None else fichiers
    notes = []
    if valider:
        print(f'Recherche du classeur "{nom}" ({len(fichiers)} fichiers Excel examines)...')
    for p in fichiers:
        if str(p.resolve()).casefold() in exclus:
            continue
        if valider and not valider(p):
            continue
        f = feuilles_de(p)
        s = score(source, p, f)
        # Sans feuilles imposees, tout classeur lisible reste selectionnable (non suggere).
        if s or (f is not None and not source.get('feuilles')):
            notes.append((s, p))
    notes.sort(key=lambda x: -x[0])  # tri stable : a score egal, le plus recent d'abord
    if notes and notes[0][0] >= 2 and (len(notes) == 1 or notes[0][0] > notes[1][0]):
        print(f'Classeur "{nom}" reconnu automatiquement : {_libelle(notes[0][1])}')
        return notes[0][1].resolve()
    print(f'\nClasseur Excel pour la source "{nom}" :')
    for i, (s, p) in enumerate(notes, 1):
        print(f'  {i}) {_libelle(p)}' + ('   <- suggere' if i == 1 and s else ''))
    if not notes:
        print('  (aucun classeur correspondant trouve automatiquement)')
    print('  P) Parcourir... (fenetre de selection)')
    print('  0) Ne pas utiliser cette source')
    defaut = '1' if notes and notes[0][0] else 'P'
    while True:
        rep = saisir(f'Votre choix [{defaut}] : ').strip().upper() or defaut
        if rep == '0':
            return None
        if rep == 'P':
            p = parcourir(f'Classeur Excel - {nom}', Path.home() / 'Downloads')
            if p and p.is_file() and p.suffix.lower() == '.xlsx':
                if valider and not valider(p):
                    print('Ce classeur ne peut pas etre importe pour cette source (colonnes ou feuilles manquantes).')
                    continue
                return p.resolve()
            print('Aucun fichier .xlsx selectionne.')
            continue
        if rep.isdigit() and 1 <= int(rep) <= len(notes):
            return notes[int(rep) - 1][1].resolve()
        print('Choix invalide.')
