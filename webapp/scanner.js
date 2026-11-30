(() => {
    'use strict';

    // --- Configuration ---
    const ALLOWED_MODES = ['music'];
    // Optionnel : URL de base d'un serveur personnel hébergeant les médias (ex: "https://media.mondomaine.fr/decibel")
    // Structure attendue sur le serveur : <MEDIA_BASE_URL>/<mode>/fichiers_audio/<fichier>.m4a et <MEDIA_BASE_URL>/<mode>/pochettes/<fichier>.jpg
    // Laisser vide "" pour utiliser le mode local + fallback iTunes.
    const MEDIA_BASE_URL = '';

    const urlParams = new URLSearchParams(window.location.search);
    const requestedMode = (urlParams.get('mode') || 'music').trim().toLowerCase();
    const currentMode = ALLOWED_MODES.includes(requestedMode) ? requestedMode : 'music';
    const DB_URL = `../modes/${currentMode}/db.json`;

    let playlistData = [];
    let html5QrcodeScanner = null;
    let isHandlingScan = false;

    // --- Éléments UI ---
    const loadingScreen = document.getElementById('loading-screen');
    const scannerScreen = document.getElementById('scanner-screen');
    const playerScreen = document.getElementById('player-screen');

    const playerCover = document.getElementById('player-cover');
    const playerTitle = document.getElementById('player-title');
    const playerArtist = document.getElementById('player-artist');
    const audioContainer = document.getElementById('audio-container');
    const loadingError = document.getElementById('loading-error');
    const btnNext = document.getElementById('btn-next');

    // --- Utilitaires de sécurité et résolution de médias ---
    function isSafeMediaUrl(url) {
        if (typeof url !== 'string') return false;
        const trimmed = url.trim();
        if (!trimmed) return false;
        // Autorise uniquement https:// ou un chemin relatif local contrôlé
        if (trimmed.startsWith('https://')) {
            try {
                const parsed = new URL(trimmed);
                return parsed.protocol === 'https:';
            } catch {
                return false;
            }
        }
        return (
            trimmed.startsWith('../modes/') ||
            trimmed.startsWith('img/')
        ) && !trimmed.includes('..//') && !/[\r\n<>"']/.test(trimmed);
    }

    function extractSafeBasename(pathStr) {
        if (typeof pathStr !== 'string' || !pathStr.trim()) return '';
        const cleaned = pathStr.trim().split('?')[0].split('#')[0];
        const parts = cleaned.split('/');
        const base = parts[parts.length - 1];
        if (!base || base === '.' || base === '..' || base.includes('\\')) return '';
        return base;
    }

    function buildMediaCandidates(localPath, remoteUrl, subFolder) {
        const candidates = [];
        const basename = extractSafeBasename(localPath);

        // 1. Serveur personnel (si configuré)
        if (MEDIA_BASE_URL && basename) {
            const base = MEDIA_BASE_URL.replace(/\/+$/, '');
            const serverUrl = `${base}/${currentMode}/${subFolder}/${encodeURIComponent(basename)}`;
            if (isSafeMediaUrl(serverUrl)) candidates.push(serverUrl);
        }

        // 2. Chemin local normalisé (corrige les anciens chemins "./fichiers_audio/..." de db.json)
        if (basename) {
            const normalizedLocal = `../modes/${currentMode}/assets/${subFolder}/${encodeURIComponent(basename)}`;
            if (isSafeMediaUrl(normalizedLocal)) candidates.push(normalizedLocal);
        }

        // 3. Fallback CDN distant (iTunes)
        if (isSafeMediaUrl(remoteUrl)) {
            candidates.push(remoteUrl.trim());
        }

        return [...new Set(candidates)];
    }

    function loadCoverWithFallback(urls) {
        const fallbackList = [...urls, 'img/LOGO.png'];
        let index = 0;

        playerCover.onerror = () => {
            index += 1;
            if (index < fallbackList.length) {
                playerCover.src = fallbackList[index];
            } else {
                playerCover.onerror = null;
            }
        };

        playerCover.src = fallbackList[0];
    }

    function renderAudioPlayer(audioUrls) {
        audioContainer.replaceChildren();

        if (!audioUrls.length) {
            const errMsg = document.createElement('p');
            errMsg.className = 'audio-error';
            errMsg.textContent = 'Aucune source audio disponible pour ce titre.';
            audioContainer.appendChild(errMsg);
            return;
        }

        const audioEl = document.createElement('audio');
        audioEl.controls = true;
        audioEl.autoplay = true;
        audioEl.preload = 'auto';

        let currentIdx = 0;
        const statusMsg = document.createElement('p');
        statusMsg.className = 'audio-error';
        statusMsg.style.display = 'none';

        function tryNextSource() {
            if (currentIdx >= audioUrls.length) {
                statusMsg.textContent = "Impossible de lire l'extrait audio (sources indisponibles).";
                statusMsg.style.display = 'block';
                return;
            }
            const nextUrl = audioUrls[currentIdx];
            currentIdx += 1;
            audioEl.src = nextUrl;
            audioEl.load();
            const playPromise = audioEl.play();
            if (playPromise && typeof playPromise.catch === 'function') {
                playPromise.catch(() => {
                    // Autoplay peut être bloqué par le navigateur ; l'utilisateur peut cliquer sur Play
                });
            }
        }

        audioEl.addEventListener('error', () => {
            tryNextSource();
        });

        audioContainer.appendChild(audioEl);
        audioContainer.appendChild(statusMsg);
        tryNextSource();
    }

    // --- PWA Service Worker ---
    if ('serviceWorker' in navigator) {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('sw.js').catch(err => {
                console.warn('ServiceWorker registration failed:', err);
            });
        });
    }

    // --- 1. Initialisation (Chargement du JSON) ---
    async function initApp() {
        if (btnNext) {
            btnNext.addEventListener('click', startScanner);
        }

        try {
            const response = await fetch(DB_URL, { cache: 'no-cache' });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);

            const data = await response.json();
            if (!Array.isArray(data)) throw new Error('Format de base de données invalide');

            playlistData = data;
            loadingScreen.style.display = 'none';
            startScanner();
        } catch (err) {
            loadingError.textContent = `Erreur de connexion à la base de données (${currentMode}).`;
            loadingError.style.display = 'block';
            console.error(err);
        }
    }

    // --- 2. Scanner ---
    function startScanner() {
        isHandlingScan = false;
        playerScreen.style.display = 'none';
        scannerScreen.style.display = 'flex';

        // Arrêter proprement tout lecteur audio en cours
        const existingAudio = audioContainer.querySelector('audio');
        if (existingAudio) {
            existingAudio.pause();
            existingAudio.removeAttribute('src');
            existingAudio.load();
        }
        audioContainer.replaceChildren();

        if (!html5QrcodeScanner) {
            html5QrcodeScanner = new Html5QrcodeScanner(
                'reader',
                { fps: 10, qrbox: { width: 250, height: 250 }, aspectRatio: 1.0 },
                /* verbose= */ false
            );
        }

        html5QrcodeScanner.render(onScanSuccess, onScanFailure);
    }

    function extractSongId(decodedText) {
        if (typeof decodedText !== 'string') return null;
        const text = decodedText.trim();
        const expectedPrefix = `${currentMode}_`;

        if (text.startsWith(expectedPrefix)) {
            const rawId = text.slice(expectedPrefix.length);
            if (/^\d+$/.test(rawId)) return parseInt(rawId, 10);
            return null;
        }

        // Rétrocompatibilité avec les anciens QR codes contenant ?id=<num>
        if (text.includes('?')) {
            const query = text.split('?')[1];
            const params = new URLSearchParams(query);
            const rawId = params.get('id');
            if (rawId && /^\d+$/.test(rawId)) return parseInt(rawId, 10);
        }

        return null;
    }

    function onScanSuccess(decodedText) {
        if (isHandlingScan) return;

        const musicId = extractSongId(decodedText);
        if (musicId === null) {
            alert('Format de QR code non reconnu pour ce jeu.');
            return;
        }

        isHandlingScan = true;
        html5QrcodeScanner
            .clear()
            .then(() => playMusic(musicId))
            .catch(error => {
                console.error('Failed to clear html5QrcodeScanner:', error);
                playMusic(musicId);
            });
    }

    function onScanFailure() {
        // Ignoré en continu pendant la recherche de QR code
    }

    // --- 3. Lecteur ---
    function playMusic(id) {
        scannerScreen.style.display = 'none';
        playerScreen.style.display = 'flex';

        const song = playlistData.find(row => Number(row.ID) === id);

        if (song) {
            playerTitle.textContent = song.Titre || 'Titre inconnu';
            playerArtist.textContent = song.Artiste || 'Artiste inconnu';

            const coverUrls = buildMediaCandidates(
                song.local_artwork_path,
                song.artwork_url_itunes,
                'pochettes'
            );
            loadCoverWithFallback(coverUrls);

            const audioUrls = buildMediaCandidates(
                song.local_preview_path,
                song.preview_url_itunes,
                'fichiers_audio'
            );
            renderAudioPlayer(audioUrls);
        } else {
            playerTitle.textContent = 'Erreur';
            playerArtist.textContent = `Musique ID ${id} introuvable`;
            playerCover.onerror = null;
            playerCover.src = 'img/LOGO.png';
            audioContainer.replaceChildren();
        }
    }

    // --- Lancement ---
    document.addEventListener('DOMContentLoaded', initApp);
})();
