import argparse
from datetime import datetime
import os
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (
    CARD_SIZE,
    QR_SIZE_ON_CARD,
    add_common_pipeline_args,
    get_artwork_filepath,
    get_card_filepaths,
    get_qr_filepath,
    parse_ids_arg,
)
from utils import get_paths, load_json

MOIS_FR = {
    1: "janvier", 2: "fevrier", 3: "mars", 4: "avril", 5: "mai", 6: "juin",
    7: "juillet", 8: "aout", 9: "septembre", 10: "octobre", 11: "novembre", 12: "decembre",
}

# Zooms spécifiques à certains titres : fallback si non définis dans db.json
ZOOMS_SPECIFIQUES = {
    ("Take on Me", "a-ha"): {"ratio": 1.15},
    ("Stayin' Alive", "Bee Gees"): {"ratio": 1.15, "y_offset": -38},
    ("Like a Rolling Stone", "Bob Dylan"): {"ratio": 1.28, "y_offset": 30},
    ("Harley Davidson", "Brigitte Bardot"): {"ratio": 1.15},
    ("Blue Suede Shoes", "The Rolling Stones"): {"ratio": 1.15},
    ("Est-ce que tu viens pour les vacances ?", "David et Jonathan"): {"ratio": 1.15},
    ("Il jouait du piano debout", "France Gall"): {"ratio": 1.10},
    ("Conmigo", "Kendji Girac"): {"ratio": 1.10},
    ("Andalouse", "Kendji Girac"): {"ratio": 1.10},
    ("U Can't Touch This", "MC Hammer"): {"ratio": 1.05},
    ("Celebration", "Kool & The Gang"): {"ratio": 1.10},
    ("Nuit sauvage", "Les Avions"): {"ratio": 1.10},
    ("Walk on the Wild Side", "Lou Reed"): {"ratio": 1.10},
    ("Wonderwall", "Oasis"): {"ratio": 1.07},
    ("Counting Stars", "OneRepublic"): {"ratio": 1.10},
    ("L'École est finie", "Sheila"): {"ratio": 1.10},
    ("Bitter Sweet Symphony", "The Verve"): {"ratio": 1.15},
    ("Je veux", "Zaz"): {"ratio": 1.10},
    ("Autobahn", "Kraftwerk"): {"ratio": 1.10},
    ("Derrière le Brouillard", "Grand Corps Malade & Louane"): {"ratio": 1.15},
    ("Steal My Girl", "One Direction"): {"ratio": 1.08},
}


def find_recto(paths: dict, filename: str) -> str:
    base = paths["base"]
    candidates = [
        os.path.join(paths["img"], filename),
        os.path.join(base, "webapp", "img", filename),
        os.path.join(base, "img", filename),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[0]


def main():
    parser = argparse.ArgumentParser(
        description="Génère les cartes recto/verso manquantes (ou forcées) depuis db.json."
    )
    add_common_pipeline_args(parser)
    args = parser.parse_args()

    mode = args.mode
    target_ids = parse_ids_arg(args.ids)
    paths = get_paths(mode)
    base = paths["base"]

    os.makedirs(paths["cartes"], exist_ok=True)

    songs = load_json(paths["db"], default=[])
    if not songs:
        print(f"Base de données vide : {paths['db']}")
        return

    # Sélection idempotente : on génère toute carte dont le recto OU le verso manque
    to_generate = []
    for song in songs:
        if not isinstance(song.get("ID"), (int, float)):
            continue
        song_id = int(song["ID"])
        if target_ids is not None and song_id not in target_ids:
            continue
        recto_out, verso_out = get_card_filepaths(paths, song)
        if args.force or not (os.path.exists(recto_out) and os.path.exists(verso_out)):
            to_generate.append((song, recto_out, verso_out))

    print(f"-> {len(to_generate)} carte(s) à générer (sur {len(songs)} entrées dans db.json).")
    if not to_generate:
        print("✅ Toutes les cartes recto/verso sont déjà à jour.")
        return

    CENTRE_X = CARD_SIZE[0] // 2
    CENTRE_Y = CARD_SIZE[1] // 2

    font_path = os.path.join(base, "fonts", "KeeponTruckin.ttf")
    font_path_title = os.path.join(base, "fonts", "COOPBL.TTF")
    recto_img_path = find_recto(paths, "recto_carteExtrait.png")

    try:
        font_annee = ImageFont.truetype(font_path, size=220)
        font_date = ImageFont.truetype(font_path, size=60)
        font_texte = ImageFont.truetype(font_path_title, size=45)
    except IOError:
        font_annee = ImageFont.load_default(size=200)
        font_date = ImageFont.load_default(size=50)
        font_texte = ImageFont.load_default(size=40)

    try:
        recto_template = Image.open(recto_img_path).convert("RGBA").resize(CARD_SIZE)
    except Exception:
        recto_template = Image.new("RGBA", CARD_SIZE, (255, 255, 255, 255))

    errors = 0
    generated = 0

    for idx, (song, recto_out, verso_out) in enumerate(to_generate, 1):
        song_id = int(song["ID"])
        titre = str(song.get("Titre", f"track_{song_id}"))
        artiste = str(song.get("Artiste", ""))

        qr_path = get_qr_filepath(paths, song)
        pochette_path = get_artwork_filepath(paths, song)

        # Vérifier la présence des deux entrées avant d'écrire quoi que ce soit
        if not os.path.exists(pochette_path):
            print(f"❌ Pochette introuvable pour ID {song_id} ({titre}) : {pochette_path}")
            errors += 1
            continue
        if not os.path.exists(qr_path):
            print(f"❌ QR code introuvable pour ID {song_id} ({titre}) : {qr_path}")
            errors += 1
            continue

        # --- VERSO (construit en premier pour garantir la validité de la pochette) ---
        try:
            pochette = Image.open(pochette_path).convert("RGBA")
        except Exception as e:
            print(f"❌ Pochette illisible pour ID {song_id} ({titre}) : {e}")
            errors += 1
            continue

        target_w, target_h = CARD_SIZE
        img_w, img_h = pochette.size
        ratio = max(target_w / img_w, target_h / img_h)
        y_offset = 0

        zoom_override = song.get("zoom")
        if zoom_override:
            ratio *= float(zoom_override)
            y_offset = int(song.get("y_offset", 0))
        else:
            key = (titre, artiste)
            if key in ZOOMS_SPECIFIQUES:
                spec = ZOOMS_SPECIFIQUES[key]
                ratio *= spec.get("ratio", 1.0)
                y_offset = spec.get("y_offset", 0)

        new_w = int(img_w * ratio)
        new_h = int(img_h * ratio)
        pochette = pochette.resize((new_w, new_h), Image.Resampling.LANCZOS)
        left = (new_w - target_w) // 2
        top = (new_h - target_h) // 2 + y_offset
        verso = pochette.crop((left, top, left + target_w, top + target_h))
        draw = ImageDraw.Draw(verso)

        try:
            date_obj = datetime.strptime(str(song.get("Date_Sortie", ""))[:10], "%Y-%m-%d")
            annee_str = str(date_obj.year)
            jour_mois_str = f"{date_obj.day} {MOIS_FR[date_obj.month]}"
        except Exception:
            annee_str = "????"
            jour_mois_str = ""

        band_thickness = 15
        y_band_top = CENTRE_Y - 250
        y_band_bottom = CENTRE_Y + 90

        blur_box = (0, y_band_top + band_thickness, CARD_SIZE[0], y_band_bottom)
        region = verso.crop(blur_box).filter(ImageFilter.GaussianBlur(radius=3))
        verso.paste(region, blur_box)

        draw.rectangle([(0, y_band_top), (CARD_SIZE[0], y_band_top + band_thickness)], fill="white")
        draw.rectangle([(0, y_band_bottom), (CARD_SIZE[0], y_band_bottom + band_thickness)], fill="white")

        overlay = Image.new("RGBA", CARD_SIZE, (255, 255, 255, 0))
        draw_overlay = ImageDraw.Draw(overlay)
        draw_overlay.rectangle([(0, y_band_top + band_thickness), (CARD_SIZE[0], y_band_bottom)], fill=(255, 255, 255, 30))

        padding = 15
        try:
            bbox_titre = draw.textbbox((CENTRE_X, 720), titre, font=font_texte, anchor="mm")
            draw_overlay.rectangle(
                (bbox_titre[0] - padding, bbox_titre[1] - padding, bbox_titre[2] + padding, bbox_titre[3] + padding),
                fill=(255, 255, 255, 200),
            )
            bbox_artiste = draw.textbbox((CENTRE_X, 780), artiste, font=font_texte, anchor="mm")
            draw_overlay.rectangle(
                (bbox_artiste[0] - padding, bbox_artiste[1] - padding, bbox_artiste[2] + padding, bbox_artiste[3] + padding),
                fill=(255, 255, 255, 200),
            )
        except Exception:
            pass

        verso = Image.alpha_composite(verso, overlay)
        draw = ImageDraw.Draw(verso)

        y_frise = CENTRE_Y - 90
        draw.text((CENTRE_X, y_frise), annee_str, fill="black", font=font_annee, anchor="mm", stroke_width=8, stroke_fill="white")
        draw.text((CENTRE_X, y_frise + 90), jour_mois_str, fill="black", font=font_date, anchor="mt", stroke_width=5, stroke_fill="white")
        draw.text((CENTRE_X, 720), titre, fill="black", font=font_texte, anchor="mm", stroke_width=3, stroke_fill="white")
        draw.text((CENTRE_X, 780), artiste, fill="black", font=font_texte, anchor="mm", stroke_width=3, stroke_fill="white")

        # --- RECTO ---
        recto = recto_template.copy()
        qr_img = Image.open(qr_path).convert("RGBA").resize((QR_SIZE_ON_CARD, QR_SIZE_ON_CARD))
        recto.paste(
            qr_img,
            (CARD_SIZE[0] // 2 - QR_SIZE_ON_CARD // 2, CARD_SIZE[1] // 2 - QR_SIZE_ON_CARD // 2),
            qr_img,
        )

        recto.save(recto_out)
        verso.save(verso_out)
        generated += 1

        if idx % 25 == 0 or idx == len(to_generate):
            print(f"Progression : {idx}/{len(to_generate)} ({generated} générée(s), {errors} erreur(s))")

    if errors:
        print(
            f"\n❌ {errors} carte(s) en erreur (pochette ou QR code manquant). "
            f"Lancez d'abord les scripts 1 et 3 pour le mode '{mode}'."
        )
        sys.exit(1)

    print(f"\n✅ {generated} carte(s) générée(s) avec succès.")


if __name__ == "__main__":
    main()
