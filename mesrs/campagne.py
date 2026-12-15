"""Controle strict de la campagne visible sur le tableau de bord MESRS."""
import re
import unicodedata


def verifier_tableau_bord(texte, attendu):
    if not re.fullmatch(r'20\d{2}-20\d{2}', attendu) or int(attendu[5:]) != int(attendu[:4])+1:
        raise ValueError('Campagne configuree invalide')
    t = ''.join(c for c in unicodedata.normalize('NFKD', texte.upper()) if not unicodedata.combining(c))
    t = ' '.join(t.split())
    if 'ESPACE ETABLISSEMENT PRIVE' not in t or 'TABLEAU DE BORD' not in t:
        raise ValueError('Tableau de bord non reconnu')
    # Code institutionnel et nom sur la meme rubrique que la campagne.
    matches = re.findall(r'(?<![A-Z0-9])EP0312\s*[·•:\-–—]\s*PIGIER\s+ABIDJAN\s*[-–—]\s*(20\d{2})\s*[-–—]\s*(20\d{2})(?![0-9])',t)
    if len(matches)!=1:
        raise ValueError('Etablissement ou campagne non identifiable de facon unique')
    a,b=matches[0]
    if int(b)!=int(a)+1 or a+'-'+b!=attendu:
        raise ValueError('Campagne active differente de la campagne configuree')
    return a+'-'+b
