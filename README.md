# MESRS Modulable V1.6.2 — dossier complet

Projet Python pour VS Code sous Windows. Version cumulative V1.4 + corrections V1.5, V1.6 et V1.6.1, avec configuration des Masters validée le 15/12/2026 et outil de relevé V4. Aucun classeur ou dossier étudiant réel n'est fourni dans cette archive. Le mode réel reste désactivé.

## Installation et migration

1. Extraire le ZIP dans un nouveau dossier, ouvrir le sous-dossier `MESRS_Modulable` dans VS Code.
2. Si une ancienne installation existe, la conserver. Avant toute consultation ou inscription, recopier les données complémentaires et photos individuelles nécessaires dans `donnees` et `photos`, et les anciens journaux (notamment `sorties/journal.sqlite3` et ses éventuels fichiers associés) et fiches dans `sorties`, après avoir fermé tous les anciens programmes. Ne jamais repartir d'un journal vide si des inscriptions ont déjà été tentées. Ne pas écraser le nouveau `config.json` avec une ancienne version ; reporter uniquement les réglages personnalisés vérifiés (chemins, année, sélecteurs, exceptions de classes, etc.). Ne pas transférer les autorisations d'envoi sans les revalider.
3. Installer les dépendances dans un environnement neuf : double-cliquer sur `INSTALLER.bat` ou exécuter dans le terminal PowerShell :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Microsoft Edge installé est utilisé par défaut. Pour Chromium seulement, installer le navigateur Playwright (`.\.venv\Scripts\python.exe -m playwright install chromium`) et préciser `--navigateur chromium` sur `main.py`.

## Mode automatique (V1.7) : `LANCER_AUTOMATIQUE.bat`

Double-cliquer sur `LANCER_AUTOMATIQUE.bat` (ou `main.py auto`). **Envois réels** : nécessite `autoriser_inscription: true`.

1. Lit toutes les sources de `config.json > automatique > sources` (Masters M1/M2 et L3), fait l'audit (`sorties/audit_<source>.csv`) et ne garde que les dossiers admissibles et pas encore inscrits d'après le journal.
2. Affiche le résumé, puis compte à rebours de 10 s (Ctrl+C pour annuler). Aucune autre question.
3. Ouvre Edge, se connecte seul, vérifie la campagne et inscrit **tous** les dossiers, puis télécharge les fiches PDF.
4. Rapport final dans `sorties/rapports/auto_<date>.csv`.

**Choix des classeurs** : le programme cherche les fichiers `.xlsx` (projet, Bureau, Documents, Téléchargements, OneDrive) et reconnaît celui de chaque source grâce aux feuilles attendues et aux `mots_cles`. S'il n'y a qu'un seul candidat clair, il le prend sans question. Sinon, il affiche une liste numérotée (Entrée = suggestion), avec `P` pour ouvrir la fenêtre Windows « Parcourir » et `0` pour ignorer la source. Le choix est enregistré dans `config.json`. Si le fichier est déplacé, le choix est reproposé. Pour changer de classeurs : `LANCER_AUTOMATIQUE.bat --classeurs`.

**Premier lancement seulement** : le programme demande aussi les identifiants du portail. Ceux-ci sont enregistrés **chiffrés par Windows** dans `donnees/identifiants.dat`, lisibles uniquement par ce compte Windows sur ce poste. Pour les changer : `LANCER_AUTOMATIQUE.bat --identifiants`. Les variables d'environnement `MESRS_UTILISATEUR` et `MESRS_MOT_DE_PASSE` ont priorité.

Comportement en cas de problème :
- Erreur sur un étudiant : notée, puis passage au suivant ; le dossier sera repris au prochain lancement.
- Session expirée : reconnexion automatique (2 fois au maximum).
- Captcha ou page de connexion non reconnue : aucun contournement. Le programme attend qu'une personne se connecte dans la fenêtre (5 min), puis reprend seul.
- Arrêt du lot : captcha en cours de route, campagne différente, navigateur fermé, 3 erreurs d'affilée, ou 2 envois non confirmés.
- Envoi non confirmé (`ENVOI_INCERTAIN`) : jamais renvoyé. Au lancement suivant, le dossier est seulement contrôlé, et récupéré s'il apparaît inscrit.

**Contrôles assouplis (`config.json > controles`, décision de l'établissement du 15/12/2026)** :
- `validation_individuelle: false` : le « OUI » par étudiant n'est plus exigé ; le lancement vaut validation.
- `date_naissance_obligatoire: false` : la date peut manquer dans Excel. L'identité est alors contrôlée sur le portail : dossier trouvé par l'IP, nom identique, et date du portail cohérente avec l'IP. Une date présente dans Excel reste contrôlée comme avant.
Remettre `true` pour revenir aux contrôles stricts (valeurs de `config.exemple.json`).

Les réglages se trouvent dans `config.json > automatique`. Les modes manuels (`audit`, `verifier`, `preparer`, `inscrire`) restent inchangés.

## Audit local (aucun accès réseau)

```powershell
.\.venv\Scripts\python.exe main.py schema
.\.venv\Scripts\python.exe main.py classes --feuille M1 --feuille M2 --niveau M1-M2
.\.venv\Scripts\python.exe main.py audit --feuille M1 --feuille M2 --niveau M1-M2 --colonne-cni Actenais_Elev
.\.venv\Scripts\python.exe main.py audit --niveau L3 --niveau-source L3
```

Le chemin du classeur est demandé si aucun n'est configuré. `--classeur` accepte également un chemin explicite. `--feuille` est répétable ; ne le préciser que si nécessaire. `--niveau-source` fournit un niveau confirmé pour les lignes qui n'en ont pas. Les en-têtes sont détectés par alias, indépendamment de l'ordre des colonnes. Les alias, colonnes et niveaux peuvent être adaptés dans `import_excel` de `config.json`. Les feuilles récapitulatives sans en-tête étudiant sont ignorées. La date de naissance peut manquer à l'import mais reste nécessaire avant la consultation automatisée et la préparation. Les dossiers en abandon sont exclus.

## Règles de formulaire

- IP, nom, naissance et classe : contrôler l'identité avec une source administrative indépendante et le dossier MESRS, jamais déduire une date seulement de l'IP.
- Email : valeur Excel, avec contrôle local de syntaxe.
- Téléphone : reprendre le texte de `celetud`, `TELEPHONE` ou autre alias reconnu, sans contrainte locale de longueur ; contact 2 identique. Numéro vide : `0000000000` provisoire, réservé aux préparations sauf autorisation explicite. Excel doit stocker les longs numéros en texte pour conserver tous les chiffres.
- Pièce : valeur exacte Excel, sans restriction de format local ; cellule vide = dossier non admissible, même si un complément CSV contient une valeur. `--colonne-cni Actenais_Elev` choisit explicitement cette colonne dans le fichier Masters. Cette valeur est utilisable en préparation même si elle représente un acte de naissance ; l'envoi réel exige que le type de pièce soit autorisé par le ministère. Aucun contournement des validations du portail.
- Sexe : lu sur le dossier MESRS après contrôle d'identité. Civilité dérivée du sexe : monsieur/mademoiselle (modifiable dans `regles_formulaire.civilites` ; madame existe aussi).
- Situation : `Celibataire` et décision : `admis` proposées en préparation ; en réel, uniquement pour les dossiers où les valeurs sont exactes ou officiellement autorisées. Un champ explicite renseigné dans la source n'est pas écrasé par défaut.
- Photo individuelle prioritaire, nommée par matricule avec extension jpg/jpeg/png. L'avatar commun fourni `photos/photo_commune.png` est utilisable en préparation ; en réel uniquement si son utilisation provisoire est officiellement autorisée. Ne pas le présenter comme une vraie photo.
- Validation administrative individuelle `OUI` obligatoire pour l'envoi réel. Aucun envoi automatique ne doit être fait à partir d'informations fictives ou non autorisées.

## Parcours et niveaux

Les six filières Masters sont déjà confirmées dans `config.json` : MACG/MAFIC/MAFIDA -> 42 (BTS FINANCES COMPTABILITE ET GESTION DES ENTREPRISES), MAGIR -> 53 (BTS INFORMATIQUE DEVELOPPEUR D'APPLICATIONS), MMA -> 47 (BTS GESTION COMMERCIALE), MAE -> 59 (BTS RESSOURCES HUMAINES ET COMMUNICATION). Les niveaux standard L3/M1/M2 utilisent 16/17/18 et les libellés exacts `Licence 3 (L3)`, `Master 1 (M1)`, `Master 2 (M2)`. Les variantes professionnel et redoublant ne sont pas utilisées. Les associations L3 restent à valider par filière, même si leurs IDs de parcours sont connus. Modifier `regles_classes` pour confirmer ou ajouter une association ; `classes` accepte des exceptions par code exact. Une classe inconnue ou contradictoire bloque le dossier.

## Relevé et préparation

```powershell
.\.venv\Scripts\python.exe relever_options.py
```

Outil de relevé V4, indépendant du classeur. Connecter manuellement le compte institutionnel, ouvrir un formulaire complet à l'aide d'un IP autorisé et appuyer sur Entrée dans le terminal. Ne jamais soumettre pour un relevé. Le JSON ne contient que les options des listes ; le diagnostic ne doit pas exposer de données individuelles. `relever_options_v4.py` est également fourni. Les scripts `valider_parcours_masters.py` et `configurer_options_mesrs.py` sont conservés pour maintenance ; inutile de les relancer dans cette version préconfigurée.

Avant le mode préparation, vérifier l'année académique réelle (2025-2026 est le paramètre initial, non vérifié sur le portail), puis configurer `annee`, `annee_libelle`, `selecteur_annee`. Les sélecteurs de la fiche existante (`selecteur_annee_fiche`, `selecteur_niveau_fiche`, `selecteur_parcours_fiche`) doivent aussi être vérifiés avant toute inscription. L'adaptateur du formulaire se trouve dans `mesrs/site.py`. La structure réelle du formulaire et la navigation automatisée restent à tester.

Exemple de test sur un dossier admissible, sans envoi :

```powershell
.\.venv\Scripts\python.exe main.py preparer --feuille M1 --niveau M1 --colonne-cni Actenais_Elev --limite 1
```

Le programme demande l'autorisation de consultation, ouvre Edge, attend la connexion manuelle et remplit un formulaire si les contrôles passent. Ne pas cliquer sur Valider ; appuyer sur Entrée dans le terminal pour terminer. `verifier` consulte des dossiers. L'option `--matricule` permet de cibler un dossier précis. `main.py --help` présente les options.

## Envoi réel : désactivé à la livraison

Ne pas activer `autoriser_inscription` avant validation des correspondances, de la campagne, du formulaire réel et des informations individuelles, et obtention des autorisations nécessaires. Les autres protections restent actives. `inscrire` exige une confirmation de lot, limite le premier envoi à un seul dossier, contrôle la fiche après envoi et réserve chaque tentative dans SQLite avant le clic. Une tentative incertaine ne doit jamais être renvoyée automatiquement : consulter le dossier et conserver le journal. Les PDF sont optionnels et leur téléchargement reste à tester en session authentifiée.

## Fichiers et tests

- `main.py` : CLI, orchestration, audit, préparation et inscription.
- `mesrs/` : import, contrôles, règles, parcours, navigateur, journal.
- `config.json` et `config.exemple.json` : configuration prévalidée Masters, protections actives.
- `sorties/` : structure_excel.json, classes.csv, audit.csv, complements_a_remplir.csv, journal SQLite et rapports. Les compléter localement seulement. Pour des dates vérifiées et autres données autorisées, copier le modèle de compléments dans `donnees/complements.csv` puis renseigner les champs utiles ; la pièce doit rester dans Excel.
- `tests/` : 53 tests locaux. La version complète a été testée avec les classeurs Masters et L3 : 384 et 495 lignes analysées, 31 codes Masters configurés. L'audit Masters affiche 382 bloqués et 2 exclus ; les données administratives, photos et anomalies d'identité restent à traiter. Aucun envoi effectué.

Ne jamais partager les mots de passe, les fichiers étudiants, photos personnelles ou journaux dans Git. Le `.gitignore` protège les principaux fichiers locaux ; vérifier avant publication. Ne pas partager les sorties nominatives hors environnement autorisé.

### V1.6.7 - Verification des fiches PDF
La recuperation du PDF utilise le formulaire POST du resume VALIDE et les identifiants dynamiques de la session. Le contenu est controle par pypdf (IP, numero de dossier et campagne), puis classe dans sorties/fiches/<campagne>/<niveau>/<classe>/<matricule>.pdf. Une fiche existante differente n'est jamais ecrasee. Les controles prealables a l'envoi reel et les autorisations de config.json restent inchanges. Le test autonome a fonctionne sur le portail ; l'integration au moteur principal est testee localement seulement. La campagne 2026-2027 a ete observee sur le PDF, mais les selecteurs de controle avant envoi restent a configurer.
