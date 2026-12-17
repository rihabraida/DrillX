# DrillX | Du profil gamma au plan de prélèvement P₂O₅

## Ma contribution en une minute

> J’ai pris comme point de départ la question que nous devons résoudre sur le terrain. Si nous avons un nombre limité d’analyses, à quelles profondeurs prélever et comment justifier ce choix ?
>
> J’ai ajouté à Diagraphie une vue qui aligne les lectures gamma, leurs rapports, les limites géologiques et les prélèvements sur la même profondeur. J’ai aussi développé un planificateur qui sélectionne des cibles et réserve des témoins. On peut vérifier chaque choix, changer les hypothèses et conserver la version envoyée au laboratoire.
>
> Une anomalie d’uranium équivalent est une raison de prélever. Seul le dosage sur le même intervalle permettra de vérifier la teneur en P₂O₅.

## Démonstration en quatre minutes

Depuis la racine du dépôt, avec Python 3.12 et un navigateur récent, exécuter cette commande.

```sh
python -m Diagraphie.server --port 8770
```

Pour générer la démo autonome sans serveur, exécuter `python Diagraphie/scripts/sampling_demo.py demo.html` puis ouvrir `demo.html`.

1. **0 à 45 s.** Ouvrir la [démo synthétique](http://127.0.0.1:8770/sampling.html?demo=1) sans données de terrain. Pour S10, ouvrir [Diagraphie](http://127.0.0.1:8770/), importer le fichier S10, appliquer les corrections éventuelles et choisir **Log & sampling**. L’exemple S5 de l’application principale est exclu de cet atelier. La démo génère son propre profil.
2. **45 à 105 s.** Cliquer sur la flèche d’une cible dans le tableau. Le profil se centre sur son maximum à un zoom de 4×. Faire défiler les pistes ensemble. Cliquer sur **Libérer**, déplacer le curseur puis cliquer pour le fixer. Montrer le brut en gris, le seuil orange, les barres d’erreur et les plages sans rapport calculable. La ligne du curseur donne la lecture la plus proche.
3. **105 à 165 s.** Ouvrir **Méthodes & validation**. Comparer les mêmes prélèvements à ×2, ×2,5 et ×3. Montrer un intervalle retenu par une seule règle. Expliquer qu’une pointe locale et un plateau élevé répondent à deux questions différentes. Les nombres sont des lectures, parfois très voisines, sans garantie d’indépendance.
4. **165 à 240 s.** Dans **Versions & exports**, enregistrer le scénario. Dans **Échantillonnage**, diminuer le budget et recalculer. Vérifier que des témoins subsistent. Modifier une borne, appliquer la ligne et vérifier son rôle. Comparer les versions puis exporter le plan CSV et le rapport HTML imprimable.

## Ce que calcule l’atelier

### Pistes et qualité

K est exprimé en %, eU et eTh en ppm. La notation « e » désigne les concentrations équivalentes déduites du signal gamma. Les valeurs brutes restent rattachées à leur profondeur d’origine par identifiant de lecture. Les traitements utilisent les valeurs de la révision appliquée. Après une nouvelle correction dans Diagraphie, rouvrir l’atelier.

| Rapport | Calcul et unité | Cas masqués par défaut |
|---|---|---|
| eU/eTh | ppm / ppm, sans dimension | eTh ≤ 0,5 ppm |
| eTh/K | ppm par point de % K | K ≤ 0,1 % |
| eU/K | ppm par point de % K | K ≤ 0,1 % |

Chaque rapport utilise les deux mesures de la même ligne. Une valeur manquante, négative ou un dénominateur trop petit donne un vide. Le CSV des mesures en indique la raison. Les planchers sont des réglages exploratoires modifiables. Leur remplacement exige les caractéristiques de l’instrument et les conditions de mesure.

Les barres sur les éléments reprennent les erreurs du fichier. Activer **Erreurs 1σ vérifiées** seulement après vérification documentaire et saisir la référence. Le logiciel enregistre cette déclaration. Il ne certifie pas la sonde. Le filtre exige alors deux erreurs positives et chaque signal au moins égal à 2 fois son erreur par défaut. Pour R = A/B et des erreurs indépendantes, σR ≈ √[(σA/B)² + (AσB/B²)²]. Des erreurs corrélées exigeraient un terme de covariance. Le réglage signal/σ et le multiplicateur d’anomalie sont indépendants.

### Géologie et prédiction

- **Par défaut**, seules les lectures de S10 alimentent le plan réel. Les colonnes d’unités et de P₂O₅ restent vides en l’absence d’information activée. Un tiret signifie indisponible.
- **Contacts saisis** en mètres, séparés par un point-virgule, par exemple `3.2;7.8;12.4`. Ils ont priorité. Documenter leur provenance dans le dossier de terrain. Les unités U1, U2, etc. suivent la profondeur.
- **Modèle en option**. Seule une application à jour du modèle de Diagraphie est affichée. Les séries contiguës de même lithologie prédite constituent des unités. Un modèle entraîné sur le jeu synthétique F1 n’apporte aucune validation de terrain. Les teneurs prédites ne classent jamais les cibles. Les unités activées peuvent modifier le plan.
- **Contacts automatiques en option** en l’absence de contacts saisis et de classes prédites actives. Deux fenêtres contiguës d’environ 0,5 m chacune, avec au moins cinq lectures chacune, comparent les médianes K et eTh séparément. Un contraste atteignant une dispersion robuste globale de l’élément crée un candidat. Le plus fort contraste passe en premier. Les limites sont espacées d’au moins une fenêtre et dix lectures avec au moins dix lectures aux extrémités. Les fenêtres incomplètes ou traversant une lacune sont ignorées. Cette heuristique peut sursegmenter. Vérifier chaque contact sur la carotte avant utilisation.
- La règle **Par unité** recalcule le fond eU dans chaque unité. Si une unité est trop courte ou constante, elle reste sans seuil. Une limite déduite du même signal ne fournit pas une preuve indépendante.

### Pourquoi comparer plusieurs seuils ?

Pour les lectures admissibles, calculer la médiane m, puis la médiane des écarts absolus MAD = médiane(|eU − m|). Définir s = 1,4826 × MAD. La constante met cette dispersion à l’échelle de l’écart-type pour une distribution normale. Elle ne prouve aucune normalité. Une alerte globale exige eU > m + k × s avec au moins dix lectures valides et une MAD positive.

| Règle | Question |
|---|---|
| ×2, ×2,5, ×3 et k libre | Quelles zones restent visibles quand on durcit la sélection ? |
| Z modifié > 3,5 | Quels excès dépassent le repère robuste unilatéral inspiré du NIST ? |
| MAD brute ×2 et ×3 | Quel serait l’effet d’omettre le facteur 1,4826 ? |
| Tukey | La lecture dépasse-t-elle Q3 + 1,5 × (Q3 − Q1) ? |
| Hampel local ×3 | La lecture dépasse-t-elle le fond local à ±0,25, ±0,50 ou ±1 m par défaut ? |
| Par unité ×2 | Le contraste persiste-t-il dans l’unité considérée ? |

×2 sert à explorer avec une plus grande sensibilité potentielle. ×3 impose un excès plus important. Aucune publication citée ne fixe le k optimal de S10. Plusieurs règles partagent les mêmes données. Leur accord ne donne pas une probabilité de phosphate. Hampel compte les échelles qui signalent au moins une lecture de l’intervalle. Un plateau peut devenir son propre fond local.

Le regroupement s’interrompt à une lecture non signalée ou à une lacune supérieure à 1,5 fois le pas médian par défaut. L’étendue va du premier au dernier centre. Une lecture isolée a une étendue nulle. La longueur physique du prélèvement relève d’un réglage distinct.

## Comment le plan est construit

1. Le plafond est le plus petit des deux nombres entre le maximum demandé et la partie entière de budget / coût unitaire. Les valeurs 3 000 MAD, 300 MAD par analyse, dix analyses et deux témoins illustrent un scénario. Ici MAD désigne le dirham marocain. Aucun devis n’est engagé.
2. À chaque centre, proposer une fenêtre de longueur égale au maximum entre longueur minimale et résolution déclarée. La valeur initiale de 0,25 m est illustrative. Une résolution à zéro signifie inconnue. Les débuts sont arrondis au millimètre. On inclut le début et on exclut la fin. Deux lectures au moins, aucune lacune interne excessive et aucun chevauchement sont exigés.
3. Réserver les témoins. Si le budget le permet, choisir une première cible. Les cibles ont au moins une alerte retenue. À espacement égal, privilégier la fraction de lectures signalées, puis la moyenne eU. Préférer des centres séparés d’au moins deux longueurs quand c’est possible.
4. Les témoins ont une moyenne ≤ m sans alerte. Privilégier la même unité que la cible si possible. Chercher d’abord un niveau faible puis un niveau proche de la médiane en favorisant la séparation jusqu’à un tiers du profil. Si les témoins manquent, conserver les places et signaler le déficit.
5. Alterner cibles, niveaux intermédiaires au-dessus de m + s, bords de contact et fond restant selon les disponibilités. Les fenêtres automatiques ne traversent pas les limites connues. Un bord de contact se situe à un pas ou moins d’une limite. Pour tester les deux côtés, ajouter manuellement le vis-à-vis sans mélanger les unités.
6. Une modification manuelle recalcule le rôle. Vérifier les traversées, les alertes QC et les témoins manquants. Pour ajouter au curseur quand le plan est plein, retirer une ligne au préalable. Le changement de méthode ou de contraintes régénère le plan après confirmation.

**Limite importante.** Cette sélection déterministe cible des contrastes. Elle ne constitue pas un échantillon aléatoire représentatif du gisement. Pour estimer une performance généralisable, réserver des intervalles indépendants ou tirés au sort par strate, consigner la règle avant les résultats et prévoir le contrôle qualité du laboratoire. Les témoins géologiques ne remplacent pas les blancs, standards et duplicatas.

## Retour du laboratoire

Le plan CSV contient une colonne vide `P2O5_pct`. Conserver les identifiants, l’unité de masse, les longueurs réelles et les éventuels décalages de profondeur. Les dosages de S10 servent à vérifier les hypothèses locales. Leur rapprochement avec le CSV se fait à part. Le module de validation externe exclut S10, S5 et F1.

Dans **Méthodes & validation**, fixer le seuil de teneur avant de consulter les résultats et recalculer. Charger un tableau JSON de forages de laboratoire indépendants. Schéma abrégé, insuffisant pour exécuter un test complet.

```json
[{
  "hole": "A",
  "origin": "laboratory",
  "independent": true,
  "readings": [{"depth_m": 0.025, "eU_ppm": 12.0}],
  "assays": [{"from_m": 0, "to_m": 0.05, "P2O5_pct": 8.0}]
}]
```

Il faut au moins dix lectures par profil, des intervalles disjoints et deux groupes exploitables au minimum. Une lecture signalée suffit à classer un intervalle positif. L’outil retient la meilleure des quatre premières règles globales selon le score F1 d’apprentissage. Il évalue ensuite le forage laissé de côté, ou un bloc de 5 m avec marge de 1 m si un seul forage est disponible. Les fonds utilisent tout le profil gamma sans les teneurs. Les blocs proches peuvent rester corrélés. Préférer plusieurs forages indépendants. Les deux classes doivent être présentes dans chaque apprentissage et dans le bilan global.

La précision est la part des positifs prédits confirmés. Le rappel est la part des positifs réels retrouvés. FPR mesure la fraction de négatifs signalés. F1 combine précision et rappel. IoU compare les longueurs d’intersection et d’union. Le coût affiché pour ce test correspond aux prédictions positives. Ce test évalue les règles globales, sans valider le plan budgétaire ou un modèle de teneur.

## Reproductibilité et intégration

- **Versions & exports** conserve sur demande les scénarios dans le navigateur, pour la même origine et la même empreinte. Les différences +/− comparent les bornes exactes. Une actualisation perd les modifications non enregistrées. Le rapport HTML, le SVG vectoriel et les CSV fonctionnent hors ligne après export. L’audit JSON inclut paramètres, historique et empreintes. Conserver l’original séparément.
- La branche `feature/s10-geological-viewer-and-sampling` part de `Diagraphie` au commit `9586aeb`. Cibler **Diagraphie** pour la revue. Les boutons ouvrent un atelier séparé. Le parcours d’origine reste disponible. Cette contribution remplace l’ancien correctif de revue. Ne pas cumuler les deux.
- Le calcul est dans `static/screening-core.mjs` et `static/sampling-core.mjs`. Le rendu vectoriel est dans `static/log-viewer.mjs`. L’interface est dans `static/sampling.mjs`. Le serveur fournit les fichiers et l’empreinte SHA-256 de l’import. Les fichiers de terrain et les exports privés restent hors de cette contribution.
- Depuis la racine du dépôt, vérifier avec Python et Node 22. Le workflow GitHub reprend ces contrôles après publication.

```sh
python -m unittest discover -s Diagraphie/tests
node Diagraphie/tests/screening.mjs
node Diagraphie/tests/sampling.mjs
node --check Diagraphie/static/sampling.mjs
```

## Repères bibliographiques

- [AIEA, TECDOC-1363](https://www-pub.iaea.org/mtcd/publications/pdf/te_1363_web.pdf#page=99) pour la spectrométrie gamma et les précautions d’interprétation des rapports.
- [Reimann, Filzmoser et Garrett, 2005](https://doi.org/10.1016/j.scitotenv.2004.11.023) pour la détermination du fond géochimique et la comparaison de seuils.
- [Documentation statistique R](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/mad.html) pour la définition et la normalisation de la MAD.
- [NIST](https://itl.nist.gov/div898/handbook/eda/section3/eda35h.htm) pour le score Z modifié et [Hampel](https://www.mathworks.com/help/signal/ref/hampel.html) pour le principe du filtre local.
- [Roberts et al., 2017](https://doi.org/10.1111/ecog.02881) pour le choix de groupes de validation en présence de dépendance spatiale.
