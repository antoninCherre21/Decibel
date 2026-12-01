(() => {
    'use strict';

    // --- Configuration ---
    const ALLOWED_MODES = ['music'];
    const MODE_LABELS = {
        music: 'Musique'
    };

    // Optionnel : URL de base d'un serveur personnel hébergeant les médias (ex: "https://media.mondomaine.fr/decibel")
    // Structure attendue sur le serveur : <MEDIA_BASE_URL>/<mode>/fichiers_audio/<fichier>.m4a et <MEDIA_BASE_URL>/<mode>/pochettes/<fichier>.jpg
    // Laisser vide "" pour utiliser GitHub Pages + CDN iTunes + fallback_audio ciblé.
    const MEDIA_BASE_URL = '';
    const GITHUB_REPO = 'antoninCherre21/Decibel';

    // Correspondance exacte avec modes/music/genres.json et les jetons physiques Décibel
    const GENRE_META = {
        1: { name: 'Pop / Variété', color: '#4287F5', dotClass: 'genre-dot--pop' },
        2: { name: 'Rock', color: '#9B59B6', dotClass: 'genre-dot--rock' },
        3: { name: 'Urbain', color: '#27AE60', dotClass: 'genre-dot--urban' },
        4: { name: 'Électronique', color: '#E67E22', dotClass: 'genre-dot--electro' },
        5: { name: 'Groove & Monde', color: '#EC407A', dotClass: 'genre-dot--groove' }
    };
    const DEFAULT_GENRE = { name: 'Musique', color: '#2D3436', dotClass: '' };

    const FRENCH_MONTHS = [
        'janvier', 'février', 'mars', 'avril', 'mai', 'juin',
        'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'
    ];

    const urlParams = new URLSearchParams(window.location.search);
    const requestedMode = (urlParams.get('mode') || 'music').trim().toLowerCase();
    const currentMode = ALLOWED_MODES.includes(requestedMode) ? requestedMode : 'music';
    const DB_URL = `../modes/${currentMode}/db.json`;

    let playlistData = [];
    let html5QrCode = null;
    let isCameraRunning = false;
    let isCameraStarting = false;
    let hasGrantedCameraInSession = false;
    let availableCameras = [];
    let currentCameraIndex = 0;
    let isHandlingScan = false;
    let isRevealed = false;
    let currentAudio = null;
    let currentSong = null;
    let isSeeking = false;
    let toastTimer = null;
    let volumeRampFrameId = null;

    // --- Éléments UI ---
    const modeBadge = document.getElementById('mode-badge');
    const releaseBannerSlot = document.getElementById('release-banner-slot');
    const scannerToast = document.getElementById('scanner-toast');

    const loadingScreen = document.getElementById('loading-screen');
    const loadingSpinner = document.getElementById('loading-spinner');
    const loadingLabel = document.getElementById('loading-label');
    const loadingError = document.getElementById('loading-error');
    const loadingErrorText = document.getElementById('loading-error-text');
    const btnRetry = document.getElementById('btn-retry');

    const scannerScreen = document.getElementById('scanner-screen');
    const scannerReticle = document.getElementById('scanner-reticle');
    const cameraPrompt = document.getElementById('camera-prompt');
    const btnStartCamera = document.getElementById('btn-start-camera');
    const cameraError = document.getElementById('camera-error');
    const cameraLoading = document.getElementById('camera-loading');
    const btnSwitchCamera = document.getElementById('btn-switch-camera');

    const playerScreen = document.getElementById('player-screen');

    const decibelCard = document.getElementById('decibel-card');
    const cardDifficulty = document.getElementById('card-difficulty');
    const playerCover = document.getElementById('player-cover');
    const cardYear = document.getElementById('card-year');
    const cardDateDetail = document.getElementById('card-date-detail');

    const mysteryHint = document.getElementById('mystery-hint');
    const answerMeta = document.getElementById('answer-meta');
    const playerTitle = document.getElementById('player-title');
    const playerArtist = document.getElementById('player-artist');
    const playerGenrePill = document.getElementById('player-genre-pill');
    const playerGenreDot = document.getElementById('player-genre-dot');
    const playerGenreName = document.getElementById('player-genre-name');

    const audioContainer = document.getElementById('audio-container');
    const btnPlayPause = document.getElementById('btn-play-pause');
    const iconPlay = document.getElementById('icon-play');
    const iconPause = document.getElementById('icon-pause');
    const audioSeek = document.getElementById('audio-seek');
    const audioCurrent = document.getElementById('audio-current');
    const audioDuration = document.getElementById('audio-duration');
    const btnReplay = document.getElementById('btn-replay');
    const audioError = document.getElementById('audio-error');
    const btnReportAudio = document.getElementById('btn-report-audio');

    const btnReveal = document.getElementById('btn-reveal');
    const btnNext = document.getElementById('btn-next');

    // --- Utilitaires UI & Formatage ---
    function showToast(message) {
        if (!scannerToast) return;
        scannerToast.textContent = message;
        scannerToast.hidden = false;

        if (toastTimer) {
            clearTimeout(toastTimer);
        }
        toastTimer = setTimeout(() => {
            scannerToast.hidden = true;
            toastTimer = null;
        }, 3500);
    }

    function formatTime(seconds) {
        if (!Number.isFinite(seconds) || seconds < 0) {
            return '0:00';
        }
        const total = Math.floor(seconds);
        const mins = Math.floor(total / 60);
        const secs = total % 60;
        return `${mins}:${secs < 10 ? '0' : ''}${secs}`;
    }

    function formatReleaseDateFr(dateStr) {
        if (typeof dateStr !== 'string' || !dateStr.trim()) {
            return { year: '—', fullDate: '' };
        }
        const trimmed = dateStr.trim();
        const fullMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(trimmed);
        if (fullMatch) {
            const year = fullMatch[1];
            const monthIdx = parseInt(fullMatch[2], 10) - 1;
            const day = parseInt(fullMatch[3], 10);
            const monthName = FRENCH_MONTHS[monthIdx];
            if (monthName && day >= 1 && day <= 31) {
                const dayLabel = day === 1 ? '1er' : String(day);
                return { year, fullDate: `${dayLabel} ${monthName} ${year}` };
            }
            return { year, fullDate: year };
        }

        const yearMonthMatch = /^(\d{4})-(\d{2})$/.exec(trimmed);
        if (yearMonthMatch) {
            const year = yearMonthMatch[1];
            const monthName = FRENCH_MONTHS[parseInt(yearMonthMatch[2], 10) - 1] || '';
            return { year, fullDate: monthName ? `${monthName} ${year}` : year };
        }

        const yearOnlyMatch = /^(\d{4})/.exec(trimmed);
        if (yearOnlyMatch) {
            return { year: yearOnlyMatch[1], fullDate: yearOnlyMatch[1] };
        }

        return { year: trimmed, fullDate: '' };
    }

    function getGenreMeta(genreValue) {
        const key = Number(genreValue);
        return GENRE_META[key] || DEFAULT_GENRE;
    }

    function cancelVolumeRamp() {
        if (volumeRampFrameId !== null) {
            cancelAnimationFrame(volumeRampFrameId);
            volumeRampFrameId = null;
        }
    }

    function rampAudioVolume(audioEl, targetVolume, durationMs = 420) {
        cancelVolumeRamp();
        if (!audioEl) return;

        const clampedTarget = Math.max(0, Math.min(1, targetVolume));
        let startVolume = 1;
        try {
            startVolume = Number.isFinite(audioEl.volume) ? audioEl.volume : 1;
        } catch {
            return;
        }

        if (durationMs <= 0 || Math.abs(clampedTarget - startVolume) < 0.005) {
            try {
                audioEl.volume = clampedTarget;
            } catch {
                // iOS Safari ignore les modifications programmatiques du volume
            }
            return;
        }

        const startTime = performance.now();

        function step(now) {
            if (currentAudio !== audioEl) {
                volumeRampFrameId = null;
                return;
            }
            const progress = Math.min(1, (now - startTime) / durationMs);
            const eased = 1 - Math.pow(1 - progress, 3);
            const nextVolume = startVolume + (clampedTarget - startVolume) * eased;

            try {
                audioEl.volume = Math.max(0, Math.min(1, nextVolume));
            } catch {
                volumeRampFrameId = null;
                return;
            }

            if (progress < 1) {
                volumeRampFrameId = requestAnimationFrame(step);
            } else {
                volumeRampFrameId = null;
            }
        }

        volumeRampFrameId = requestAnimationFrame(step);
    }

    function setRevealed(revealed) {
        isRevealed = Boolean(revealed);

        if (decibelCard) {
            decibelCard.classList.toggle('is-revealed', isRevealed);
            decibelCard.setAttribute('aria-pressed', isRevealed ? 'true' : 'false');
            decibelCard.setAttribute(
                'aria-label',
                isRevealed ? 'Masquer la réponse' : 'Afficher la réponse'
            );
        }

        if (mysteryHint) {
            mysteryHint.hidden = isRevealed;
        }
        if (answerMeta) {
            answerMeta.hidden = !isRevealed;
        }
        if (btnReveal) {
            btnReveal.textContent = isRevealed ? 'Masquer la réponse' : 'Afficher la réponse';
        }

        if (currentAudio && !currentAudio.paused && !currentAudio.ended) {
            if (isRevealed) {
                rampAudioVolume(currentAudio, 0.25, 450);
            } else {
                rampAudioVolume(currentAudio, 1.0, 350);
            }
        }
    }

    function toggleReveal() {
        setRevealed(!isRevealed);
    }

    function setPlayingState(playing) {
        if (decibelCard) {
            decibelCard.classList.toggle('is-playing', playing);
        }
        if (iconPlay) {
            iconPlay.hidden = playing;
        }
        if (iconPause) {
            iconPause.hidden = !playing;
        }
        if (btnPlayPause) {
            btnPlayPause.setAttribute(
                'aria-label',
                playing ? "Mettre en pause l'extrait" : "Lire l'extrait"
            );
        }
    }

    function setAudioControlsEnabled(enabled) {
        if (btnPlayPause) btnPlayPause.disabled = !enabled;
        if (audioSeek) audioSeek.disabled = !enabled;
        if (btnReplay) btnReplay.disabled = !enabled;
    }

    function updateSeekVisual(current, duration) {
        const safeDuration = Number.isFinite(duration) && duration > 0 ? duration : 0;
        const clampedCurrent = Number.isFinite(current) && current > 0 ? Math.min(current, safeDuration || current) : 0;
        const percent = safeDuration > 0 ? Math.min(100, (clampedCurrent / safeDuration) * 100) : 0;

        if (audioSeek && !isSeeking) {
            audioSeek.value = String(percent);
        }
        if (audioSeek) {
            audioSeek.style.setProperty('--seek-progress', `${percent.toFixed(2)}%`);
        }
        if (audioCurrent) {
            audioCurrent.textContent = formatTime(clampedCurrent);
        }
        if (audioDuration) {
            audioDuration.textContent = safeDuration > 0 ? formatTime(safeDuration) : '0:30';
        }
    }

    function buildReportIssueUrl(song) {
        const base = `https://github.com/${GITHUB_REPO}/issues/new`;
        if (!song) return base;
        const id = song.ID ?? '?';
        const titre = song.Titre || 'Titre inconnu';
        const artiste = song.Artiste || 'Artiste inconnu';
        const title = `[Extrait HS] ${currentMode} #${id} — ${titre} (${artiste})`;
        const body = [
            `Bonjour, l'extrait audio suivant ne se charge plus dans le scanner Décibel :`,
            '',
            `- **Mode** : \`${currentMode}\``,
            `- **ID** : \`${id}\``,
            `- **Titre** : ${titre}`,
            `- **Artiste** : ${artiste}`,
            `- **URL iTunes actuelle** : ${song.preview_url_itunes || '(aucune)'}`,
            '',
            `_Signalé automatiquement depuis le scanner web._`
        ].join('\n');
        const params = new URLSearchParams({ title, body });
        return `${base}?${params.toString()}`;
    }

    function showAudioErrorWithReport(message) {
        if (audioError) {
            audioError.textContent = message;
            audioError.hidden = false;
        }
        if (btnReportAudio && currentSong) {
            btnReportAudio.href = buildReportIssueUrl(currentSong);
            btnReportAudio.hidden = false;
        }
    }

    function resetAudioUI() {
        setPlayingState(false);
        updateSeekVisual(0, 0);
        if (audioError) {
            audioError.textContent = '';
            audioError.hidden = true;
        }
        if (btnReportAudio) {
            btnReportAudio.hidden = true;
        }
    }

    function stopCurrentAudio() {
        cancelVolumeRamp();
        if (currentAudio) {
            currentAudio.pause();
            currentAudio.removeAttribute('src');
            currentAudio.load();
            currentAudio = null;
        }
        if (audioContainer) {
            audioContainer.replaceChildren();
        }
        resetAudioUI();
        setAudioControlsEnabled(false);
    }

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

        // 1. Serveur personnel (si explicitement configuré)
        if (MEDIA_BASE_URL && basename) {
            const base = MEDIA_BASE_URL.replace(/\/+$/, '');
            const serverUrl = `${base}/${currentMode}/${subFolder}/${encodeURIComponent(basename)}`;
            if (isSafeMediaUrl(serverUrl)) candidates.push(serverUrl);
        }

        // 2. CDN distant (Apple iTunes) — source principale sur GitHub Pages (évite les 404 inutiles)
        if (isSafeMediaUrl(remoteUrl)) {
            candidates.push(remoteUrl.trim());
        }

        // 3. Fallback ciblé sur GitHub (uniquement pour les rares titres disparus d'iTunes)
        if (subFolder === 'fichiers_audio' && basename) {
            const fallbackAudio = `../modes/${currentMode}/assets/fallback_audio/${encodeURIComponent(basename)}`;
            if (isSafeMediaUrl(fallbackAudio)) candidates.push(fallbackAudio);
        }

        // 4. Chemin local normalisé (utile en développement local)
        if (basename) {
            const normalizedLocal = `../modes/${currentMode}/assets/${subFolder}/${encodeURIComponent(basename)}`;
            if (isSafeMediaUrl(normalizedLocal)) candidates.push(normalizedLocal);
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
        stopCurrentAudio();

        if (!audioUrls.length) {
            showAudioErrorWithReport('Aucune source audio disponible pour ce titre.');
            return;
        }

        const audioEl = document.createElement('audio');
        audioEl.preload = 'auto';
        audioEl.autoplay = true;
        try {
            audioEl.volume = 1.0;
        } catch {
            // Ignoré sur les navigateurs où le volume est contrôlé par le matériel
        }
        currentAudio = audioEl;
        setAudioControlsEnabled(true);

        let currentIdx = 0;

        function tryNextSource() {
            if (currentAudio !== audioEl) return;
            if (currentIdx >= audioUrls.length) {
                setPlayingState(false);
                setAudioControlsEnabled(false);
                showAudioErrorWithReport("Impossible de lire l'extrait audio (sources indisponibles).");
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
                    setPlayingState(false);
                });
            }
        }

        audioEl.addEventListener('error', () => {
            tryNextSource();
        });

        audioEl.addEventListener('play', () => {
            if (currentAudio !== audioEl) return;
            if (audioError) audioError.hidden = true;
            if (btnReportAudio) btnReportAudio.hidden = true;
            setPlayingState(true);
        });

        audioEl.addEventListener('pause', () => {
            if (currentAudio !== audioEl) return;
            setPlayingState(false);
        });

        audioEl.addEventListener('ended', () => {
            if (currentAudio !== audioEl) return;
            setPlayingState(false);
            updateSeekVisual(audioEl.duration || 0, audioEl.duration || 0);
            if (!isRevealed) {
                setRevealed(true);
            }
        });

        audioEl.addEventListener('loadedmetadata', () => {
            if (currentAudio !== audioEl) return;
            updateSeekVisual(audioEl.currentTime, audioEl.duration);
        });

        audioEl.addEventListener('timeupdate', () => {
            if (currentAudio !== audioEl || isSeeking) return;
            updateSeekVisual(audioEl.currentTime, audioEl.duration);
        });

        audioContainer.appendChild(audioEl);
        tryNextSource();
    }

    // --- Notification de mise à jour GitHub (non bloquante) ---
    function loadReleaseBanner() {
        if (
            !releaseBannerSlot ||
            !window.DecibelReleases ||
            typeof window.DecibelReleases.fetchRecentModeRelease !== 'function'
        ) {
            return;
        }

        window.DecibelReleases.fetchRecentModeRelease(currentMode)
            .then(release => {
                if (!release) return;
                const bannerEl = window.DecibelReleases.createReleaseNoticeElement(release, {
                    variant: 'banner',
                    dismissible: true,
                    theme: 'dark'
                });
                if (!bannerEl) return;

                const dismissBtn = bannerEl.querySelector('.release-notice__dismiss');
                if (dismissBtn) {
                    dismissBtn.addEventListener('click', () => {
                        releaseBannerSlot.hidden = true;
                    });
                }

                releaseBannerSlot.replaceChildren(bannerEl);
                releaseBannerSlot.hidden = false;
            })
            .catch(() => {
                // Silencieux en cas d'échec réseau ou hors-ligne
            });
    }

    // --- PWA Service Worker ---
    if ('serviceWorker' in navigator) {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('sw.js').catch(err => {
                console.warn('ServiceWorker registration failed:', err);
            });
        });
    }

    // --- Contrôles utilisateur ---
    function bindControls() {
        if (btnNext) {
            btnNext.addEventListener('click', startScanner);
        }

        if (btnRetry) {
            btnRetry.addEventListener('click', loadDatabase);
        }

        if (btnStartCamera) {
            btnStartCamera.addEventListener('click', () => {
                startCamera();
            });
        }

        if (btnSwitchCamera) {
            btnSwitchCamera.addEventListener('click', () => {
                switchCamera();
            });
        }

        if (btnReveal) {
            btnReveal.addEventListener('click', toggleReveal);
        }

        if (decibelCard) {
            decibelCard.addEventListener('click', toggleReveal);
            decibelCard.addEventListener('keydown', event => {
                if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    toggleReveal();
                }
            });
        }

        if (btnPlayPause) {
            btnPlayPause.addEventListener('click', () => {
                if (!currentAudio) return;
                if (currentAudio.paused || currentAudio.ended) {
                    if (currentAudio.ended) {
                        currentAudio.currentTime = 0;
                    }
                    const playPromise = currentAudio.play();
                    if (playPromise && typeof playPromise.catch === 'function') {
                        playPromise.catch(() => {
                            setPlayingState(false);
                        });
                    }
                } else {
                    currentAudio.pause();
                }
            });
        }

        if (btnReplay) {
            btnReplay.addEventListener('click', () => {
                if (!currentAudio) return;
                currentAudio.currentTime = 0;
                updateSeekVisual(0, currentAudio.duration);
                const playPromise = currentAudio.play();
                if (playPromise && typeof playPromise.catch === 'function') {
                    playPromise.catch(() => {
                        setPlayingState(false);
                    });
                }
            });
        }

        if (audioSeek) {
            audioSeek.addEventListener('pointerdown', () => {
                isSeeking = true;
            });
            audioSeek.addEventListener('pointerup', () => {
                isSeeking = false;
            });
            audioSeek.addEventListener('blur', () => {
                isSeeking = false;
            });
            audioSeek.addEventListener('input', () => {
                if (!currentAudio || !Number.isFinite(currentAudio.duration) || currentAudio.duration <= 0) {
                    return;
                }
                const pct = parseFloat(audioSeek.value);
                if (!Number.isFinite(pct)) return;
                const targetTime = (pct / 100) * currentAudio.duration;
                currentAudio.currentTime = targetTime;
                audioSeek.style.setProperty('--seek-progress', `${pct.toFixed(2)}%`);
                if (audioCurrent) {
                    audioCurrent.textContent = formatTime(targetTime);
                }
            });
            audioSeek.addEventListener('change', () => {
                isSeeking = false;
            });
        }
    }

    // --- 1. Initialisation (Chargement du JSON) ---
    async function loadDatabase() {
        if (loadingError) loadingError.hidden = true;
        if (loadingSpinner) loadingSpinner.hidden = false;
        if (loadingLabel) loadingLabel.textContent = 'Chargement de la base musicale…';

        try {
            const response = await fetch(DB_URL, { cache: 'no-cache' });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);

            const data = await response.json();
            if (!Array.isArray(data)) throw new Error('Format de base de données invalide');

            playlistData = data;
            if (loadingScreen) loadingScreen.hidden = true;
            startScanner();
        } catch (err) {
            if (loadingSpinner) loadingSpinner.hidden = true;
            if (loadingLabel) loadingLabel.textContent = 'Chargement interrompu';
            if (loadingErrorText) {
                loadingErrorText.textContent = `Impossible de charger la base de données (${MODE_LABELS[currentMode] || currentMode}).`;
            }
            if (loadingError) loadingError.hidden = false;
            console.error(err);
        }
    }

    function initApp() {
        const modeLabel = MODE_LABELS[currentMode] || currentMode;
        if (modeBadge) {
            modeBadge.textContent = modeLabel;
        }
        document.title = `Décibel — ${modeLabel}`;

        bindControls();
        loadReleaseBanner();
        loadDatabase();
    }

    // --- 2. Scanner (Html5Qrcode sur mesure) ---
    function showCameraPromptState(errorMessage = '') {
        if (cameraLoading) cameraLoading.hidden = true;
        if (scannerReticle) scannerReticle.hidden = true;
        if (btnSwitchCamera) btnSwitchCamera.hidden = true;
        if (cameraPrompt) cameraPrompt.hidden = false;

        if (cameraError) {
            if (errorMessage) {
                cameraError.textContent = errorMessage;
                cameraError.hidden = false;
            } else {
                cameraError.textContent = '';
                cameraError.hidden = true;
            }
        }
    }

    function getFriendlyCameraError(err) {
        if (!window.isSecureContext) {
            return 'La caméra nécessite une connexion sécurisée (HTTPS).';
        }
        const errName = typeof err === 'object' && err && err.name ? String(err.name) : '';
        const errText = `${errName} ${typeof err === 'string' ? err : err?.message || ''}`.toLowerCase();

        if (
            errName === 'NotAllowedError' ||
            errName === 'PermissionDeniedError' ||
            errText.includes('permission') ||
            errText.includes('denied') ||
            errText.includes('notallowed')
        ) {
            return 'Accès caméra refusé. Autorisez la caméra dans les réglages de votre navigateur puis réessayez.';
        }

        if (
            errName === 'NotFoundError' ||
            errName === 'DevicesNotFoundError' ||
            errText.includes('not found') ||
            errText.includes('no camera') ||
            errText.includes('requested device not found')
        ) {
            return 'Aucune caméra détectée sur cet appareil.';
        }

        if (
            errName === 'NotReadableError' ||
            errName === 'TrackStartError' ||
            errText.includes('in use') ||
            errText.includes('could not start video source')
        ) {
            return 'La caméra est déjà utilisée par une autre application. Fermez-la puis réessayez.';
        }

        return "Impossible d'ouvrir la caméra. Vérifiez les autorisations de votre navigateur puis réessayez.";
    }

    async function stopCameraSafe() {
        if (scannerReticle) scannerReticle.hidden = true;
        if (btnSwitchCamera) btnSwitchCamera.hidden = true;

        if (html5QrCode && isCameraRunning) {
            isCameraRunning = false;
            try {
                await html5QrCode.stop();
            } catch {
                // La caméra était peut-être déjà arrêtée
            }
            try {
                html5QrCode.clear();
            } catch {
                // Nettoyage best-effort du conteneur
            }
        } else {
            isCameraRunning = false;
        }
    }

    async function refreshAvailableCameras(activeCameraId) {
        // IMPORTANT (iOS Safari) : ne JAMAIS appeler Html5Qrcode.getCameras() pendant qu'un flux
        // caméra est actif, car getCameras() relance getUserMedia() puis le coupe, ce qui tue
        // le flux vidéo actif sur iPhone (écran noir). enumerateDevices() lit les caméras sans
        // rouvrir de flux.
        if (!navigator.mediaDevices || typeof navigator.mediaDevices.enumerateDevices !== 'function') {
            return;
        }
        try {
            const devices = await navigator.mediaDevices.enumerateDevices();
            const videoInputs = devices
                .filter(device => device.kind === 'videoinput' && device.deviceId)
                .map(device => ({ id: device.deviceId, label: device.label || '' }));

            if (videoInputs.length > 0) {
                availableCameras = videoInputs;
                if (typeof activeCameraId === 'string') {
                    const idx = availableCameras.findIndex(cam => cam.id === activeCameraId);
                    if (idx >= 0) currentCameraIndex = idx;
                }
                if (btnSwitchCamera) {
                    btnSwitchCamera.hidden = !(isCameraRunning && availableCameras.length > 1);
                }
            }
        } catch {
            // Optionnel : ne bloque pas le scan si l'énumération échoue
        }
    }

    function ensureInlineVideoPlayback() {
        const videoEl = document.querySelector('#reader video');
        if (!videoEl) return;
        videoEl.setAttribute('playsinline', 'true');
        videoEl.setAttribute('webkit-playsinline', 'true');
        videoEl.muted = true;
        if (videoEl.paused) {
            const playPromise = videoEl.play();
            if (playPromise && typeof playPromise.catch === 'function') {
                playPromise.catch(() => {
                    // Ignoré si déjà en cours de lecture
                });
            }
        }
    }

    async function startCamera(cameraIdOrConfig) {
        if (isCameraStarting) return;
        isCameraStarting = true;

        try {
            // Ne pas céder le geste utilisateur iOS avec un await inutile si aucune caméra ne tourne
            if (html5QrCode && isCameraRunning) {
                await stopCameraSafe();
            }

            if (cameraError) {
                cameraError.textContent = '';
                cameraError.hidden = true;
            }
            if (cameraPrompt) cameraPrompt.hidden = true;
            if (cameraLoading) cameraLoading.hidden = false;

            if (typeof Html5Qrcode === 'undefined') {
                throw new Error('Bibliothèque de scan indisponible.');
            }

            if (!html5QrCode) {
                html5QrCode = new Html5Qrcode('reader', { verbose: false });
            }

            const cameraConfig = cameraIdOrConfig || { facingMode: 'environment' };
            const scanConfig = {
                fps: 10,
                qrbox: (viewfinderWidth, viewfinderHeight) => {
                    const minEdge = Math.min(viewfinderWidth || 0, viewfinderHeight || 0);
                    if (minEdge < 80) {
                        return { width: 200, height: 200 };
                    }
                    const side = Math.max(50, Math.min(minEdge - 12, Math.floor(minEdge * 0.68)));
                    return { width: side, height: side };
                }
            };

            await html5QrCode.start(cameraConfig, scanConfig, onScanSuccess, onScanFailure);
            ensureInlineVideoPlayback();

            isCameraRunning = true;
            hasGrantedCameraInSession = true;

            if (cameraLoading) cameraLoading.hidden = true;
            if (cameraPrompt) cameraPrompt.hidden = true;
            if (scannerReticle) scannerReticle.hidden = false;

            await refreshAvailableCameras(typeof cameraIdOrConfig === 'string' ? cameraIdOrConfig : null);
        } catch (err) {
            isCameraRunning = false;
            showCameraPromptState(getFriendlyCameraError(err));
        } finally {
            isCameraStarting = false;
        }
    }

    async function switchCamera() {
        if (availableCameras.length <= 1 || isCameraStarting) return;
        currentCameraIndex = (currentCameraIndex + 1) % availableCameras.length;
        const targetCamera = availableCameras[currentCameraIndex];
        if (targetCamera && targetCamera.id) {
            await startCamera(targetCamera.id);
        }
    }

    async function startScanner() {
        isHandlingScan = false;
        if (playerScreen) playerScreen.hidden = true;
        if (scannerScreen) scannerScreen.hidden = false;

        stopCurrentAudio();
        setRevealed(false);

        if (hasGrantedCameraInSession) {
            const preferredId = availableCameras[currentCameraIndex]?.id;
            startCamera(preferredId);
            return;
        }

        if (navigator.permissions && typeof navigator.permissions.query === 'function') {
            try {
                const status = await navigator.permissions.query({ name: 'camera' });
                if (status && status.state === 'granted') {
                    startCamera();
                    return;
                }
            } catch {
                // Safari / Firefox peuvent ne pas supporter permissions.query({ name: 'camera' })
            }
        }

        showCameraPromptState();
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
            showToast('Format de QR code non reconnu pour ce mode.');
            return;
        }

        isHandlingScan = true;
        stopCameraSafe()
            .then(() => playMusic(musicId))
            .catch(error => {
                console.error('Failed to stop camera cleanly:', error);
                playMusic(musicId);
            });
    }

    function onScanFailure() {
        // Ignoré en continu pendant la recherche de QR code
    }

    // --- 3. Lecteur ---
    function playMusic(id) {
        if (scannerScreen) scannerScreen.hidden = true;
        if (playerScreen) playerScreen.hidden = false;

        const song = playlistData.find(row => Number(row.ID) === id);
        currentSong = song || null;

        if (song) {
            const genre = getGenreMeta(song.Genre);
            const { year, fullDate } = formatReleaseDateFr(song.Date_Sortie);

            if (decibelCard) {
                decibelCard.style.setProperty('--card-genre-color', genre.color);
            }

            if (cardDifficulty) {
                cardDifficulty.hidden = song['Difficulté'] !== 'Difficile';
            }

            if (cardYear) {
                cardYear.textContent = year;
            }
            if (cardDateDetail) {
                cardDateDetail.textContent = fullDate;
                cardDateDetail.hidden = !fullDate;
            }

            if (playerTitle) {
                playerTitle.textContent = song.Titre || 'Titre inconnu';
            }
            if (playerArtist) {
                playerArtist.textContent = song.Artiste || 'Artiste inconnu';
            }

            if (playerGenreDot) {
                playerGenreDot.className = genre.dotClass ? `genre-dot ${genre.dotClass}` : 'genre-dot';
                playerGenreDot.style.backgroundColor = genre.dotClass ? '' : genre.color;
            }
            if (playerGenreName) {
                playerGenreName.textContent = genre.name;
            }
            if (playerGenrePill) {
                playerGenrePill.hidden = false;
            }

            if (btnReveal) {
                btnReveal.hidden = false;
            }

            // Toujours commencer face Mystère pour éviter tout spoiler en blind-test
            setRevealed(false);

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
            if (decibelCard) {
                decibelCard.style.setProperty('--card-genre-color', DEFAULT_GENRE.color);
            }
            if (cardDifficulty) cardDifficulty.hidden = true;
            if (cardYear) cardYear.textContent = '—';
            if (cardDateDetail) {
                cardDateDetail.textContent = '';
                cardDateDetail.hidden = true;
            }
            if (playerTitle) playerTitle.textContent = 'Carte introuvable';
            if (playerArtist) playerArtist.textContent = `Aucun extrait associé à l'identifiant ${id}.`;
            if (playerGenrePill) playerGenrePill.hidden = true;
            if (btnReveal) btnReveal.hidden = true;

            playerCover.onerror = null;
            playerCover.src = 'img/LOGO.png';
            stopCurrentAudio();
            setRevealed(true);
        }
    }

    // --- Lancement ---
    document.addEventListener('DOMContentLoaded', initApp);
})();
