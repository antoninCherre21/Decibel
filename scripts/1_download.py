import argparse
import os
import sys
import time
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (
    HTTP_TIMEOUT,
    add_common_pipeline_args,
    get_artwork_filepath,
    get_audio_filepath,
    parse_ids_arg,
)
from utils import get_paths, is_safe_http_url, load_json, safe_filename, save_json


_SESSION = requests.Session()
_SESSION.headers.update({"User-Agent": "Decibel/1.0 (+https://github.com/antoninCherre21/Decibel)"})


def download_file(url: str, filepath: str, force: bool = False, max_retries: int = 3) -> bool:
    """Télécharge un fichier depuis une URL avec réessais automatiques (backoff). Retourne True si succès."""
    if not is_safe_http_url(url):
        return False
    if not force and os.path.exists(filepath) and os.path.getsize(filepath) > 0:
        return True

    for attempt in range(1, max_retries + 1):
        try:
            response = _SESSION.get(url, timeout=HTTP_TIMEOUT)
            if response.status_code == 200 and response.content:
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                with open(filepath, "wb") as f:
                    f.write(response.content)
                time.sleep(0.15)
                return True
            if response.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                wait = 2 ** (attempt - 1)
                print(f"   ⏳ HTTP {response.status_code} (tentative {attempt}/{max_retries}), nouvel essai dans {wait}s...")
                time.sleep(wait)
                continue
            print(f"Erreur HTTP {response.status_code} pour {url}")
            return False
        except Exception as e:
            if attempt < max_retries:
                wait = 2 ** (attempt - 1)
                print(f"   ⏳ Erreur réseau ({e}), nouvel essai {attempt + 1}/{max_retries} dans {wait}s...")
                time.sleep(wait)
            else:
                print(f"Erreur lors du téléchargement de {url}: {e}")
    return False


def get_max_id(db: list) -> int:
    """Retourne l'ID maximum dans la base de données."""
    if not db:
        return -1
    try:
        return max(int(song.get("ID", -1)) for song in db)
    except (ValueError, TypeError):
        return -1


def process_new_queue(mode: str, paths: dict, db: list, skip_audio: bool = False) -> list:
    """Traite la file d'attente provisoire (nouveautés issues du script 0)."""
    queue = load_json(paths["prov"], default=[])
    if not queue:
        print(f"Aucune nouveauté en attente dans {os.path.basename(paths['prov'])}.")
        return db

    current_max_id = get_max_id(db)
    COLUMNS_ORDER = [
        "ID", "Date_Ajout", "Date_Sortie", "Titre", "Artiste", "Genre",
        "Difficulté", "preview_url_itunes", "artwork_url_itunes",
        "local_preview_path", "local_artwork_path",
    ]
    remaining = []

    for item in queue:
        titre = safe_filename(item.get("Titre", "titre_inconnu"))
        artiste = safe_filename(item.get("Artiste", "artiste_inconnu"))
        audio_url = item.get("preview_url_itunes", "")
        artwork_url = item.get("artwork_url_itunes", "")

        new_id = current_max_id + 1
        local_audio_path = ""
        local_artwork_path = ""

        # --- Téléchargement audio ---
        audio_filename = f"{new_id}_{titre}_{artiste}.m4a"
        audio_path = os.path.join(paths["audio"], audio_filename)
        if skip_audio:
            local_audio_path = f"../modes/{mode}/assets/fichiers_audio/{audio_filename}"
        elif is_safe_http_url(audio_url):
            if download_file(audio_url, audio_path):
                local_audio_path = f"../modes/{mode}/assets/fichiers_audio/{audio_filename}"
            else:
                print(f"⚠️  Échec téléchargement audio pour {item.get('Titre')}.")
        else:
            print(f"⚠️  URL audio invalide ou manquante pour {item.get('Titre')}.")

        # --- Téléchargement pochette ---
        artwork_filename = f"{new_id}_{titre}_{artiste}.jpg"
        artwork_path = os.path.join(paths["pochettes"], artwork_filename)
        if is_safe_http_url(artwork_url):
            if download_file(artwork_url, artwork_path):
                local_artwork_path = f"../modes/{mode}/assets/pochettes/{artwork_filename}"
            else:
                print(f"⚠️  Échec téléchargement pochette pour {item.get('Titre')}.")
        else:
            print(f"⚠️  URL pochette invalide ou manquante pour {item.get('Titre')}.")

        if local_audio_path and local_artwork_path:
            new_entry = {col: item.get(col, "") for col in COLUMNS_ORDER}
            new_entry["ID"] = new_id
            new_entry["local_preview_path"] = local_audio_path
            new_entry["local_artwork_path"] = local_artwork_path

            db.append(new_entry)
            save_json(db, paths["db"])

            current_max_id = new_id
            print(f"✅ Ajouté à la base finale (ID {new_id}) : {item.get('Titre')}")
        else:
            print(f"❌ Échec pour : {item.get('Titre')}. Laissé en attente.")
            remaining.append(item)

    save_json(remaining, paths["prov"])
    downloaded = len(queue) - len(remaining)
    print(f"Nouveautés : {downloaded} musique(s) basculée(s) vers db.json.")
    if remaining:
        print(f"⚠️  Il reste {len(remaining)} musique(s) en échec dans le fichier provisoire.")

    return db


def sync_missing_assets(
    paths: dict,
    db: list,
    force: bool = False,
    target_ids=None,
    skip_audio: bool = False,
) -> tuple:
    """
    Vérifie chaque entrée de db.json et télécharge automatiquement les pochettes
    (et audios) manquants localement.
    Retourne (nb_pochettes_ok, nb_audios_ok, nb_echecs_pochettes, nb_echecs_audios).
    """
    songs = [
        s for s in db
        if isinstance(s.get("ID"), (int, float))
        and (target_ids is None or int(s["ID"]) in target_ids)
    ]

    missing_art = []
    missing_audio = []
    for song in songs:
        art_path = get_artwork_filepath(paths, song)
        if force or not (os.path.exists(art_path) and os.path.getsize(art_path) > 0):
            missing_art.append((song, art_path))

        if not skip_audio:
            aud_path = get_audio_filepath(paths, song)
            if force or not (os.path.exists(aud_path) and os.path.getsize(aud_path) > 0):
                missing_audio.append((song, aud_path))

    if not missing_art and not missing_audio:
        print("✅ Tous les assets locaux (pochettes & audios) sont déjà présents.")
        return 0, 0, 0, 0

    print(
        f"\n🔄 Synchronisation des assets manquants pour db.json : "
        f"{len(missing_art)} pochette(s), {len(missing_audio)} audio(s) à récupérer..."
    )

    art_ok = art_fail = 0
    for idx, (song, art_path) in enumerate(missing_art, 1):
        url = song.get("artwork_url_itunes", "")
        if download_file(url, art_path, force=force):
            art_ok += 1
        else:
            art_fail += 1
            print(f"   ❌ Pochette introuvable pour ID {song['ID']} ({song.get('Titre')})")
        if idx % 50 == 0 or idx == len(missing_art):
            print(f"   Pochettes : {idx}/{len(missing_art)} traitées ({art_ok} OK, {art_fail} échec(s))")

    aud_ok = aud_fail = 0
    for idx, (song, aud_path) in enumerate(missing_audio, 1):
        url = song.get("preview_url_itunes", "")
        if download_file(url, aud_path, force=force):
            aud_ok += 1
        else:
            aud_fail += 1
            print(f"   ⚠️  Audio indisponible pour ID {song['ID']} ({song.get('Titre')})")
        if idx % 50 == 0 or idx == len(missing_audio):
            print(f"   Audios    : {idx}/{len(missing_audio)} traités ({aud_ok} OK, {aud_fail} échec(s))")

    return art_ok, aud_ok, art_fail, aud_fail


def main():
    parser = argparse.ArgumentParser(
        description="Télécharge les nouveautés et synchronise les assets locaux manquants depuis db.json."
    )
    add_common_pipeline_args(parser)
    parser.add_argument(
        "--skip-audio",
        action="store_true",
        help="Ne télécharge pas les fichiers audio .m4a (pochettes uniquement).",
    )
    args = parser.parse_args()

    mode = args.mode
    target_ids = parse_ids_arg(args.ids)
    paths = get_paths(mode)

    os.makedirs(paths["audio"], exist_ok=True)
    os.makedirs(paths["pochettes"], exist_ok=True)

    db = load_json(paths["db"], default=[])

    # 1. Traiter les nouveautés en attente (sauf si --ids cible des IDs existants)
    if target_ids is None:
        db = process_new_queue(mode, paths, db, skip_audio=args.skip_audio)

    # 2. Rattraper tous les assets manquants de db.json
    if db:
        _, _, art_fail, aud_fail = sync_missing_assets(
            paths,
            db,
            force=args.force,
            target_ids=target_ids,
            skip_audio=args.skip_audio,
        )
        if art_fail > 0:
            print(
                f"\n⚠️  {art_fail} pochette(s) n'ont pas pu être téléchargées. "
                f"Lancez 'python scripts/recherche_pochette.py --mode {mode}' pour les corriger."
            )
            sys.exit(1)
        if aud_fail > 0:
            print(
                f"\n⚠️  {aud_fail} extrait(s) audio iTunes ont échoué (la génération des cartes peut tout de même continuer)."
            )


if __name__ == "__main__":
    main()
