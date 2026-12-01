import argparse
import os
import sys
import qrcode
from PIL import Image, ImageDraw
from qrcode.image.styledpil import StyledPilImage
from qrcode.image.styles.colormasks import SolidFillColorMask
from qrcode.image.styles.moduledrawers import RoundedModuleDrawer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import COLORS_RGB, add_common_pipeline_args, get_qr_filepath, parse_ids_arg
from utils import get_paths, load_json


def creer_logo_custom(size=500, color=(0, 0, 0)):
    """Crée un logo circulaire avec un triangle play."""
    img = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    center = size // 2
    border_thickness = size // 15
    draw.ellipse([0, 0, size, size], fill=(255, 255, 255, 255))
    margin = border_thickness
    fill_color = color + (255,)
    draw.ellipse([margin, margin, size - margin, size - margin], fill=fill_color)
    triangle_height = size // 2.5
    triangle_width = size // 3
    offset_x = size // 100
    point_haut = (center - triangle_width // 2 + offset_x, center - triangle_height // 2)
    point_bas = (center - triangle_width // 2 + offset_x, center + triangle_height // 2)
    point_pointe = (center + triangle_width // 1.5 + offset_x, center)
    draw.polygon([point_haut, point_bas, point_pointe], fill=(255, 255, 255, 255))
    return img


def main():
    parser = argparse.ArgumentParser(description="Génère les QR Codes manquants (ou forcés) depuis db.json.")
    add_common_pipeline_args(parser)
    args = parser.parse_args()

    mode = args.mode
    target_ids = parse_ids_arg(args.ids)
    paths = get_paths(mode)
    os.makedirs(paths["qrcodes"], exist_ok=True)

    songs = load_json(paths["db"], default=[])
    if not songs:
        print(f"Base de données vide : {paths['db']}")
        return

    # Mapping genre ID (int) → couleur RGB, construit depuis genres.json
    genre_colors_map = {}
    for g in load_json(paths["genres"], default=[]):
        try:
            gid = int(g["id"])
            color_name = g.get("Couleur", "noir")
            genre_colors_map[gid] = COLORS_RGB.get(color_name, COLORS_RGB["noir"])
        except (ValueError, KeyError):
            pass

    # Sélection idempotente : on génère uniquement ce qui manque (sauf --force)
    to_generate = []
    for song in songs:
        if not isinstance(song.get("ID"), (int, float)):
            continue
        song_id = int(song["ID"])
        if target_ids is not None and song_id not in target_ids:
            continue
        qr_path = get_qr_filepath(paths, song)
        if args.force or not os.path.exists(qr_path):
            to_generate.append((song, qr_path))

    print(f"-> {len(to_generate)} QR Code(s) à générer (sur {len(songs)} entrées dans db.json).")
    if not to_generate:
        print("✅ Tous les QR codes sont déjà à jour.")
        return

    errors = 0
    for i, (song, qr_path) in enumerate(to_generate, 1):
        song_id = int(song["ID"])
        try:
            qr = qrcode.QRCode(
                version=None,
                error_correction=qrcode.constants.ERROR_CORRECT_H,
                box_size=10,
                border=1,
            )
            qr.add_data(f"{mode}_{song_id}")
            qr.make(fit=True)

            difficulte = str(song.get("Difficulté", ""))
            if difficulte == "Difficile":
                c_mask = SolidFillColorMask(front_color=(255, 0, 0), back_color=(255, 255, 255))
                logo_color_rgb = COLORS_RGB["noir"]
            else:
                c_mask = SolidFillColorMask(front_color=(0, 0, 0), back_color=(255, 255, 255))
                try:
                    genre_id = int(song.get("Genre", -1))
                    logo_color_rgb = genre_colors_map.get(genre_id, COLORS_RGB["noir"])
                except (ValueError, TypeError):
                    logo_color_rgb = COLORS_RGB["noir"]

            qr_img = qr.make_image(
                image_factory=StyledPilImage,
                module_drawer=RoundedModuleDrawer(),
                color_mask=c_mask,
            ).convert("RGB")

            qr_width, qr_height = qr_img.size
            logo_size = int(qr_width * 0.25)
            logo_img = creer_logo_custom(size=600, color=logo_color_rgb)
            logo_resized = logo_img.resize((logo_size, logo_size), Image.Resampling.LANCZOS)
            pos_x = (qr_width - logo_size) // 2
            pos_y = (qr_height - logo_size) // 2
            qr_img.paste(logo_resized, (pos_x, pos_y), mask=logo_resized)

            qr_img.save(qr_path)

            if i % 50 == 0 or i == len(to_generate):
                print(f"Progression : {i}/{len(to_generate)}")

        except Exception as e:
            errors += 1
            print(f"❌ Erreur sur {song.get('Titre', song_id)} : {e}")

    print(f"\nTerminé ! Les QR codes sont dans '{paths['qrcodes']}'.")
    if errors:
        print(f"❌ {errors} erreur(s) lors de la génération des QR codes.")
        sys.exit(1)


if __name__ == "__main__":
    main()
