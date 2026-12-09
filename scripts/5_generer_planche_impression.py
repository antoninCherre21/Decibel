import argparse
import os
import sys
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (
    A4_HEIGHT,
    A4_WIDTH,
    BLEED_MM,
    BORDER_OUT_MM,
    CARD_SIZE,
    CARDS_PER_COL,
    CARDS_PER_PAGE,
    CARDS_PER_ROW,
    DPI,
    MM_TO_PX,
    SPACING_MM,
    add_common_pipeline_args,
    parse_ids_arg,
)
from utils import get_paths, load_json, save_json


def render_planche_pdf(chunk: list, cards: dict, output_pdf: str):
    """Génère un PDF A4 recto/verso de 1 à 6 cartes avec traits de coupe et fond perdu."""
    card_px = CARD_SIZE[0]
    spacing = int(SPACING_MM * MM_TO_PX)
    bleed = int(BLEED_MM * MM_TO_PX)
    border_out = int(BORDER_OUT_MM * MM_TO_PX)

    total_w = (CARDS_PER_ROW * card_px) + (CARDS_PER_ROW - 1) * spacing
    total_h = (CARDS_PER_COL * card_px) + (CARDS_PER_COL - 1) * spacing
    margin_x = (A4_WIDTH - total_w) // 2
    margin_y = (A4_HEIGHT - total_h) // 2

    inner_crop_gap = 12  # ~1 mm de blanc entre le bord de la carte et le trait de coupe intérieur
    inner_x_gaps = [
        (
            margin_x + col * (card_px + spacing) + card_px + inner_crop_gap,
            margin_x + (col + 1) * (card_px + spacing) - inner_crop_gap,
        )
        for col in range(CARDS_PER_ROW - 1)
    ]
    inner_y_gaps = [
        (
            margin_y + row * (card_px + spacing) + card_px + inner_crop_gap,
            margin_y + (row + 1) * (card_px + spacing) - inner_crop_gap,
        )
        for row in range(CARDS_PER_COL - 1)
    ]

    def draw_crop_marks(draw, x_positions, y_positions):
        color = (180, 180, 180)
        for x in x_positions:
            draw.line([(x, 0), (x, margin_y - 20)], fill=color, width=2)
            draw.line([(x, A4_HEIGHT), (x, A4_HEIGHT - margin_y + 20)], fill=color, width=2)
            for y0, y1 in inner_y_gaps:
                if y1 > y0:
                    draw.line([(x, y0), (x, y1)], fill=color, width=2)
        for y in y_positions:
            draw.line([(0, y), (margin_x - 20, y)], fill=color, width=2)
            draw.line([(A4_WIDTH, y), (A4_WIDTH - margin_x + 20, y)], fill=color, width=2)
            for x0, x1 in inner_x_gaps:
                if x1 > x0:
                    draw.line([(x0, y), (x1, y)], fill=color, width=2)

    # Échantillonner la couleur de fond du premier recto pour le fond perdu
    bg_color = (18, 22, 45)
    try:
        sample_img = Image.open(cards[chunk[0]]["recto"]).convert("RGB")
        bg_color = sample_img.getpixel((10, 10))
    except Exception:
        pass

    page_recto = Image.new("RGB", (A4_WIDTH, A4_HEIGHT), "white")
    draw_r = ImageDraw.Draw(page_recto)

    for pos, cid in enumerate(chunk):
        img = Image.open(cards[cid]["recto"]).resize((card_px, card_px))
        col = pos % CARDS_PER_ROW
        row = pos // CARDS_PER_ROW
        x = margin_x + col * (card_px + spacing)
        y = margin_y + row * (card_px + spacing)

        draw_r.rectangle(
            [x - border_out, y - border_out, x + card_px + border_out, y + card_px + border_out],
            fill=bg_color,
        )
        page_recto.paste(img, (x, y))

    page_verso = Image.new("RGB", (A4_WIDTH, A4_HEIGHT), "white")
    draw_v = ImageDraw.Draw(page_verso)

    x_cuts = []
    y_cuts = []

    for pos, cid in enumerate(chunk):
        img = Image.open(cards[cid]["verso"]).resize((card_px, card_px))
        col_recto = pos % CARDS_PER_ROW
        row_recto = pos // CARDS_PER_ROW
        col_verso = (CARDS_PER_ROW - 1) - col_recto

        x = margin_x + col_verso * (card_px + spacing)
        y = margin_y + row_recto * (card_px + spacing)
        page_verso.paste(img, (x, y))

        x_cuts.extend([x + bleed, x + card_px - bleed])
        y_cuts.extend([y + bleed, y + card_px - bleed])

    draw_crop_marks(draw_v, sorted(set(x_cuts)), sorted(set(y_cuts)))
    page_recto.save(output_pdf, save_all=True, append_images=[page_verso], resolution=DPI)


def generate_pdf():
    parser = argparse.ArgumentParser(
        description="Génère les planches PDF manquantes et les nouvelles planches d'impression."
    )
    add_common_pipeline_args(parser)
    args = parser.parse_args()

    mode = args.mode
    target_ids = parse_ids_arg(args.ids)
    paths = get_paths(mode)
    input_dir = paths["cartes"]
    planches_dir = paths["planches_extraits"]
    tracking_file = paths["planches_suivi"]

    os.makedirs(planches_dir, exist_ok=True)

    if not os.path.exists(input_dir):
        print(f"❌ Erreur : Le dossier {input_dir} n'existe pas.")
        sys.exit(1)

    # Indexer toutes les cartes recto/verso présentes sur disque
    cards = {}
    for f in sorted(os.listdir(input_dir)):
        if not f.endswith(".png"):
            continue
        parts = f.split("_")
        if len(parts) >= 3:
            try:
                card_id = int(parts[0])
                type_face = parts[1]
                cards.setdefault(card_id, {})[type_face] = os.path.join(input_dir, f)
            except ValueError:
                pass

    tracking_data = load_json(tracking_file, default={"planches": [], "release_packs": []})
    tracking_data.setdefault("planches", [])
    tracking_data.setdefault("release_packs", [])

    already_placed_ids = set()
    for planche in tracking_data["planches"]:
        already_placed_ids.update(planche.get("card_ids", []))

    # --- Phase 1 : Régénérer les planches déjà suivies si le PDF manque (ou --force / --ids) ---
    regenerated = 0
    missing_card_errors = 0

    for planche in tracking_data["planches"]:
        chunk = planche.get("card_ids", [])
        pdf_name = planche["fichier"]
        output_pdf = os.path.join(planches_dir, pdf_name)

        needs_regen = (
            args.force
            or not os.path.exists(output_pdf)
            or (target_ids is not None and any(cid in target_ids for cid in chunk))
        )
        if not needs_regen:
            continue

        missing = [cid for cid in chunk if not ("recto" in cards.get(cid, {}) and "verso" in cards.get(cid, {}))]
        if missing:
            print(f"❌ Impossible de régénérer {pdf_name} : cartes recto/verso manquantes pour IDs {missing}")
            missing_card_errors += 1
            continue

        render_planche_pdf(chunk, cards, output_pdf)
        regenerated += 1
        if regenerated % 15 == 0:
            print(f"   🔄 {regenerated} planche(s) existante(s) régénérée(s)...")

    if regenerated:
        print(f"✅ {regenerated} planche(s) existante(s) régénérée(s) depuis planches_suivi.json.")

    # --- Phase 2 : Créer les nouvelles planches pour les nouvelles cartes ---
    new_card_ids = sorted([
        cid for cid in cards
        if "recto" in cards[cid]
        and "verso" in cards[cid]
        and cid not in already_placed_ids
        and (target_ids is None or cid in target_ids)
    ])

    created = 0
    if new_card_ids:
        print(f"-> {len(new_card_ids)} nouvelle(s) carte(s) à placer sur de nouvelles planches.")
        planche_counter = max((p.get("planche", 0) for p in tracking_data["planches"]), default=0) + 1

        for i in range(0, len(new_card_ids), CARDS_PER_PAGE):
            chunk = new_card_ids[i:i + CARDS_PER_PAGE]
            planche_name_base = f"planche_{planche_counter:03d}"
            output_pdf = os.path.join(planches_dir, f"{planche_name_base}.pdf")

            render_planche_pdf(chunk, cards, output_pdf)
            tracking_data["planches"].append({
                "planche": planche_counter,
                "fichier": f"{planche_name_base}.pdf",
                "card_ids": chunk,
            })
            print(f"  ✅ Nouvelle planche {planche_counter} générée ({len(chunk)} cartes) -> {planche_name_base}.pdf")
            planche_counter += 1
            created += 1

        save_json(tracking_data, tracking_file)

    if missing_card_errors:
        print(f"\n❌ {missing_card_errors} planche(s) n'ont pas pu être générées (cartes manquantes).")
        sys.exit(1)

    if not regenerated and not created:
        print("✅ Toutes les planches PDF sont déjà présentes et à jour.")
    else:
        print(f"\n🎉 Terminé ! ({regenerated} régénérée(s), {created} nouvelle(s)) -> '{planches_dir}'.")


if __name__ == "__main__":
    generate_pdf()
