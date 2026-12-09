# 🎵 Décibel — Le Jeu Musical Open-Source à Imprimer & Jouer

**Décibel** est un jeu de société de type *Blind-Test chronologique* (inspiré de Hitster), **100 % open-source, gratuit et évolutif**.  
Imprimez vos propres cartes munies de QR codes, flashez-les avec votre smartphone via notre Web App gratuite, écoutez l'extrait de 30 secondes et placez la chanson au bon endroit sur votre frise chronologique !

🌐 **Lancer la Web App (sans rien installer) :** [https://antonincherre21.github.io/Decibel/](https://antonincherre21.github.io/Decibel/)  
📦 **Télécharger les planches à imprimer :** [Accéder aux Releases GitHub](https://github.com/antoninCherre21/Decibel/releases)

---

## ✨ Pourquoi jouer à Décibel ?

- **500 titres déjà prêts à jouer** dans le mode Musique (des années 60 aux hits récents, répartis par genres et niveaux de difficulté).
- **Des Cartes Chance & Tickets** pour pimenter les parties (vols d'extraits, indices décennie, sabotages, vitesse x2...).
- **Évolutif chaque année :** de nouveaux packs de cartes (`music-pack-002`, etc.) peuvent être imprimés séparément sans jamais avoir à réimprimer votre jeu existant.
- **Zéro abonnement, zéro App Store :** la Web App fonctionne directement dans votre navigateur et s'installe en 10 secondes sur l'écran d'accueil de votre téléphone (iOS & Android).
- **100 % personnalisable :** vous pouvez même ajouter vos propres musiques préférées grâce aux scripts Python fournis.

---

## 🎯 Comment démarrer en 3 étapes ?

### Étape 1 — Récupérer et imprimer vos cartes

Rendez-vous sur les **[Releases du projet](https://github.com/antoninCherre21/Decibel/releases)** et téléchargez le pack adapté à votre besoin :

- **Première impression :** téléchargez **`music-complet`** (tout-en-un : règles, tickets, cartes Chance et toutes les cartes Musique, rangés par dossiers).
- **Vous avez déjà imprimé le jeu :** téléchargez uniquement le dernier pack de nouveautés (**`music-pack-XXX`**).
- **Besoin d'un élément précis :** `regles-du-jeu`, `music-tickets`, `music-cartes-chances` ou `music-extraits-complet`.

#### 🖨️ 2 façons d'imprimer vos cartes
1. **À la maison (DIY, économique et rendu pro) :**
   - **Combo recommandé :** papier **photo mat double face 180 g/m²** + **plastification mate 80 microns/face** (zéro reflet sous les lampes pour un scan QR instantané, et une vraie rigidité de carte de jeu !).
   - Imprimez en **taille réelle (100 %)** et faites toujours **1 feuille test en brouillon** pour vérifier l'alignement recto/verso.
2. **Chez un imprimeur (local ou en ligne) :**
   - Apportez les PDF en reprographie (papier 300–350 g/m² mat pelliculé) ou passez par un imprimeur de cartes personnalisées avec découpe automatique.

👉 **[Lire le Guide Complet d'Impression & Fabrication DIY](docs/GUIDE_IMPRESSION.md)** *(types d'imprimantes jet d'encre/laser, choix du papier, réglages recto/verso, découpe, plastification et liens imprimeurs)*

---

### Étape 2 — Installer l'application sur votre téléphone (20 secondes)

La Web App est une **PWA** (Progressive Web App) : pas besoin de passer par l'App Store ou le Play Store.

- **iPhone / iPad (Safari) :** ouvrez [la Web App](https://antonincherre21.github.io/Decibel/) → touchez **Partager** → **« Sur l'écran d'accueil »**.
- **Android (Chrome) :** ouvrez [la Web App](https://antonincherre21.github.io/Decibel/) → menu **⋮** → **« Installer l'application »**.

👉 **[Lire le Guide d'Installation sur Smartphone & Astuces de Soirée](docs/INSTALLATION_APP.md)**

---

### Étape 3 — Jouer !

1. Ouvrez l'icône **Décibel** sur votre téléphone (idéalement connecté à une enceinte Bluetooth).
2. Choisissez le mode **🎵 Musique** et autorisez la caméra (utilisée uniquement en local pour lire les QR codes).
3. Flashez une carte : l'extrait de 30 secondes se lance instantanément !

---

## 💖 Soutenir le projet

Décibel est développé bénévolement et partagé librement. Si le jeu vous a fait passer de super soirées et que vous souhaitez donner un coup de pouce pour aider à financer **l'hébergement des serveurs médias, le nom de domaine et les futurs modes de jeu (Films, Séries...)** :

> ☕ **Cagnotte / Soutien :** *Lien à venir (Ko-fi / Buy Me a Coffee / PayPal)*

Un simple ⭐ sur ce dépôt GitHub ou un retour d'expérience aide déjà énormément le projet !

---

## 📚 Toute la documentation

| Guide | Pour qui ? | Contenu |
|---|---|---|
| [docs/GUIDE_IMPRESSION.md](docs/GUIDE_IMPRESSION.md) | 🎲 Joueurs | Papier mat double face 180 g/m², jet d'encre vs laser, plastification mate 80 µm, découpe, imprimeurs pro |
| [docs/INSTALLATION_APP.md](docs/INSTALLATION_APP.md) | 📱 Joueurs | Installer la Web App sur iOS / Android, autorisation caméra, astuces soirée & dépannage |
| [docs/RELEASES.md](docs/RELEASES.md) | 📦 Créateurs | Architecture des 7 releases modulaires, ajout annuel de musiques, commandes de `6_auto_create_release.py` |
| [docs/HEBERGEMENT_SERVEUR.md](docs/HEBERGEMENT_SERVEUR.md) | 🖥️ Auto-hébergeurs | Héberger les audios `.m4a`, pochettes et PDF sur son propre serveur (`MEDIA_BASE_URL`, Nginx, `rsync`) |
| [modes/music/README.md](modes/music/README.md) | 🎵 Créateurs | Structure détaillée du mode Musique et format de `db.json` |

---

## 🛠️ Espace Créateurs & Développeurs

Vous souhaitez ajouter vos propres musiques, créer un nouveau mode de jeu (`movies`, `series`) ou contribuer au code ?

### Architecture du dépôt

```text
/Decibel
├── index.html               # Menu principal (choix du mode de jeu)
├── requirements.txt         # Dépendances Python
├── run_all.py               # Orchestrateur complet (API → Audio → QR → Cartes → PDF → Release)
├── docs/                    # Guides joueurs, releases et auto-hébergement
├── webapp/                  # Progressive Web App 100% statique (sans dépendance CDN JS)
│   ├── scanner.html         # Interface du scanner et lecteur audio (CSP stricte)
│   ├── scanner.js           # Logique scanner, fallbacks audio/pochette, support serveur perso
│   ├── vendor/              # html5-qrcode.min.js hébergé localement
│   ├── manifest.json        # Manifeste PWA
│   ├── sw.js                # Service Worker (Network-First JSON/HTML, Cache-First assets)
│   └── img/                 # Logo et icônes
├── modes/                   # Données par mode de jeu
│   └── music/               # Base JSON (500 titres), genres, cartes Chance, visuels
└── scripts/                 # Pipeline d'automatisation Python
    ├── utils.py             # Chemins, JSON, validation sécurisée des chemins/URLs
    ├── 0_recherche_API.py
    ├── 1_download.py
    ├── 2_Verification_BDD.py
    ├── 3_generer_qrcodes.py
    ├── 4_generer_cartes_musique.py
    ├── 5_generer_planche_impression.py
    ├── 6_auto_create_release.py
    ├── generer_cartes_chances.py
    ├── recherche_pochette.py
    └── supprimer_musique.py
```

### 1. Installer les dépendances Python (Python 3.9+)

```bash
pip install -r requirements.txt
```

> Installe : `requests`, `Pillow`, `qrcode[pil]`.

### 2. Ajouter de nouvelles cartes musicales

1. Ajoutez vos titres dans `modes/music/to_add.json` :
   ```json
   [
       {
           "Titre": "Nom de la chanson",
           "Artiste": "Nom de l'artiste",
           "Date": "YYYY-MM-DD",
           "Genre": "Pop",
           "Difficulté": "Facile"
       }
   ]
   ```
2. Lancez le pipeline complet depuis la racine :
   ```bash
   python run_all.py
   ```
   Le script enchaîne : **Recherche API iTunes → Téléchargement médias → Vérification BDD → Génération QR → Génération Cartes → Génération Planches PDF → Publication Release**.

### 3. Personnaliser une pochette ou son cadrage

- **Changer de pochette depuis iTunes :**
  ```bash
  python scripts/recherche_pochette.py --mode music
  ```
- **Ajuster le zoom / décalage vertical** : ajoutez `"zoom": 1.15` et/ou `"y_offset": -20` directement sur l'entrée concernée dans `modes/music/db.json`, puis relancez `scripts/4_generer_cartes_musique.py`.
- **Supprimer un titre proprement :**
  ```bash
  python scripts/supprimer_musique.py --mode music
  ```
