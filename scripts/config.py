"""
config.py — Configuration globale, constantes et conventions de nommage partagées
entre tous les scripts du pipeline Décibel.

Assure la cohérence entre :
  - 0_recherche_API.py
  - 1_download.py
  - 2_Verification_BDD.py
  - 3_generer_qrcodes.py
  - 4_generer_cartes_musique.py
  - 5_generer_planche_impression.py
  - 6_auto_create_release.py
  - run_all.py
"""
import argparse
import os
from typing import Optional, Set, Tuple

from utils import get_available_modes, safe_filename, safe_resolve_within

# ─────────────────────────── Projet ─────────────────────────────
GITHUB_REPO = "antoninCherre21/Decibel"
WEBAPP_URL = "https://antonincherre21.github.io/Decibel/"
HTTP_TIMEOUT = 10

# ─────────────────── Impression & Mise en page ──────────────────
DPI = 300
MM_TO_PX = DPI / 25.4

A4_WIDTH = 2480
A4_HEIGHT = 3508

CARD_SIZE = (945, 945)
CARDS_PER_ROW = 2
CARDS_PER_COL = 3
CARDS_PER_PAGE = CARDS_PER_ROW * CARDS_PER_COL

SPACING_MM = 5
BLEED_MM = 1
BORDER_OUT_MM = 3
QR_SIZE_ON_CARD = 280

# Correspondance nom de couleur (genres.json) → RGB (pour les logos des QR Codes)
COLORS_RGB = {
    "bleu": (66, 135, 245),
    "violet": (155, 89, 182),
    "vert": (39, 174, 96),
    "orange": (230, 126, 34),
    "rose": (236, 64, 122),
    "noir": (45, 52, 54),
}


# ─────────────────── Conventions de nommage ─────────────────────

def get_title_safe_for_card(song: dict) -> str:
    """Nom de titre normalisé utilisé de façon identique par les scripts QR et Cartes."""
    song_id = int(song["ID"])
    titre = str(song.get("Titre", f"track_{song_id}"))
    return "".join(x for x in titre if x.isalnum() or x in [" ", "-", "_"]).strip()[:50]


def get_audio_filepath(paths: dict, song: dict) -> str:
    """Retourne le chemin absolu sûr du fichier audio local pour une entrée db.json."""
    existing = song.get("local_preview_path", "")
    if existing:
        resolved = safe_resolve_within(paths["audio"], existing)
        if resolved:
            return resolved
    song_id = int(song["ID"])
    titre = safe_filename(song.get("Titre", "titre_inconnu"))
    artiste = safe_filename(song.get("Artiste", "artiste_inconnu"))
    return os.path.join(paths["audio"], f"{song_id}_{titre}_{artiste}.m4a")


def get_artwork_filepath(paths: dict, song: dict) -> str:
    """Retourne le chemin absolu sûr de la pochette locale pour une entrée db.json."""
    existing = song.get("local_artwork_path", "")
    if existing:
        resolved = safe_resolve_within(paths["pochettes"], existing)
        if resolved:
            return resolved
    song_id = int(song["ID"])
    titre = safe_filename(song.get("Titre", "titre_inconnu"))
    artiste = safe_filename(song.get("Artiste", "artiste_inconnu"))
    return os.path.join(paths["pochettes"], f"{song_id}_{titre}_{artiste}.jpg")


def get_qr_filepath(paths: dict, song: dict) -> str:
    """Retourne le chemin absolu du QR code pour une entrée db.json."""
    song_id = int(song["ID"])
    titre_safe = get_title_safe_for_card(song)
    return os.path.join(paths["qrcodes"], f"qr_{song_id}_{titre_safe}.png")


def get_card_filepaths(paths: dict, song: dict) -> Tuple[str, str]:
    """Retourne le couple (recto_path, verso_path) pour une entrée db.json."""
    song_id = int(song["ID"])
    titre_safe = get_title_safe_for_card(song)
    recto = os.path.join(paths["cartes"], f"{song_id}_recto_{titre_safe}.png")
    verso = os.path.join(paths["cartes"], f"{song_id}_verso_{titre_safe}.png")
    return recto, verso


# ─────────────────── Arguments CLI partagés ─────────────────────

def parse_ids_arg(ids_str: Optional[str]) -> Optional[Set[int]]:
    """
    Parse une liste/plage d'IDs CLI.
    Exemples : "42" -> {42}, "10,42,500" -> {10, 42, 500}, "10-12,42" -> {10, 11, 12, 42}.
    """
    if not ids_str:
        return None
    result: Set[int] = set()
    for part in ids_str.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            bounds = part.split("-", 1)
            if bounds[0].strip().isdigit() and bounds[1].strip().isdigit():
                start, end = int(bounds[0].strip()), int(bounds[1].strip())
                if start <= end:
                    result.update(range(start, end + 1))
                else:
                    raise argparse.ArgumentTypeError(f"Plage d'IDs invalide : {part}")
            else:
                raise argparse.ArgumentTypeError(f"Plage d'IDs invalide : {part}")
        elif part.isdigit():
            result.add(int(part))
        else:
            raise argparse.ArgumentTypeError(f"ID invalide : {part}")
    return result or None


def add_common_pipeline_args(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """Ajoute les arguments communs --mode, --force et --ids à un parser."""
    modes = get_available_modes()
    parser.add_argument(
        "--mode",
        type=str,
        default=modes[0] if modes else "music",
        choices=modes,
        help=f"Mode de jeu. Disponibles : {', '.join(modes)}",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Régénère/retélécharge même si les fichiers locaux existent déjà.",
    )
    parser.add_argument(
        "--ids",
        type=str,
        default=None,
        help="Cible uniquement certains IDs (ex: '42,500' ou '10-20,42').",
    )
    return parser
