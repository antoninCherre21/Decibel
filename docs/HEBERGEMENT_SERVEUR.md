# Organisation Serveur & Archivage Privé — Décibel

## 1. Architecture recommandée (GitHub Pages + Serveur 100 % privé)

Pour garantir la **disponibilité 24/7** du jeu, la **sécurité du serveur personnel** et la **pérennité des extraits audio**, l'architecture recommandée sépare clairement les responsabilités :

| Ressource | Emplacement | Rôle |
| :--- | :--- | :--- |
| **Application web (PWA)** | **GitHub Pages** | Disponible 24/7 en HTTPS même si votre serveur domestique est éteint ou hors-ligne. |
| **Code, `db.json`, templates, `planches_suivi.json`** | **Dépôt GitHub** | Source de vérité versionnée. |
| **Packs officiels imprimables (PDF / ZIP)** | **GitHub Releases** | Distribués via `scripts/6_auto_create_release.py` sans encombrer le serveur. |
| **Archive irremplaçable (`.m4a` + pochettes `.jpg`)** | **Serveur privé (LAN / Tailscale)** | Sauvegarde privée de sécurité si Apple iTunes retire un titre. **Aucun port exposé sur internet.** |
| **Fichiers intermédiaires** (QR codes, cartes PNG, planches locales) | **PC local uniquement** | 100 % régénérables à la demande par les scripts. |
| **Rares extraits iTunes disparus** | **`modes/<mode>/assets/fallback_audio/`** (GitHub) | Uniquement les quelques `.m4a` définitivement introuvables sur iTunes. |

---

## 2. Ordre de résolution audio dans `webapp/scanner.js`

Lorsqu'une carte est scannée, `buildMediaCandidates()` dans [`webapp/scanner.js`](../webapp/scanner.js) teste dans l'ordre :

1. **Serveur HTTPS personnalisé** *(uniquement si `MEDIA_BASE_URL` est explicitement renseigné)*
2. **CDN Apple iTunes** (`preview_url_itunes` / `artwork_url_itunes`) — source principale sur GitHub Pages (évite les requêtes `404` inutiles)
3. **Fallback ciblé sur GitHub** (`../modes/<mode>/assets/fallback_audio/<fichier>.m4a`) — utilisé uniquement si le lien iTunes échoue et que l'extrait a été promu depuis votre archive privée
4. **Chemin local** (`../modes/<mode>/assets/<dossier>/<fichier>`) — pratique en développement local

Si aucune source audio ne répond, le scanner affiche un lien **« Signaler cet extrait indisponible sur GitHub »** ouvrant une issue pré-remplie (ID, mode, titre, artiste, URL).

---

## 3. Synchroniser l'archive privée avec le serveur (`sync_serveur.py`)

### Configuration initiale (une seule fois)

Copiez le modèle de configuration locale (ignoré par Git) :

```bash
cp .env.server.example .env.server
```

Renseignez votre cible SSH privée (LAN ou Tailscale + `ProxyJump` optionnel) dans `.env.server` :

```bash
DECIBEL_SSH_TARGET="admin@192.168.1.102"
DECIBEL_SSH_JUMP="" # Optionnel : ex. root@<ip-tailscale-proxmox>
DECIBEL_SERVER_DIR="/srv/data/projects/decibel"
```

> **Sécurité :** `.env.server` est listé dans `.gitignore` et ne doit **jamais** être commité.

### Synchronisation après chaque ajout de titres

Le script [`scripts/sync_serveur.py`](../scripts/sync_serveur.py) ne transfère que les fichiers irremplaçables (`fichiers_audio/` et `pochettes/`) :

```bash
# Simulation (aucune modification)
python3 scripts/sync_serveur.py --mode music --push --dry-run

# Envoi PC -> Serveur privé
python3 scripts/sync_serveur.py --mode music --push

# Récupération Serveur privé -> PC (ex. changement de machine)
python3 scripts/sync_serveur.py --mode music --pull
```

---

## 4. Vérifier et réparer un extrait iTunes HS (`verifier_liens_itunes.py`)

Lorsqu'un joueur signale un extrait indisponible (ou lors d'un audit périodique), utilisez [`scripts/verifier_liens_itunes.py`](../scripts/verifier_liens_itunes.py) :

```bash
# Audit complet de tous les liens audio de db.json
python3 scripts/verifier_liens_itunes.py --mode music

# Vérifier et réparer un titre précis signalé (ex. ID 42) :
# 1) Tente d'abord de trouver une nouvelle URL valide sur l'API iTunes
# 2) Si vraiment disparu d'iTunes, rapatrie uniquement ce .m4a depuis le serveur privé dans fallback_audio/
python3 scripts/verifier_liens_itunes.py --mode music --id 42 --fix-itunes --pull-fallback
```

S'il a fallu placer un `.m4a` dans `modes/music/assets/fallback_audio/`, il suffit ensuite de le publier :

```bash
git add modes/music/assets/fallback_audio/
git commit -m "fix(audio): add fallback audio for track #42"
git push
```

---

## 5. Option avancée : exposer un serveur média HTTPS public (`MEDIA_BASE_URL`)

Si vous disposez d'un VPS ou d'un serveur déjà exposé publiquement en HTTPS et souhaitez servir l'intégralité des médias depuis votre propre domaine plutôt que via iTunes :

1. Renseignez `const MEDIA_BASE_URL = 'https://media.mondomaine.fr/decibel';` dans [`webapp/scanner.js`](../webapp/scanner.js).
2. Déployez l'arborescence `<MEDIA_BASE_URL>/<mode>/fichiers_audio/*.m4a` et `<MEDIA_BASE_URL>/<mode>/pochettes/*.jpg`.
3. Resserrez la CSP dans [`webapp/scanner.html`](../webapp/scanner.html) en remplaçant `https:` par votre domaine dans `img-src` et `media-src`.
4. Servez les fichiers statiques en HTTPS (Nginx/Caddy) avec `autoindex off`, `limit_except GET HEAD`, support natif des requêtes `Range` et en-tête CORS `Access-Control-Allow-Origin "https://antonincherre21.github.io"`.
