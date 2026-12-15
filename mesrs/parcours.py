"""Resolution declarative des classes. Aucun ID de portail n'est devine."""
import re


def identifier(classe, regles):
    code = str(classe or '').strip().upper()
    if not code or 'ABANDON' in code:
        return {}
    matches = []
    for filiere, r in regles.get('filieres', {}).items():
        match = re.fullmatch(r['motif'], code, flags=re.ASCII)
        if not match:
            continue
        niv = r.get('niveau') or ('M' + match.group('annee'))
        matches.append({'filiere': filiere, 'niveau': niv,
                        'parc_libelle': r.get('parc_libelle', ''),
                        'parc_id': r.get('parc_id', ''),
                        'parc_id_historique': r.get('parc_id_historique', ''),
                        'association_confirmee': r.get('association_confirmee') is True})
    if len(matches) != 1:
        return {}
    m = matches[0]
    n = regles.get('niveaux', {}).get(m['niveau'], {})
    m.update(niv_id=n.get('id', ''), niv_libelle=n.get('libelle', ''),
             niv_id_historique=n.get('id_historique', ''))
    return m


def resoudre(classe, cfg):
    code = str(classe or '').strip().upper()
    if 'ABANDON' in code:
        return {}
    auto = identifier(code, cfg.get('regles_classes', {}))
    exact = cfg.get('classes', {}).get(code)
    if exact is None:
        return auto
    # Une exception explicite peut preciser un parcours; jamais masquer un conflit de niveau.
    if auto and exact.get('niveau') and exact['niveau'] != auto['niveau']:
        return {}
    return dict(exact)


def etat(m):
    if not m:
        return 'CLASSE_NON_CONFIGUREE'
    if m.get('association_confirmee') is False:
        return 'ASSOCIATION_A_CONFIRMER'
    if not all(str(m.get(k) or '').strip() for k in ('niv_id', 'niv_libelle', 'parc_id', 'parc_libelle')):
        return 'IDS_PORTAIL_A_RELEVER'
    return 'CONFIGURE'
