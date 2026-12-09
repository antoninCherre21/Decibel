#!/usr/bin/env python3
"""
6_auto_create_release.py — Construit les packs ZIP imprimables et publie/met à jour
les Releases GitHub Décibel (ou les exporte localement pour un serveur personnel).

Architecture des Releases :
  - regles-du-jeu           : Règles du jeu (PDF dans docs/regles/) [rolling]
  - <mode>-tickets          : Planches PDF (ou PNG) des tickets [rolling]
  - <mode>-cartes-chances   : Planches PDF des cartes Chance [rolling]
  - <mode>-pack-XXX         : Pack incrémental des nouvelles cartes uniquement [immuable]
  - <mode>-extraits-complet : Toutes les planches d'extraits du mode [rolling]
  - <mode>-complet          : Pack Tout-en-Un du mode (règles + tickets + chances + extraits) [rolling]
  - all-complet             : Pack Global tous modes confondus [rolling]

Exemples d'usage :
    python scripts/6_auto_create_release.py --mode music
    python scripts/6_auto_create_release.py --mode music --dry-run
    python scripts/6_auto_create_release.py --mode music --local-only
    python scripts/6_auto_create_release.py --mode music --only regles
    python scripts/6_auto_create_release.py --all-modes
"""

import os
import sys
import shutil
import zipfile
import subprocess
import argparse
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import GITHUB_REPO, WEBAPP_URL
from utils import get_paths, load_json, save_json, get_available_modes


# ─────────────────────────── Helpers ────────────────────────────

def get_gh_bin() -> str:
    """Retourne le chemin de l'exécutable gh (PATH ou emplacements usuels)."""
    found = shutil.which("gh")
    if found:
        return found
    for candidate in (
        os.path.expanduser("~/.local/bin/gh"),
        "/usr/local/bin/gh",
        "/usr/bin/gh",
    ):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return ""


def check_gh():
    """Vérifie que gh CLI est installé et authentifié."""
    gh_bin = get_gh_bin()
    if not gh_bin:
        print("❌  gh CLI introuvable. Installez-le (https://cli.github.com/) ou utilisez --local-only.")
        sys.exit(1)
    r = subprocess.run([gh_bin, "auth", "status"], capture_output=True, text=True)
    if r.returncode != 0:
        print("❌  gh CLI non authentifié. Lancez : gh auth login")
        sys.exit(1)


def list_files_with_ext(directory: str, extensions: tuple) -> list:
    """Retourne les chemins triés des fichiers ayant une des extensions données dans directory."""
    if not directory or not os.path.isdir(directory):
        return []
    return sorted([
        os.path.join(directory, f)
        for f in os.listdir(directory)
        if f.lower().endswith(extensions) and os.path.isfile(os.path.join(directory, f))
    ])


def make_structured_zip(entries: list, zip_path: str, dry_run: bool = False) -> str:
    """
    Crée un ZIP propre avec arborescence interne.
    entries : liste de tuples (chemin_local, chemin_dans_zip)
    """
    if dry_run:
        existing = sum(1 for src_path, _ in entries if os.path.exists(src_path))
        print(f"   📦 [DRY-RUN] ZIP simulé : {os.path.basename(zip_path)} ({existing} fichier(s))")
        return zip_path

    os.makedirs(os.path.dirname(os.path.abspath(zip_path)), exist_ok=True)
    added = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for src_path, arcname in entries:
            if os.path.exists(src_path):
                zf.write(src_path, arcname)
                added += 1
    size_mb = os.path.getsize(zip_path) / 1_048_576
    print(f"   📦 ZIP créé : {os.path.basename(zip_path)} ({size_mb:.1f} Mo, {added} fichier(s))")
    return zip_path


def release_exists(tag: str) -> bool:
    gh_bin = get_gh_bin() or "gh"
    r = subprocess.run(
        [gh_bin, "release", "view", tag, "--repo", GITHUB_REPO],
        capture_output=True
    )
    return r.returncode == 0


def publish_release(tag, title, notes, assets, update=False, latest=False, dry_run=False, local_only=False):
    """Crée ou met à jour une Release GitHub (ou ignore la publication si --local-only / --dry-run)."""
    if local_only:
        print(f"   [LOCAL-ONLY] Archive prête pour la release '{tag}' → {', '.join(assets)}")
        return True

    if dry_run:
        action = "màj" if update else "création"
        print(f"   [DRY-RUN] {action} release → {tag} ({len(assets)} asset(s))")
        return True

    gh_bin = get_gh_bin() or "gh"
    if update and release_exists(tag):
        edit_cmd = [
            gh_bin, "release", "edit", tag,
            "--repo", GITHUB_REPO,
            "--title", title,
            "--notes", notes,
        ]
        if latest:
            edit_cmd.append("--latest")
        r_edit = subprocess.run(edit_cmd, capture_output=True, text=True)
        if r_edit.returncode != 0:
            print(f"   ⚠️  Erreur édition release {tag} : {r_edit.stderr.strip()}")
            return False

        r = subprocess.run(
            [gh_bin, "release", "upload", tag, "--repo", GITHUB_REPO, "--clobber"] + assets,
            capture_output=True, text=True
        )
    else:
        flags = ["--latest"] if latest else ["--latest=false"]
        r = subprocess.run(
            [gh_bin, "release", "create", tag,
             "--repo", GITHUB_REPO,
             "--title", title,
             "--notes", notes] + flags + assets,
            capture_output=True, text=True
        )

    if r.returncode != 0:
        print(f"   ⚠️  Erreur publication {tag} : {r.stderr.strip()}")
        return False
    return True


# ─────────────────────────── Notes ──────────────────────────────

def notes_regles(nb_files, date_str):
    return f"""## 📖 Règles du Jeu — Décibel

Ce pack contient les règles officielles de Décibel prêtes à imprimer.

### Contenu
- **{nb_files} fichier(s) PDF** des règles du jeu
- Mis à jour le : {date_str}

### Jouer
🌐 {WEBAPP_URL}
"""


def notes_tickets(mode, nb_files, is_pdf, date_str):
    kind = "planche(s) PDF prête(s) à imprimer" if is_pdf else "visuel(s) PNG haute définition"
    return f"""## 🎟️ Tickets — Mode {mode.capitalize()}

Ce pack contient les tickets du mode **{mode.capitalize()}**.

### Contenu
- **{nb_files} {kind}**
- Mis à jour le : {date_str}

### Guide d'impression
→ [Documentation des Releases](https://github.com/{GITHUB_REPO}/blob/main/docs/RELEASES.md)

### Jouer
🌐 {WEBAPP_URL}
"""


def notes_chances(mode, nb_planches, date_str):
    return f"""## 🃏 Cartes Chance — Mode {mode.capitalize()}

Ce pack contient l'ensemble des planches de **Cartes Chance** (recto/verso).

### Contenu
- **{nb_planches} planche(s) PDF** (A4 paysage, recto/verso, 8 cartes par page)
- Mis à jour le : {date_str}

### Guide d'impression
→ [Documentation des Releases](https://github.com/{GITHUB_REPO}/blob/main/docs/RELEASES.md)

### Jouer
🌐 {WEBAPP_URL}
"""


def notes_pack(mode, pack_num, new_cards, new_planches):
    planche_list = "\n".join(f"- `{p['fichier']}`" for p in new_planches)
    return f"""## 🎵 Pack {pack_num:03d} (Nouveautés) — Mode {mode.capitalize()}

**+{new_cards} nouvelles cartes** ajoutées dans cette extension.

### Contenu
- {len(new_planches)} planche(s) PDF — format A4, recto/verso, 6 cartes par page
{planche_list}

### Utilisation
Imprimez **uniquement ce pack** pour compléter votre jeu existant sans réimprimer les anciennes cartes.
→ [Guide d'impression](https://github.com/{GITHUB_REPO}#%EF%B8%8F-comment-imprimer-ses-cartes-)

### Jouer
🌐 {WEBAPP_URL}
"""


def notes_extraits_complet(mode, total_cards, nb_planches, date_str):
    return f"""## 🎵 Toutes les Cartes Extraits — Mode {mode.capitalize()}

Ce pack contient **uniquement toutes les cartes musicales/extraits** du mode (sans les règles, tickets ni cartes Chance).

### Contenu
- **{total_cards} cartes** au total
- **{nb_planches} planches PDF** (A4, recto/verso, 6 cartes par page)
- Mis à jour le : {date_str}

> ℹ️ Pour ne télécharger que les nouveautés ajoutées récemment, utilisez les packs incrémentaux (`{mode}-pack-XXX`).

### Jouer
🌐 {WEBAPP_URL}
"""


def notes_complet(mode, total_cards, nb_extraits, nb_chances, nb_tickets, nb_regles, date_str):
    return f"""## 📦 Pack Complet Tout-en-Un — Mode {mode.capitalize()}

Ce pack contient **tout le nécessaire pour imprimer et jouer** au mode {mode.capitalize()} dès aujourd'hui.

### Contenu (organisé par dossiers dans le ZIP)
- `extraits/` : **{total_cards} cartes** ({nb_extraits} planche(s) PDF)
- `cartes_chances/` : **{nb_chances} planche(s) PDF**
- `tickets/` : **{nb_tickets} fichier(s)**
- `regles/` : **{nb_regles} fichier(s) PDF**
- Mis à jour le : {date_str}

> ⚠️ Ce pack est automatiquement mis à jour à chaque ajout de nouvelles cartes. Si vous possédez déjà le jeu imprimé, téléchargez uniquement le dernier pack incrémental (`{mode}-pack-XXX`).

### Imprimer
→ [Guide d'impression](https://github.com/{GITHUB_REPO}#%EF%B8%8F-comment-imprimer-ses-cartes-)

### Jouer
🌐 {WEBAPP_URL}
"""


def notes_all(modes_summary, nb_regles, date_str):
    lines = "\n".join(f"- **{m}** : {c} cartes" for m, c in modes_summary)
    total = sum(c for _, c in modes_summary)
    return f"""## 🎮 Pack Global — Tous les Modes

Ce pack regroupe **tous les modes de jeu** (règles, tickets, cartes Chance et extraits) en un seul téléchargement, rangés par dossiers.

### Contenu
{lines}
- **Règles du jeu** : {nb_regles} fichier(s)
- **Total : {total} cartes**
- Mis à jour le : {date_str}

### Jouer
🌐 {WEBAPP_URL}
"""


# ─────────────────────────── Collecte ───────────────────────────

def collect_mode_assets(mode: str) -> dict:
    """Collecte tous les assets imprimables disponibles pour un mode."""
    paths = get_paths(mode)
    tracking = load_json(paths["planches_suivi"], default={"planches": [], "release_packs": []})
    tracking.setdefault("planches", [])
    tracking.setdefault("release_packs", [])

    published_ids = {pid for pack in tracking["release_packs"] for pid in pack.get("planche_ids", [])}

    available_extraits = []
    new_extraits = []
    missing_extraits = []
    for p in tracking["planches"]:
        pdf_path = os.path.join(paths["planches_extraits"], p["fichier"])
        if os.path.exists(pdf_path):
            available_extraits.append((p, pdf_path))
            if p["planche"] not in published_ids:
                new_extraits.append((p, pdf_path))
        else:
            missing_extraits.append(p["fichier"])

    chances_pdfs = list_files_with_ext(paths["planches_chances"], (".pdf",))

    tickets_pdfs = list_files_with_ext(paths["planches_tickets"], (".pdf",))
    tickets_is_pdf = bool(tickets_pdfs)
    tickets_files = tickets_pdfs if tickets_is_pdf else list_files_with_ext(paths["tickets_img"], (".png", ".jpg", ".jpeg"))

    regles_pdfs = list_files_with_ext(paths["regles"], (".pdf",))

    return {
        "paths": paths,
        "tracking": tracking,
        "available_extraits": available_extraits,
        "new_extraits": new_extraits,
        "missing_extraits": missing_extraits,
        "chances_pdfs": chances_pdfs,
        "tickets_files": tickets_files,
        "tickets_is_pdf": tickets_is_pdf,
        "regles_pdfs": regles_pdfs,
    }


# ─────────────────────────── Core ───────────────────────────────

def publish_regles(regles_pdfs, out_dir, date_str, dry_run=False, local_only=False) -> bool:
    if not regles_pdfs:
        print("\n  ℹ️  Aucun PDF de règles trouvé dans docs/regles/ → release 'regles-du-jeu' ignorée.")
        return True
    zip_path = os.path.join(out_dir, "decibel_regles_du_jeu.zip")
    entries = [(p, os.path.basename(p)) for p in regles_pdfs]
    make_structured_zip(entries, zip_path, dry_run=dry_run)
    print("\n  ▶ Mise à jour release : regles-du-jeu")
    ok = publish_release(
        "regles-du-jeu",
        "📖 Décibel — Règles du Jeu",
        notes_regles(len(regles_pdfs), date_str),
        [zip_path],
        update=True,
        dry_run=dry_run,
        local_only=local_only,
    )
    if ok:
        print("  ✅ Règles publiées → regles-du-jeu")
    return ok


def process_mode(mode, out_dir, only="all", dry_run=False, local_only=False, complete_only=False, allow_partial=False) -> bool:
    """Traite un mode selon les composants demandés."""
    all_ok = True
    data = collect_mode_assets(mode)
    paths = data["paths"]
    tracking = data["tracking"]
    available = data["available_extraits"]
    new_planches = data["new_extraits"]
    missing_extraits = data["missing_extraits"]
    chances_pdfs = data["chances_pdfs"]
    tickets_files = data["tickets_files"]
    tickets_is_pdf = data["tickets_is_pdf"]
    regles_pdfs = data["regles_pdfs"]

    total_cards = sum(len(p[0].get("card_ids", [])) for p in available)
    new_cards = sum(len(p[0].get("card_ids", [])) for p in new_planches)
    date_str = datetime.now().strftime("%d/%m/%Y")

    print(f"\n{'─' * 55}")
    print(f"  Mode : {mode.upper()}")
    print(f"  Extraits disponibles   : {len(available)}/{len(tracking['planches'])} planches ({total_cards} cartes)")
    if missing_extraits:
        print(f"  ⚠️  Planches manquantes : {len(missing_extraits)} (ex: {', '.join(missing_extraits[:3])})")
    print(f"  Nouveaux non publiés   : {len(new_planches)} planches ({new_cards} cartes)")
    print(f"  Cartes Chance (PDF)    : {len(chances_pdfs)}")
    print(f"  Tickets ({'PDF' if tickets_is_pdf else 'PNG'})         : {len(tickets_files)}")
    print(f"  Règles du jeu (PDF)    : {len(regles_pdfs)}")

    # Garde-fou anti-écrasement : interdire la publication d'un pack complet tronqué
    if missing_extraits and only in ("all", "extraits", "complet") and not allow_partial:
        print(
            f"\n❌ Arrêt de sécurité : {len(missing_extraits)} planche(s) déclarée(s) dans planches_suivi.json "
            f"sont absentes en local."
        )
        print(
            f"   -> Lancez 'python scripts/5_generer_planche_impression.py --mode {mode}' "
            f"(ou 'python run_all.py --mode {mode}') pour les régénérer avant de publier."
        )
        print("   -> Pour ignorer ce garde-fou (non recommandé), ajoutez --allow-partial.")
        sys.exit(1)

    # 1. Règles du jeu
    if only in ("all", "regles"):
        if not publish_regles(regles_pdfs, out_dir, date_str, dry_run=dry_run, local_only=local_only):
            all_ok = False

    # 2. Tickets
    if only in ("all", "tickets"):
        if tickets_files:
            tag_t = f"{mode}-tickets"
            zip_t = os.path.join(out_dir, f"pack_tickets_{mode}.zip")
            make_structured_zip([(p, os.path.basename(p)) for p in tickets_files], zip_t, dry_run=dry_run)
            print(f"\n  ▶ Mise à jour release : {tag_t}")
            ok = publish_release(
                tag_t,
                f"🎟️ {mode.capitalize()} — Tickets",
                notes_tickets(mode, len(tickets_files), tickets_is_pdf, date_str),
                [zip_t],
                update=True,
                dry_run=dry_run,
                local_only=local_only,
            )
            if ok:
                print(f"  ✅ Tickets mis à jour → {tag_t}")
            else:
                all_ok = False
        else:
            print("\n  ℹ️  Aucun fichier de tickets trouvé → release tickets ignorée.")

    # 3. Cartes Chance
    if only in ("all", "chances"):
        if chances_pdfs:
            tag_ch = f"{mode}-cartes-chances"
            zip_ch = os.path.join(out_dir, f"pack_cartes_chances_{mode}.zip")
            make_structured_zip([(p, os.path.basename(p)) for p in chances_pdfs], zip_ch, dry_run=dry_run)
            print(f"\n  ▶ Mise à jour release : {tag_ch}")
            ok = publish_release(
                tag_ch,
                f"🃏 {mode.capitalize()} — Cartes Chance",
                notes_chances(mode, len(chances_pdfs), date_str),
                [zip_ch],
                update=True,
                dry_run=dry_run,
                local_only=local_only,
            )
            if ok:
                print(f"  ✅ Cartes Chance mises à jour → {tag_ch}")
            else:
                all_ok = False
        else:
            print("\n  ℹ️  Aucune planche de cartes Chance trouvée → release ignorée.")

    # 4. Pack incrémental d'extraits + Extraits complets
    if only in ("all", "extraits"):
        if not complete_only and new_planches:
            pack_num = len(tracking["release_packs"]) + 1
            tag = f"{mode}-pack-{pack_num:03d}"
            title = f"🎵 {mode.capitalize()} — Pack {pack_num:03d} (+{new_cards} cartes · {date_str})"
            zip_path = os.path.join(out_dir, f"pack_{pack_num:03d}_{mode}.zip")
            make_structured_zip([(p[1], os.path.basename(p[1])) for p in new_planches], zip_path, dry_run=dry_run)

            print(f"\n  ▶ Création release incrémentale : {tag}")
            ok = publish_release(
                tag,
                title,
                notes_pack(mode, pack_num, new_cards, [p[0] for p in new_planches]),
                [zip_path],
                update=False,
                dry_run=dry_run,
                local_only=local_only,
            )
            if not ok:
                all_ok = False
            elif not dry_run and not local_only:
                tracking["release_packs"].append({
                    "pack": pack_num,
                    "tag": tag,
                    "date": datetime.now().strftime("%Y-%m-%d"),
                    "planche_ids": [p[0]["planche"] for p in new_planches],
                    "cards_count": new_cards,
                })
                save_json(tracking, paths["planches_suivi"])
                print(f"  ✅ Pack {pack_num:03d} publié et enregistré → {tag}")
        elif not complete_only:
            print("\n  ℹ️  Aucune nouvelle planche d'extraits → pas de pack incrémental.")

        if available:
            tag_ex = f"{mode}-extraits-complet"
            zip_ex = os.path.join(out_dir, f"pack_extraits_complet_{mode}.zip")
            make_structured_zip([(p[1], os.path.basename(p[1])) for p in available], zip_ex, dry_run=dry_run)
            print(f"\n  ▶ Mise à jour release extraits complets : {tag_ex}")
            ok = publish_release(
                tag_ex,
                f"🎵 {mode.capitalize()} — Toutes les Cartes Extraits ({total_cards} cartes)",
                notes_extraits_complet(mode, total_cards, len(available), date_str),
                [zip_ex],
                update=True,
                dry_run=dry_run,
                local_only=local_only,
            )
            if ok:
                print(f"  ✅ Extraits complets mis à jour → {tag_ex}")
            else:
                all_ok = False

    # 5. Pack Complet Tout-en-Un du mode
    if only in ("all", "complet"):
        entries = []
        entries.extend((p[1], f"extraits/{os.path.basename(p[1])}") for p in available)
        entries.extend((p, f"cartes_chances/{os.path.basename(p)}") for p in chances_pdfs)
        entries.extend((p, f"tickets/{os.path.basename(p)}") for p in tickets_files)
        entries.extend((p, f"regles/{os.path.basename(p)}") for p in regles_pdfs)

        if entries:
            tag_c = f"{mode}-complet"
            title_c = f"📦 {mode.capitalize()} — Pack Complet ({total_cards} cartes)"
            zip_c = os.path.join(out_dir, f"pack_complet_{mode}.zip")
            make_structured_zip(entries, zip_c, dry_run=dry_run)

            print(f"\n  ▶ Mise à jour pack complet : {tag_c}")
            ok = publish_release(
                tag_c,
                title_c,
                notes_complet(
                    mode,
                    total_cards,
                    len(available),
                    len(chances_pdfs),
                    len(tickets_files),
                    len(regles_pdfs),
                    date_str,
                ),
                [zip_c],
                update=True,
                latest=True,
                dry_run=dry_run,
                local_only=local_only,
            )
            if ok:
                print(f"  ✅ Pack complet mis à jour → {tag_c}")
            else:
                all_ok = False

    return all_ok


def process_all_modes(out_dir, dry_run=False, local_only=False) -> bool:
    """Met à jour le pack global tous modes avec une arborescence propre par mode."""
    modes = get_available_modes()
    entries = []
    summary = []
    date_str = datetime.now().strftime("%d/%m/%Y")
    regles_pdfs = []

    for mode in modes:
        data = collect_mode_assets(mode)
        if not regles_pdfs:
            regles_pdfs = data["regles_pdfs"]

        total = sum(len(p[0].get("card_ids", [])) for p in data["available_extraits"])
        entries.extend((p[1], f"{mode}/extraits/{os.path.basename(p[1])}") for p in data["available_extraits"])
        entries.extend((p, f"{mode}/cartes_chances/{os.path.basename(p)}") for p in data["chances_pdfs"])
        entries.extend((p, f"{mode}/tickets/{os.path.basename(p)}") for p in data["tickets_files"])
        summary.append((mode, total))

    entries.extend((p, f"regles/{os.path.basename(p)}") for p in regles_pdfs)

    if not entries:
        print("❌ Aucune planche trouvée dans les modes disponibles.")
        return False

    zip_all = os.path.join(out_dir, "pack_complet_all_modes.zip")
    make_structured_zip(entries, zip_all, dry_run=dry_run)

    total_all = sum(c for _, c in summary)
    tag = "all-complet"
    title = f"🎮 Tous les Modes — Pack Complet ({total_all} cartes)"

    print(f"\n  ▶ Mise à jour pack global : {tag}")
    ok = publish_release(
        tag,
        title,
        notes_all(summary, len(regles_pdfs), date_str),
        [zip_all],
        update=True,
        dry_run=dry_run,
        local_only=local_only,
    )
    if ok:
        print(f"  ✅ Pack global mis à jour → {tag}")
    return ok


# ─────────────────────────── Main ───────────────────────────────

def main():
    available_modes = get_available_modes()
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    default_out_dir = os.path.join(base_dir, "dist_releases")

    parser = argparse.ArgumentParser(
        description="Construit les packs ZIP et publie/met à jour les Releases GitHub Décibel"
    )
    parser.add_argument("--mode", type=str, choices=available_modes,
                        help=f"Mode à publier ({', '.join(available_modes)}). Omettez avec --all-modes.")
    parser.add_argument("--all-modes", action="store_true",
                        help="Met à jour le pack global tous modes uniquement.")
    parser.add_argument("--only", type=str,
                        choices=["all", "regles", "tickets", "chances", "extraits", "complet"],
                        default="all",
                        help="Composant spécifique à publier (défaut: all).")
    parser.add_argument("--complete-only", action="store_true",
                        help="Ne crée pas de nouveau pack incrémental (met à jour uniquement les packs complets).")
    parser.add_argument("--output-dir", type=str, default=default_out_dir,
                        help="Dossier de sortie des archives ZIP (défaut: dist_releases/).")
    parser.add_argument("--local-only", action="store_true",
                        help="Génère les ZIP localement sans appeler GitHub (idéal pour transfert vers un serveur personnel).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Simule sans créer/modifier de Release GitHub.")
    parser.add_argument("--allow-partial", action="store_true",
                        help="Autorise la publication même si des planches de planches_suivi.json manquent localement.")
    args = parser.parse_args()

    if not args.mode and not args.all_modes:
        if available_modes:
            args.mode = available_modes[0]
            print(f"ℹ️  Aucun --mode spécifié, utilisation du mode par défaut : {args.mode}")
        else:
            parser.print_help()
            sys.exit(1)

    os.makedirs(args.output_dir, exist_ok=True)

    if not args.dry_run and not args.local_only:
        check_gh()

    if args.all_modes:
        ok = process_all_modes(args.output_dir, dry_run=args.dry_run, local_only=args.local_only)
    else:
        ok = process_mode(
            args.mode,
            args.output_dir,
            only=args.only,
            dry_run=args.dry_run,
            local_only=args.local_only,
            complete_only=args.complete_only,
            allow_partial=args.allow_partial,
        )

    if not ok:
        print("\n❌ Certaines releases n'ont pas pu être publiées.")
        sys.exit(1)

    print("\n🎉 Terminé !")


if __name__ == "__main__":
    main()
