"""Valide les six correspondances Master dans la configuration V1.4."""
import json
from pathlib import Path
from datetime import datetime
import os

FIN = 'BTS FINANCES COMPTABILITE ET GESTION DES ENTREPRISES'
EXPECTED = {'MACG': FIN, 'MAFIC': FIN, 'MAFIDA': FIN,
            'MAGIR': "BTS INFORMATIQUE DEVELOPPEUR D'APPLICATIONS",
            'MMA': 'BTS GESTION COMMERCIALE',
            'MAE': 'BTS RESSOURCES HUMAINES ET COMMUNICATION'}

def main():
    p = Path(__file__).resolve().parent / 'config.json'
    original = p.read_bytes()
    cfg = json.loads(original.decode('utf-8-sig'))
    rules = cfg['regles_classes']['filieres']
    for name, label in EXPECTED.items():
        if rules.get(name, {}).get('parc_libelle') != label:
            raise ValueError(f'Libelle divergent ou filiere absente : {name}. Aucun changement.')
    for name in EXPECTED:
        rules[name]['association_confirmee'] = True
    backup = p.with_name('config.sauvegarde_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.json')
    with backup.open('xb') as f:
        f.write(original)
    tmp = p.with_name('config.validation.tmp')
    with tmp.open('x', encoding='utf-8') as f:
        f.write(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n')
    os.replace(tmp, p)
    print('6 correspondances Masters confirmees.')
    print('Sauvegarde :', backup.name)
    print('Identifiants et autres parametres inchanges.')

if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SystemExit(f'Arret : {e}')
