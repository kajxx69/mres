"""Identifiants du portail, chiffres par Windows (DPAPI) pour le compte Windows courant.

Le fichier chiffre n'est lisible que par ce compte Windows, sur ce poste.
Le mot de passe n'est jamais affiche, journalise ni ecrit en clair.
Variables d'environnement prioritaires : MESRS_UTILISATEUR et MESRS_MOT_DE_PASSE.
"""
import ctypes
import json
import os
import sys
from ctypes import wintypes
from getpass import getpass
from pathlib import Path


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]


def _api():
    if sys.platform != 'win32':
        raise OSError('Chiffrement DPAPI disponible uniquement sous Windows')
    c = ctypes.windll.crypt32
    k = ctypes.windll.kernel32
    sig = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob), ctypes.c_void_p,
           ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    for f in (c.CryptProtectData, c.CryptUnprotectData):
        f.argtypes = sig
        f.restype = wintypes.BOOL
    k.LocalFree.argtypes = [ctypes.c_void_p]
    k.LocalFree.restype = ctypes.c_void_p
    return c, k


def _appel(nom, data):
    c, k = _api()
    buf = ctypes.create_string_buffer(data, len(data))
    entree = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    sortie = _Blob()
    # 0x1 = CRYPTPROTECT_UI_FORBIDDEN : jamais de fenetre Windows.
    if not getattr(c, nom)(ctypes.byref(entree), None, None, None, None, 0x1, ctypes.byref(sortie)):
        raise OSError('Operation de chiffrement Windows impossible')
    try:
        return ctypes.string_at(sortie.pbData, sortie.cbData)
    finally:
        k.LocalFree(ctypes.cast(sortie.pbData, ctypes.c_void_p))


def proteger(data: bytes) -> bytes:
    return _appel('CryptProtectData', data)


def deproteger(data: bytes) -> bytes:
    return _appel('CryptUnprotectData', data)


def lire(path: Path):
    u, m = os.environ.get('MESRS_UTILISATEUR'), os.environ.get('MESRS_MOT_DE_PASSE')
    if u and m:
        return u, m
    if not path.is_file():
        return None
    try:
        d = json.loads(deproteger(path.read_bytes()).decode('utf-8'))
        return d['utilisateur'], d['mot_de_passe']
    except Exception:
        raise ValueError('Identifiants enregistres illisibles (autre compte Windows ?) : relancer avec --identifiants') from None


def enregistrer(path: Path, utilisateur: str, mot_de_passe: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_bytes(proteger(json.dumps({'utilisateur': utilisateur, 'mot_de_passe': mot_de_passe}).encode('utf-8')))
    os.replace(tmp, path)


def demander(path: Path):
    print('Identifiants du compte etablissement MESRS : saisis une seule fois, chiffres pour ce compte Windows.')
    u = input('Identifiant : ').strip()
    m = getpass('Mot de passe (la saisie reste invisible) : ')
    if not u or not m:
        raise ValueError('Identifiants vides')
    enregistrer(path, u, m)
    print('Identifiants enregistres (chiffres) :', path)
    return u, m


def obtenir(path: Path, renouveler=False):
    if not renouveler:
        r = lire(path)
        if r:
            return r
    return demander(path)
