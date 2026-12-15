"""Controle en lecture seule du resume d'inscription MESRS."""
import re
from .donnees import normaliser
from .fiches import extraire_identifiants


def lire_resume(texte):
    ip, numero = extraire_identifiants(texte)
    lignes = [x.strip() for x in texte.splitlines() if x.strip()]
    titres = [i for i,x in enumerate(lignes) if normaliser(x) == 'INFORMATIONS SUR L INSCRIPTION']
    if len(titres) != 1:
        raise ValueError('Rubrique inscription absente ou ambigue')
    # Les libelles de cette rubrique sont distincts des autres rubriques.
    bloc = lignes[titres[0]+1:]
    labels = {'ETABLISSEMENT':'etablissement','FILIERE':'filiere','NIVEAU':'niveau','CONTACTS':'contacts','EMAIL':'email'}
    indices = [(i, labels[normaliser(x)]) for i,x in enumerate(bloc) if normaliser(x) in labels]
    if len(indices) != 5 or {k for i,k in indices} != set(labels.values()):
        raise ValueError('Libelles inscription absents ou ambigus')
    valeurs = {}
    for n,(i,k) in enumerate(indices):
        fin = indices[n+1][0] if n+1 < len(indices) else len(bloc)
        morceaux = bloc[i+1:fin]
        if k == 'email':
            morceaux = [x for x in morceaux if re.fullmatch(r'[^\s@]+@[^\s@]+',x)]
        else:
            # Aucun des libelles administratifs attendus ne doit manquer.
            morceaux = [x for x in morceaux if not re.match(r'^(?:Version\s|Copyright\b)',x,re.I)]
        if not morceaux or (k=='email' and len(morceaux)!=1):
            raise ValueError('Valeur du resume absente ou ambigue : '+k)
        valeurs[k] = ' '.join(morceaux)
    dates = re.findall(r'DATE DE VALIDATION\s*:?\s*(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}:\d{2})',texte,re.I)
    if len(dates)!=1:
        raise ValueError('Date de validation non identifiable')
    from datetime import datetime
    datetime.strptime(' '.join(dates[0].split()),'%d/%m/%Y %H:%M:%S')
    return dict(valeurs, ip=ip, numero=numero, date_validation=dates[0])


def resume_conforme(texte, m, etablissement='PIGIER ABIDJAN'):
    try:
        r = lire_resume(texte)
    except ValueError:
        return False
    attendus = {'etablissement':etablissement,'filiere':m.get('parc_libelle'),'niveau':m.get('niv_libelle')}
    return all(v and normaliser(r[k])==normaliser(v) for k,v in attendus.items())
