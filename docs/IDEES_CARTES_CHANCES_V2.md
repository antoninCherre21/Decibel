# Idées de Nouvelles Cartes Chance — Décibel (Extension / V2)

> **Document provisoire de game design** — Ce fichier regroupe les pistes d'extension pour passer le paquet de **40 cartes (5 planches A4)** à **48 cartes (6 planches A4 complètes, soit +8 exemplaires)**, sans modifier pour l'instant la base validée [`db_cartes_chances.json`](../modes/music/db_cartes_chances.json).

## État actuel du paquet (V1 — 38 cartes / 5 planches, 2 places libres)
- **Bonus (vert)** : 8 cartes uniques — **16 exemplaires** (42,1 %)
- **Malus (rouge)** : 11 cartes uniques — **13 exemplaires** (34,2 %) *(après suppression de Main de Fer ×2 — **ID `17` laissé vacant**, les cartes `18` à `24` conservent leurs numéros d'origine ; la première carte V2 ajoutée reprendra l'ID `17` !)*
- **Interaction (violet)** : 4 cartes uniques — **9 exemplaires** (23,7 %)

> **Bilan V1 + V2 (+18 exemplaires → 56 cartes / 7 planches A4 pleines, ou +10 exemplaires → 48 cartes / 6 planches A4 pleines) :**
> - Avec **+18 exemplaires** (les 16 cartes V2 + 2 Malus pour combler les 2 places libérées par *Main de Fer*) : **22 Bonus (39,3 %) · 17 Malus (30,4 %) · 17 Interaction (30,4 %)** = **56 cartes** !

---

## 1. Cartes retenues à creuser

### 1. « Veto » / « Coup de Frein » *(Interaction · violet · ×2)*
- **Concept** : Miroir exact du *Bouclier* (`08`), joué en réaction lorsqu'une équipe adverse active un Bonus.
- **Décision d'équilibrage** : **Annuler & défausser** la carte Bonus (et non la voler, ce qui serait trop fort face à *Pickpocket*). En catégorie **Interaction (violet)** pour signifier son usage réactif et éviter les chaînes infinies avec *Bouclier*.
- **Piste de formulation** :  
  *Une équipe se donne un coup de pouce ?* **Annulez immédiatement la carte Bonus qu'elle vient de jouer !**
- **Piste de logo** : Une carte carrée barrée d'une croix ou d'un panneau « stop » violet, ou une main levée « stop » devant une carte.

### 2. « Indice Artiste » / « Qui Chante ? » *(Bonus · vert · ×2)*
- **Concept** : Cousin direct de *Zoom Décennie* (`02`). Très fort stratégiquement car connaître l'artiste aide à dater le morceau ET facilite le doublé artiste + titre pour regagner une carte Chance.
- **Piste de formulation** :  
  *Un trou de mémoire sur l'interprète ?* **Demandez au DJ de vous révéler l'artiste de l'Extrait !**
- **Piste de logo** : Une silhouette de buste/chanteur avec un point d'interrogation vert ou une étiquette « nom » / badge micro.

### 3. « Jackpot » / « Double Pioche » *(Bonus · vert · ×2)*
- **Concept** : Pioche immédiate de 2 cartes Chance. Nourrit les mains en Bonus/Interactions et équilibre l'arrivée de *Veto*.
- **Piste de formulation** :  
  *Besoin de munitions ?* **Piochez immédiatement deux nouvelles cartes Chance !**
- **Piste de logo** : Deux cartes Chance en éventail avec un `+2` vert, ou une main tirant 2 cartes.

### 4. « En Duo » / « Alliance » *(Interaction · violet · ×1 ou ×2)* — **VALIDÉE (V2)**
- **Concept** : S'allier avec une équipe adverse sur l'Extrait en cours.
- **Mécanique validée (Disque d'Or)** :
  - Si l'alliance réussit : l'équipe active garde la carte Extrait sur sa frise, et l'équipe alliée remporte un **Disque d'Or** (carte/jeton doré dédié, posé à côté de la frise, qui compte comme **+1 point bonus** vers la victoire sans bloquer d'année sur la frise).
- **Piste de formulation** :  
  *L'union fait la force !* **Alliez-vous avec une équipe sur cet Extrait : si vous réussissez, vous gagnez l'Extrait et elle remporte un Disque d'Or !**
- **Piste de logo** : Deux silhouettes / deux mains qui se serrent (ou deux cartes carrées reliées par un arc violet).

### 5. « Passe-Droit » / « Coup de Grâce » / « Express » *(Bonus · vert · ×1)* — **VALIDÉE (V2 — à tester en partie)**
- **Concept** : Remporter directement l'Extrait de son tour sans avoir à le placer (sans condition de retard — la tension vient du fait qu'il faut attendre son prochain tour pour la jouer, laissant le temps aux adversaires de tenter un *Pickpocket*, un *Échange de Mains* ou un *Veto* !).
- **Exemplaires** : `×1` (carte rare, à ajuster après playtest si trop forte).
- **Piste de formulation** :  
  *Pas le temps de réfléchir ?* **Remportez directement l'Extrait de ce tour et placez-le sur votre frise !**
- **Piste de logo** : Une fusée verte qui décolle ou une flèche de raccourci sautant directement sur la frise.

### 6. « Échange de Mains » *(Interaction · violet · ×1 ou ×2)* — **VALIDÉE (V2)**
- **Concept** : Échangez toute votre main de cartes Chance (sauf cette carte) avec celle d'une équipe adverse — redoutable quand on a peu de cartes en main face à une équipe qui stocke (ou qui garde un *Passe-Droit* pour le tour suivant !).
- **Piste de formulation** :  
  *L'herbe est plus verte ailleurs ?* **Échangez toutes vos cartes Chance en main avec celles d'une équipe adverse !**
- **Piste de logo** : Deux éventails de cartes qui se croisent avec des flèches d'échange violettes.

---

## 2. Nouvelles idées bonus en réserve

### 7. « Entracte » / « Pause » *(Malus · rouge · ×1 ou ×2)* — **VALIDÉE (V2)**
- **Concept** : Miroir Malus de *Combo* (`06`) : fait passer son prochain tour à une équipe adverse (façon Uno). À limiter à `×1` ou `×2` max pour garder du rythme autour de la table.
- **Piste de formulation** :  
  *Besoin de souffler ?* **L'équipe adverse de votre choix passe son prochain tour !**
- **Piste de logo** : Un gros symbole **Pause (`||`)** rouge dans un bouton lecteur / vinyle.

### 8. « Changement de Sens » *(Interaction · violet · ×1)* — **VALIDÉE (V2)**
- **Concept** : Inverse le sens du jeu autour de la table (classique Uno, ultra simple, zéro règle à retenir, super drôle pour retarder le tour du leader).
- **Piste de formulation** :  
  *On inverse la cadence !* **Changez immédiatement le sens du tour autour de la table !**
- **Piste de logo** : Deux flèches courbes en sens inverse (ou un vinyle qui repart en sens inverse).

### 9. « Coup d'Œil » / « Faites votre Marché » *(Bonus · vert · ×1 ou ×2)* — **VALIDÉE (V2)**
- **Concept** : Regardez secrètement les 3 premières cartes de la pioche Chance, gardez-en une et remettez les autres sous la pioche.
- **Piste de formulation** :  
  *Faites votre marché !* **Regardez les 3 prochaines cartes Chance, gardez-en une et remettez les autres sous la pioche !**
- **Piste de logo** : Trois cartes en éventail sous une loupe ou un œil vert.

---

## 2. Idées en réserve (à mûrir)

### 10. « Quitte ou Double » *(Interaction · violet · ×1)* — *À réfléchir (complexité)*
- **Concept** : Misez une carte de votre frise avant de placer votre Extrait : si vous réussissez, vous remportez l'Extrait **plus un Disque d'Or** (+2 points d'un coup !) ; si vous échouez, vous défaussez la carte misée ! Réutilise le **Disque d'Or** imaginé pour *En Duo*.
- **Note de vigilance** : Mécanique sympa mais **un peu plus complexe** que les autres cartes Chance — à garder sous le coude et simplifier si besoin avant de l'intégrer.
- **Piste de formulation** :  
  *Tout pour le tout !* **Misez une carte de votre frise : réussissez l'Extrait pour gagner un Disque d'Or, sinon défaussez-la !**
- **Piste de logo** : Un Disque d'Or au-dessus d'une balance ou d'une pièce qui tourne.

### 11. « Miroir » / « Copieur » *(Interaction · violet · ×1)* — **VALIDÉE (V2)**
- **Concept** : Jouée en réaction quand une autre équipe joue une carte Chance : on laisse l'équipe résoudre son effet normalement, puis on **récupère sa carte Chance dans sa propre main** (au lieu qu'elle parte en défausse) pour la jouer plus tard ! Zéro effort de mémoire, 100 % physique sur la table (précisé dans le livret de règles, arbitré par le DJ).
- **Piste de formulation** :  
  *Belle idée, on prend la même !* **Récupérez dans votre main la carte Chance qu'une équipe vient de jouer !**
- **Piste de logo** : Deux cartes identiques face à face dans un miroir violet.

---

## 3. Idées écartées (pour mémoire)
- **« Rappel » (écouter un autre passage)** : écartée car les aperçus iTunes/Apple Music font 30 secondes fixes sans autre extrait disponible.
- **Voler un Bonus adverse au lieu de l'annuler** : écartée car trop puissante (double swing + redondant/supérieur à *Pickpocket*).
- **« Patate Chaude » (refiler son Extrait à un adversaire)** : écartée car soit on rejoue un Extrait (doublon avec *Seconde Chance*), soit on perd son tour pour offrir un essai gratuit à l'adversaire.
- **« Duel » (premier à crier titre + artiste)** : écartée car trop risquée de faire un gros flop si aucune des deux équipes ne connaît le morceau.
- **« Cartes sur Table » (révéler sa main)** : écartée car trop faible / peu d'impact concret sur l'issue de la partie.
- **« Avant ou Après ? »** : écartée car utilisée quasiment de la même façon que *Double Chance* (`10`).
- **« Nouveau Tirage » (défausser et repiocher la main adverse)** : écartée car trop aléatoire à l'aveugle (risque d'améliorer la main adverse).
- **« Robin des Bois » (le leader donne une carte au dernier)** : écartée car n'avantage pas directement l'équipe qui la joue.
- **« Coup Double »** : écartée car trop conditionnelle / risque de rester bloquée en main sans jamais être jouée.
- **« Verrou » (interdire de jouer une carte Chance)** : écartée car redondante avec *Veto* (et une équipe ne peut de toute façon pas cumuler plusieurs bonus au même tour).
