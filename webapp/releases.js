(function (global) {
    'use strict';

    var GITHUB_REPO = 'antoninCherre21/Decibel';
    var API_URL = 'https://api.github.com/repos/' + GITHUB_REPO + '/releases?per_page=30';
    var ALLOWED_URL_PREFIX = 'https://github.com/' + GITHUB_REPO + '/releases/';
    var ONE_YEAR_MS = 365 * 24 * 60 * 60 * 1000;
    var DAY_MS = 24 * 60 * 60 * 1000;
    var CACHE_KEY = 'decibel_github_releases_v1';
    var CACHE_TTL_MS = 15 * 60 * 1000;
    var DISMISS_PREFIX = 'decibel_release_dismissed_';

    function safeStorageGet(key) {
        try {
            return global.sessionStorage ? global.sessionStorage.getItem(key) : null;
        } catch (_err) {
            return null;
        }
    }

    function safeStorageSet(key, value) {
        try {
            if (global.sessionStorage) {
                global.sessionStorage.setItem(key, value);
            }
        } catch (_err) {
            // Ignore storage quota or private-mode errors
        }
    }

    function isSafeReleaseUrl(url) {
        return typeof url === 'string' && url.indexOf(ALLOWED_URL_PREFIX) === 0;
    }

    function escapeRegExp(str) {
        return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }

    function stripLeadingEmojis(text) {
        if (typeof text !== 'string') {
            return '';
        }
        var cleaned = text.trim();
        try {
            // Strip leading pictographs, variation selectors, ZWJ, keycap marks, and separators
            cleaned = cleaned.replace(/^[\s\p{Extended_Pictographic}\p{Emoji_Presentation}\uFE0F\u200D\u20E3]+/u, '');
        } catch (_err) {
            // Fallback for older engines without Unicode property escapes
            cleaned = cleaned.replace(/^[\s\uD800-\uDBFF\uDC00-\uDFFF\u2600-\u27BF\uFE0F\u200D]+/, '');
        }
        return cleaned.replace(/^[\s\-·–—:]+/, '').trim();
    }

    function formatRelativeDateFr(isoDate) {
        var ts = Date.parse(isoDate);
        if (isNaN(ts)) {
            return '';
        }
        var diffMs = Math.max(0, Date.now() - ts);
        var days = Math.floor(diffMs / DAY_MS);

        if (days === 0) {
            return "aujourd'hui";
        }
        if (days === 1) {
            return 'hier';
        }
        if (days < 7) {
            return 'il y a ' + days + ' jours';
        }
        var weeks = Math.floor(days / 7);
        if (days < 30) {
            return weeks === 1 ? 'il y a 1 semaine' : 'il y a ' + weeks + ' semaines';
        }
        var months = Math.floor(days / 30);
        if (months <= 1) {
            return 'il y a 1 mois';
        }
        return 'il y a ' + months + ' mois';
    }

    function getCachedReleases() {
        var raw = safeStorageGet(CACHE_KEY);
        if (!raw) {
            return null;
        }
        try {
            var parsed = JSON.parse(raw);
            if (
                parsed &&
                typeof parsed.fetchedAt === 'number' &&
                Array.isArray(parsed.releases) &&
                Date.now() - parsed.fetchedAt < CACHE_TTL_MS
            ) {
                return parsed.releases;
            }
        } catch (_err) {
            return null;
        }
        return null;
    }

    function setCachedReleases(releases) {
        var minimal = releases.map(function (r) {
            return {
                tag_name: r.tag_name || '',
                name: r.name || '',
                draft: Boolean(r.draft),
                published_at: r.published_at || '',
                created_at: r.created_at || '',
                html_url: r.html_url || ''
            };
        });
        safeStorageSet(
            CACHE_KEY,
            JSON.stringify({
                fetchedAt: Date.now(),
                releases: minimal
            })
        );
    }

    function fetchAllReleases() {
        var cached = getCachedReleases();
        if (cached) {
            return Promise.resolve(cached);
        }

        if (typeof global.fetch !== 'function') {
            return Promise.resolve(null);
        }

        return global
            .fetch(API_URL, {
                headers: {
                    Accept: 'application/vnd.github+json'
                }
            })
            .then(function (response) {
                if (!response.ok) {
                    return null;
                }
                return response.json();
            })
            .then(function (data) {
                if (!Array.isArray(data)) {
                    return null;
                }
                setCachedReleases(data);
                return data;
            })
            .catch(function () {
                return null;
            });
    }

    function matchModeRelease(release, modeLower, wordRegex) {
        var tag = typeof release.tag_name === 'string' ? release.tag_name.trim() : '';
        var name = typeof release.name === 'string' ? release.name.trim() : '';
        var tagLower = tag.toLowerCase();

        if (tagLower.indexOf(modeLower + '-') === 0) {
            return { matched: true, isGlobal: false };
        }
        if (tagLower === 'all-complet') {
            return { matched: true, isGlobal: true };
        }
        if (wordRegex.test(tag) || wordRegex.test(name)) {
            return { matched: true, isGlobal: false };
        }
        return { matched: false, isGlobal: false };
    }

    function fetchRecentModeRelease(mode) {
        if (typeof mode !== 'string' || !mode.trim()) {
            return Promise.resolve(null);
        }

        var modeLower = mode.trim().toLowerCase();
        var wordRegex = new RegExp('\\b' + escapeRegExp(modeLower) + '\\b', 'i');

        return fetchAllReleases()
            .then(function (releases) {
                if (!Array.isArray(releases) || releases.length === 0) {
                    return null;
                }

                var now = Date.now();
                var candidates = [];

                for (var i = 0; i < releases.length; i++) {
                    var rel = releases[i];
                    if (!rel || rel.draft) {
                        continue;
                    }
                    if (!isSafeReleaseUrl(rel.html_url)) {
                        continue;
                    }

                    var dateIso = rel.published_at || rel.created_at;
                    var ts = Date.parse(dateIso);
                    if (isNaN(ts)) {
                        continue;
                    }

                    var ageMs = now - ts;
                    if (ageMs >= ONE_YEAR_MS) {
                        continue;
                    }

                    var match = matchModeRelease(rel, modeLower, wordRegex);
                    if (!match.matched) {
                        continue;
                    }

                    var rawTitle = (rel.name && rel.name.trim()) ? rel.name.trim() : rel.tag_name;
                    var cleanTitle = stripLeadingEmojis(rawTitle) || rel.tag_name;

                    candidates.push({
                        tagName: rel.tag_name,
                        title: rawTitle,
                        cleanTitle: cleanTitle,
                        publishedAt: dateIso,
                        relativeDateFr: formatRelativeDateFr(dateIso),
                        url: rel.html_url,
                        isGlobal: match.isGlobal,
                        _ts: ts,
                        _day: Math.floor(ts / DAY_MS)
                    });
                }

                if (candidates.length === 0) {
                    return null;
                }

                candidates.sort(function (a, b) {
                    if (a._day === b._day && a.isGlobal !== b.isGlobal) {
                        return a.isGlobal ? 1 : -1;
                    }
                    return b._ts - a._ts;
                });

                var top = candidates[0];
                return {
                    tagName: top.tagName,
                    title: top.title,
                    cleanTitle: top.cleanTitle,
                    publishedAt: top.publishedAt,
                    relativeDateFr: top.relativeDateFr,
                    url: top.url,
                    isGlobal: top.isGlobal
                };
            })
            .catch(function () {
                return null;
            });
    }

    function isDismissed(tagName) {
        if (!tagName) {
            return false;
        }
        return safeStorageGet(DISMISS_PREFIX + tagName) === '1';
    }

    function dismissRelease(tagName) {
        if (tagName) {
            safeStorageSet(DISMISS_PREFIX + tagName, '1');
        }
    }

    function createReleaseNoticeElement(release, options) {
        if (!release || !isSafeReleaseUrl(release.url)) {
            return null;
        }

        var opts = options || {};
        var variant = opts.variant === 'banner' ? 'banner' : 'pill';
        var dismissible = typeof opts.dismissible === 'boolean' ? opts.dismissible : variant === 'banner';
        var theme = opts.theme === 'dark' || opts.theme === 'light'
            ? opts.theme
            : (variant === 'banner' ? 'dark' : 'light');

        if (dismissible && isDismissed(release.tagName)) {
            return null;
        }

        var root = document.createElement('div');
        root.setAttribute('role', 'status');
        root.setAttribute('aria-live', 'polite');

        if (variant === 'banner') {
            root.className = theme === 'light' ? 'release-banner release-banner--light' : 'release-banner';
        } else {
            root.className = theme === 'dark' ? 'release-pill release-pill--dark' : 'release-pill';
        }

        var main = document.createElement('div');
        main.className = 'release-notice__main';

        var dot = document.createElement('span');
        dot.className = 'release-notice__dot';
        dot.setAttribute('aria-hidden', 'true');
        main.appendChild(dot);

        var textWrap = document.createElement('span');
        textWrap.className = 'release-notice__text';

        var label = document.createElement('strong');
        label.className = 'release-notice__label';
        label.textContent = 'Mise à jour récente';
        textWrap.appendChild(label);

        var meta = document.createElement('span');
        meta.className = 'release-notice__meta';
        var dateSuffix = release.relativeDateFr ? ' (' + release.relativeDateFr + ')' : '';
        meta.textContent = release.cleanTitle + dateSuffix;
        textWrap.appendChild(meta);

        main.appendChild(textWrap);
        root.appendChild(main);

        var actions = document.createElement('span');
        actions.className = 'release-notice__actions';

        var link = document.createElement('a');
        link.className = 'release-notice__link';
        link.setAttribute('href', release.url);
        link.setAttribute('target', '_blank');
        link.setAttribute('rel', 'noopener noreferrer');
        link.textContent = 'Voir la release';
        actions.appendChild(link);

        if (dismissible) {
            var dismissBtn = document.createElement('button');
            dismissBtn.type = 'button';
            dismissBtn.className = 'release-notice__dismiss';
            dismissBtn.setAttribute('aria-label', 'Fermer la notification de mise à jour');
            dismissBtn.textContent = '×';
            dismissBtn.addEventListener('click', function () {
                dismissRelease(release.tagName);
                if (root.parentNode) {
                    root.parentNode.removeChild(root);
                }
            });
            actions.appendChild(dismissBtn);
        }

        root.appendChild(actions);
        return root;
    }

    global.DecibelReleases = {
        GITHUB_REPO: GITHUB_REPO,
        ONE_YEAR_MS: ONE_YEAR_MS,
        fetchRecentModeRelease: fetchRecentModeRelease,
        createReleaseNoticeElement: createReleaseNoticeElement,
        isDismissed: isDismissed,
        dismissRelease: dismissRelease
    };
})(window);
