# Notes & Subtilités — Future Fiche « Détails des Cartes Chance » (Mode Musique)

> Ce fichier regroupe les cas particuliers et subtilités déjà identifiés pour la future fiche dédiée aux **Cartes Chance** (rangées par numéro **#1 à #24+**) et à la **FAQ en ligne**.
> *À ne pas mettre dans la fiche A5 des règles de base afin de garder cette dernière courte et accessible.*

---

## 1. Interactions avec les Cartes Extrait « Piège » (QR Code Rouge)

- **#8 Bouclier & #21 Ricochet :** ne bloquent **pas** l'effet audio aléatoire d'une Carte Extrait « Piège » (QR code rouge). Ce n'est pas un Malus envoyé par une équipe adverse, mais un événement de la pioche.
- **Effet audio cumulé (#12 Avance Rapide, #13 Chrono 5'', #19 Vinyle Fatigué, #20 Sous le Tunnel) :** sur une Carte Extrait « Piège » (QR code rouge), l'application déclenche déjà un effet audio aléatoire ; **aucun Malus modifiant l'audio** ne peut être ajouté par-dessus. *(Option alternative à trancher si jamais on veut autoriser le cumul plus tard.)*
- **Genre caché (#3 Libre Choix & #11 Choix Imposé) :** le rond central (flèche Play) d'un QR code rouge est **noir** (aucune couleur de genre visible). Une Carte Extrait « Piège » ne peut donc pas être sélectionnée via *Libre Choix* ou *Choix Imposé*.
- **#17 Main de Fer :** permet justement d'imposer une Carte Extrait « Piège » (QR code rouge) à une équipe adverse.

## 2. Parties individuelles (sans équipes)

- Les Cartes Chance conçues uniquement pour le jeu en équipe sont défaussées et immédiatement remplacées par une nouvelle pioche :
  - **#22 « Silence dans la Salle »**
  - **#23 « En Solo »**
- Toutes les autres cartes restent jouables en individuel.

## 3. Points d'harmonisation technique à ne pas oublier

- **Noms des effets audio dans `webapp/scanner.html`** à aligner avec `modes/music/db_cartes_chances.json` :
  - `Avance Rapide` (×2) → déjà aligné (#12)
  - `Ralenti` (×0.5) → renommer en **Vinyle Fatigué** (#19)
  - `Silence Radio` (5 s) → renommer en **Chrono 5''** (#13)
  - `Grésillement` (Haché) → renommer en **Sous le Tunnel** (#20)
- **Nouvelles Cartes Chance en cours de réflexion :** voir [docs/IDEES_CARTES_CHANCES_V2.md](../IDEES_CARTES_CHANCES_V2.md).
