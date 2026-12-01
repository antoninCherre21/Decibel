#!/usr/bin/env python3
"""
run_all.py — Orchestrateur complet et idempotent du pipeline Décibel.

Enchaîne dans l'ordre :
  0. scripts/0_recherche_API.py          (nouveaux titres dans to_add.json)
  1. scripts/1_download.py               (télécharge nouveautés + rattrape tous les assets manquants de db.json)
  2. scripts/2_Verification_BDD.py       (vérification doublons, genres, stats)
  *. scripts/sync_serveur.py             (push des assets vers votre serveur si .env.server est configuré)
  3. scripts/3_generer_qrcodes.py        (QR codes manquants ou forcés)
  4. scripts/4_generer_cartes_musique.py (cartes recto/verso manquantes ou forcées)
  5. scripts/5_generer_planche_impression.py (régénère les planches manquantes + crée les nouvelles)
  6. scripts/6_auto_create_release.py    (publie/met à jour les Releases GitHub avec garde-fou anti-écrasement)

Exemples :
  python run_all.py
  python run_all.py --mode music
  python run_all.py --mode music --force
  python run_all.py --mode music --ids 42,500
  python run_all.py --mode music --skip-audio --skip-release
  python run_all.py --mode music --dry-run
"""
import argparse
import os
import subprocess
import sys


def detect_modes(base_dir: str) -> list:
    """Détecte automatiquement les modes disponibles dans le dossier modes/."""
    modes_dir = os.path.join(base_dir, "modes")
    if not os.path.isdir(modes_dir):
        return []
    return sorted([
        d for d in os.listdir(modes_dir)
        if os.path.isdir(os.path.join(modes_dir, d)) and not d.startswith(".")
    ])


def server_sync_configured(base_dir: str) -> bool:
    """Indique si .env.server ou DECIBEL_SSH_TARGET est configuré."""
    if os.environ.get("DECIBEL_SSH_TARGET", "").strip():
        return True
    env_path = os.path.join(base_dir, ".env.server")
    if os.path.isfile(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s.startswith("DECIBEL_SSH_TARGET=") and s.split("=", 1)[1].strip().strip('"').strip("'"):
                    return True
    return False


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(base_dir)

    modes_disponibles = detect_modes(base_dir)
    if not modes_disponibles:
        print("❌ Aucun mode trouvé dans le dossier 'modes/'. Abandon.")
        sys.exit(1)

    parser = argparse.ArgumentParser(description="Orchestrateur global du pipeline Décibel")
    parser.add_argument("--mode", type=str, choices=modes_disponibles, default=None,
                        help=f"Mode de jeu ({', '.join(modes_disponibles)}). Interactif si omis.")
    parser.add_argument("--force", action="store_true",
                        help="Régénère/retélécharge tous les fichiers sans exception.")
    parser.add_argument("--ids", type=str, default=None,
                        help="Cible uniquement certains IDs (ex: '42,500' ou '10-20').")
    parser.add_argument("--skip-audio", action="store_true",
                        help="Ne télécharge pas les .m4a lors de l'étape 1 (pochettes uniquement).")
    parser.add_argument("--no-sync-server", action="store_true",
                        help="Désactive l'envoi automatique des médias vers le serveur privé.")
    parser.add_argument("--skip-release", action="store_true",
                        help="Ne lance pas l'étape 6 (création/mise à jour des Releases GitHub).")
    parser.add_argument("--local-only", action="store_true",
                        help="Génère les ZIP de release localement (sans appeler GitHub).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Simule le sync serveur et la publication des Releases.")
    args = parser.parse_args()

    print("=" * 60)
    print(" Bienvenue dans le processus global Décibel")
    print("=" * 60)

    if args.mode:
        mode = args.mode
    else:
        print("\nModes disponibles :")
        for i, m in enumerate(modes_disponibles):
            print(f"  {i + 1}. {m}")
        choix = input("\nEntrez le numéro du mode à générer (défaut: 1) : ").strip()
        mode = modes_disponibles[0]
        if choix.isdigit() and 1 <= int(choix) <= len(modes_disponibles):
            mode = modes_disponibles[int(choix) - 1]

    print(f"\n🚀 Lancement du processus pour le mode : {mode.upper()}")

    # Construction dynamique de la chaîne de commandes cohérentes
    common_flags = []
    if args.force:
        common_flags.append("--force")
    if args.ids:
        common_flags.extend(["--ids", args.ids])

    pipeline = []

    # Étape 0 : uniquement hors mode --ids ciblé
    if not args.ids:
        pipeline.append(("scripts/0_recherche_API.py", ["--mode", mode]))

    # Étape 1 : téléchargement nouveautés + rattrapage automatique des assets manquants
    s1_args = ["--mode", mode] + common_flags
    if args.skip_audio:
        s1_args.append("--skip-audio")
    pipeline.append(("scripts/1_download.py", s1_args))

    # Étape 2 : vérification BDD
    pipeline.append(("scripts/2_Verification_BDD.py", ["--mode", mode]))

    # Étape optionnelle : synchronisation vers le serveur privé (si configuré)
    sync_script = "scripts/sync_serveur.py"
    if not args.no_sync_server and os.path.isfile(sync_script):
        if server_sync_configured(base_dir):
            sync_args = ["--mode", mode, "--push"]
            if args.dry_run:
                sync_args.append("--dry-run")
            pipeline.append((sync_script, sync_args))
        else:
            print("ℹ️  Synchronisation serveur ignorée (.env.server non configuré).")

    # Étapes 3, 4, 5 : génération idempotente des QR, cartes et planches PDF
    pipeline.append(("scripts/3_generer_qrcodes.py", ["--mode", mode] + common_flags))
    pipeline.append(("scripts/4_generer_cartes_musique.py", ["--mode", mode] + common_flags))
    pipeline.append(("scripts/5_generer_planche_impression.py", ["--mode", mode] + common_flags))

    # Étape 6 : publication des Releases modulaires
    if not args.skip_release:
        s6_args = ["--mode", mode]
        if args.local_only:
            s6_args.append("--local-only")
        if args.dry_run:
            s6_args.append("--dry-run")
        pipeline.append(("scripts/6_auto_create_release.py", s6_args))

    for script, script_args in pipeline:
        print(f"\n{'=' * 60}")
        print(f"▶ Lancement de : {script} {' '.join(script_args)}")
        print(f"{'=' * 60}\n")

        result = subprocess.run([sys.executable, script] + script_args)

        if result.returncode != 0:
            if "2_Verification_BDD.py" in script:
                print("\n❌ Arrêt : des erreurs ont été détectées dans la base de données !")
                print(f"   -> Consultez 'modes/{mode}/erreurs.txt' pour les détails.")
                print(f"   -> Pour ignorer une erreur, copiez la ligne exacte dans 'modes/{mode}/erreurs_ignorees.txt'.")
                print(f"   -> Pour corriger manuellement, éditez 'modes/{mode}/db.json'.")
            else:
                print(f"\n❌ Erreur rencontrée lors de l'exécution de {script}.")

            print("\nArrêt du processus global.")
            sys.exit(result.returncode)

        print(f"\n✅ {script} terminé avec succès.")

    print(f"\n{'=' * 60}")
    print("🎉 Tous les scripts ont été exécutés avec succès !")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
