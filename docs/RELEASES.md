# Gestion des Releases & Packs Imprimables — Décibel

Ce guide explique l'architecture des **Releases modulaires** de Décibel, la séparation entre le dépôt Git et les archives téléchargeables, le fonctionnement du script [`scripts/6_auto_create_release.py`](../scripts/6_auto_create_release.py) et le workflow incrémental pour publier de nouvelles cartes sans obliger les joueurs à tout réimprimer.

---

## 1. Dépôt Git vs Releases GitHub (ou serveur personnel)

Le projet sépare strictement les **sources légères** (versionnées dans Git) des **fichiers binaires lourds** (distribués via les Releases GitHub ou un serveur dédié) :

| Emplacement | Contenu | Pourquoi ? |
| :--- | :--- | :--- |
| **Dépôt Git** | Code source (`scripts/`, `webapp/`), bases JSON (`modes/<mode>/db.json`, `db_cartes_chances.json`, `planches_suivi.json`), templates graphiques légers, documentation (`docs/`). | Garde l'historique Git rapide, léger et facile à cloner ou déployer sur GitHub Pages. |
| **Releases GitHub / Serveur** | Archives `.zip` contenant les planches d'impression PDF haute définition, les visuels de tickets, les règles PDF (générés dans `dist_releases/`). | Les PDF et ZIP imprimables pèsent plusieurs dizaines/centaines de Mo et ne doivent **jamais** être commités dans Git. |

> **Astuce :** Le dossier `dist_releases/` généré localement sert de zone de staging pour les archives `.zip` avant leur envoi sur GitHub Releases ou leur synchronisation vers un serveur personnel (voir [HEBERGEMENT_SERVEUR.md](HEBERGEMENT_SERVEUR.md)).

---

## 2. Architecture des Releases modulaires

Le script `scripts/6_auto_create_release.py` produit et maintient **7 types de Releases** afin que chaque joueur puisse télécharger exactement ce dont il a besoin (soit le jeu complet, soit uniquement un composant ou les dernières nouveautés).

| Tag GitHub | Type | Nom du ZIP généré | Dossier source (`utils.py`) | Contenu & structure |
| :--- | :--- | :--- | :--- | :--- |
| `regles-du-jeu` | **Rolling** (mis à jour) | `decibel_regles_du_jeu.zip` | `docs/regles/` (`.pdf`) | Tous les fichiers PDF des règles du jeu, à la racine du ZIP. |
| `<mode>-tickets` | **Rolling** (mis à jour) | `pack_tickets_<mode>.zip` | `modes/<mode>/exports/planches/tickets/` (`.pdf`) **ou**, à défaut, `modes/<mode>/img/Tickets/` (`.png`, `.jpg`, `.jpeg`) | Planches PDF prêtes à imprimer (prioritaires) ou visuels haute définition des tickets. |
| `<mode>-cartes-chances` | **Rolling** (mis à jour) | `pack_cartes_chances_<mode>.zip` | `modes/<mode>/exports/planches/chances/` (`.pdf`) | Toutes les planches PDF des Cartes Chance (A4 paysage, recto/verso, 8 cartes/page). |
| `<mode>-pack-XXX` | **Immuable** (créé une seule fois) | `pack_XXX_<mode>.zip` | `modes/<mode>/exports/planches/extraits/` (`.pdf` non encore publiés) | **Uniquement les nouvelles planches** d'extraits générées depuis le dernier pack (`001`, `002`, `003`…). |
| `<mode>-extraits-complet` | **Rolling** (mis à jour) | `pack_extraits_complet_<mode>.zip` | `modes/<mode>/exports/planches/extraits/` (tous les `.pdf` suivis) | L'intégralité des planches d'extraits du mode (sans règles, tickets ni cartes Chance). |
| `<mode>-complet` | **Rolling** (marqué **`latest`**) | `pack_complet_<mode>.zip` | Tous les dossiers ci-dessus | Pack **Tout-en-Un** du mode, organisé en 4 sous-dossiers : `extraits/`, `cartes_chances/`, `tickets/`, `regles/`. |
| `all-complet` | **Rolling** (mis à jour) | `pack_complet_all_modes.zip` | Tous les modes détectés dans `modes/` + `docs/regles/` | Pack global regroupant tous les modes dans `<mode>/extraits/`, `<mode>/cartes_chances/`, `<mode>/tickets/` et `regles/`. |

### Détails importants sur le comportement

- **Rolling (`update=True`) :** Si la Release existe déjà sur GitHub, son titre et ses notes sont mis à jour (`gh release edit`) et son fichier ZIP est remplacé en place (`gh release upload --clobber`). Le lien de téléchargement reste donc stable dans le temps.
- **Immuable (`update=False`) :** Chaque pack incrémental (`music-pack-001`, `music-pack-002`, etc.) est figé dès sa publication afin que les joueurs qui ont déjà imprimé le pack `001` puissent imprimer uniquement le pack `002` plus tard.
- **Priorité des tickets :** Si au moins un `.pdf` est présent dans `modes/<mode>/exports/planches/tickets/`, ce sont ces planches PDF qui sont empaquetées. Sinon, le script bascule automatiquement sur les images (`.png`, `.jpg`, `.jpeg`) présentes dans `modes/<mode>/img/Tickets/`.
- **Marqueur `latest` :** Seule la release `<mode>-complet` est publiée avec le drapeau `--latest` sur GitHub (toutes les autres utilisent `--latest=false`), pour que les nouveaux venus tombent immédiatement sur le pack Tout-en-Un.

---

## 3. Workflow incrémental (ajout de musiques d'une année sur l'autre)

Décibel suit précisément quelles planches d'extraits ont déjà été publiées grâce au fichier :
```text
modes/<mode>/exports/planches_suivi.json
```

Ce fichier contient deux listes clés :
- `"planches"` : la liste de toutes les planches PDF générées par `5_generer_planche_impression.py` (numéro de planche, nom du fichier, IDs des cartes).
- `"release_packs"` : l'historique des packs incrémentaux déjà publiés (`pack`, `tag`, `date`, `planche_ids`, `cards_count`).

### Scénario concret : ajout de nouvelles musiques l'année suivante

1. **Ajout des titres :** Vous ajoutez de nouvelles musiques dans le mode `music` (via le fichier de playlist ou `modes/music/to_add.json`).
2. **Exécution du pipeline complet :** Vous lancez le script principal à la racine du dépôt :
   ```bash
   python run_all.py
   ```
   `run_all.py` exécute successivement les étapes `0_recherche_API.py` → `1_download.py` → `2_Verification_BDD.py` → `3_generer_qrcodes.py` → `4_generer_cartes_musique.py` → `5_generer_planche_impression.py` → `6_auto_create_release.py --mode music`.
3. **Détection automatique des nouveautés :**
   - `5_generer_planche_impression.py` génère uniquement les nouvelles planches PDF dans `modes/music/exports/planches/extraits/` et les enregistre dans `planches_suivi.json`.
   - `6_auto_create_release.py` compare `planches` aux `planche_ids` déjà présents dans `release_packs`.
4. **Publication automatique :**
   - Création d'une nouvelle release immuable **`music-pack-002`** (`pack_002_music.zip`) contenant **uniquement** les nouvelles planches.
   - Enregistrement de `music-pack-002` dans `modes/music/exports/planches_suivi.json` (uniquement si la publication GitHub réussit et que ni `--dry-run` ni `--local-only` n'est actif).
   - Mise à jour de **`music-extraits-complet`** (`pack_extraits_complet_music.zip`) avec l'ensemble des planches d'extraits.
   - Mise à jour de **`music-complet`** (`pack_complet_music.zip`) avec l'ensemble des extraits, cartes Chance, tickets et règles.
5. **Commit du suivi :** Pensez à commiter la mise à jour de `modes/music/db.json` et `modes/music/exports/planches_suivi.json` dans Git pour conserver l'état des packs publiés.

> **Note :** Si aucune nouvelle planche d'extraits n'a été générée, aucun pack incrémental n'est créé ; seules les releases rolling concernées sont mises à jour.

---

## 4. Prérequis et référence des commandes CLI

### Prérequis pour publier sur GitHub

La publication GitHub utilise [GitHub CLI (`gh`)](https://cli.github.com/). Vérifiez votre authentification avant la première publication :

```bash
gh auth login
gh auth status
```

*(Non requis si vous utilisez `--dry-run` ou `--local-only`.)*

### Options disponibles

```text
python scripts/6_auto_create_release.py [--mode <mode> | --all-modes]
                                        [--only {all,regles,tickets,chances,extraits,complet}]
                                        [--complete-only]
                                        [--output-dir <dossier>]
                                        [--local-only]
                                        [--dry-run]
```

| Option | Description |
| :--- | :--- |
| `--mode <mode>` | Mode à publier (détecté automatiquement dans `modes/`, ex. `music`). |
| `--all-modes` | Met à jour uniquement la release globale `all-complet` (`pack_complet_all_modes.zip`) en regroupant tous les modes disponibles. |
| `--only <cible>` | Restreint l'opération à un seul composant : `all` (défaut), `regles`, `tickets`, `chances`, `extraits` ou `complet`. |
| `--complete-only` | Empêche la création d'un nouveau pack incrémental `<mode>-pack-XXX` et met uniquement à jour les packs complets. |
| `--output-dir <dir>` | Dossier où enregistrer les ZIP générés (défaut : `dist_releases/` à la racine du projet). |
| `--local-only` | Génère les ZIP localement sans appeler `gh` ni modifier `planches_suivi.json` (idéal pour un hébergement sur serveur personnel). |
| `--dry-run` | Construit les ZIP et simule les actions GitHub sans créer ni modifier aucune Release, ni toucher à `planches_suivi.json`. |

### Exemples concrets

**1. Simuler une publication complète sans rien envoyer sur GitHub :**
```bash
python scripts/6_auto_create_release.py --mode music --dry-run
```

**2. Générer toutes les archives ZIP en local (pour un serveur personnel) :**
```bash
python scripts/6_auto_create_release.py --mode music --local-only
```

**3. Mettre à jour uniquement les règles du jeu (après modification d'un PDF dans `docs/regles/`) :**
```bash
python scripts/6_auto_create_release.py --mode music --only regles
```

**4. Mettre à jour uniquement les tickets :**
```bash
python scripts/6_auto_create_release.py --mode music --only tickets
```

**5. Mettre à jour uniquement les Cartes Chance :**
```bash
python scripts/6_auto_create_release.py --mode music --only chances
```

**6. Recréer les packs complets sans créer de nouveau pack incrémental (`music-pack-XXX`) :**
```bash
python scripts/6_auto_create_release.py --mode music --complete-only
```

**7. Publier ou mettre à jour le pack global regroupant tous les modes (`all-complet`) :**
```bash
python scripts/6_auto_create_release.py --all-modes
```

**8. Exporter les ZIP dans un dossier personnalisé sans toucher à GitHub :**
```bash
python scripts/6_auto_create_release.py --mode music --local-only --output-dir /tmp/decibel_packs
```
