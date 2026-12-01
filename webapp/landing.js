(function () {
    'use strict';

    function loadMusicStats() {
        var statsEl = document.querySelector('[data-music-stats]');
        if (!statsEl || typeof window.fetch !== 'function') {
            return;
        }

        window
            .fetch('modes/music/stats.json')
            .then(function (response) {
                if (!response.ok) {
                    return null;
                }
                return response.json();
            })
            .then(function (entries) {
                if (!Array.isArray(entries)) {
                    return;
                }

                var totalTracks = 0;
                var minYear = Infinity;
                var maxYear = -Infinity;

                for (var i = 0; i < entries.length; i++) {
                    var item = entries[i];
                    if (!item || item.Type !== 'Année') {
                        continue;
                    }
                    var count = Number(item.Nombre);
                    var year = parseInt(item.Valeur, 10);
                    if (!isNaN(count) && count > 0) {
                        totalTracks += count;
                    }
                    if (!isNaN(year)) {
                        if (year < minYear) {
                            minYear = year;
                        }
                        if (year > maxYear) {
                            maxYear = year;
                        }
                    }
                }

                if (totalTracks > 0 && isFinite(minYear) && isFinite(maxYear)) {
                    statsEl.textContent = totalTracks + ' extraits · ' + minYear + '–' + maxYear;
                }
            })
            .catch(function () {
                // Keep static fallback text silently
            });
    }

    function loadModeRelease(mode) {
        var slot = document.querySelector('[data-release-slot="' + mode + '"]');
        if (!slot || !window.DecibelReleases) {
            return;
        }

        window.DecibelReleases.fetchRecentModeRelease(mode).then(function (release) {
            if (!release) {
                return;
            }
            var notice = window.DecibelReleases.createReleaseNoticeElement(release, {
                variant: 'pill',
                dismissible: false,
                theme: 'light'
            });
            if (!notice) {
                return;
            }
            slot.textContent = '';
            slot.appendChild(notice);
            slot.classList.add('is-visible');
        });
    }

    function init() {
        loadMusicStats();
        loadModeRelease('music');
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
