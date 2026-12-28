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

    // Correspondance exacte avec modes/music/genres.json et les cartes et tickets physiques Décibel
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

    // Effets audio Cartes Chance (armés sur l'écran scanner, one-shot par carte)
    const CLIP5_LIMIT_SECONDS = 5.0;
    const DEFAULT_MYSTERY_HINT = "Écoutez l'extrait, puis affichez la réponse quand vous êtes prêts.";
    const PIEGE_READY_HINT = "Carte Piège — prévenez l'équipe puis appuyez sur Lecture.";
    const ENDED_MYSTERY_HINT = 'Extrait terminé — affichez la réponse quand vous êtes prêts.';
    const CLIP5_FINISHED_HINT = '5 secondes écoulées — affichez la réponse quand vous êtes prêts.';
    const CHANCE_EFFECT_ORDER = ['fast', 'slow', 'clip5', 'stutter'];
    const CHANCE_EFFECT_LABELS = {
        fast: 'Avance Rapide (×2)',
        slow: 'Vinyle Fatigué (×0,5)',
        clip5: "Chrono 5'' (5 s)",
        stutter: 'Sous le Tunnel (Radio brouillée)'
    };

    const urlParams = new URLSearchParams(window.location.search);
    const requestedMode = (urlParams.get('mode') || 'music').trim().toLowerCase();
    const currentMode = ALLOWED_MODES.includes(requestedMode) ? requestedMode : 'music';
    const DB_URL = `../modes/${currentMode}/db.json`;

    // WAV silencieux minimal (1 échantillon) pour déverrouiller l'élément <audio> unique sur iOS Safari
    const SILENT_WAV_DATA_URI = 'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA';

    let playlistData = [];
    let html5QrCode = null;
    let isCameraRunning = false;
    let isCameraStarting = false;
    let hasGrantedCameraInSession = false;
    let isHandlingScan = false;
    let isRevealed = false;
    let sharedAudio = null;
    let isAudioUnlocked = false;
    let playbackSessionId = 0;
    let activeAudioUrls = [];
    let activeAudioIdx = 0;
    let activeAutoplay = true;
    let pendingAutoplayRetry = false;
    let currentAudio = null;
    let currentSong = null;
    let isSeeking = false;
    let toastTimer = null;
    let volumeRampFrameId = null;

    const activeEffects = {
        fast: false,
        slow: false,
        clip5: false,
        stutter: false
    };
    let piegeRolledEffect = null;
    let isEffectBypassed = false;
    let clip5WatchIntervalId = null;
    let stutterTimerId = null;
    let radioAudioCtx = null;
    let radioStaticGain = null;
    let radioStaticSource = null;
    let isStutterMuted = false;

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
    const chanceEffectButtons = Array.from(document.querySelectorAll('.chance-effect-btn'));

    const playerScreen = document.getElementById('player-screen');
    const activeEffectsBadge = document.getElementById('active-effects-badge');
    const activeEffectsText = document.getElementById('active-effects-text');
    const activeEffectsAction = document.getElementById('active-effects-action');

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
                return { year, fullDate: `${dayLabel} ${monthName}` };
            }
            return { year, fullDate: '' };
        }

        const yearMonthMatch = /^(\d{4})-(\d{2})$/.exec(trimmed);
        if (yearMonthMatch) {
            const year = yearMonthMatch[1];
            const monthName = FRENCH_MONTHS[parseInt(yearMonthMatch[2], 10) - 1] || '';
            return { year, fullDate: monthName };
        }

        const yearOnlyMatch = /^(\d{4})/.exec(trimmed);
        if (yearOnlyMatch) {
            return { year: yearOnlyMatch[1], fullDate: '' };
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

    // --- Effets audio Cartes Chance ---
    function isEffectActive(key) {
        return !isEffectBypassed && Boolean(activeEffects[key]);
    }

    function syncChanceEffectsUI() {
        chanceEffectButtons.forEach(btn => {
            const key = btn.dataset.effect;
            const isActive = Boolean(key && activeEffects[key]);
            btn.classList.toggle('is-active', isActive);
            btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
        });

        if (decibelCard) {
            decibelCard.classList.toggle('effect-fast', isEffectActive('fast'));
            decibelCard.classList.toggle('effect-slow', isEffectActive('slow'));
        }

        if (activeEffectsBadge && activeEffectsText) {
            const labels = CHANCE_EFFECT_ORDER
                .filter(key => activeEffects[key])
                .map(key => CHANCE_EFFECT_LABELS[key]);
            const isPiegeBadge = Boolean(piegeRolledEffect);
            activeEffectsBadge.classList.toggle('active-effects-badge--piege', isPiegeBadge && !isEffectBypassed);
            activeEffectsBadge.classList.toggle('active-effects-badge--bypassed', isEffectBypassed);
            activeEffectsBadge.setAttribute('aria-pressed', isEffectBypassed ? 'false' : 'true');

            if (labels.length > 0) {
                if (isEffectBypassed) {
                    activeEffectsText.textContent = 'Son original';
                    if (activeEffectsAction) activeEffectsAction.textContent = "Réactiver l'effet";
                    activeEffectsBadge.setAttribute('aria-label', "Réactiver l'effet déformé");
                } else {
                    const prefix = isPiegeBadge ? 'Carte Piège · ' : 'Carte Chance · ';
                    activeEffectsText.textContent = `${prefix}${labels.join(' + ')}`;
                    if (activeEffectsAction) activeEffectsAction.textContent = 'Son original';
                    activeEffectsBadge.setAttribute('aria-label', "Couper l'effet pour écouter le son original");
                }
                activeEffectsBadge.hidden = false;
            } else {
                activeEffectsText.textContent = '';
                activeEffectsBadge.hidden = true;
            }
        }
    }

    function toggleEffectBypass() {
        const hasAnyEffect = CHANCE_EFFECT_ORDER.some(key => activeEffects[key]);
        if (!hasAnyEffect) return;

        isEffectBypassed = !isEffectBypassed;
        syncChanceEffectsUI();

        if (!currentAudio) return;

        applyPlaybackRate(currentAudio);
        if (isEffectBypassed) {
            stopClip5Watcher();
            stopStutterLoop(currentAudio);
            updateSeekVisual(currentAudio.currentTime, getEffectiveDuration(currentAudio));

            // Si l'extrait était déjà terminé (ou coupé à 5 s), relancer directement le son original depuis le début
            const wasStoppedAtLimit =
                currentAudio.ended ||
                (activeEffects.clip5 && currentAudio.paused && currentAudio.currentTime >= CLIP5_LIMIT_SECONDS - 0.15);

            if (wasStoppedAtLimit) {
                currentAudio.currentTime = 0;
                if (mysteryHint) {
                    mysteryHint.textContent = DEFAULT_MYSTERY_HINT;
                }
                updateSeekVisual(0, getEffectiveDuration(currentAudio));
                const playPromise = currentAudio.play();
                syncPlayingState(currentAudio);
                if (playPromise && typeof playPromise.then === 'function') {
                    playPromise
                        .then(() => syncPlayingState(currentAudio))
                        .catch(() => syncPlayingState(currentAudio));
                }
            }
        } else {
            // Réactivation de l'effet
            updateSeekVisual(currentAudio.currentTime, getEffectiveDuration(currentAudio));
            if (!currentAudio.paused && !currentAudio.ended) {
                if (isEffectActive('clip5') && currentAudio.currentTime >= CLIP5_LIMIT_SECONDS) {
                    enforceClip5Limit(currentAudio);
                } else {
                    startClip5Watcher(currentAudio);
                    startStutterLoop(currentAudio);
                }
            }
        }
    }

    function toggleChanceEffect(effectKey) {
        if (!Object.prototype.hasOwnProperty.call(activeEffects, effectKey)) return;
        const nextState = !activeEffects[effectKey];
        activeEffects[effectKey] = nextState;

        if (effectKey === 'fast' && nextState) {
            activeEffects.slow = false;
        } else if (effectKey === 'slow' && nextState) {
            activeEffects.fast = false;
        }

        syncChanceEffectsUI();
    }

    function resetChanceEffects() {
        CHANCE_EFFECT_ORDER.forEach(key => {
            activeEffects[key] = false;
        });
        piegeRolledEffect = null;
        isEffectBypassed = false;
        syncChanceEffectsUI();
    }

    function randomModulo4() {
        if (window.crypto && typeof window.crypto.getRandomValues === 'function') {
            const buf = new Uint32Array(1);
            window.crypto.getRandomValues(buf);
            return buf[0] % 4;
        }
        return Math.floor(Math.random() * 4);
    }

    function applyRandomPiegeEffect() {
        const rolledKey = CHANCE_EFFECT_ORDER[randomModulo4()];
        if (rolledKey === 'fast') {
            activeEffects.slow = false;
        } else if (rolledKey === 'slow') {
            activeEffects.fast = false;
        }
        activeEffects[rolledKey] = true;
        piegeRolledEffect = rolledKey;
        return rolledKey;
    }

    function applyPlaybackRate(audioEl) {
        if (!audioEl) return;
        const rate = isEffectActive('fast') ? 2.0 : isEffectActive('slow') ? 0.5 : 1.0;
        const preservePitch = rate === 1.0;

        try {
            audioEl.preservesPitch = preservePitch;
            audioEl.mozPreservesPitch = preservePitch;
            audioEl.webkitPreservesPitch = preservePitch;
        } catch {
            // Ignoré si le navigateur ne supporte pas ces propriétés
        }

        try {
            audioEl.defaultPlaybackRate = rate;
            audioEl.playbackRate = rate;
        } catch {
            // Ignoré si le taux n'est pas encore modifiable
        }
    }

    function getEffectiveDuration(audioEl) {
        const rawDuration =
            audioEl && Number.isFinite(audioEl.duration) && audioEl.duration > 0
                ? audioEl.duration
                : 0;
        if (isEffectActive('clip5')) {
            return rawDuration > 0 ? Math.min(rawDuration, CLIP5_LIMIT_SECONDS) : CLIP5_LIMIT_SECONDS;
        }
        return rawDuration;
    }

    function stopClip5Watcher() {
        if (clip5WatchIntervalId !== null) {
            clearInterval(clip5WatchIntervalId);
            clip5WatchIntervalId = null;
        }
    }

    function randomBetween(minMs, maxMs) {
        return Math.floor(minMs + Math.random() * (maxMs - minMs));
    }

    function ensureRadioStaticEngine() {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (!AudioCtx) return null;

        try {
            if (!radioAudioCtx) {
                radioAudioCtx = new AudioCtx();
            }
            if (radioAudioCtx.state === 'suspended') {
                radioAudioCtx.resume().catch(() => {});
            }
            if (radioStaticGain && radioStaticSource) {
                return radioStaticGain;
            }

            // Génère une boucle de 4 secondes de vrai grésillement radio organique :
            // - aucun sinus continu (zéro effet aspirateur)
            // - aucun souffle grave continu (zéro effet vague)
            // - tapis radio médium très léger + rafales irrégulières de crépitements secs (« krr-tzk-krrk »)
            const sampleRate = radioAudioCtx.sampleRate;
            const length = sampleRate * 4;
            const buffer = radioAudioCtx.createBuffer(1, length, sampleRate);
            const channel = buffer.getChannelData(0);

            let prev = 0;
            let flutterEnv = 0.5;
            let flutterTarget = 0.5;
            let flutterCountdown = 0;
            let crackleRemaining = 0;
            let crackleAmp = 0;

            for (let i = 0; i < length; i += 1) {
                const white = Math.random() * 2 - 1;
                // Léger filtre doux pour éviter le sifflement trop aigu tout en restant sec
                const filtered = white * 0.65 - prev * 0.35;
                prev = white;

                // Modulation irrégulière d'enveloppe (~8–22 Hz) pour casser tout bruit monotone
                if (flutterCountdown <= 0) {
                    flutterTarget = 0.2 + Math.random() * 0.8;
                    flutterCountdown = Math.floor(sampleRate * (0.045 + Math.random() * 0.085));
                }
                flutterCountdown -= 1;
                flutterEnv += (flutterTarget - flutterEnv) * 0.004;

                // Fond radio très discret
                let sample = filtered * 0.22 * flutterEnv;

                // Petites rafales de crépitements secs (1 à 4 ms) façon parasite FM / antenne
                if (crackleRemaining <= 0 && Math.random() < 0.0018) {
                    crackleRemaining = Math.floor(sampleRate * (0.001 + Math.random() * 0.0035));
                    crackleAmp = 0.55 + Math.random() * 0.65;
                }
                if (crackleRemaining > 0) {
                    sample += (Math.random() * 2 - 1) * crackleAmp;
                    crackleAmp *= 0.96;
                    crackleRemaining -= 1;
                }

                // Micro-clics isolés façon décharge statique
                if (Math.random() < 0.0022) {
                    sample += (Math.random() * 2 - 1) * 0.95;
                }

                channel[i] = Math.max(-1, Math.min(1, sample));
            }

            const source = radioAudioCtx.createBufferSource();
            source.buffer = buffer;
            source.loop = true;

            // Bande radio large et naturelle (650 Hz – 4200 Hz, sans pic résonant)
            const highpass = radioAudioCtx.createBiquadFilter();
            highpass.type = 'highpass';
            highpass.frequency.value = 650;
            highpass.Q.value = 0.7;

            const lowpass = radioAudioCtx.createBiquadFilter();
            lowpass.type = 'lowpass';
            lowpass.frequency.value = 4200;
            lowpass.Q.value = 0.7;

            const gainNode = radioAudioCtx.createGain();
            gainNode.gain.value = 0;

            source.connect(highpass);
            highpass.connect(lowpass);
            lowpass.connect(gainNode);
            gainNode.connect(radioAudioCtx.destination);
            source.start(0);

            radioStaticSource = source;
            radioStaticGain = gainNode;
            return radioStaticGain;
        } catch {
            return null;
        }
    }

    function setRadioStaticLevel(level, rampSeconds = 0.025) {
        if (!radioAudioCtx || !radioStaticGain) return;
        try {
            const now = radioAudioCtx.currentTime;
            const scaledLevel = isRevealed ? level * 0.35 : level;
            radioStaticGain.gain.cancelScheduledValues(now);
            radioStaticGain.gain.setTargetAtTime(Math.max(0, scaledLevel), now, Math.max(0.008, rampSeconds));
        } catch {
            // Ignoré si le contexte audio est suspendu
        }
    }

    function setStutterMutedState(audioEl, muted, staticLevel = 0) {
        isStutterMuted = Boolean(muted);
        if (audioEl) {
            audioEl.muted = isStutterMuted;
        }
        if (decibelCard) {
            decibelCard.classList.toggle('is-stutter-muted', isStutterMuted);
        }
        setRadioStaticLevel(staticLevel, isStutterMuted ? 0.015 : 0.03);
    }

    function applyRadioDrift(audioEl, driftRate) {
        // Ne pas écraser une vitesse explicite (Avance Rapide ×2 / Vinyle Fatigué ×0,5)
        if (!audioEl || isEffectActive('fast') || isEffectActive('slow')) return;
        const rate = Number.isFinite(driftRate) ? driftRate : 1.0;
        const preservePitch = rate === 1.0;
        try {
            audioEl.preservesPitch = preservePitch;
            audioEl.mozPreservesPitch = preservePitch;
            audioEl.webkitPreservesPitch = preservePitch;
            audioEl.playbackRate = rate;
        } catch {
            // Ignoré si le navigateur bloque la modification
        }
    }

    function stopStutterLoop(audioEl) {
        if (stutterTimerId !== null) {
            clearTimeout(stutterTimerId);
            stutterTimerId = null;
        }
        const target = audioEl || currentAudio;
        setStutterMutedState(target, false, 0);
        applyPlaybackRate(target);
    }

    function startStutterLoop(audioEl) {
        stopStutterLoop(audioEl);
        if (
            !isEffectActive('stutter') ||
            !audioEl ||
            currentAudio !== audioEl ||
            audioEl.paused ||
            audioEl.ended
        ) {
            return;
        }

        ensureRadioStaticEngine();

        // Algorithme de réception radio dégradée « Sous le Tunnel » :
        // - très courts fragments de musique (130–310 ms) avec léger souffle FM + légère dérive de fréquence (0.90×–1.12×)
        // - pertes de signal irrégulières plus longues (440–950 ms) remplacées par du grésillement/crépitement
        // - rafales aléatoires de micro-coupures (65–135 ms) façon réseau qui décroche
        let glitchBurstRemaining = 0;

        function pickSubtleDrift() {
            // Légère instabilité radio (~0.90× à 1.12×) sans empiéter sur ×0.5 ni ×2
            return 0.9 + Math.random() * 0.22;
        }

        function step(currentlyMuted) {
            if (
                !isEffectActive('stutter') ||
                currentAudio !== audioEl ||
                audioEl.paused ||
                audioEl.ended
            ) {
                setStutterMutedState(audioEl, false, 0);
                applyPlaybackRate(audioEl);
                return;
            }

            let delay;
            if (glitchBurstRemaining > 0) {
                glitchBurstRemaining -= 1;
                const nextMuted = !currentlyMuted;
                const level = nextMuted ? 0.1 : 0.028;
                if (!nextMuted) {
                    applyRadioDrift(audioEl, pickSubtleDrift());
                }
                setStutterMutedState(audioEl, nextMuted, level);
                delay = randomBetween(65, 135);
                stutterTimerId = setTimeout(() => {
                    stutterTimerId = null;
                    step(nextMuted);
                }, delay);
                return;
            }

            if (!currentlyMuted) {
                // Passage en perte de signal (silence musique + grésillement radio discret et sec)
                const staticIntensity = 0.07 + Math.random() * 0.04;
                setStutterMutedState(audioEl, true, staticIntensity);
                delay = randomBetween(440, 950);
                // 45 % de chance d'enchaîner sur une rafale de micro-coupures au retour du signal
                if (Math.random() < 0.45) {
                    glitchBurstRemaining = randomBetween(2, 6);
                }
                stutterTimerId = setTimeout(() => {
                    stutterTimerId = null;
                    step(true);
                }, delay);
            } else {
                // Bref retour du signal musical (130–310 ms) avec légère dérive radio et très léger grésillement
                applyRadioDrift(audioEl, pickSubtleDrift());
                setStutterMutedState(audioEl, false, 0.018);
                delay = randomBetween(130, 310);
                stutterTimerId = setTimeout(() => {
                    stutterTimerId = null;
                    step(false);
                }, delay);
            }
        }

        // Démarre sur un très court fragment audible puis décroche rapidement dans le tunnel
        applyRadioDrift(audioEl, pickSubtleDrift());
        setStutterMutedState(audioEl, false, 0.018);
        stutterTimerId = setTimeout(() => {
            stutterTimerId = null;
            step(false);
        }, randomBetween(180, 310));
    }

    function enforceClip5Limit(audioEl) {
        if (!isEffectActive('clip5') || !audioEl || currentAudio !== audioEl) {
            return false;
        }
        if (audioEl.currentTime >= CLIP5_LIMIT_SECONDS) {
            stopClip5Watcher();
            stopStutterLoop(audioEl);
            audioEl.pause();
            try {
                audioEl.currentTime = CLIP5_LIMIT_SECONDS;
            } catch {
                // Ignoré si le média n'autorise pas le seek exact
            }
            setPlayingState(false);
            updateSeekVisual(CLIP5_LIMIT_SECONDS, getEffectiveDuration(audioEl));
            if (mysteryHint) {
                mysteryHint.textContent = CLIP5_FINISHED_HINT;
            }
            return true;
        }
        return false;
    }

    function startClip5Watcher(audioEl) {
        stopClip5Watcher();
        if (!isEffectActive('clip5') || !audioEl) return;
        clip5WatchIntervalId = setInterval(() => {
            if (currentAudio !== audioEl || audioEl.paused || audioEl.ended) {
                stopClip5Watcher();
                return;
            }
            if (!enforceClip5Limit(audioEl) && !isSeeking) {
                updateSeekVisual(audioEl.currentTime, getEffectiveDuration(audioEl));
            }
        }, 40);
    }

    function setRevealed(revealed) {
        isRevealed = Boolean(revealed);

        if (decibelCard) {
            decibelCard.classList.toggle('is-revealed', isRevealed);
            decibelCard.setAttribute('aria-pressed', isRevealed ? 'true' : 'false');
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
        const isPlaying = Boolean(playing);
        if (decibelCard) {
            decibelCard.classList.toggle('is-playing', isPlaying);
            decibelCard.setAttribute(
                'aria-label',
                isPlaying
                    ? "Mettre en pause l'extrait (ou glisser pour retourner la carte)"
                    : "Lire l'extrait (ou glisser pour retourner la carte)"
            );
        }
        if (iconPlay) {
            iconPlay.hidden = isPlaying;
        }
        if (iconPause) {
            iconPause.hidden = !isPlaying;
        }
        if (btnPlayPause) {
            btnPlayPause.classList.toggle('is-playing', isPlaying);
            btnPlayPause.setAttribute(
                'aria-label',
                isPlaying ? "Mettre en pause l'extrait" : "Lire l'extrait"
            );
        }
    }

    function syncPlayingState(audioEl) {
        const target = audioEl || currentAudio;
        const isActuallyPlaying = Boolean(target && currentAudio === target && !target.paused && !target.ended);
        setPlayingState(isActuallyPlaying);
    }

    function togglePlayPause() {
        if (!currentAudio) return;
        if (currentAudio.paused || currentAudio.ended) {
            if (
                currentAudio.ended ||
                (isEffectActive('clip5') && currentAudio.currentTime >= CLIP5_LIMIT_SECONDS - 0.05)
            ) {
                currentAudio.currentTime = 0;
                if (mysteryHint) {
                    mysteryHint.textContent = DEFAULT_MYSTERY_HINT;
                }
            }
            applyPlaybackRate(currentAudio);
            const playPromise = currentAudio.play();
            syncPlayingState(currentAudio);
            if (playPromise && typeof playPromise.then === 'function') {
                playPromise
                    .then(() => {
                        syncPlayingState(currentAudio);
                    })
                    .catch(() => {
                        syncPlayingState(currentAudio);
                    });
            }
        } else {
            currentAudio.pause();
            syncPlayingState(currentAudio);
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
            const fallbackLabel = isEffectActive('clip5') ? formatTime(CLIP5_LIMIT_SECONDS) : '0:30';
            audioDuration.textContent = safeDuration > 0 ? formatTime(safeDuration) : fallbackLabel;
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
        playbackSessionId += 1;
        pendingAutoplayRetry = false;
        activeAudioUrls = [];
        activeAudioIdx = 0;
        cancelVolumeRamp();
        stopClip5Watcher();
        stopStutterLoop(sharedAudio || currentAudio);
        if (sharedAudio) {
            sharedAudio.pause();
            try {
                sharedAudio.currentTime = 0;
            } catch {
                // Ignoré si aucun média n'est chargé
            }
            sharedAudio.muted = false;
        }
        currentAudio = null;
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

    function ensureSharedAudio() {
        if (sharedAudio) return sharedAudio;

        const audioEl = document.createElement('audio');
        audioEl.preload = 'auto';
        audioEl.setAttribute('playsinline', 'true');
        audioEl.setAttribute('webkit-playsinline', 'true');
        sharedAudio = audioEl;

        audioEl.addEventListener('error', () => {
            if (currentAudio !== audioEl) return;
            tryNextAudioSource(playbackSessionId);
        });

        audioEl.addEventListener('canplay', () => {
            if (currentAudio !== audioEl || !pendingAutoplayRetry) return;
            pendingAutoplayRetry = false;
            applyPlaybackRate(audioEl);
            if (audioEl.paused && !audioEl.ended) {
                const retryPromise = audioEl.play();
                if (retryPromise && typeof retryPromise.then === 'function') {
                    retryPromise
                        .then(() => syncPlayingState(audioEl))
                        .catch(() => syncPlayingState(audioEl));
                }
            }
        });

        audioEl.addEventListener('play', () => {
            if (currentAudio !== audioEl) return;
            pendingAutoplayRetry = false;
            if (audioError) audioError.hidden = true;
            if (btnReportAudio) btnReportAudio.hidden = true;
            applyPlaybackRate(audioEl);
            if (isEffectActive('clip5') && audioEl.currentTime >= CLIP5_LIMIT_SECONDS) {
                audioEl.currentTime = 0;
            }
            if (mysteryHint) {
                mysteryHint.textContent = DEFAULT_MYSTERY_HINT;
            }
            syncPlayingState(audioEl);
            startClip5Watcher(audioEl);
            startStutterLoop(audioEl);
        });

        audioEl.addEventListener('playing', () => {
            if (currentAudio !== audioEl) return;
            syncPlayingState(audioEl);
        });

        audioEl.addEventListener('pause', () => {
            if (currentAudio !== audioEl) return;
            stopClip5Watcher();
            stopStutterLoop(audioEl);
            syncPlayingState(audioEl);
        });

        audioEl.addEventListener('ended', () => {
            if (currentAudio !== audioEl) return;
            stopClip5Watcher();
            stopStutterLoop(audioEl);
            setPlayingState(false);
            const effectiveDuration = getEffectiveDuration(audioEl);
            updateSeekVisual(effectiveDuration, effectiveDuration);
            if (!isRevealed && mysteryHint) {
                mysteryHint.textContent = ENDED_MYSTERY_HINT;
            }
        });

        audioEl.addEventListener('loadedmetadata', () => {
            if (currentAudio !== audioEl) return;
            applyPlaybackRate(audioEl);
            updateSeekVisual(audioEl.currentTime, getEffectiveDuration(audioEl));
        });

        audioEl.addEventListener('timeupdate', () => {
            if (currentAudio !== audioEl) return;
            if (enforceClip5Limit(audioEl)) return;
            if (isSeeking) return;
            updateSeekVisual(audioEl.currentTime, getEffectiveDuration(audioEl));
        });

        if (audioContainer) {
            audioContainer.replaceChildren(audioEl);
        }
        return audioEl;
    }

    function unlockSharedAudio() {
        ensureRadioStaticEngine();
        if (isAudioUnlocked) return;
        const audioEl = ensureSharedAudio();
        // Si une piste est déjà en cours, ne pas interrompre sa source
        if (currentAudio === audioEl) {
            isAudioUnlocked = true;
            return;
        }
        try {
            audioEl.muted = true;
            audioEl.src = SILENT_WAV_DATA_URI;
            const p = audioEl.play();
            if (p && typeof p.then === 'function') {
                p.then(() => {
                    if (currentAudio !== audioEl) {
                        audioEl.pause();
                        audioEl.muted = false;
                    }
                    isAudioUnlocked = true;
                }).catch(() => {
                    audioEl.muted = false;
                });
            } else {
                audioEl.pause();
                audioEl.muted = false;
                isAudioUnlocked = true;
            }
        } catch {
            audioEl.muted = false;
        }
    }

    function tryNextAudioSource(sessionId) {
        if (sessionId !== playbackSessionId || !sharedAudio || currentAudio !== sharedAudio) return;
        if (activeAudioIdx >= activeAudioUrls.length) {
            pendingAutoplayRetry = false;
            setPlayingState(false);
            setAudioControlsEnabled(false);
            showAudioErrorWithReport("Impossible de lire l'extrait audio (sources indisponibles).");
            return;
        }

        const nextUrl = activeAudioUrls[activeAudioIdx];
        activeAudioIdx += 1;
        pendingAutoplayRetry = activeAutoplay;
        sharedAudio.src = nextUrl;
        sharedAudio.load();
        applyPlaybackRate(sharedAudio);

        if (!activeAutoplay) {
            setPlayingState(false);
            return;
        }

        const playPromise = sharedAudio.play();
        if (playPromise && typeof playPromise.then === 'function') {
            playPromise
                .then(() => {
                    if (sessionId === playbackSessionId) {
                        syncPlayingState(sharedAudio);
                    }
                })
                .catch(() => {
                    // Si le flux est encore en cours de chargement, l'événement 'canplay' retentera une fois prêt
                    if (sessionId === playbackSessionId) {
                        syncPlayingState(sharedAudio);
                    }
                });
        }
    }

    function renderAudioPlayer(audioUrls, options = {}) {
        stopCurrentAudio();

        if (!audioUrls.length) {
            showAudioErrorWithReport('Aucune source audio disponible pour ce titre.');
            return;
        }

        const audioEl = ensureSharedAudio();
        playbackSessionId += 1;
        const sessionId = playbackSessionId;
        activeAudioUrls = audioUrls;
        activeAudioIdx = 0;
        activeAutoplay = options.autoplay !== false;

        audioEl.muted = false;
        try {
            audioEl.volume = 1.0;
        } catch {
            // Ignoré sur les navigateurs où le volume est contrôlé par le matériel
        }
        currentAudio = audioEl;
        setAudioControlsEnabled(true);

        tryNextAudioSource(sessionId);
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
        ensureSharedAudio();
        document.addEventListener('pointerdown', unlockSharedAudio, { capture: true, passive: true });

        if (btnNext) {
            btnNext.addEventListener('click', () => {
                unlockSharedAudio();
                startScanner();
            });
        }

        if (btnRetry) {
            btnRetry.addEventListener('click', loadDatabase);
        }

        if (btnStartCamera) {
            btnStartCamera.addEventListener('click', () => {
                unlockSharedAudio();
                startCamera();
            });
        }

        if (btnReveal) {
            btnReveal.addEventListener('click', toggleReveal);
        }

        if (activeEffectsBadge) {
            activeEffectsBadge.addEventListener('click', toggleEffectBypass);
        }

        if (decibelCard) {
            let swipeStartX = 0;
            let swipeStartY = 0;
            let swipeTracking = false;
            let suppressNextCardClick = false;

            decibelCard.addEventListener('pointerdown', event => {
                if (event.pointerType === 'mouse' && event.button !== 0) return;
                swipeStartX = event.clientX;
                swipeStartY = event.clientY;
                swipeTracking = true;
            });

            decibelCard.addEventListener('pointerup', event => {
                if (!swipeTracking) return;
                swipeTracking = false;
                const dx = event.clientX - swipeStartX;
                const dy = event.clientY - swipeStartY;

                // Glisser horizontalement sur la carte (gauche ou droite) la retourne
                if (Math.abs(dx) >= 38 && Math.abs(dx) > Math.abs(dy) * 1.15) {
                    suppressNextCardClick = true;
                    toggleReveal();
                }
            });

            decibelCard.addEventListener('pointercancel', () => {
                swipeTracking = false;
            });

            decibelCard.addEventListener('click', () => {
                if (suppressNextCardClick) {
                    suppressNextCardClick = false;
                    return;
                }
                togglePlayPause();
            });

            decibelCard.addEventListener('keydown', event => {
                if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    togglePlayPause();
                } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
                    event.preventDefault();
                    toggleReveal();
                }
            });
        }

        chanceEffectButtons.forEach(btn => {
            btn.addEventListener('click', () => {
                toggleChanceEffect(btn.dataset.effect);
            });
        });

        if (btnPlayPause) {
            btnPlayPause.addEventListener('click', togglePlayPause);
        }

        if (btnReplay) {
            btnReplay.addEventListener('click', () => {
                if (!currentAudio) return;
                currentAudio.currentTime = 0;
                if (mysteryHint) {
                    mysteryHint.textContent = DEFAULT_MYSTERY_HINT;
                }
                updateSeekVisual(0, getEffectiveDuration(currentAudio));
                applyPlaybackRate(currentAudio);
                const playPromise = currentAudio.play();
                syncPlayingState(currentAudio);
                startClip5Watcher(currentAudio);
                startStutterLoop(currentAudio);
                if (playPromise && typeof playPromise.then === 'function') {
                    playPromise
                        .then(() => {
                            syncPlayingState(currentAudio);
                        })
                        .catch(() => {
                            syncPlayingState(currentAudio);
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
                const effectiveDuration = getEffectiveDuration(currentAudio);
                if (!currentAudio || effectiveDuration <= 0) {
                    return;
                }
                const pct = parseFloat(audioSeek.value);
                if (!Number.isFinite(pct)) return;
                let targetTime = (pct / 100) * effectiveDuration;
                if (isEffectActive('clip5')) {
                    targetTime = Math.min(targetTime, CLIP5_LIMIT_SECONDS);
                    if (targetTime < CLIP5_LIMIT_SECONDS && mysteryHint) {
                        mysteryHint.textContent = DEFAULT_MYSTERY_HINT;
                    }
                }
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

    async function startCamera() {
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

            // Toujours privilégier strictement la caméra arrière (dos du téléphone).
            // Repli automatique sur facingMode: 'environment' uniquement sur les appareils sans caméra arrière (ex: PC).
            try {
                await html5QrCode.start(
                    { facingMode: { exact: 'environment' } },
                    scanConfig,
                    onScanSuccess,
                    onScanFailure
                );
            } catch (exactErr) {
                const errName = exactErr && exactErr.name ? String(exactErr.name) : '';
                const errMsg = `${errName} ${typeof exactErr === 'string' ? exactErr : exactErr?.message || ''}`.toLowerCase();
                const isConstraintMismatch =
                    errName === 'OverconstrainedError' ||
                    errName === 'ConstraintNotSatisfiedError' ||
                    errMsg.includes('overconstrained') ||
                    errMsg.includes('constraint');

                if (!isConstraintMismatch) {
                    throw exactErr;
                }

                await html5QrCode.start(
                    { facingMode: 'environment' },
                    scanConfig,
                    onScanSuccess,
                    onScanFailure
                );
            }

            ensureInlineVideoPlayback();

            isCameraRunning = true;
            hasGrantedCameraInSession = true;

            if (cameraLoading) cameraLoading.hidden = true;
            if (cameraPrompt) cameraPrompt.hidden = true;
            if (scannerReticle) scannerReticle.hidden = false;
        } catch (err) {
            isCameraRunning = false;
            showCameraPromptState(getFriendlyCameraError(err));
        } finally {
            isCameraStarting = false;
        }
    }

    async function startScanner() {
        isHandlingScan = false;
        if (playerScreen) playerScreen.hidden = true;
        if (scannerScreen) scannerScreen.hidden = false;

        stopCurrentAudio();
        setRevealed(false);
        resetChanceEffects();
        if (mysteryHint) {
            mysteryHint.textContent = DEFAULT_MYSTERY_HINT;
        }

        if (hasGrantedCameraInSession) {
            startCamera();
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

            const isPiegeCard = song['Difficulté'] === 'Piège';
            isEffectBypassed = false;
            if (cardDifficulty) {
                cardDifficulty.hidden = !isPiegeCard;
            }
            if (isPiegeCard) {
                applyRandomPiegeEffect();
            } else {
                piegeRolledEffect = null;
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
            if (mysteryHint) {
                mysteryHint.textContent = isPiegeCard ? PIEGE_READY_HINT : DEFAULT_MYSTERY_HINT;
            }
            syncChanceEffectsUI();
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
            renderAudioPlayer(audioUrls, { autoplay: !isPiegeCard });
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
            if (activeEffectsBadge) activeEffectsBadge.hidden = true;
            stopCurrentAudio();
            setRevealed(true);
        }
    }

    // --- Lancement ---
    document.addEventListener('DOMContentLoaded', initApp);
})();
