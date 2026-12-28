import argparse
from collections import Counter
import os
import random
import re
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


def _normalize_artist(artiste: str) -> str:
    """Extrait l'artiste principal en minuscules (ex. 'Daft Punk ft. Pharrell' -> 'daft punk')."""
    s = str(artiste or "").strip().lower()
    return re.split(r"\s+(?:ft\.?|feat\.?|&|x|vs\.?|with)\s+|,\s*", s)[0].strip()


def _get_decade(date_str: str) -> str:
    y = str(date_str or "")[:4]
    return f"{int(y) // 10 * 10}s" if y.isdigit() else "unknown"


def mix_cards_for_planches(
    card_ids: list,
    songs_by_id: dict,
    cards_per_page: int = CARDS_PER_PAGE,
    seed: int = 42,
) -> list:
    """
    Ordonne une liste d'IDs de cartes (sans jamais modifier les IDs) pour maximiser
    la variété sur chaque planche d'impression et entre cartes consécutives :
      1. Aucun doublon d'artiste sur une même planche + espacement maximal entre titres d'un même artiste.
      2. Variété des genres sur chaque planche + évite deux genres identiques consécutifs.
      3. Variété des décennies sur chaque planche + évite deux décennies identiques consécutives.
      4. Répartition homogène des cartes Piège (au plus 1 par planche).
    Déterministe à seed fixé.
    """
    n = len(card_ids)
    if n <= 1:
        return list(card_ids)

    meta = {}
    for cid in card_ids:
        song = songs_by_id.get(cid, {})
        meta[cid] = {
            "artist": _normalize_artist(song.get("Artiste", f"id_{cid}")),
            "genre": song.get("Genre", -1),
            "decade": _get_decade(song.get("Date_Sortie", "")),
            "piege": str(song.get("Difficulté", "")) == "Piège",
        }

    total_genre = Counter(meta[cid]["genre"] for cid in card_ids)
    total_decade = Counter(meta[cid]["decade"] for cid in card_ids)
    total_artist = Counter(meta[cid]["artist"] for cid in card_ids)
    total_piege = sum(1 for cid in card_ids if meta[cid]["piege"])

    remaining = list(card_ids)
    random.Random(seed).shuffle(remaining)

    ordered = []
    placed_genre = Counter()
    placed_decade = Counter()
    placed_artist = Counter()
    placed_piege = 0
    last_artist_pos = {}

    for pos in range(n):
        sheet_start = (pos // cards_per_page) * cards_per_page
        current_sheet = ordered[sheet_start:]
        sheet_artists = {meta[c]["artist"] for c in current_sheet}
        sheet_genres = Counter(meta[c]["genre"] for c in current_sheet)
        sheet_decades = Counter(meta[c]["decade"] for c in current_sheet)
        sheet_pieges = sum(1 for c in current_sheet if meta[c]["piege"])

        prev_genre = meta[ordered[-1]]["genre"] if ordered else None
        prev_decade = meta[ordered[-1]]["decade"] if ordered else None
        prev_piege = meta[ordered[-1]]["piege"] if ordered else False

        progress = (pos + 1) / n
        best_idx = 0
        best_score = float("inf")

        for idx, cid in enumerate(remaining):
            m = meta[cid]
            a, g, d, p = m["artist"], m["genre"], m["decade"], m["piege"]
            score = 0.0

            # 1. Espacement des artistes (priorité maximale)
            if a in sheet_artists:
                score += 100_000.0
            if a in last_artist_pos:
                dist = pos - last_artist_pos[a]
                ideal_dist = n / max(1, total_artist[a])
                if dist < ideal_dist * 0.7:
                    score += 8000.0 * (1.0 - dist / (ideal_dist * 0.7))
                score += 1500.0 / dist
            artist_deficit = (progress * total_artist[a]) - placed_artist[a]
            score -= artist_deficit * 15.0

            # 2. Diversité et équilibre global des genres
            score += (sheet_genres[g] ** 2) * 80.0
            if g == prev_genre:
                score += 400.0
            genre_deficit = (progress * total_genre[g]) - placed_genre[g]
            score -= genre_deficit * 120.0

            # 3. Diversité et équilibre global des décennies
            score += (sheet_decades[d] ** 2) * 35.0
            if d == prev_decade:
                score += 80.0
            decade_deficit = (progress * total_decade[d]) - placed_decade[d]
            score -= decade_deficit * 35.0

            # 4. Répartition homogène des cartes Piège
            if p:
                if sheet_pieges > 0:
                    score += 600.0
                if prev_piege:
                    score += 300.0
            piege_deficit = (progress * total_piege) - placed_piege
            if p:
                score -= piege_deficit * 60.0
            elif piege_deficit > 1.0:
                score += piege_deficit * 30.0

            if score < best_score:
                best_score = score
                best_idx = idx

        chosen = remaining.pop(best_idx)
        ordered.append(chosen)
        m = meta[chosen]
        placed_genre[m["genre"]] += 1
        placed_decade[m["decade"]] += 1
        placed_artist[m["artist"]] += 1
        if m["piege"]:
            placed_piege += 1
        last_artist_pos[m["artist"]] = pos

    return ordered


def _print_mix_stats(ordered_ids: list, songs_by_id: dict, cards_per_page: int = CARDS_PER_PAGE):
    """Affiche un bilan synthétique de la qualité du mélange généré."""
    if len(ordered_ids) < 2 or not songs_by_id:
        return
    sheets = [ordered_ids[i:i + cards_per_page] for i in range(0, len(ordered_ids), cards_per_page)]
    same_artist_sheets = sum(
        1 for sh in sheets
        if len({_normalize_artist(songs_by_id.get(c, {}).get("Artiste", f"id_{c}")) for c in sh}) < len(sh)
    )
    consec_genre = sum(
        1 for i in range(1, len(ordered_ids))
        if songs_by_id.get(ordered_ids[i], {}).get("Genre") == songs_by_id.get(ordered_ids[i - 1], {}).get("Genre")
    )
    consec_decade = sum(
        1 for i in range(1, len(ordered_ids))
        if _get_decade(songs_by_id.get(ordered_ids[i], {}).get("Date_Sortie", ""))
        == _get_decade(songs_by_id.get(ordered_ids[i - 1], {}).get("Date_Sortie", ""))
    )
    last_a = {}
    min_artist_dist = None
    for i, c in enumerate(ordered_ids):
        a = _normalize_artist(songs_by_id.get(c, {}).get("Artiste", f"id_{c}"))
        if a in last_a:
            d = i - last_a[a]
            min_artist_dist = d if min_artist_dist is None else min(min_artist_dist, d)
        last_a[a] = i

    dist_str = f"{min_artist_dist} cartes (~{min_artist_dist / cards_per_page:.1f} planches)" if min_artist_dist is not None else "aucun doublon"
    print(
        f"🔀 Qualité du mélange ({len(ordered_ids)} cartes / {len(sheets)} planches) : "
        f"doublons artiste/planche={same_artist_sheets}, "
        f"dist. min même artiste={dist_str}, "
        f"genres consécutifs={consec_genre}, "
        f"décennies consécutives={consec_decade}."
    )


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
    parser.add_argument(
        "--reshuffle",
        action="store_true",
        help="Reconstruit entièrement planches_suivi.json et toutes les planches PDF avec un mélange équilibré (sans modifier les IDs des musiques).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Graine déterministe pour le mélange des planches (défaut : 42).",
    )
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

    songs_list = load_json(paths["db"], default=[])
    songs_by_id = {
        int(s["ID"]): s
        for s in songs_list
        if isinstance(s.get("ID"), (int, float))
    }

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

    if args.reshuffle:
        if tracking_data.get("release_packs"):
            print("⚠️  Attention : des release_packs existent déjà dans planches_suivi.json ; réinitialisation des planches uniquement.")
        tracking_data["planches"] = []
        # Nettoyer les anciennes planches PDF avant reconstruction complète
        for old_pdf in os.listdir(planches_dir):
            if old_pdf.startswith("planche_") and old_pdf.endswith(".pdf"):
                os.remove(os.path.join(planches_dir, old_pdf))
        print("🔀 Mode --reshuffle activé : reconstruction complète de toutes les planches avec mélange équilibré.")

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

    # --- Phase 2 : Créer les nouvelles planches pour les nouvelles cartes (mélangées intelligemment) ---
    raw_new_card_ids = sorted([
        cid for cid in cards
        if "recto" in cards[cid]
        and "verso" in cards[cid]
        and cid not in already_placed_ids
        and (target_ids is None or cid in target_ids)
    ])
    new_card_ids = mix_cards_for_planches(raw_new_card_ids, songs_by_id, CARDS_PER_PAGE, seed=args.seed)

    created = 0
    if new_card_ids:
        print(f"-> {len(new_card_ids)} nouvelle(s) carte(s) à placer sur de nouvelles planches.")
        _print_mix_stats(new_card_ids, songs_by_id, CARDS_PER_PAGE)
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
            if created < 5 or (created + 1) % 20 == 0 or i + CARDS_PER_PAGE >= len(new_card_ids):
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
