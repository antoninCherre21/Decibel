#!/usr/bin/env python3
"""
verifier_liens_itunes.py — Audit et réparation des liens audio Apple iTunes dans db.json.

Workflow en 3 niveaux (sans exposer le serveur privé) :
  1. Vérifie les URLs `preview_url_itunes` (et optionnellement `artwork_url_itunes`) via requêtes HEAD.
  2. Avec `--fix-itunes` : interroge l'API iTunes Search pour voir si Apple a simplement renouvelé l'URL,
     et met à jour `db.json` après vérification HTTP 200.
  3. Avec `--pull-fallback` : pour un titre vraiment disparu d'iTunes, rapatrie UNIQUEMENT son `.m4a`
     depuis le serveur privé (via `.env.server`) dans `modes/<mode>/assets/fallback_audio/` afin qu'il
     puisse être commité de manière ciblée sur GitHub Pages.

Exemples :
  python3 scripts/verifier_liens_itunes.py --mode music
  python3 scripts/verifier_liens_itunes.py --mode music --id 42 --fix-itunes --pull-fallback
  python3 scripts/verifier_liens_itunes.py --mode music --fix-itunes --dry-run
"""
import argparse
import os
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from sync_serveur import build_ssh_command, load_server_env
from utils import get_paths, is_safe_http_url, load_json, safe_resolve_within, save_json

ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
USER_AGENT = "DecibelLinkChecker/1.0"


def check_url(url: str, timeout: float = 8.0) -> tuple:
    """Vérifie si une URL HTTP(S) répond en 2xx. Retourne (ok: bool, status_info: str)."""
    if not url or not is_safe_http_url(url):
        return False, "URL absente ou invalide"
    headers = {"User-Agent": USER_AGENT}
    try:
        resp = requests.head(url, headers=headers, allow_redirects=True, timeout=timeout)
        if resp.status_code == 405:
            resp = requests.get(url, headers=headers, stream=True, allow_redirects=True, timeout=timeout)
            resp.close()
        if 200 <= resp.status_code < 300:
            return True, f"HTTP {resp.status_code}"
        return False, f"HTTP {resp.status_code}"
    except requests.RequestException as exc:
        return False, str(exc)


def search_itunes_replacement(titre: str, artiste: str, timeout: float = 10.0) -> tuple:
    """Cherche une nouvelle preview_url_itunes (et artwork) valide via l'API iTunes."""
    query = f"{titre} {artiste}".strip()
    try:
        resp = requests.get(
            ITUNES_SEARCH_URL,
            params={"term": query, "media": "music", "entity": "song", "limit": 5, "country": "FR"},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
    except (requests.RequestException, ValueError):
        return None, None

    titre_low = titre.lower()
    artiste_low = artiste.lower()

    # Priorité aux correspondances exactes/proches sur le titre et l'artiste
    def score(item):
        t = (item.get("trackName") or "").lower()
        a = (item.get("artistName") or "").lower()
        s = 0
        if titre_low in t or t in titre_low:
            s += 2
        if artiste_low in a or a in artiste_low:
            s += 2
        return s

    ranked = sorted(results, key=score, reverse=True)
    for item in ranked:
        if score(item) < 2:
            continue
        preview = item.get("previewUrl")
        if preview:
            ok, _ = check_url(preview, timeout=timeout)
            if ok:
                artwork = item.get("artworkUrl100", "")
                if artwork:
                    artwork = artwork.replace("100x100bb", "600x600bb")
                return preview, artwork or None
    return None, None


def pull_fallback_from_server(mode: str, basename: str, fallback_dir: str, base_dir: str, dry_run: bool) -> bool:
    """Récupère un unique fichier .m4a depuis le serveur privé vers fallback_audio/."""
    dest_path = safe_resolve_within(fallback_dir, basename)
    if not dest_path:
        print(f"  ❌ Nom de fichier invalide : {basename}")
        return False

    # 1. S'il est déjà présent dans modes/<mode>/assets/fichiers_audio/ en local, on copie directement
    local_audio = safe_resolve_within(get_paths(mode)["audio"], basename)
    if local_audio and os.path.isfile(local_audio):
        if dry_run:
            print(f"  [DRY-RUN] Copie locale : {local_audio} -> {dest_path}")
            return True
        os.makedirs(fallback_dir, exist_ok=True)
        shutil.copy2(local_audio, dest_path)
        print(f"  ✅ Copié depuis le dossier local vers fallback_audio/{basename}")
        return True

    # 2. Sinon, on rapatrie uniquement ce fichier depuis le serveur privé via rsync
    if not shutil.which("rsync"):
        print("  ❌ 'rsync' introuvable pour rapatrier depuis le serveur.")
        return False

    config = load_server_env(base_dir)
    if not config["DECIBEL_SSH_TARGET"]:
        print("  ❌ .env.server non configuré (DECIBEL_SSH_TARGET manquant).")
        return False

    server_root = config["DECIBEL_SERVER_DIR"].rstrip("/")
    remote_file = f"{config['DECIBEL_SSH_TARGET']}:{server_root}/modes/{mode}/assets/fichiers_audio/{basename}"
    ssh_rsh = " ".join(shlex.quote(part) for part in build_ssh_command(config))

    if dry_run:
        print(f"  [DRY-RUN] rsync {remote_file} -> {dest_path}")
        return True

    os.makedirs(fallback_dir, exist_ok=True)
    cmd = ["rsync", "-avh", "-e", ssh_rsh, remote_file, dest_path]
    res = subprocess.run(cmd, check=False)
    if res.returncode == 0:
        print(f"  ✅ Rapatrié depuis le serveur privé vers fallback_audio/{basename}")
        return True
    print(f"  ❌ Impossible de rapatrier {basename} depuis le serveur (code {res.returncode})")
    return False


def main():
    parser = argparse.ArgumentParser(
        description="Vérifie les liens audio Apple iTunes dans db.json et répare les extraits HS."
    )
    parser.add_argument("--mode", default="music", help="Mode à vérifier (défaut: music)")
    parser.add_argument("--id", type=int, default=None, help="Vérifier un seul titre par son ID")
    parser.add_argument("--workers", type=int, default=8, help="Nombre de requêtes parallèles (défaut: 8)")
    parser.add_argument("--check-covers", action="store_true", help="Vérifie aussi les pochettes artwork_url_itunes")
    parser.add_argument("--fix-itunes", action="store_true", help="Tente de renouveler les URLs HS via l'API iTunes")
    parser.add_argument(
        "--pull-fallback",
        action="store_true",
        help="Pour les titres vraiment disparus d'iTunes, copie leur .m4a dans fallback_audio/ (prêt à commiter)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Simule les réparations sans modifier db.json ni copier")
    args = parser.parse_args()

    paths = get_paths(args.mode)
    db = load_json(paths["db"], default=[])
    if not db:
        print(f"❌ Base vide ou introuvable : {paths['db']}")
        sys.exit(1)

    targets = [s for s in db if s.get("ID") == args.id] if args.id is not None else db
    if not targets:
        print(f"❌ Aucun titre trouvé avec l'ID {args.id} dans {paths['db']}")
        sys.exit(1)

    print(f"🔎 Vérification de {len(targets)} extrait(s) iTunes pour le mode '{args.mode}'...")

    broken_audio = []
    broken_covers = []

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        audio_futures = {
            pool.submit(check_url, song.get("preview_url_itunes", "")): song for song in targets
        }
        for fut in as_completed(audio_futures):
            song = audio_futures[fut]
            ok, info = fut.result()
            if not ok:
                broken_audio.append((song, info))

        if args.check_covers:
            cover_futures = {
                pool.submit(check_url, song.get("artwork_url_itunes", "")): song for song in targets
            }
            for fut in as_completed(cover_futures):
                song = cover_futures[fut]
                ok, info = fut.result()
                if not ok:
                    broken_covers.append((song, info))

    broken_audio.sort(key=lambda x: x[0].get("ID", 0))
    broken_covers.sort(key=lambda x: x[0].get("ID", 0))

    print(f"\n📊 Résultat audio : {len(targets) - len(broken_audio)}/{len(targets)} OK, {len(broken_audio)} HS")
    if args.check_covers:
        print(f"📊 Résultat pochettes : {len(targets) - len(broken_covers)}/{len(targets)} OK, {len(broken_covers)} HS")

    if not broken_audio and not broken_covers:
        print("✅ Tous les liens iTunes vérifiés fonctionnent !")
        return

    db_modified = False
    fallback_added = 0
    base_dir = os.path.dirname(SCRIPT_DIR)

    for song, info in broken_audio:
        sid = song.get("ID")
        titre = song.get("Titre", "?")
        artiste = song.get("Artiste", "?")
        basename = os.path.basename((song.get("local_preview_path") or "").strip())
        fallback_path = safe_resolve_within(paths["fallback_audio"], basename) if basename else ""
        has_fallback = bool(fallback_path and os.path.isfile(fallback_path))

        status_tag = " [fallback GitHub présent]" if has_fallback else ""
        print(f"\n❌ #{sid} — {titre} ({artiste}) : {info}{status_tag}")

        repaired_itunes = False
        if args.fix_itunes:
            new_preview, new_artwork = search_itunes_replacement(titre, artiste)
            if new_preview:
                print(f"  🔁 Nouvelle URL iTunes valide trouvée : {new_preview}")
                if not args.dry_run:
                    song["preview_url_itunes"] = new_preview
                    if new_artwork and not check_url(song.get("artwork_url_itunes", ""))[0]:
                        song["artwork_url_itunes"] = new_artwork
                    db_modified = True
                repaired_itunes = True
            else:
                print("  ⚠️  Aucun extrait de remplacement trouvé sur iTunes.")

        if not repaired_itunes and args.pull_fallback and not has_fallback:
            if not basename:
                print("  ⚠️  local_preview_path absent dans db.json, impossible de déterminer le nom de fichier.")
            elif pull_fallback_from_server(args.mode, basename, paths["fallback_audio"], base_dir, args.dry_run):
                fallback_added += 1

    for song, info in broken_covers:
        print(f"⚠️  Pochette HS #{song.get('ID')} — {song.get('Titre')} ({song.get('Artiste')}) : {info}")

    if db_modified and not args.dry_run:
        save_json(db, paths["db"])
        print(f"\n💾 {paths['db']} mis à jour avec les nouvelles URLs iTunes.")

    if fallback_added > 0 and not args.dry_run:
        print(
            f"\n📦 {fallback_added} extrait(s) ajouté(s) dans modes/{args.mode}/assets/fallback_audio/."
            "\n   Pensez à faire : git add modes/*/assets/fallback_audio/ && git commit && git push"
        )


if __name__ == "__main__":
    main()
