"""Validation des huit correspondances L3 (MESRS V1.6.2). Hors ligne."""
import copy
import json
import os
from datetime import datetime
from pathlib import Path
import re

FIN = 'BTS FINANCES COMPTABILITE ET GESTION DES ENTREPRISES'
INFO = "BTS INFORMATIQUE DEVELOPPEUR D'APPLICATIONS"
RH = 'BTS RESSOURCES HUMAINES ET COMMUNICATION'
COM = 'BTS GESTION COMMERCIALE'
AD = 'BTS ASSISTANAT DE DIRECTION'
L3 = {'RGL': ('53', INFO), 'CF': ('42', FIN), 'ACG': ('42', FIN),
      'GE': ('42', FIN), 'GRH': ('59', RH), 'CDM': ('59', RH),
      'MA': ('47', COM), 'AD': ('36', AD)}


def appliquer(cfg):
    cfg = copy.deepcopy(cfg)
    regles = cfg['regles_classes']
    n = regles['niveaux']['L3']
    if str(n.get('id')) != '16' or n.get('libelle') != 'Licence 3 (L3)':
        raise ValueError('Niveau L3 divergent : verifier config.json.')
    filieres = regles['filieres']
    for f, (ident, label) in L3.items():
        r = filieres['L3_' + f]
        if r.get('niveau') != 'L3' or r.get('parc_libelle') != label or str(r.get('parc_id')) != ident:
            raise ValueError(f'Correspondance divergente : {f}.')
        for code, exact in cfg.get('classes', {}).items():
            if re.fullmatch(r['motif'], str(code).strip().upper(), flags=re.ASCII):
                if (exact.get('niveau') != 'L3' or str(exact.get('niv_id')) != '16'
                    or exact.get('niv_libelle') != 'Licence 3 (L3)'
                    or str(exact.get('parc_id')) != ident or exact.get('parc_libelle') != label
                    or exact.get('association_confirmee') is False):
                    raise ValueError(f'Exception de classe a verifier : {code}.')
        r['association_confirmee'] = True
    return cfg


def main():
    p = Path(__file__).resolve().parent / 'config.json'
    original = p.read_bytes()
    cfg = appliquer(json.loads(original.decode('utf-8-sig')))
    backup = p.with_name('config.sauvegarde_L3_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.json')
    with backup.open('xb') as f:
        f.write(original)
    tmp = p.with_name(backup.stem + '.tmp')
    try:
        with tmp.open('x', encoding='utf-8') as f:
            f.write(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n')
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            tmp.unlink()
    for f, (ident, label) in L3.items():
        print(f'{f} : {ident} - {label} - CONFIRME')
    print('8 filieres L3 confirmees ; niveau L3 = 16.')
    print('Masters, autres parametres et autorisations inchanges.')
    print('Sauvegarde :', backup.name)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SystemExit(f'Arret : {e}')
