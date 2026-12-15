"""Applique les options MESRS relevees le 15/12/2026 a la V1.4.
Aucun acces reseau, aucune inscription. Sauvegarde avant modification.
"""
import json
import os
from datetime import datetime
from pathlib import Path

NIVEAUX = {'L3': ('16', 'Licence 3 (L3)'),
           'M1': ('17', 'Master 1 (M1)'),
           'M2': ('18', 'Master 2 (M2)')}
FIN = 'BTS FINANCES COMPTABILITE ET GESTION DES ENTREPRISES'
INFO = "BTS INFORMATIQUE DEVELOPPEUR D'APPLICATIONS"
RH = 'BTS RESSOURCES HUMAINES ET COMMUNICATION'
COM = 'BTS GESTION COMMERCIALE'
AD = 'BTS ASSISTANAT DE DIRECTION'
PARCOURS = {AD: '36', COM: '47', RH: '59', FIN: '42', INFO: '53',
            'BTS TOURISME HOTELLERIE': '63'}
MASTERS = {'MACG': FIN, 'MAFIC': FIN, 'MAFIDA': FIN, 'MAGIR': INFO,
           'MMA': COM, 'MAE': RH}


def appliquer(cfg):
    rules = cfg['regles_classes']
    filieres = rules['filieres']
    for f, label in MASTERS.items():
        if filieres.get(f, {}).get('parc_libelle') != label:
            raise ValueError(f'Filiere absente ou libelle divergent : {f}')
    for n, (ident, label) in NIVEAUX.items():
        if n not in rules['niveaux']:
            raise ValueError(f'Niveau absent : {n}')
        if str(rules['niveaux'][n].get('id') or '') not in ('', ident):
            raise ValueError(f'ID de niveau divergent : {n}')
    for f, r in filieres.items():
        label = r.get('parc_libelle')
        if label in PARCOURS and str(r.get('parc_id') or '') not in ('', PARCOURS[label]):
            raise ValueError(f'ID de parcours divergent : {f}')
    # Explicit overrides may supersede the dynamic rules. Do not silently alter them.
    for code, r in cfg.get('classes', {}).items():
        if r.get('niveau') in NIVEAUX:
            ident, label = NIVEAUX[r['niveau']]
            if str(r.get('niv_id') or '') != ident or r.get('niv_libelle') != label:
                raise ValueError(f'Exception de classe a verifier : {code} (niveau)')
            if PARCOURS.get(r.get('parc_libelle')) != str(r.get('parc_id') or ''):
                raise ValueError(f'Exception de classe a verifier : {code} (parcours)')
    for n, (ident, label) in NIVEAUX.items():
        rules['niveaux'][n].update(id=ident, libelle=label)
    for f, r in filieres.items():
        if r.get('parc_libelle') in PARCOURS:
            r['parc_id'] = PARCOURS[r['parc_libelle']]
        if f in MASTERS:
            r['association_confirmee'] = True
    # Values already configured in V1.4; verify them, never alter administrative consent.
    form = cfg['regles_formulaire']
    if form.get('situation') != 'Celibataire' or form.get('decision') != 'admis':
        raise ValueError('Regles administratives personnalisees : verifier manuellement.')
    civ = form.get('civilites', {})
    if civ.get('masculin') != 'monsieur' or civ.get('feminin') not in ('madame', 'mademoiselle'):
        raise ValueError('Regles de civilite a verifier.')
    return cfg


def main():
    p = Path(__file__).resolve().parent / 'config.json'
    original = p.read_bytes()
    cfg = appliquer(json.loads(original.decode('utf-8-sig')))
    backup = p.with_name('config.sauvegarde_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.json')
    with backup.open('xb') as f:
        f.write(original)
    tmp = p.with_name('config.options_mesrs.tmp')
    with tmp.open('x', encoding='utf-8') as f:
        f.write(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n')
    os.replace(tmp, p)
    print('Niveaux confirmes : L3=16, M1=17, M2=18')
    print('6 filieres Masters confirmees ; identifiants des parcours renseignes.')
    print('Associations L3 conservees (non confirmees si elles ne l etaient pas).')
    print('Civilite feminine conservee :', cfg['regles_formulaire']['civilites']['feminin'])
    print('Autorisations, controles et autres parametres inchanges.')
    print('Sauvegarde :', backup.name)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SystemExit(f'Arret : {e}')
