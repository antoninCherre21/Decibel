# Hébergement sur Serveur Personnel — Décibel

Par défaut, l'application web (`webapp/scanner.html`) s'appuie sur les URLs distantes d'iTunes (`preview_url_itunes`, `artwork_url_itunes`) pour lire les extraits audio et afficher les pochettes, et les packs imprimables sont hébergés sur GitHub Releases.

Ce guide explique comment **auto-héberger vos extraits `.m4a`, vos pochettes `.jpg` et vos packs imprimables `.zip`/`.pdf`** sur votre propre serveur web (VPS, NAS, serveur dédié) afin de :
- **ne plus dépendre de la disponibilité ou de l'expiration des liens iTunes** ;
- **ne plus subir les limites de taille ou de bande passante de GitHub** (dépôt et Releases) ;
- **conserver un chargement rapide et maîtrisé en HTTPS**.

---

## 1. Arborescence attendue sur le serveur

Le scanner résout automatiquement les médias selon la convention suivante :

```text
<MEDIA_BASE_URL>/<mode>/fichiers_audio/<fichier>.m4a
<MEDIA_BASE_URL>/<mode>/pochettes/<fichier>.jpg
```

En prenant par exemple `https://media.mondomaine.fr/decibel` comme URL de base et `/var/www/decibel` comme racine sur le serveur, l'arborescence exacte à déployer est :

```text
/var/www/decibel/
├── music/
│   ├── fichiers_audio/      # Extraits audio (.m4a) issus de modes/music/assets/fichiers_audio/
│   │   ├── 1_Artiste_Titre.m4a
│   │   └── ...
│   └── pochettes/           # Pochettes (.jpg) issues de modes/music/assets/pochettes/
│       ├── 1_Artiste_Titre.jpg
│       └── ...
└── releases/                # Packs imprimables (.zip / .pdf) issus de dist_releases/
    ├── decibel_regles_du_jeu.zip
    ├── pack_jetons_music.zip
    ├── pack_cartes_chances_music.zip
    ├── pack_001_music.zip
    ├── pack_extraits_complet_music.zip
    ├── pack_complet_music.zip
    └── pack_complet_all_modes.zip
```

> Si vous ajoutez d'autres modes plus tard (ex. `cinema`), il suffira de créer le dossier correspondant `/var/www/decibel/<mode>/fichiers_audio/` et `/var/www/decibel/<mode>/pochettes/`.

---

## 2. Fonctionnement des fallbacks dans `webapp/scanner.js`

Lorsqu'une carte est scannée, la fonction `buildMediaCandidates()` de [`webapp/scanner.js`](../webapp/scanner.js) construit automatiquement une liste ordonnée d'URLs candidates (dédupliquées et validées par `isSafeMediaUrl()`) et passe à la suivante en cas d'erreur de chargement :

1. **Serveur personnel (prioritaire si configuré)** :
   `<MEDIA_BASE_URL>/<mode>/<subFolder>/<basename>`
   *(Uniquement si `MEDIA_BASE_URL` est non vide et utilise strictement `https://`.)*
2. **Chemin local normalisé** :
   `../modes/<mode>/assets/<subFolder>/<basename>`
   *(Utile en développement local ou si les assets sont hébergés à côté de la webapp.)*
3. **Fallback CDN distant (iTunes)** :
   `song.preview_url_itunes` (audio) et `song.artwork_url_itunes` (pochette), si l'URL est en `https://`.
4. **Fallback ultime pour la pochette uniquement** (`loadCoverWithFallback()`) :
   `img/LOGO.png` si aucune pochette n'a pu être chargée.

Ainsi, même si un fichier venait à manquer temporairement sur votre serveur personnel, la lecture bascule automatiquement sur le fallback suivant sans bloquer la partie.

---

## 3. Activer `MEDIA_BASE_URL` dans `webapp/scanner.js`

Ouvrez [`webapp/scanner.js`](../webapp/scanner.js) (ligne 9) et renseignez l'URL HTTPS de votre serveur (avec ou sans slash final, celui-ci est nettoyé automatiquement) :

```javascript
// Avant
const MEDIA_BASE_URL = '';

// Après
const MEDIA_BASE_URL = 'https://media.mondomaine.fr/decibel';
```

> **Important :** `isSafeMediaUrl()` exige impérativement le protocole **`https://`** pour toute URL distante. Un serveur en HTTP simple sera ignoré par sécurité (et bloqué de toute façon par le contenu mixte sur GitHub Pages).

---

## 4. Resserrer la Content Security Policy (CSP) dans `webapp/scanner.html`

Dans [`webapp/scanner.html`](../webapp/scanner.html) (ligne 6), la balise `<meta http-equiv="Content-Security-Policy">` actuelle est :

```html
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob: https://*.mzstatic.com https:; media-src 'self' blob: https://audio-ssl.itunes.apple.com https:; connect-src 'self'; object-src 'none'; base-uri 'self';">
```

Les directives `img-src` et `media-src` contiennent un `https:` large pour tolérer les différents sous-domaines CDN d'iTunes. Une fois votre serveur personnel actif, vous pouvez **resserrer la CSP** en retirant `https:` et en autorisant explicitement votre domaine.

### Option A — Serveur personnel + conservation du fallback iTunes (recommandé)

```html
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob: https://media.mondomaine.fr https://*.mzstatic.com; media-src 'self' blob: https://media.mondomaine.fr https://audio-ssl.itunes.apple.com; connect-src 'self'; object-src 'none'; base-uri 'self';">
```

### Option B — Serveur personnel exclusivement (aucune requête vers iTunes)

```html
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob: https://media.mondomaine.fr; media-src 'self' blob: https://media.mondomaine.fr; connect-src 'self'; object-src 'none'; base-uri 'self';">
```

---

## 5. Exemple de configuration Nginx

Voici un exemple de bloc `server` Nginx sécurisé pour servir les médias et les packs imprimables en HTTPS (avec certificat Let's Encrypt / Certbot) :

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name media.mondomaine.fr;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name media.mondomaine.fr;

    ssl_certificate     /etc/letsencrypt/live/media.mondomaine.fr/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/media.mondomaine.fr/privkey.pem;

    # Ne jamais lister le contenu des répertoires
    autoindex off;

    # En-têtes de sécurité de base
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "no-referrer" always;

    # Racine des fichiers Décibel (/decibel/...)
    location /decibel/ {
        alias /var/www/decibel/;

        # Uniquement lecture (GET/HEAD)
        limit_except GET HEAD {
            deny all;
        }

        # CORS minimal : autoriser uniquement l'origine de la webapp
        add_header Access-Control-Allow-Origin "https://antonincherre21.github.io" always;
        add_header Access-Control-Allow-Methods "GET, HEAD" always;
        add_header Vary "Origin" always;
    }

    # Cache long pour les extraits audio (.m4a) et pochettes (.jpg)
    location ~* ^/decibel/[^/]+/(fichiers_audio|pochettes)/.*\.(m4a|jpg|jpeg|png|webp)$ {
        root /var/www;

        limit_except GET HEAD {
            deny all;
        }

        expires 30d;
        add_header Cache-Control "public, max-age=2592000, immutable" always;
        add_header Access-Control-Allow-Origin "https://antonincherre21.github.io" always;
        add_header Access-Control-Allow-Methods "GET, HEAD" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "no-referrer" always;
        add_header Vary "Origin" always;
    }

    # Packs imprimables (.zip, .pdf) : cache court car les packs rolling sont mis à jour
    location /decibel/releases/ {
        alias /var/www/decibel/releases/;

        limit_except GET HEAD {
            deny all;
        }

        expires 1h;
        add_header Cache-Control "public, max-age=3600" always;
        add_header X-Content-Type-Options "nosniff" always;
    }
}
```

> **Notes Nginx :**
> - Nginx prend nativement en charge les requêtes `Range` (`Accept-Ranges: bytes`) pour les fichiers statiques `.m4a`, ce qui permet la lecture et le positionnement audio sur iOS/Safari et Android/Chrome.
> - Adaptez `Access-Control-Allow-Origin` si vous hébergez également la webapp sur votre propre domaine.
> - Testez toujours la configuration avant de recharger : `sudo nginx -t && sudo systemctl reload nginx`.

---

## 6. Synchronisation depuis la machine locale avec `rsync`

### Étape 1 — Générer les archives ZIP localement

Si vous souhaitez héberger les packs imprimables sur votre serveur plutôt que (ou en plus de) GitHub Releases :

```bash
python scripts/6_auto_create_release.py --mode music --local-only
```

Les archives sont créées dans `dist_releases/`.

### Étape 2 — Créer l'arborescence sur le serveur (première fois)

```bash
ssh user@media.mondomaine.fr "mkdir -p /var/www/decibel/music/fichiers_audio /var/www/decibel/music/pochettes /var/www/decibel/releases"
```

### Étape 3 — Synchroniser les médias (`modes/music/assets/`)

```bash
rsync -avz --progress \
  modes/music/assets/fichiers_audio/ \
  user@media.mondomaine.fr:/var/www/decibel/music/fichiers_audio/

rsync -avz --progress \
  modes/music/assets/pochettes/ \
  user@media.mondomaine.fr:/var/www/decibel/music/pochettes/
```

*(Ajoutez `--delete` uniquement si vous souhaitez supprimer sur le serveur les fichiers retirés localement.)*

### Étape 4 — Synchroniser les packs imprimables (`dist_releases/`)

```bash
rsync -avz --progress --delete \
  dist_releases/ \
  user@media.mondomaine.fr:/var/www/decibel/releases/
```

### Étape 5 — Vérification rapide

Vérifiez que les fichiers sont bien servis en HTTPS et que le listing de répertoire est bloqué :

```bash
# Doit retourner HTTP 403 ou 404 (autoindex off)
curl -I https://media.mondomaine.fr/decibel/music/fichiers_audio/

# Doit retourner HTTP 200 avec Content-Type: audio/mp4 (ou audio/x-m4a)
curl -I https://media.mondomaine.fr/decibel/music/fichiers_audio/<un_fichier>.m4a
```
