from PIL import Image, ImageDraw, ImageFont
import math
import os
import re
from utils import get_mode_arg, get_paths, load_json, safe_resolve_within

# --- Palette & Design System Décibel (Cartes Chance V3 — Bord Perdu & Zoom Print) ---
BG_COLOR = (251, 251, 249)      # Blanc cassé éditorial (#FBFBF9)
INK_DARK = (18, 22, 45)         # Bleu nuit Décibel (#12162D)
INK_MUTED = (90, 98, 122)       # Gris-ardoise pour la phrase d'accroche
INK_FOOTER = (145, 153, 173)    # Gris discret pour le pied de carte

TYPE_STYLES = {
    "bonus": {
        "label": "BONUS",
        "color": (39, 174, 96),     # Vert Émeraude Décibel (#27AE60)
    },
    "malus": {
        "label": "MALUS",
        "color": (231, 76, 60),     # Rouge Corail Décibel (#E74C3C)
    },
    "interaction": {
        "label": "INTERACTION",
        "color": (155, 89, 182),    # Violet Améthyste Décibel (#9B59B6)
    },
}
DEFAULT_TYPE_STYLE = {
    "label": "CHANCE",
    "color": INK_DARK,
}


def blend_color(color, bg, alpha):
    return tuple(int(round(c * alpha + b * (1 - alpha))) for c, b in zip(color, bg))


def load_font(fonts_dir, filename, size, fallback_file="COOPBL.TTF"):
    path = os.path.join(fonts_dir, filename)
    if os.path.exists(path):
        try:
            return ImageFont.truetype(path, size=size)
        except IOError:
            pass
    fallback_path = os.path.join(fonts_dir, fallback_file)
    if os.path.exists(fallback_path):
        try:
            return ImageFont.truetype(fallback_path, size=size)
        except IOError:
            pass
    return ImageFont.load_default(size=size)


def get_fitted_title_font(draw, text, fonts_dir, base_size, max_width, min_size=46):
    size = base_size
    while size >= min_size:
        font = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
        size -= 2
    return load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", min_size)


def prepare_icon(logo_path, target_size, max_w=None, max_h=None):
    """Rend le fond blanc transparent, recadre l'icône et normalise sa superficie visuelle (W×H ≈ constante)."""
    img = Image.open(logo_path).convert("RGBA")
    pixels = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = pixels[x, y]
            dist = max(255 - r, 255 - g, 255 - b)
            if dist <= 12:
                pixels[x, y] = (r, g, b, 0)
            elif dist < 42:
                new_a = int((dist - 12) / 30.0 * a)
                pixels[x, y] = (r, g, b, new_a)

    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)

    cw, ch = img.size
    if cw == 0 or ch == 0:
        return img

    max_w = max_w or target_size
    max_h = max_h or target_size
    target_area = float(target_size * target_size)
    scale_factor = math.sqrt(target_area / float(cw * ch))
    scale_factor = min(scale_factor, max_w / float(cw), max_h / float(ch))

    new_w = max(1, int(round(cw * scale_factor)))
    new_h = max(1, int(round(ch * scale_factor)))
    return img.resize((new_w, new_h), Image.Resampling.LANCZOS)


def normalize_french_punctuation(text):
    """Remplace les espaces avant ? ! : ; par une espace fine insécable pour éviter les ponctuations orphelines."""
    return re.sub(r"\s+([?!:;])", "\u202f\\1", text)


def split_hook_and_rule(desc):
    cleaned = normalize_french_punctuation(desc.strip())
    m = re.match(r"^(.+?[\?\!…\.])\s+(.+)$", cleaned)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return "", cleaned


def draw_spaced_text_centered(draw, text, font, cx, y, fill, tracking=4):
    chars = list(text)
    widths = [
        draw.textbbox((0, 0), ch, font=font)[2] - draw.textbbox((0, 0), ch, font=font)[0]
        for ch in chars
    ]
    total_w = sum(widths) + tracking * max(0, len(chars) - 1)
    x = cx - total_w / 2
    for ch, w in zip(chars, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        x += w + tracking


def measure_text_width(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0]


def wrap_text_balanced(draw, text, font, max_width):
    """Découpe le texte en lignes équilibrées (style CSS text-wrap: balance) pour éviter tout mot orphelin."""
    words = text.split(" ")
    n = len(words)
    if n <= 1:
        return text

    def line_width(i, j):
        return measure_text_width(draw, " ".join(words[i:j]), font)

    # 1. Nombre minimal de lignes nécessaires
    min_lines = 1
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        if measure_text_width(draw, test, font) <= max_width or not cur:
            cur = test
        else:
            min_lines += 1
            cur = w

    if min_lines == 1:
        return text

    # 2. Répartition optimale pour homogénéiser la largeur des lignes sans mot orphelin
    total_w = line_width(0, n)
    target_w = total_w / min_lines

    INF = float("inf")
    dp = [[(INF, -1)] * (n + 1) for _ in range(min_lines + 1)]
    dp[0][0] = (0.0, -1)

    for k in range(1, min_lines + 1):
        for j in range(k, n + 1):
            best_cost = INF
            best_i = -1
            for i in range(k - 1, j):
                prev_cost = dp[k - 1][i][0]
                if prev_cost == INF:
                    continue
                lw = line_width(i, j)
                if lw > max_width and (j - i) > 1:
                    continue
                orphan_penalty = 200000.0 if (j - i == 1 and n >= 3) else 0.0
                diff = lw - target_w
                cost = prev_cost + (diff * diff) + orphan_penalty
                if cost < best_cost:
                    best_cost = cost
                    best_i = i
            dp[k][j] = (best_cost, best_i)

    if dp[min_lines][n][0] == INF:
        lines, cur = [], ""
        for w in words:
            test = f"{cur} {w}".strip()
            if measure_text_width(draw, test, font) <= max_width or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return "\n".join(lines)

    lines = []
    idx = n
    for k in range(min_lines, 0, -1):
        prev_idx = dp[k][idx][1]
        lines.append(" ".join(words[prev_idx:idx]))
        idx = prev_idx
    lines.reverse()
    return "\n".join(lines)


def compute_text_block_metrics(font, text, spacing):
    """Calcule la hauteur d'un bloc de texte à partir des métriques fixes de la police (indépendant des jambages g/p/y et accents)."""
    lines = text.split("\n") if text else []
    n = len(lines)
    if n == 0:
        return [], 0, 0, 0
    ascent, descent = font.getmetrics()
    line_h = ascent + descent
    step = line_h + spacing
    total_h = n * line_h + max(0, n - 1) * spacing
    return lines, total_h, ascent, step


def draw_lines_by_baseline(draw, cx, top_y, lines, font, ascent, step, fill):
    """Dessine chaque ligne sur une ligne de base (baseline) strictement régulière."""
    for idx, line in enumerate(lines):
        baseline_y = top_y + ascent + idx * step
        draw.text((cx, baseline_y), line, font=font, fill=fill, anchor="ms")


def fit_description_fonts(draw, hook, rule, fonts_dir, max_text_w, max_box_h, scale):
    """Choisit la taille entre-deux optimale (~10,6 pt règle / ~8,9 pt accroche à 300 DPI)
    en garantissant strictement : accroche <= 1 ligne et règle <= 3 lignes."""
    S = scale

    # 1. Accroche (gris italique) : strictement 1 ligne max
    hook_sizes = [37, 35, 33, 31, 29]
    hook_font = load_font(fonts_dir, "PlusJakartaSans-Italic.ttf", hook_sizes[-1] * S)
    hook_lines, hook_h, hook_asc, hook_step = [], 0, 0, 0
    if hook:
        for h_sz in hook_sizes:
            cand_font = load_font(fonts_dir, "PlusJakartaSans-Italic.ttf", h_sz * S)
            wrapped = wrap_text_balanced(draw, hook, cand_font, max_text_w)
            lines, h_tot, asc, step = compute_text_block_metrics(cand_font, wrapped, 7 * S)
            hook_font, hook_lines, hook_h, hook_asc, hook_step = cand_font, lines, h_tot, asc, step
            if len(lines) <= 1:
                break

    # 2. Règle d'action (gras foncé) : strictement 3 lignes max + tient dans le cartouche
    rule_candidates = [
        (44, 10, 22),   # Optimal entre-deux : ~10.6pt règle
        (42, 9, 20),    # ~10.1pt règle
        (40, 8, 18),    # ~9.6pt règle
        (38, 8, 16),
        (36, 7, 14),
    ]
    for r_sz, r_sp, gap in rule_candidates:
        rule_font = load_font(fonts_dir, "PlusJakartaSans-SemiBold.ttf", r_sz * S)
        rule_wrapped = wrap_text_balanced(draw, rule, rule_font, max_text_w)
        rule_lines, rule_h, rule_asc, rule_step = compute_text_block_metrics(rule_font, rule_wrapped, r_sp * S)
        effective_gap = gap * S if hook_lines else 0
        total_h = hook_h + effective_gap + rule_h
        if len(rule_lines) <= 3 and total_h <= max_box_h:
            return (
                hook_font, rule_font,
                hook_lines, rule_lines,
                hook_h, rule_h,
                hook_asc, hook_step,
                rule_asc, rule_step,
                effective_gap,
            )

    return (
        hook_font, rule_font,
        hook_lines, rule_lines,
        hook_h, rule_h,
        hook_asc, hook_step,
        rule_asc, rule_step,
        effective_gap,
    )


def render_chance_verso(card, fonts_dir, logos_dir, card_w=803, card_h=1092, scale=2):
    """Génère le verso V3 (bandeau supérieur plein bord perdu, éléments agrandis, supersampling x2)."""
    W = card_w * scale
    H = card_h * scale
    S = scale

    cid = card["id"]
    titre = card["titre"]
    desc = card["description"]
    logo_file = card.get("logo", "")
    card_type = str(card.get("type", "")).strip().lower()
    style = TYPE_STYLES.get(card_type, DEFAULT_TYPE_STYLE)
    accent = style["color"]
    label = style["label"]

    img = Image.new("RGB", (W, H), BG_COLOR)
    draw = ImageDraw.Draw(img)

    # Polices zoomées pour un confort maximal en jeu sur table (format 68×92,5 mm)
    badge_font = load_font(fonts_dir, "PlusJakartaSans-Bold.ttf", 29 * S)
    title_font = get_fitted_title_font(draw, titre, fonts_dir, 68 * S, max_width=708 * S, min_size=48 * S)
    footer_font = load_font(fonts_dir, "PlusJakartaSans-Bold.ttf", 22 * S)

    # 1. Bandeau supérieur plein bord perdu (zéro cadre latéral -> tolérance maximale à la découpe)
    draw.rectangle([0, 0, W, 38 * S], fill=accent)

    # 2. Pastille de catégorie (BONUS / MALUS / INTERACTION)
    pill_w = (348 if label == "INTERACTION" else 274) * S
    pill_h = 54 * S
    px0 = (W - pill_w) / 2
    py0 = 64 * S
    draw.rounded_rectangle(
        [px0, py0, px0 + pill_w, py0 + pill_h],
        radius=pill_h / 2,
        fill=accent,
    )
    bbox_b = draw.textbbox((0, 0), label, font=badge_font)
    bh = bbox_b[3] - bbox_b[1]
    draw_spaced_text_centered(
        draw,
        label,
        badge_font,
        W / 2,
        py0 + (pill_h - bh) / 2 - bbox_b[1],
        "white",
        tracking=4 * S,
    )

    # 3. Titre aligné sur une ligne de base fixe + barre d'accent à hauteur 100 % fixe sur les 24 cartes
    title_baseline_y = 198 * S
    draw.text((W / 2, title_baseline_y), titre, font=title_font, fill=INK_DARK, anchor="ms")

    bar_w, bar_h = 84 * S, 7 * S
    bar_y = 226 * S
    draw.rounded_rectangle(
        [(W - bar_w) / 2, bar_y, (W + bar_w) / 2, bar_y + bar_h],
        radius=4 * S,
        fill=accent,
    )

    # 4. Icône centrée directement sur le fond éditorial (sans bulle/médaillon pour un rendu moins « Canva »)
    cx, cy = W // 2, 440 * S

    if logo_file:
        logo_path = safe_resolve_within(logos_dir, logo_file)
        if logo_path and os.path.exists(logo_path):
            try:
                icon = prepare_icon(logo_path, target_size=310 * S, max_w=460 * S, max_h=335 * S)
                ix = cx - icon.width // 2
                iy = cy - icon.height // 2
                img.paste(icon, (ix, iy), icon)
            except Exception as e:
                print(f"Erreur avec le logo {logo_file}: {e}")
        else:
            print(f"Attention: logo {logo_file} introuvable.")

    # 5. Cartouche règle équilibré (accroche 1 ligne max + règle 3 lignes max)
    box_x0, box_y0, box_x1, box_y1 = 36 * S, 652 * S, W - 36 * S, 1008 * S
    draw.rounded_rectangle(
        [box_x0, box_y0, box_x1, box_y1],
        radius=26 * S,
        fill=blend_color(accent, BG_COLOR, 0.07),
        outline=blend_color(accent, BG_COLOR, 0.19),
        width=2 * S,
    )

    hook, rule = split_hook_and_rule(desc)
    max_text_w = (box_x1 - box_x0) - 44 * S
    max_box_h = (box_y1 - box_y0) - 36 * S

    (
        hook_font, rule_font,
        hook_lines, rule_lines,
        hook_h, rule_h,
        hook_asc, hook_step,
        rule_asc, rule_step,
        gap,
    ) = fit_description_fonts(draw, hook, rule, fonts_dir, max_text_w, max_box_h, S)

    total_text_h = hook_h + gap + rule_h
    start_y = box_y0 + ((box_y1 - box_y0) - total_text_h) / 2

    if hook_lines:
        draw_lines_by_baseline(draw, W / 2, start_y, hook_lines, hook_font, hook_asc, hook_step, INK_MUTED)
        start_y += hook_h + gap

    draw_lines_by_baseline(draw, W / 2, start_y, rule_lines, rule_font, rule_asc, rule_step, INK_DARK)

    # 6. Pied de carte éditorial discret
    footer_text = f"DÉCIBEL  •  {cid:02d}"
    draw_spaced_text_centered(draw, footer_text, footer_font, W / 2, 1026 * S, INK_FOOTER, tracking=3 * S)

    if scale > 1:
        img = img.resize((card_w, card_h), Image.Resampling.LANCZOS)
    return img


def generate_versos(paths, default_copies=2):
    db_path = paths["db_chances"]
    cartes_dir = paths["cartes_chances"]
    logos_dir = os.path.join(paths["img"], "logos_cartesChances")
    fonts_dir = os.path.join(paths["base"], "fonts")

    os.makedirs(cartes_dir, exist_ok=True)
    cards_data = load_json(db_path, default=[])

    if not cards_data:
        print(f"Aucune donnée dans {db_path}.")
        return []

    generated_entries = []
    print("-> Génération des versos des Cartes Chances (V3 bord perdu & zoom print)...")
    for card in cards_data:
        cid = card["id"]
        copies = int(card.get("exemplaires", default_copies))
        card_type = str(card.get("type", "")).strip().lower()
        accent = TYPE_STYLES.get(card_type, DEFAULT_TYPE_STYLE)["color"]

        img = render_chance_verso(card, fonts_dir, logos_dir)

        out_filename = f"verso_chance_{cid:03d}.png"
        out_path = os.path.join(cartes_dir, out_filename)
        img.save(out_path)

        for _ in range(max(0, copies)):
            generated_entries.append((out_path, accent))

    print(f"✅ {len(cards_data)} cartes chances uniques générées ({len(generated_entries)} cartes totales dans le paquet).")
    return generated_entries


def draw_crop_marks(
    draw,
    x_positions,
    y_positions,
    width,
    height,
    margin_x,
    margin_y,
    gap=26,
    inner_x_gaps=(),
    inner_y_gaps=(),
):
    """Dessine des traits de coupe dans les marges extérieures et entre les cartes, sans jamais toucher le fond perdu."""
    color = (170, 170, 170)  # Gris clair
    for x in x_positions:
        draw.line([(x, 0), (x, margin_y - gap)], fill=color, width=2)
        draw.line([(x, height), (x, height - margin_y + gap)], fill=color, width=2)
        for y0, y1 in inner_y_gaps:
            if y1 > y0:
                draw.line([(x, y0), (x, y1)], fill=color, width=2)
    for y in y_positions:
        draw.line([(0, y), (margin_x - gap, y)], fill=color, width=2)
        draw.line([(width, y), (width - margin_x + gap, y)], fill=color, width=2)
        for x0, x1 in inner_x_gaps:
            if x1 > x0:
                draw.line([(x0, y), (x1, y)], fill=color, width=2)


def generate_planches(paths, verso_entries):
    if not verso_entries:
        return

    planches_dir = paths["planches_chances"]
    os.makedirs(planches_dir, exist_ok=True)

    A4_WIDTH = 3508  # Format Paysage 300 DPI
    A4_HEIGHT = 2480
    CARD_W = 803
    CARD_H = 1092
    CARDS_PER_ROW = 4
    CARDS_PER_COL = 2
    CARDS_PER_PAGE = CARDS_PER_ROW * CARDS_PER_COL

    DPI = 300
    MM_TO_PX = DPI / 25.4
    SPACING = int(5 * MM_TO_PX)
    BLEED = int(1 * MM_TO_PX)
    BORDER_OUT_RECTO = int(3 * MM_TO_PX)   # 3 mm de fond perdu côté recto noir (absorbe le décalage recto/verso)
    BORDER_OUT_VERSO = int(1 * MM_TO_PX)   # 1 mm supplémentaire côté verso (+1 mm de rogne = 2 mm au-delà du trait de coupe)
    CROP_MARK_GAP = BORDER_OUT_VERSO + 16  # Espace propre entre le fond perdu et les traits de coupe extérieurs
    INNER_CROP_GAP = BORDER_OUT_VERSO + 5  # Espace propre entre le fond perdu verso et les traits de coupe intérieurs

    TOTAL_W = (CARDS_PER_ROW * CARD_W) + (CARDS_PER_ROW - 1) * SPACING
    TOTAL_H = (CARDS_PER_COL * CARD_H) + (CARDS_PER_COL - 1) * SPACING
    MARGIN_X = (A4_WIDTH - TOTAL_W) // 2
    MARGIN_Y = (A4_HEIGHT - TOTAL_H) // 2

    inner_x_gaps = [
        (
            MARGIN_X + col * (CARD_W + SPACING) + CARD_W + INNER_CROP_GAP,
            MARGIN_X + (col + 1) * (CARD_W + SPACING) - INNER_CROP_GAP,
        )
        for col in range(CARDS_PER_ROW - 1)
    ]
    inner_y_gaps = [
        (
            MARGIN_Y + row * (CARD_H + SPACING) + CARD_H + INNER_CROP_GAP,
            MARGIN_Y + (row + 1) * (CARD_H + SPACING) - INNER_CROP_GAP,
        )
        for row in range(CARDS_PER_COL - 1)
    ]

    # Chargement du recto commun
    recto_path = os.path.join(paths["img"], "recto_carteChance.png")
    if not os.path.exists(recto_path):
        print(f"Erreur : Recto introuvable à {recto_path}")
        return

    recto_img_orig = Image.open(recto_path).convert("RGB")
    recto_img = recto_img_orig.resize((CARD_W, CARD_H), Image.Resampling.LANCZOS)

    # Couleur de fond pour le bleed du recto (échantillonnée)
    bg_color_recto = recto_img_orig.getpixel((10, 10))

    print("-> Génération des planches...")
    planche_counter = 1

    for i in range(0, len(verso_entries), CARDS_PER_PAGE):
        chunk = verso_entries[i:i + CARDS_PER_PAGE]
        planche_name = f"planche_chances_{planche_counter:03d}.pdf"

        # --- PAGE RECTO ---
        page_recto = Image.new("RGB", (A4_WIDTH, A4_HEIGHT), "white")
        draw_r = ImageDraw.Draw(page_recto)

        for pos in range(len(chunk)):
            col = pos % CARDS_PER_ROW
            row = pos // CARDS_PER_ROW
            x = MARGIN_X + col * (CARD_W + SPACING)
            y = MARGIN_Y + row * (CARD_H + SPACING)

            draw_r.rectangle(
                [x - BORDER_OUT_RECTO, y - BORDER_OUT_RECTO, x + CARD_W + BORDER_OUT_RECTO, y + CARD_H + BORDER_OUT_RECTO],
                fill=bg_color_recto,
            )
            page_recto.paste(recto_img, (x, y))

        # --- PAGE VERSO ---
        page_verso = Image.new("RGB", (A4_WIDTH, A4_HEIGHT), "white")
        draw_v = ImageDraw.Draw(page_verso)

        x_cuts = []
        y_cuts = []

        for pos, (v_path, accent_color) in enumerate(chunk):
            v_img = Image.open(v_path).resize((CARD_W, CARD_H), Image.Resampling.LANCZOS)

            # Miroir horizontal pour l'alignement recto/verso
            col_recto = pos % CARDS_PER_ROW
            row_recto = pos // CARDS_PER_ROW
            col_verso = (CARDS_PER_ROW - 1) - col_recto

            x = MARGIN_X + col_verso * (CARD_W + SPACING)
            y = MARGIN_Y + row_recto * (CARD_H + SPACING)

            # Fond perdu fin (bleed verso) : 2 mm au total au-delà du trait de coupe, sans empiéter sur les repères
            draw_v.rectangle(
                [x - BORDER_OUT_VERSO, y - BORDER_OUT_VERSO, x + CARD_W + BORDER_OUT_VERSO, y + CARD_H + BORDER_OUT_VERSO],
                fill=BG_COLOR,
            )
            draw_v.rectangle(
                [x - BORDER_OUT_VERSO, y - BORDER_OUT_VERSO, x + CARD_W + BORDER_OUT_VERSO, y + 38],
                fill=accent_color,
            )
            page_verso.paste(v_img, (x, y))

            x_cuts.extend([x + BLEED, x + CARD_W - BLEED])
            y_cuts.extend([y + BLEED, y + CARD_H - BLEED])

        draw_crop_marks(
            draw_v,
            sorted(list(set(x_cuts))),
            sorted(list(set(y_cuts))),
            A4_WIDTH,
            A4_HEIGHT,
            MARGIN_X,
            MARGIN_Y,
            gap=CROP_MARK_GAP,
            inner_x_gaps=inner_x_gaps,
            inner_y_gaps=inner_y_gaps,
        )

        output_pdf = os.path.join(planches_dir, planche_name)
        page_recto.save(output_pdf, save_all=True, append_images=[page_verso], resolution=300)

        print(f"  ✅ Planche {planche_counter} générée ({len(chunk)} cartes) -> {planche_name}")
        planche_counter += 1


def main():
    mode = get_mode_arg()
    paths = get_paths(mode)

    DEFAULT_COPIES = 2
    verso_entries = generate_versos(paths, default_copies=DEFAULT_COPIES)
    generate_planches(paths, verso_entries)

    print("\n🎉 Terminé ! Les planches de cartes chances sont prêtes.")


if __name__ == "__main__":
    main()
