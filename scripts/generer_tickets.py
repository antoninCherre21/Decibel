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

# Format fini d'un ticket : 70 × 35 mm (ratio 2:1, idéal pour découpe droite au massicot)
TICKET_W_MM = 70.0
TICKET_H_MM = 35.0
TICKET_W = int(round(TICKET_W_MM * MM_TO_PX))  # 827 px
TICKET_H = int(round(TICKET_H_MM * MM_TO_PX))  # 413 px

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
VINYL_BLACK = (11, 12, 16)
NAVY_DARK = (18, 22, 45)
GOLD_MAIN = (212, 175, 55)
GOLD_LIGHT = (238, 210, 125)
OFF_WHITE = (251, 251, 249)
TEXT_MUTED_DARK = (161, 161, 166)
TEXT_MUTED_LIGHT = (90, 98, 122)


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
                opx[x, y] = (245, 245, 247, alpha)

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


# ─── Rendu du Recto Universel (Noir Vinyle, Or & Ampoule-Casque) ─────────

def render_ticket_recto(fonts_dir, ampoule_img, serial_text="N° 01", scale=2):
    S = scale
    W, H = TICKET_W * S, TICKET_H * S
    img = Image.new("RGBA", (W, H), VINYL_BLACK + (255,))
    draw = ImageDraw.Draw(img)

    # 1. Sillons de vinyle concentriques très subtils
    cx_v, cy_v = int(W * 0.36), int(H * 0.5)
    for i, r in enumerate(range(70 * S, 360 * S, 11 * S)):
        c = (24, 26, 33, 255) if i % 2 == 0 else (18, 20, 26, 255)
        draw.ellipse([cx_v - r, cy_v - r, cx_v + r, cy_v + r], outline=c, width=max(1, S))

    # 2. Cadre double filet doré & blanc à encoches optiques + coins arrondis concentriques (Recto V3)
    inset = int(26 * S)
    notch_r = int(34 * S)
    corner_r = int(20 * S)
    draw_ticket_frame(draw, W, H, inset, notch_r, GOLD_MAIN, width=max(2, int(3 * S)), corner_r=corner_r)
    draw_ticket_frame(draw, W, H, inset + int(8 * S), notch_r + int(7 * S), (245, 245, 247, 55), width=max(1, S), corner_r=max(0, corner_r - int(6 * S)))

    # 3. Perforation verticale du talon droit
    stub_x = int(W * 0.755)
    draw_dashed_vline(draw, stub_x, inset + 4 * S, H - inset - 4 * S, GOLD_MAIN, width=max(2, int(2.2 * S)), dash=8 * S, gap=8 * S)
    r_dot = int(5 * S)
    draw.ellipse([stub_x - r_dot, inset - r_dot, stub_x + r_dot, inset + r_dot], fill=VINYL_BLACK, outline=GOLD_MAIN, width=2 * S)
    draw.ellipse([stub_x - r_dot, H - inset - r_dot, stub_x + r_dot, H - inset + r_dot], fill=VINYL_BLACK, outline=GOLD_MAIN, width=2 * S)

    # 4. Ampoule-casque authentique (nettoyée par BFS)
    if ampoule_img is not None:
        max_w, max_h = int(205 * S), int(255 * S)
        icon = ampoule_img.copy()
        icon.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        ix = int(W * 0.215 - icon.width / 2)
        iy = int(H * 0.50 - icon.height / 2)
        img.alpha_composite(icon, (ix, iy))

    # 5. Typographie centrale (DECIBEL + pastille dorée + mention)
    center_x = int(W * 0.545)
    font_brand = load_font(fonts_dir, "COOPBL.TTF", int(62 * S))
    font_pill = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(19 * S))
    font_sub = load_font(fonts_dir, "PlusJakartaSans-SemiBold.ttf", int(12.5 * S))

    bw, bh = measure_text(draw, "DECIBEL", font_brand)
    draw.text((center_x - bw / 2, int(H * 0.265)), "DECIBEL", font=font_brand, fill=(245, 245, 247))

    pill_w, pill_h = int(226 * S), int(44 * S)
    px0 = center_x - pill_w // 2
    py0 = int(H * 0.52)
    draw.rounded_rectangle([px0, py0, px0 + pill_w, py0 + pill_h], radius=pill_h // 2, fill=GOLD_LIGHT)
    draw_spaced_centered(draw, "TICKET BONUS", font_pill, center_x, py0 + int(10 * S), VINYL_BLACK, tracking=int(2.5 * S))

    draw_spaced_centered(
        draw,
        "ÉDITION MUSIQUE • COLLECTOR",
        font_sub,
        center_x,
        int(H * 0.69),
        TEXT_MUTED_DARK,
        tracking=int(2.2 * S),
    )

    # 6. Talon droit : ALL ACCESS + code-barres onde sonore + numéro de série
    font_stub = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(17 * S))
    font_num = load_font(fonts_dir, "PlusJakartaSans-Bold.ttf", int(16 * S))

    draw_rotated_text(img, "ALL ACCESS", font_stub, stub_x + int(28 * S), H / 2, (245, 245, 247), angle=90, tracking=int(3.2 * S))

    # Code-barres en forme d'onde sonore
    bars = [12, 22, 16, 32, 42, 26, 50, 38, 56, 44, 32, 52, 40, 26, 46, 34, 22, 34, 18, 12]
    wave_cx = stub_x + int(76 * S)
    y_start = int(H * 0.195)
    step = int(12.8 * S)
    for i, bw_bar in enumerate(bars):
        by = y_start + i * step
        bar_w = int(bw_bar * S)
        bar_h = int(5.5 * S)
        color = GOLD_LIGHT if i % 3 == 0 else (245, 245, 247)
        draw.rounded_rectangle(
            [wave_cx - bar_w // 2, by, wave_cx + bar_w // 2, by + bar_h],
            radius=bar_h // 2,
            fill=color,
        )

    if serial_text:
        draw_rotated_text(img, serial_text, font_num, stub_x + int(118 * S), H / 2, GOLD_LIGHT, angle=90, tracking=int(2.2 * S))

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

    # Mode "illustration" (hybride) : gabarit officiel + illustration cadrée
    theme = str(ticket.get("theme", "light")).strip().lower()
    bg_color = hex_to_rgb(ticket.get("couleur_fond"), OFF_WHITE if theme == "light" else NAVY_DARK)
    accent = hex_to_rgb(ticket.get("couleur_accent"), GOLD_MAIN)
    talon_bg = hex_to_rgb(ticket.get("couleur_talon"), NAVY_DARK)
    ink_main = NAVY_DARK if theme == "light" else (245, 245, 247)
    ink_sub = TEXT_MUTED_LIGHT if theme == "light" else TEXT_MUTED_DARK

    img = Image.new("RGBA", (W, H), bg_color + (255,))
    draw = ImageDraw.Draw(img)

    stub_x = int(W * 0.755)

    # 1. Zone principale PLEIN BORD (0 -> stub_x, 0 -> H) : la carte EST le ticket (zéro marge blanche extérieure !)
    art_x0, art_y0 = 0, 0
    art_x1, art_y1 = stub_x, H
    art_w, art_h = art_x1 - art_x0, art_y1 - art_y0

    if has_illus:
        src = Image.open(illus_path).convert("RGBA")
        fitted = ImageOps.fit(src, (art_w, art_h), method=Image.Resampling.LANCZOS)
        img.alpha_composite(fitted, (art_x0, art_y0))

        # Titre & sous-titre éditoriaux adaptés automatiquement à la luminosité du bas-gauche de l'illustration
        titre = str(ticket.get("titre", "")).strip()
        if titre and ticket.get("afficher_titre_sur_image", True):
            sample_box = fitted.crop((0, int(art_h * 0.72), int(art_w * 0.62), art_h)).convert("L")
            avg_lum = sum(sample_box.getdata()) / max(1, sample_box.width * sample_box.height)

            font_title = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(32 * S))
            font_sub = load_font(fonts_dir, "PlusJakartaSans-Bold.ttf", int(13 * S))

            if avg_lum > 170:
                # Fond bas clair (papier crème) : zéro voile gris sale, typo encre bleu nuit + sous-titre couleur d'accent !
                scrim_h = int(art_h * 0.30)
                scrim = Image.new("RGBA", (art_w, scrim_h), (0, 0, 0, 0))
                spx = scrim.load()
                for y in range(scrim_h):
                    a = int(165 * ((y / max(1, scrim_h - 1)) ** 1.6))
                    for x in range(art_w):
                        spx[x, y] = (bg_color[0], bg_color[1], bg_color[2], a)
                img.alpha_composite(scrim, (art_x0, art_y1 - scrim_h))
                title_fill = NAVY_DARK
                sub_fill = accent
            else:
                # Fond bas sombre : voile doux sombre + typo blanche & sous-titre doré
                scrim_h = int(art_h * 0.34)
                scrim = Image.new("RGBA", (art_w, scrim_h), (0, 0, 0, 0))
                spx = scrim.load()
                for y in range(scrim_h):
                    a = int(195 * ((y / max(1, scrim_h - 1)) ** 1.4))
                    for x in range(art_w):
                        spx[x, y] = (11, 12, 16, a)
                img.alpha_composite(scrim, (art_x0, art_y1 - scrim_h))
                title_fill = (248, 248, 250)
                sub_fill = GOLD_LIGHT

            # Marge de sécurité confortable (36 px = ~3 mm) pour ne jamais approcher le bord de coupe / arrondi
            draw.text((int(38 * S), art_y1 - int(84 * S)), titre, font=font_title, fill=title_fill)
            sous_titre = str(ticket.get("sous_titre", "")).strip()
            if sous_titre:
                draw.text((int(40 * S), art_y1 - int(44 * S)), sous_titre, font=font_sub, fill=sub_fill)
    else:
        # Aperçu maquette propre en attendant l'illustration
        soft_tint = blend(accent, bg_color, 0.10 if theme == "light" else 0.16)
        draw.rounded_rectangle([int(32 * S), int(32 * S), art_x1 - int(24 * S), art_y1 - int(32 * S)], radius=16 * S, fill=soft_tint, outline=blend(accent, bg_color, 0.40), width=max(2, int(2 * S)))

        badge = str(ticket.get("badge", f"#{ticket['id']:02d}")).strip().upper()
        font_badge = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(15 * S))
        bw, bh = measure_text(draw, badge, font_badge)
        pw = max(int(96 * S), bw + int(42 * S))
        ph = int(34 * S)
        bx0 = int(56 * S)
        by0 = int(56 * S)
        draw.rounded_rectangle([bx0, by0, bx0 + pw, by0 + ph], radius=ph // 2, fill=accent)
        draw_spaced_centered(draw, badge, font_badge, bx0 + pw / 2, by0 + int(7 * S), (255, 255, 255), tracking=int(2 * S))

        titre = str(ticket.get("titre", f"Ticket {ticket['id']}")).strip()
        sous_titre = str(ticket.get("sous_titre", "")).strip()
        font_title = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(42 * S))
        font_sub = load_font(fonts_dir, "PlusJakartaSans-Bold.ttf", int(14 * S))
        font_hint = load_font(fonts_dir, "PlusJakartaSans-Italic.ttf", int(12.5 * S))

        draw.text((bx0, by0 + int(56 * S)), titre, font=font_title, fill=ink_main)
        if sous_titre:
            draw.text((bx0, by0 + int(118 * S)), sous_titre, font=font_sub, fill=accent)

        draw.line([(bx0, art_y1 - int(78 * S)), (art_x1 - int(48 * S), art_y1 - int(78 * S))], fill=blend(ink_main, bg_color, 0.16), width=max(1, S))
        hint = f"Illustration attendue : img/Tickets/illustrations/{illus_name}" if illus_name else "Zone d'illustration"
        draw.text((bx0, art_y1 - int(64 * S)), hint, font=font_hint, fill=ink_sub)

    # 2. Fond du talon droit PLEIN BORD (fines rayures ton-sur-ton façon papier billet collector)
    draw.rectangle([stub_x, 0, W, H], fill=talon_bg)
    stripe_color = blend((255, 255, 255), talon_bg, 0.045) if sum(talon_bg) < 380 else blend(NAVY_DARK, talon_bg, 0.05)
    for sx in range(stub_x + int(8 * S), W, int(10 * S)):
        draw.line([(sx, 0), (sx, H)], fill=stripe_color, width=max(1, S))

    # Bandeau couleur d'accent plein bord tout en haut du talon
    draw.rectangle([stub_x, 0, W, int(20 * S)], fill=accent)

    # Ligne de micro-perforation verticale bord à bord (sépare le corps illustré du talon)
    draw_dashed_vline(draw, stub_x, 0, H, accent, width=max(2, int(2.6 * S)), dash=9 * S, gap=8 * S)

    # 3. Contenu éditorial du talon droit (centré sur toute la largeur du talon, zéro encoche gênante !)
    talon_pad = int(20 * S)
    usable_left = stub_x + talon_pad
    usable_right = W - talon_pad
    talon_cx = (usable_left + usable_right) / 2.0
    usable_w = usable_right - usable_left

    is_dark_talon = sum(talon_bg) < 380
    talon_ink = (245, 245, 247) if is_dark_talon else NAVY_DARK
    talon_muted = (158, 162, 178) if is_dark_talon else TEXT_MUTED_LIGHT
    talon_frame_color = GOLD_LIGHT if is_dark_talon else NAVY_DARK
    hairline_col = blend(talon_frame_color, talon_bg, 0.35)

    # 3a. En-tête marque : DECIBEL + micro-mention COLLECTOR
    font_decibel = load_font(fonts_dir, "COOPBL.TTF", int(23 * S))
    dw, _ = measure_text(draw, "DECIBEL", font_decibel)
    draw.text((talon_cx - dw / 2, int(H * 0.125)), "DECIBEL", font=font_decibel, fill=talon_ink)

    font_micro = load_font(fonts_dir, "PlusJakartaSans-Bold.ttf", int(10 * S))
    draw_spaced_centered(draw, "COLLECTOR", font_micro, talon_cx, int(H * 0.215), talon_muted, tracking=int(2.8 * S))

    # Filet séparateur haut avec losange central
    sep1_y = int(H * 0.285)
    draw.line([(usable_left + int(4 * S), sep1_y), (talon_cx - int(8 * S), sep1_y)], fill=hairline_col, width=max(1, S))
    draw.line([(talon_cx + int(8 * S), sep1_y), (usable_right - int(4 * S), sep1_y)], fill=hairline_col, width=max(1, S))
    d_r = int(3.5 * S)
    draw.polygon([(talon_cx, sep1_y - d_r), (talon_cx + d_r, sep1_y), (talon_cx, sep1_y + d_r), (talon_cx - d_r, sep1_y)], fill=accent)

    # 3b. Cartouche typographique central (badge auto-dimensionné + double filet accent + mini onde)
    badge_txt = str(ticket.get("badge", "BONUS")).strip().upper()
    badge_size = int(30 * S)
    while badge_size > int(14 * S):
        font_hero = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", badge_size)
        bw_h, bh_h = measure_text(draw, badge_txt, font_hero)
        if bw_h <= usable_w - int(8 * S):
            break
        badge_size -= int(2 * S)
    else:
        font_hero = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(14 * S))
        bw_h, bh_h = measure_text(draw, badge_txt, font_hero)

    rule_w = min(usable_w - int(10 * S), max(bw_h + int(16 * S), int(76 * S)))
    badge_cy = int(H * 0.455)
    draw.rectangle([talon_cx - rule_w / 2, badge_cy - int(29 * S), talon_cx + rule_w / 2, badge_cy - int(26 * S)], fill=accent)
    draw.text((talon_cx - bw_h / 2, badge_cy - bh_h / 2 - int(3 * S)), badge_txt, font=font_hero, fill=talon_ink)
    draw.rectangle([talon_cx - rule_w / 2, badge_cy + int(23 * S), talon_cx + rule_w / 2, badge_cy + int(26 * S)], fill=accent)

    # Mini spectre sonore graphique sous le badge
    mini_bars = [10, 18, 26, 16, 30, 22, 14, 24, 12]
    bar_w_px = int(5 * S)
    bar_gap = int(5 * S)
    total_bars_w = len(mini_bars) * bar_w_px + (len(mini_bars) - 1) * bar_gap
    bx_start = talon_cx - total_bars_w / 2.0
    wave_base_y = int(H * 0.625)
    for idx, bh_bar in enumerate(mini_bars):
        bx = bx_start + idx * (bar_w_px + bar_gap)
        bh_s = int(bh_bar * 0.78 * S)
        b_col = accent if idx % 2 == 0 else GOLD_LIGHT
        draw.rounded_rectangle(
            [bx, wave_base_y - bh_s // 2, bx + bar_w_px, wave_base_y + bh_s // 2],
            radius=bar_w_px // 2,
            fill=b_col,
        )

    # Filet séparateur bas + zone SÉRIE
    sep2_y = int(H * 0.72)
    draw.line([(usable_left + int(4 * S), sep2_y), (usable_right - int(4 * S), sep2_y)], fill=hairline_col, width=max(1, S))
    draw_spaced_centered(draw, "SÉRIE", font_micro, talon_cx, int(H * 0.748), talon_muted, tracking=int(2.8 * S))

    if serial_text:
        font_ser = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(22 * S))
        sw_t, _ = measure_text(draw, serial_text, font_ser)
        draw.text((talon_cx - sw_t / 2, int(H * 0.80)), serial_text, font=font_ser, fill=GOLD_LIGHT)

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
    stub_x = int(W * 0.755)
    canvas = recto_rgb.resize((W, H), Image.Resampling.LANCZOS).convert("RGBA")
    font_num = load_font(fonts_dir, "PlusJakartaSans-Bold.ttf", int(16 * S))
    draw_rotated_text(canvas, serial_text, font_num, stub_x + int(118 * S), H / 2, GOLD_LIGHT, angle=90, tracking=int(2.2 * S))
    return canvas.convert("RGB").resize((TICKET_W, TICKET_H), Image.Resampling.LANCZOS)


def stamp_verso_serial(verso_rgb, fonts_dir, serial_text):
    """Tamponne le numéro de série (ex. 'N° 01') en mémoire dans la zone dédiée du talon droit."""
    if not serial_text:
        return verso_rgb
    S = 2
    W, H = TICKET_W * S, TICKET_H * S
    stub_x = int(W * 0.755)
    talon_pad = int(20 * S)
    talon_cx = ((stub_x + talon_pad) + (W - talon_pad)) / 2.0

    canvas = verso_rgb.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    draw = ImageDraw.Draw(canvas)
    font_ser = load_font(fonts_dir, "PlusJakartaSans-ExtraBold.ttf", int(22 * S))
    sw_t, _ = measure_text(draw, serial_text, font_ser)
    draw.text((talon_cx - sw_t / 2, int(H * 0.80)), serial_text, font=font_ser, fill=GOLD_LIGHT)
    return canvas.resize((TICKET_W, TICKET_H), Image.Resampling.LANCZOS)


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
            v_img = stamp_verso_serial(get_verso_base(entry["verso"]), fonts_dir, serial_str)

            # Fond perdu verso : couleur de fond principale à gauche, couleur de talon à droite
            bg_left = entry["bg_color"]
            bg_right = entry["talon_color"]
            split_x = x + int(TICKET_W * 0.755)

            draw_v.rectangle(
                [x - border_out_verso, y - border_out_verso, split_x, y + TICKET_H + border_out_verso],
                fill=bg_left,
            )
            draw_v.rectangle(
                [split_x, y - border_out_verso, x + TICKET_W + border_out_verso, y + TICKET_H + border_out_verso],
                fill=bg_right,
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

        talon_color = hex_to_rgb(ticket.get("couleur_talon"), NAVY_DARK)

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
