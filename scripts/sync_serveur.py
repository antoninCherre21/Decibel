#!/usr/bin/env python3
"""
sync_serveur.py — Synchronisation privée des assets irremplaçables Décibel (.m4a & pochettes .jpg).

Principes :
  - Ne synchronise QUE les fichiers irremplaçables :
      modes/<mode>/assets/fichiers_audio/
      modes/<mode>/assets/pochettes/
  - Les fichiers régénérables (QR codes, cartes PNG, planches PDF) restent locaux.
  - Les releases officielles (ZIP/PDF prêts à imprimer) restent sur GitHub Releases.
  - Les paramètres de connexion sont lus depuis les variables d'environnement ou `.env.server`
    (fichier ignoré par Git, jamais versionné).

Exemples :
  python3 scripts/sync_serveur.py --mode music --push --dry-run
  python3 scripts/sync_serveur.py --mode music --push
  python3 scripts/sync_serveur.py --all-modes --pull
"""
import argparse
import os
import shlex
import shutil
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from utils import get_available_modes, get_paths

ASSET_SUBDIRS = ("fichiers_audio", "pochettes")


def load_server_env(base_dir: str) -> dict:
    """Charge la configuration serveur depuis .env.server puis les variables d'environnement."""
    config = {
        "DECIBEL_SSH_TARGET": "",
        "DECIBEL_SSH_JUMP": "",
        "DECIBEL_SERVER_DIR": "/srv/data/projects/decibel",
    }

    env_path = os.path.join(base_dir, ".env.server")
    if os.path.isfile(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key in config:
                    config[key] = value

    # Les variables d'environnement explicites prennent le dessus sur .env.server
    for key in list(config.keys()):
        if os.environ.get(key):
            config[key] = os.environ[key].strip()

    return config


def build_ssh_command(config: dict) -> list:
    """Construit la commande SSH de base (avec ProxyJump optionnel)."""
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
    if config.get("DECIBEL_SSH_JUMP"):
        cmd.extend(["-J", config["DECIBEL_SSH_JUMP"]])
    return cmd


def ensure_remote_dir(config: dict, remote_path: str, dry_run: bool) -> bool:
    """Crée le dossier cible sur le serveur distant si nécessaire."""
    if dry_run:
        return True
    ssh_cmd = build_ssh_command(config) + [
        config["DECIBEL_SSH_TARGET"],
        f"mkdir -p {shlex.quote(remote_path)}",
    ]
    res = subprocess.run(ssh_cmd, check=False)
    return res.returncode == 0


def sync_mode(mode: str, direction: str, config: dict, dry_run: bool, delete: bool) -> bool:
    """Synchronise fichiers_audio et pochettes pour un mode donné."""
    paths = get_paths(mode)
    target = config["DECIBEL_SSH_TARGET"]
    server_root = config["DECIBEL_SERVER_DIR"].rstrip("/")
    ssh_rsh = " ".join(shlex.quote(part) for part in build_ssh_command(config))

    ok = True
    for sub in ASSET_SUBDIRS:
        local_dir = os.path.join(paths["assets"], sub)
        remote_dir = f"{server_root}/modes/{mode}/assets/{sub}"

        if direction == "push":
            if not os.path.isdir(local_dir):
                print(f"ℹ️  Dossier local absent, ignoré : {local_dir}")
                continue
            if not ensure_remote_dir(config, remote_dir, dry_run):
                print(f"❌ Impossible de créer le dossier distant : {remote_dir}")
                ok = False
                continue
            src = f"{local_dir}/"
            dst = f"{target}:{remote_dir}/"
        else:
            if not dry_run:
                os.makedirs(local_dir, exist_ok=True)
            src = f"{target}:{remote_dir}/"
            dst = f"{local_dir}/"

        cmd = ["rsync", "-avh", "--progress", "-e", ssh_rsh]
        if dry_run:
            cmd.append("--dry-run")
        if delete:
            cmd.append("--delete")
        cmd.extend([src, dst])

        arrow = "PC → Serveur" if direction == "push" else "Serveur → PC"
        print(f"\n🔄 [{mode}/{sub}] {arrow}{' (DRY-RUN)' if dry_run else ''}")
        print(f"   {src}  ->  {dst}")

        res = subprocess.run(cmd, check=False)
        if res.returncode != 0:
            print(f"❌ Échec rsync pour {mode}/{sub} (code {res.returncode})")
            ok = False

    return ok


def main():
    parser = argparse.ArgumentParser(
        description="Synchronise l'archive privée Décibel (.m4a + pochettes .jpg) avec le serveur."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--mode", default="music", help="Mode à synchroniser (défaut: music)")
    mode_group.add_argument("--all-modes", action="store_true", help="Synchroniser tous les modes disponibles")

    dir_group = parser.add_mutually_exclusive_group()
    dir_group.add_argument("--push", action="store_true", help="Envoyer du PC vers le serveur (défaut)")
    dir_group.add_argument("--pull", action="store_true", help="Récupérer du serveur vers le PC")

    parser.add_argument("--dry-run", action="store_true", help="Simule le transfert sans rien modifier")
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Supprime sur la destination les fichiers absents de la source (désactivé par défaut par sécurité)",
    )
    args = parser.parse_args()

    if not shutil.which("rsync"):
        print("❌ La commande 'rsync' est requise mais introuvable sur cette machine.")
        sys.exit(1)

    base_dir = os.path.dirname(SCRIPT_DIR)
    config = load_server_env(base_dir)
    if not config["DECIBEL_SSH_TARGET"]:
        print("❌ DECIBEL_SSH_TARGET n'est pas configuré.")
        print("   Copiez .env.server.example vers .env.server et renseignez votre cible SSH.")
        sys.exit(1)

    direction = "pull" if args.pull else "push"
    modes = get_available_modes() if args.all_modes else [args.mode]

    all_ok = True
    for mode in modes:
        if not sync_mode(mode, direction, config, args.dry_run, args.delete):
            all_ok = False

    if not all_ok:
        sys.exit(1)
    print("\n✅ Synchronisation terminée avec succès.")


if __name__ == "__main__":
    main()
