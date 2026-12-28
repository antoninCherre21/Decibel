#!/usr/bin/env python3
"""
generer_tickets.py — Génère les Tickets Bonus Décibel (recto universel, versos collectors)
et les planches d'impression A4 recto/verso à 300 DPI avec fond perdu et traits de coupe.

Workflow hybride :
  - Chaque modèle de ticket est défini dans `modes/<mode>/db_tickets.json`.
  - Déposez vos illustrations dans `modes/<mode>/img/Tickets/illustrations/` :
      * mode_image = "illustration" : l'image est intégrée automatiquement dans le gabarit
        officiel du ticket (cadre à encoches optiques, perforation, talon DECIBEL + badge + N°).
      * mode_image = "complet"      : l'image déjà finalisée est recadrée proprement au format
        ticket (70 × 35 mm) et placée directement sur les planches A4.
  - Si une illustration n'est pas encore créée, un aperçu maquette élégant est généré pour
    permettre de tester l'alignement et l'impression dès maintenant.

Exemples :
    python scripts/generer_tickets.py --mode music
    python scripts/generer_tickets.py --mode music --no-serial
    python scripts/generer_tickets.py --mode music --skip-planches
"""

import argparse
from collections import deque
import math
import os
import sys
from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import get_available_modes, get_paths, load_json, safe_resolve_within


# ─── Constantes physiques d'impression (300 DPI) ─────────────────────────
DPI = 300
MM_TO_PX = DPI / 25.4

# Format fini d'un ticket : 80 × 40 mm (ratio 2:1, coupé 78 × 38 mm = demi-carte Extrait)
TICKET_W_MM = 80.0
TICKET_H_MM = 40.0
TICKET_W = int(round(TICKET_W_MM * MM_TO_PX))  # 945 px
TICKET_H = int(round(TICKET_H_MM * MM_TO_PX))  # 472 px

# Planche A4 Paysage (297 × 210 mm) : 3 colonnes × 4 lignes = 12 tickets / page
A4_WIDTH = 3508
A4_HEIGHT = 2480
TICKETS_PER_ROW = 3
TICKETS_PER_COL = 4
TICKETS_PER_PAGE = TICKETS_PER_ROW * TICKETS_PER_COL

SPACING_MM = 7.0           # Espace entre tickets pour absorber les fonds perdus sans chevauchement
BLEED_MM = 1.0             # Rogne de sécurité interne (1 mm de chaque côté du trait de coupe)
BORDER_OUT_RECTO_MM = 3.0  # 3 mm de fond perdu noir côté recto (absorbe le décalage recto/verso)
BORDER_OUT_VERSO_MM = 1.5  # 1,5 mm de fond perdu externe côté verso

# Palette Décibel
VINYL_BLACK = (0, 0, 0)         # Noir profond pur (identique aux cartes Extraits & Chance)
PURE_WHITE = (255, 255, 255)    # Blanc profond pur (contraste maximal à l'impression)
NAVY_DARK = (18, 22, 45)
GOLD_MAIN = (212, 175, 55)
GOLD_LIGHT = (238, 210, 125)
OFF_WHITE = (251, 251, 249)
TEXT_MUTED_DARK = (161, 161, 166)
TEXT_MUTED_LIGHT = (90, 98, 122)

RECTO_STUB_RATIO = 0.745
# Au verso, le talon passe à gauche pour tomber strictement dos-à-dos avec celui du recto (retournement gauche ↔ droite)
VERSO_STUB_RATIO = round(1.0 - RECTO_STUB_RATIO, 3)  # 0.255 -> pointillés alignés au millimètre près !


# ─── Utilitaires couleurs & polices ──────────────────────────────────────

def hex_to_rgb(hex_color, default=(18, 22, 45)):
    if not hex_color or not isinstance(hex_color, str):
        return default
    h = hex_color.strip().lstrip("#")
    if len(h) == 6:
        try:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return default
    return default


def blend(c1, c2, alpha):
    return tuple(int(round(a * alpha + b * (1.0 - alpha))) for a, b in zip(c1, c2))


def lighten_for_dark_bg(rgb, amount=0.24):
    """Éclaircit légèrement une couleur d'accent sombre pour qu'elle reste lisible sur fond noir."""
    r, g, b = rgb
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    if lum < 145:
        factor = min(0.52, amount + (145 - lum) / 380.0)
        return blend((255, 255, 255), rgb, factor)
    return rgb


def load_font(fonts_dir, filename, size, fallback="COOPBL.TTF"):
    for name in (filename, fallback):
        path = os.path.join(fonts_dir, name)
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except IOError:
                pass
    return ImageFont.load_default(size=size)


def measure_text(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def draw_spaced_centered(draw, text, font, cx, y, fill, tracking=4):
    chars = list(text)
    if not chars:
        return
    widths = [measure_text(draw, ch, font)[0] for ch in chars]
    total_w = sum(widths) + tracking * max(0, len(chars) - 1)
    x = cx - total_w / 2.0
    for ch, w in zip(chars, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        x += w + tracking


def draw_rotated_text(canvas, text, font, cx, cy, fill, angle=90, tracking=3):
    """Dessine un texte centré et pivoté (angle en degrés, anti-horaire) sur canvas RGBA."""
    tmp_draw = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    chars = list(text)
    widths = [measure_text(tmp_draw, ch, font)[0] for ch in chars]
    _, max_h = measure_text(tmp_draw, text, font)
    total_w = sum(widths) + tracking * max(0, len(chars) - 1)

    pad = 24
    txt_img = Image.new("RGBA", (int(total_w) + pad * 2, int(max_h) + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt_img)
    x = pad
    for ch, w in zip(chars, widths):
        d.text((x, pad), ch, font=font, fill=fill)
        x += w + tracking

    bbox = txt_img.getbbox()
    if bbox:
        txt_img = txt_img.crop(bbox)
    rot = txt_img.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    canvas.alpha_composite(rot, (int(round(cx - rot.width / 2)), int(round(cy - rot.height / 2))))


# ─── Détourage chirurgical de l'ampoule-casque (zéro bout de lettre) ─────

def extract_ampoule_clean(recto_chance_path):
    """
    Extrait l'icône ampoule-casque + ondes vinyle de recto_carteChance.png en supprimant
    proprement les lettres 'DECIBEL' du haut par analyse de composantes connexes (BFS),
    sans jamais couper le haut du casque.
    """
    if not os.path.exists(recto_chance_path):
        return None

    img = Image.open(recto_chance_path).convert("RGB")
    w, h = img.size

    # Travail à demi-résolution pour un BFS rapide, puis masque remonté proprement
    scale = 2
    sw, sh = w // scale, h // scale
    small = img.resize((sw, sh), Image.Resampling.BILINEAR)
    spx = small.load()

    visited = [[False] * sw for _ in range(sh)]
    keep_mask_small = Image.new("L", (sw, sh), 0)
    kpx = keep_mask_small.load()

    # Toute composante connexe blanche dont le bord bas est au-dessus de 23.5 % de la hauteur
    # (ou dont le centre Y est au-dessus de 19.5 %) fait partie du lettrage DECIBEL / arcs du titre.
    for y in range(sh):
        for x in range(sw):
            if visited[y][x]:
                continue
            r, g, b = spx[x, y]
            if max(r, g, b) < 40:
                continue

            q = deque([(x, y)])
            visited[y][x] = True
            comp = []
            min_y = max_y = y
            sum_y = 0

            while q:
                cx, cy = q.popleft()
                comp.append((cx, cy))
                sum_y += cy
                if cy < min_y:
                    min_y = cy
                if cy > max_y:
                    max_y = cy

                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < sw and 0 <= ny < sh and not visited[ny][nx]:
                        nr, ng, nb = spx[nx, ny]
                        if max(nr, ng, nb) >= 40:
                            visited[ny][nx] = True
                            q.append((nx, ny))

            cy_mean = sum_y / len(comp)
            # On rejette les lettres DECIBEL (haut) ainsi que les deux petits arcs décoratifs sous le titre
            is_title_part = (cy_mean < sh * 0.245) and (max_y < sh * 0.30)
            if not is_title_part:
                for px_x, px_y in comp:
                    kpx[px_x, px_y] = 255

    # Remonter le masque à pleine résolution et appliquer une alpha douce basée sur la luminance
    keep_mask = keep_mask_small.resize((w, h), Image.Resampling.BILINEAR)
    km_px = keep_mask.load()
    orig_px = img.load()

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    opx = out.load()
    for y in range(h):
        for x in range(w):
            if km_px[x, y] < 32:
                continue
            r, g, b = orig_px[x, y]
            lum = int(0.299 * r + 0.587 * g + 0.114 * b)
            if lum > 24:
                alpha = min(255, int((lum - 24) / 195.0 * 255))
                opx[x, y] = (255, 255, 255, alpha)

    bbox = out.getbbox()
    if bbox:
        out = out.crop(bbox)
    return out


# ─── Primitives de dessin de ticket (encoches optiques + perforation) ────

def draw_ticket_frame(draw, w, h, inset, notch_r, color, width, corner_r=0):
    """
    Dessine un cadre de ticket avec encoches demi-lune optiques sur les bords gauche et droit
    et coins extérieurs arrondis concentriques (pour épouser proprement un arrondisseur d'angles R3–R4 mm).
    """
    x0, y0 = inset, inset
    x1, y1 = w - inset, h - inset
    cy = h / 2.0
    r = max(0, int(corner_r))

    # Haut & bas (entre les arcs de coins)
    draw.line([(x0 + r, y0), (x1 - r, y0)], fill=color, width=width)
    draw.line([(x0 + r, y1), (x1 - r, y1)], fill=color, width=width)

    # Côté gauche (au-dessus et en dessous de l'encoche)
    draw.line([(x0, y0 + r), (x0, cy - notch_r)], fill=color, width=width)
    draw.line([(x0, cy + notch_r), (x0, y1 - r)], fill=color, width=width)
    draw.arc(
        [x0 - notch_r, cy - notch_r, x0 + notch_r, cy + notch_r],
        start=270, end=90, fill=color, width=width,
    )

    # Côté droit (au-dessus et en dessous de l'encoche)
    draw.line([(x1, y0 + r), (x1, cy - notch_r)], fill=color, width=width)
    draw.line([(x1, cy + notch_r), (x1, y1 - r)], fill=color, width=width)
    draw.arc(
        [x1 - notch_r, cy - notch_r, x1 + notch_r, cy + notch_r],
        start=90, end=270, fill=color, width=width,
    )

    # 4 coins arrondis concentriques
    if r > 0:
        d = 2 * r
        draw.arc([x0, y0, x0 + d, y0 + d], start=180, end=270, fill=color, width=width)
        draw.arc([x1 - d, y0, x1, y0 + d], start=270, end=360, fill=color, width=width)
        draw.arc([x1 - d, y1 - d, x1, y1], start=0, end=90, fill=color, width=width)
        draw.arc([x0, y1 - d, x0 + d, y1], start=90, end=180, fill=color, width=width)


def draw_dashed_vline(draw, x, y0, y1, color, width=4, dash=14, gap=14):
    y = y0
    while y < y1:
        y_end = min(y + dash, y1)
        draw.line([(x, y), (x, y_end)], fill=color, width=width)
        y += dash + gap


def draw_vertical_barcode(draw, cx, y_top, y_bot, width, col):
    """Dessine un vrai code-barres vertical de billet de concert (monochrome net)."""
    pattern = [
        (3, 2), (1, 2), (2, 3), (4, 2), (1, 2), (2, 2), (1, 3), (3, 2),
        (2, 2), (1, 2), (4, 3), (1, 2), (2, 2), (3, 2), (1, 3), (2, 2),
        (1, 2), (3, 2), (2, 3), (1, 2), (4, 2), (1, 2), (2, 2), (1, 3),
        (3, 2), (2, 2), (1, 2), (2, 2), (3, 2), (1, 2), (3, 0),
    ]
    total_units = sum(b + g for b, g in pattern)
    unit = (y_bot - y_top) / total_units
    x0 = cx - width // 2
    x1 = cx + width // 2
    y = y_top
    for b, g in pattern:
        bh = max(1, int(round(b * unit)))
        draw.rectangle([x0, int(round(y)), x1, int(round(y)) + bh], fill=col)
        y += (b + g) * unit


def draw_vertical_compound(canvas, parts, cx, cy, S, angle=90):
    """
    Dessine une ligne horizontale composée (texte + losange séparateur + texte) parfaitement alignée
    sur son axe central (anchor='mm'), puis la pivote à 90° sur le talon.
    """
    tmp_draw = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    gap_px = int(11 * S)
    measured = []
    max_h = 0

    for item in parts:
        kind = item[0]
        if kind == "text":
            _, txt, font, col, tracking = item
            widths = [measure_text(tmp_draw, ch, font)[0] for ch in txt]
            w = sum(widths) + tracking * max(0, len(txt) - 1)
            _, h = measure_text(tmp_draw, txt, font)
            measured.append(("text", txt, font, col, tracking, w, widths))
            max_h = max(max_h, h)
        elif kind == "diamond":
            _, r, col = item
            measured.append(("diamond", r, col, r * 2))
            max_h = max(max_h, r * 2)

    total_w = sum(m[5] if m[0] == "text" else m[3] for m in measured) + gap_px * max(0, len(measured) - 1)
    pad = int(20 * S)
    strip = Image.new("RGBA", (int(total_w) + pad * 2, int(max_h) + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(strip)
    mid_y = strip.height / 2.0

    x = pad
    for m in measured:
        if m[0] == "text":
            _, txt, font, col, tracking, w, widths = m
            for ch, cw in zip(txt, widths):
                d.text((x + cw / 2.0, mid_y), ch, font=font, fill=col, anchor="mm")
                x += cw + tracking
            x = x - tracking + gap_px
        elif m[0] == "diamond":
            _, r, col, _ = m
            mx = x + r
            d.polygon([(mx, mid_y - r), (mx + r, mid_y), (mx, mid_y + r), (mx - r, mid_y)], fill=col)
            x += r * 2 + gap_px

    bbox = strip.getbbox()
    if bbox:
        strip = strip.crop(bbox)
    rot = strip.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    canvas.alpha_composite(rot, (int(round(cx - rot.width / 2)), int(round(cy - rot.height / 2))))


# ─── Rendu du Recto Universel (Noir Vinyle, Or & Ampoule-Casque) ─────────

def render_ticket_recto(fonts_dir, ampoule_img, serial_text="N° 01", scale=2):
    S = scale
    W, H = TICKET_W * S, TICKET_H * S
    img = Image.new("RGBA", (W, H), VINYL_BLACK + (255,))
    draw = ImageDraw.Draw(img)

    # 1. Sillons de vinyle concentriques très subtils (préserve le noir pur 0,0,0 en impression)
    cx_v, cy_v = int(W * 0.36), int(H * 0.5)
    for i, r in enumerate(range(80 * S, 415 * S, 13 * S)):
        c = (15, 16, 20, 255) if i % 2 == 0 else (9, 10, 13, 255)
        draw.ellipse([cx_v - r, cy_v - r, cx_v + r, cy_v + r], outline=c, width=max(1, S))

    # 2. Cadre double filet doré & blanc à encoches optiques + coins arrondis concentriques (Recto V3)
    inset = int(28 * S)
    notch_r = int(38 * S)
    corner_r = int(24 * S)
    draw_ticket_frame(draw, W, H, inset, notch_r, GOLD_MAIN, width=max(2, int(3.2 * S)), corner_r=corner_r)
    draw_ticket_frame(draw, W, H, inset + int(9 * S), notch_r + int(8 * S), (255, 255, 255, 60), width=max(1, S), corner_r=max(0, corner_r - int(7 * S)))

    # 3. Perforation verticale du talon droit
    stub_x = int(W * RECTO_STUB_RATIO)
    draw_dashed_vline(draw, stub_x, inset + 4 * S, H - inset - 4 * S, GOLD_MAIN, width=max(2, int(2.4 * S)), dash=9 * S, gap=9 * S)
    r_dot = int(5.5 * S)
    draw.ellipse([stub_x - r_dot, inset - r_dot, stub_x + r_dot, inset + r_dot], fill=VINYL_BLACK, outline=GOLD_MAIN, width=2 * S)
    draw.ellipse([stub_x - r_dot, H - inset - r_dot, stub_x + r_dot, H - inset + r_dot], fill=VINYL_BLACK, outline=GOLD_MAIN, width=2 * S)

    # 4. Ampoule-casque authentique (nettoyée par BFS, blanc pur)
    if ampoule_img is not None:
        max_w, max_h = int(235 * S), int(295 * S)
        icon = ampoule_img.copy()
        icon.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        ix = int(W * 0.205 - icon.width / 2)
        iy = int(H * 0.50 - icon.height / 2)
        img.alpha_composite(icon, (ix, iy))

    # 5. Typographie centrale agrandie pour une lecture nette en impression (DECIBEL + pastille dorée + mention)
    center_x = int(W * 0.528)
    font_brand = load_font(fonts_dir, "COOPBL.TTF", int(76 * S))
    font_pill = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(26 * S))
    font_sub = load_font(fonts_dir, "PlusJakartaSans-Bold.ttf", int(20.5 * S))

    bw, bh = measure_text(draw, "DECIBEL", font_brand)
    draw.text((center_x - bw / 2, int(H * 0.245)), "DECIBEL", font=font_brand, fill=PURE_WHITE)

    pill_w, pill_h = int(306 * S), int(56 * S)
    px0 = center_x - pill_w // 2
    py0 = int(H * 0.505)
    draw.rounded_rectangle([px0, py0, px0 + pill_w, py0 + pill_h], radius=pill_h // 2, fill=GOLD_LIGHT)
    bbox_p = draw.textbbox((0, 0), "TICKET BONUS", font=font_pill)
    ph = bbox_p[3] - bbox_p[1]
    draw_spaced_centered(
        draw,
        "TICKET BONUS",
        font_pill,
        center_x,
        py0 + (pill_h - ph) / 2 - bbox_p[1],
        VINYL_BLACK,
        tracking=int(3.0 * S),
    )

    draw_spaced_centered(
        draw,
        "ÉDITION MUSIQUE • COLLECTOR",
        font_sub,
        center_x,
        int(H * 0.692),
        (195, 197, 204),
        tracking=int(1.4 * S),
    )

    # 6. Talon droit : ALL ACCESS + code-barres onde sonore + numéro de série (agrandis, blanc pur)
    font_stub = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(23 * S))
    font_num = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(23 * S))

    draw_rotated_text(img, "ALL ACCESS", font_stub, stub_x + int(30 * S), H / 2, PURE_WHITE, angle=90, tracking=int(3.2 * S))

    # Code-barres en forme d'onde sonore
    bars = [14, 26, 18, 36, 48, 30, 58, 44, 62, 48, 36, 58, 44, 30, 50, 38, 26, 38, 20, 14]
    wave_cx = stub_x + int(84 * S)
    y_start = int(H * 0.185)
    step = int(14.8 * S)
    for i, bw_bar in enumerate(bars):
        by = y_start + i * step
        bar_w = int(bw_bar * S)
        bar_h = int(6.5 * S)
        draw.rounded_rectangle(
            [wave_cx - bar_w // 2, by, wave_cx + bar_w // 2, by + bar_h],
            radius=bar_h // 2,
            fill=PURE_WHITE,
        )

    if serial_text:
        draw_rotated_text(img, serial_text, font_num, stub_x + int(136 * S), H / 2, GOLD_LIGHT, angle=90, tracking=int(2.4 * S))

    out = img.convert("RGB")
    if scale > 1:
        out = out.resize((TICKET_W, TICKET_H), Image.Resampling.LANCZOS)
    return out


# ─── Rendu du Verso (Hybride Illustration IA ou Visuel Complet) ──────────

def render_ticket_verso(ticket, fonts_dir, illus_dir, serial_text="N° 01", scale=2):
    S = scale
    W, H = TICKET_W * S, TICKET_H * S

    mode_image = str(ticket.get("mode_image", "illustration")).strip().lower()
    illus_name = str(ticket.get("illustration", "")).strip()
    illus_path = safe_resolve_within(illus_dir, illus_name) if illus_name else ""
    has_illus = bool(illus_path and os.path.exists(illus_path))

    # Mode "complet" : image déjà construite de bout en bout
    if mode_image == "complet" and has_illus:
        src = Image.open(illus_path).convert("RGB")
        fitted = ImageOps.fit(src, (TICKET_W, TICKET_H), method=Image.Resampling.LANCZOS)
        return fitted, fitted.getpixel((6, 6))

    # Mode "illustration" (hybride) : gabarit officiel plein bord + talon noir vinyle épuré
    theme = str(ticket.get("theme", "light")).strip().lower()
    bg_color = hex_to_rgb(ticket.get("couleur_fond"), OFF_WHITE if theme == "light" else NAVY_DARK)
    accent = hex_to_rgb(ticket.get("couleur_accent"), GOLD_MAIN)
    accent_pop = lighten_for_dark_bg(accent)
    talon_bg = hex_to_rgb(ticket.get("couleur_talon"), VINYL_BLACK)
    ink_main = NAVY_DARK if theme == "light" else (245, 245, 247)
    ink_sub = TEXT_MUTED_LIGHT if theme == "light" else TEXT_MUTED_DARK

    img = Image.new("RGBA", (W, H), bg_color + (255,))
    draw = ImageDraw.Draw(img)

    stub_w = int(W * VERSO_STUB_RATIO)

    # 1. Zone principale PLEIN BORD à droite (stub_w -> W, 0 -> H) : illustrations conservées dans leur vrai sens !
    art_x0, art_y0 = stub_w, 0
    art_x1, art_y1 = W, H
    art_w, art_h = art_x1 - art_x0, art_y1 - art_y0

    if has_illus:
        src = Image.open(illus_path).convert("RGBA")
        bottom_trim = float(ticket.get("bottom_trim", 0.0) or 0.0)
        if 0.0 < bottom_trim < 0.45:
            src = src.crop((0, 0, src.width, int(round(src.height * (1.0 - bottom_trim)))))
        crop_x = float(ticket.get("crop_x", 0.5) if ticket.get("crop_x") is not None else 0.5)
        fitted = ImageOps.fit(src, (art_w, art_h), method=Image.Resampling.LANCZOS, centering=(crop_x, 0.5))
        img.alpha_composite(fitted, (art_x0, art_y0))
    else:
        # Aperçu maquette propre en attendant l'illustration
        soft_tint = blend(accent, bg_color, 0.10 if theme == "light" else 0.16)
        draw.rounded_rectangle([art_x0 + int(24 * S), int(32 * S), art_x1 - int(32 * S), art_y1 - int(32 * S)], radius=16 * S, fill=soft_tint, outline=blend(accent, bg_color, 0.40), width=max(2, int(2 * S)))

        titre = str(ticket.get("titre", f"Ticket {ticket['id']}")).strip()
        font_title = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(42 * S))
        font_hint = load_font(fonts_dir, "PlusJakartaSans-Italic.ttf", int(12.5 * S))
        bx0 = art_x0 + int(48 * S)
        draw.text((bx0, int(112 * S)), titre, font=font_title, fill=ink_main)
        hint = f"Illustration attendue : img/Tickets/illustrations/{illus_name}" if illus_name else "Zone d'illustration"
        draw.text((bx0, art_y1 - int(64 * S)), hint, font=font_hint, fill=ink_sub)

    # 2. Fond du talon GAUCHE PLEIN BORD (Noir pur assorti au Recto, dos-à-dos avec le talon droit du Recto)
    draw.rectangle([0, 0, stub_w, H], fill=talon_bg)

    # Bandeau couleur d'accent plein bord tout en haut du talon gauche
    draw.rectangle([0, 0, stub_w, int(25 * S)], fill=accent)

    # Ligne de perforation verticale discrète gris argent (style L2 validé, alignée sur la perforation du Recto)
    draw_dashed_vline(draw, stub_w, 0, H, (205, 208, 216), width=max(2, int(2.6 * S)), dash=9 * S, gap=8 * S)

    # 3. Contenu épuré du talon gauche : colonne extérieure DECIBEL ◆ N° XX + grand code-barres vertical blanc
    left_cx = int(stub_w * 0.24)
    code_cx = int(stub_w * 0.66)
    mid_y = int(H * 0.53)

    draw_vertical_barcode(draw, code_cx, int(H * 0.15), int(H * 0.90), int(76 * S), PURE_WHITE)

    ink_talon = PURE_WHITE
    font_decibel = load_font(fonts_dir, "COOPBL.TTF", int(25 * S))
    if serial_text:
        font_num = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(24 * S))
        draw_vertical_compound(
            img,
            [
                ("text", "DECIBEL", font_decibel, ink_talon, int(1.6 * S)),
                ("diamond", int(6.5 * S), ink_talon),
                ("text", serial_text, font_num, GOLD_LIGHT, int(1.8 * S)),
            ],
            left_cx,
            mid_y,
            S,
        )
    else:
        draw_rotated_text(img, "DECIBEL", font_decibel, left_cx, mid_y, ink_talon, angle=90, tracking=int(2.0 * S))

    out = img.convert("RGB")
    if scale > 1:
        out = out.resize((TICKET_W, TICKET_H), Image.Resampling.LANCZOS)
    return out, bg_color


# ─── Génération des planches PDF A4 (Recto/Verso + Fond perdu + Repères) ─

def draw_crop_marks(
    draw,
    x_positions,
    y_positions,
    width,
    height,
    margin_x,
    margin_y,
    gap=30,
    inner_x_gaps=(),
    inner_y_gaps=(),
):
    """Dessine des traits de coupe gris fins dans les marges extérieures et entre les tickets, sans toucher au fond perdu."""
    color = (165, 165, 165)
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


def stamp_recto_serial(recto_rgb, fonts_dir, serial_text):
    """Tamponne le numéro de série (ex. 'N° 01') en mémoire sur une copie du recto de base."""
    if not serial_text:
        return recto_rgb
    S = 2
    W, H = TICKET_W * S, TICKET_H * S
    stub_x = int(W * RECTO_STUB_RATIO)
    canvas = recto_rgb.resize((W, H), Image.Resampling.LANCZOS).convert("RGBA")
    font_num = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(23 * S))
    draw_rotated_text(canvas, serial_text, font_num, stub_x + int(136 * S), H / 2, GOLD_LIGHT, angle=90, tracking=int(2.4 * S))
    return canvas.convert("RGB").resize((TICKET_W, TICKET_H), Image.Resampling.LANCZOS)


def stamp_verso_serial(verso_rgb, fonts_dir, serial_text, accent_rgb=GOLD_MAIN, talon_bg=VINYL_BLACK):
    """Tamponne proprement 'DECIBEL ◆ N° XX' centré verticalement dans la colonne extérieure du talon gauche."""
    if not serial_text:
        return verso_rgb
    S = 2
    W, H = TICKET_W * S, TICKET_H * S
    stub_w = int(W * VERSO_STUB_RATIO)
    left_cx = int(stub_w * 0.24)
    mid_y = int(H * 0.53)

    canvas = verso_rgb.resize((W, H), Image.Resampling.LANCZOS).convert("RGBA")
    draw = ImageDraw.Draw(canvas)
    # Nettoie proprement la colonne gauche (sous le bandeau couleur) avant d'y centrer DECIBEL ◆ N° XX
    draw.rectangle([0, int(27 * S), int(stub_w * 0.44), H], fill=talon_bg + (255,))

    font_decibel = load_font(fonts_dir, "COOPBL.TTF", int(25 * S))
    font_num = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(24 * S))
    draw_vertical_compound(
        canvas,
        [
            ("text", "DECIBEL", font_decibel, PURE_WHITE, int(1.6 * S)),
            ("diamond", int(6.5 * S), PURE_WHITE),
            ("text", serial_text, font_num, GOLD_LIGHT, int(1.8 * S)),
        ],
        left_cx,
        mid_y,
        S,
    )
    return canvas.convert("RGB").resize((TICKET_W, TICKET_H), Image.Resampling.LANCZOS)


def generate_planches(paths, recto_path, ticket_entries, fonts_dir, use_serial=True):
    """
    Assemble les tickets en planches A4 Paysage 300 DPI (12 tickets/page, 3 × 4),
    avec numérotation à la volée en mémoire, fond perdu recto/verso, miroir horizontal
    et traits de coupe au massicot.
    """
    if not ticket_entries:
        return

    planches_dir = paths["planches_tickets"]
    os.makedirs(planches_dir, exist_ok=True)

    # Nettoyer les anciennes planches tickets avant régénération
    for f in os.listdir(planches_dir):
        if f.startswith("planche_tickets_") and f.endswith(".pdf"):
            try:
                os.remove(os.path.join(planches_dir, f))
            except OSError:
                pass

    spacing = int(round(SPACING_MM * MM_TO_PX))
    bleed = int(round(BLEED_MM * MM_TO_PX))
    border_out_recto = int(round(BORDER_OUT_RECTO_MM * MM_TO_PX))
    border_out_verso = int(round(BORDER_OUT_VERSO_MM * MM_TO_PX))
    crop_gap = border_out_verso + 18
    inner_crop_gap = border_out_verso + 8

    total_w = (TICKETS_PER_ROW * TICKET_W) + (TICKETS_PER_ROW - 1) * spacing
    total_h = (TICKETS_PER_COL * TICKET_H) + (TICKETS_PER_COL - 1) * spacing
    margin_x = (A4_WIDTH - total_w) // 2
    margin_y = (A4_HEIGHT - total_h) // 2

    inner_x_gaps = [
        (
            margin_x + col * (TICKET_W + spacing) + TICKET_W + inner_crop_gap,
            margin_x + (col + 1) * (TICKET_W + spacing) - inner_crop_gap,
        )
        for col in range(TICKETS_PER_ROW - 1)
    ]
    inner_y_gaps = [
        (
            margin_y + row * (TICKET_H + spacing) + TICKET_H + inner_crop_gap,
            margin_y + (row + 1) * (TICKET_H + spacing) - inner_crop_gap,
        )
        for row in range(TICKETS_PER_COL - 1)
    ]

    # Charger une seule fois le recto de base et mettre en cache chaque verso unique
    base_recto = Image.open(recto_path).convert("RGB")
    if base_recto.size != (TICKET_W, TICKET_H):
        base_recto = base_recto.resize((TICKET_W, TICKET_H), Image.Resampling.LANCZOS)

    verso_cache = {}

    def get_verso_base(v_path):
        if v_path not in verso_cache:
            img_v = Image.open(v_path).convert("RGB")
            if img_v.size != (TICKET_W, TICKET_H):
                img_v = img_v.resize((TICKET_W, TICKET_H), Image.Resampling.LANCZOS)
            verso_cache[v_path] = img_v
        return verso_cache[v_path]

    print(f"-> Génération des planches A4 ({TICKETS_PER_PAGE} tickets/page, format {TICKET_W_MM:.0f}×{TICKET_H_MM:.0f} mm)...")
    planche_num = 1

    for i in range(0, len(ticket_entries), TICKETS_PER_PAGE):
        chunk = ticket_entries[i:i + TICKETS_PER_PAGE]
        planche_name = f"planche_tickets_{planche_num:03d}.pdf"

        # --- PAGE RECTO ---
        page_recto = Image.new("RGB", (A4_WIDTH, A4_HEIGHT), "white")
        draw_r = ImageDraw.Draw(page_recto)

        for pos, entry in enumerate(chunk):
            col = pos % TICKETS_PER_ROW
            row = pos // TICKETS_PER_ROW
            x = margin_x + col * (TICKET_W + spacing)
            y = margin_y + row * (TICKET_H + spacing)

            serial_str = f"N° {entry['serial']:02d}" if use_serial else ""
            r_img = stamp_recto_serial(base_recto, fonts_dir, serial_str)

            draw_r.rectangle(
                [x - border_out_recto, y - border_out_recto, x + TICKET_W + border_out_recto, y + TICKET_H + border_out_recto],
                fill=VINYL_BLACK,
            )
            page_recto.paste(r_img, (x, y))

        # --- PAGE VERSO (miroir horizontal pour alignement recto/verso bord court) ---
        page_verso = Image.new("RGB", (A4_WIDTH, A4_HEIGHT), "white")
        draw_v = ImageDraw.Draw(page_verso)

        x_cuts = []
        y_cuts = []

        for pos, entry in enumerate(chunk):
            col_recto = pos % TICKETS_PER_ROW
            row_recto = pos // TICKETS_PER_ROW
            col_verso = (TICKETS_PER_ROW - 1) - col_recto

            x = margin_x + col_verso * (TICKET_W + spacing)
            y = margin_y + row_recto * (TICKET_H + spacing)

            serial_str = f"N° {entry['serial']:02d}" if (use_serial and entry["stamp_verso_serial"]) else ""
            v_img = stamp_verso_serial(
                get_verso_base(entry["verso"]),
                fonts_dir,
                serial_str,
                accent_rgb=entry.get("accent_color", GOLD_MAIN),
                talon_bg=entry["talon_color"],
            )

            # Fond perdu verso : noir talon + bandeau accent en haut à gauche, couleur de fond de l'illustration à droite
            bg_art = entry["bg_color"]
            bg_talon = entry["talon_color"]
            accent_top = entry.get("accent_color", bg_talon)
            split_x = x + int(TICKET_W * VERSO_STUB_RATIO)

            draw_v.rectangle(
                [x - border_out_verso, y - border_out_verso, split_x, y + TICKET_H + border_out_verso],
                fill=bg_talon,
            )
            draw_v.rectangle(
                [x - border_out_verso, y - border_out_verso, split_x, y + 25],
                fill=accent_top,
            )
            draw_v.rectangle(
                [split_x, y - border_out_verso, x + TICKET_W + border_out_verso, y + TICKET_H + border_out_verso],
                fill=bg_art,
            )
            page_verso.paste(v_img, (x, y))

            x_cuts.extend([x + bleed, x + TICKET_W - bleed])
            y_cuts.extend([y + bleed, y + TICKET_H - bleed])

        draw_crop_marks(
            draw_v,
            sorted(set(x_cuts)),
            sorted(set(y_cuts)),
            A4_WIDTH,
            A4_HEIGHT,
            margin_x,
            margin_y,
            gap=crop_gap,
            inner_x_gaps=inner_x_gaps,
            inner_y_gaps=inner_y_gaps,
        )

        out_pdf = os.path.join(planches_dir, planche_name)
        page_recto.save(out_pdf, save_all=True, append_images=[page_verso], resolution=DPI)
        print(f"  ✅ Planche {planche_num} générée ({len(chunk)} tickets) -> {planche_name}")
        planche_num += 1


# ─── Main ────────────────────────────────────────────────────────────────

def main():
    available_modes = get_available_modes()
    parser = argparse.ArgumentParser(
        description="Génère les Tickets Bonus Décibel (recto/verso) et leurs planches d'impression A4."
    )
    parser.add_argument(
        "--mode",
        type=str,
        default=available_modes[0] if available_modes else "music",
        choices=available_modes,
        help="Mode de jeu (défaut : music).",
    )
    parser.add_argument(
        "--no-serial",
        action="store_true",
        help="Ne pas imprimer de numéro de série (N° 01, N° 02…) sur les tickets.",
    )
    parser.add_argument(
        "--skip-planches",
        action="store_true",
        help="Génère uniquement les images individuelles des tickets sans assembler les PDF A4.",
    )
    args = parser.parse_args()

    paths = get_paths(args.mode)
    db_path = paths["db_tickets"]
    out_dir = paths["cartes_tickets"]
    illus_dir = os.path.join(paths["tickets_img"], "illustrations")
    fonts_dir = os.path.join(paths["base"], "fonts")
    recto_chance_path = os.path.join(paths["img"], "recto_carteChance.png")

    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(illus_dir, exist_ok=True)

    tickets_data = load_json(db_path, default=[])
    if not tickets_data:
        print(f"❌ Aucune donnée trouvée dans {db_path}.")
        sys.exit(1)

    # Nettoyer les anciens PNG générés dans exports/tickets/ pour éviter tout résidu ou doublon
    for f in os.listdir(out_dir):
        if f.endswith(".png") and (f.startswith("recto_ticket") or f.startswith("verso_ticket")):
            try:
                os.remove(os.path.join(out_dir, f))
            except OSError:
                pass

    print("-> Extraction propre de l'ampoule-casque Décibel...")
    ampoule_img = extract_ampoule_clean(recto_chance_path)

    # 1 seul fichier Recto de base (sans numéro gravé — la numérotation se fait à la volée sur les planches)
    recto_base_path = os.path.join(out_dir, "recto_ticket.png")
    render_ticket_recto(fonts_dir, ampoule_img, serial_text="").save(recto_base_path)

    DEFAULT_COPIES = 3
    ticket_entries = []
    serial_counter = 1
    found_illus = 0

    print(f"-> Génération des modèles uniques depuis {os.path.basename(db_path)}...")
    for ticket in tickets_data:
        tid = int(ticket["id"])
        copies = max(0, int(ticket.get("exemplaires", DEFAULT_COPIES)))
        if copies == 0:
            continue

        mode_image = str(ticket.get("mode_image", "illustration")).strip().lower()
        illus_name = str(ticket.get("illustration", "")).strip()
        illus_path = safe_resolve_within(illus_dir, illus_name) if illus_name else ""
        has_illus = bool(illus_path and os.path.exists(illus_path))
        if has_illus:
            found_illus += 1

        talon_color = hex_to_rgb(ticket.get("couleur_talon"), VINYL_BLACK)
        accent_color = hex_to_rgb(ticket.get("couleur_accent"), GOLD_MAIN)

        # 1 seul fichier Verso par modèle unique (sans doublon sur le disque !)
        verso_img, bg_color = render_ticket_verso(ticket, fonts_dir, illus_dir, serial_text="")
        verso_path = os.path.join(out_dir, f"verso_ticket_{tid:03d}.png")
        verso_img.save(verso_path)

        # On ne tamponne pas le N° sur un verso "complet" déjà illustré de bout en bout
        stamp_verso = not (mode_image == "complet" and has_illus)

        for _ in range(copies):
            ticket_entries.append({
                "verso": verso_path,
                "bg_color": bg_color,
                "talon_color": talon_color,
                "accent_color": accent_color,
                "serial": serial_counter,
                "stamp_verso_serial": stamp_verso,
            })
            serial_counter += 1

    print(
        f"✅ 1 recto + {len(tickets_data)} versos uniques générés "
        f"({len(ticket_entries)} tickets au total sur les planches, "
        f"{found_illus}/{len(tickets_data)} illustrations personnalisées détectées)."
    )

    if not args.skip_planches:
        generate_planches(paths, recto_base_path, ticket_entries, fonts_dir, use_serial=not args.no_serial)

    print(f"\n🎉 Terminé ! Planches prêtes dans : {paths['planches_tickets']}")


if __name__ == "__main__":
    main()
