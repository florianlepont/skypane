# Autonomie de la batterie : ce que le tableau dit, et ce qui manque (en français)

Ce tableau compare les intervalles entre eux. Il ne peut pas encore dire combien de mois la batterie tiendra. La raison est simple : personne n'a encore vidé cette batterie complètement, du plein jusqu'à l'arrêt du cadre. Sans cette mesure, on peut dire « plus longtemps » ou « moins longtemps » qu'à 5 minutes, mais pas « tant de jours ».

Vous n'avez rien à faire pour l'instant. Si quelque chose n'est pas clair, écrivez-moi dans le chat.

Quelques mots :

- **Intervalle** : le temps entre deux réveils du cadre. À 5 minutes, il se réveille toutes les 5 minutes.
- **Facteur** : combien de fois plus longtemps la batterie devrait tenir, par rapport à l'intervalle de 5 minutes. Un facteur de 2 veut dire « deux fois plus longtemps ». Un facteur de 0,5 veut dire « deux fois moins longtemps ».
- **Fourchette** : la plus petite et la plus grande valeur raisonnables. Plus elle est large, moins on est sûr.
- **Estimation relative** : un calcul à partir de la baisse de tension de la batterie. Ce n'est pas une mesure du courant, et ce n'est pas une capacité en mAh. Les 10000 mAh et 3000 mAh sont les chiffres écrits sur les batteries, pas des mesures.

## Ce que dit le tableau

Pour le cadre 13,3 pouces (batterie 10000 mAh annoncés). Lecture : « à tel intervalle, la batterie devrait durer entre X et Y fois plus (ou moins) qu'à 5 minutes ». Estimations relatives.

| Intervalle entre deux réveils | Facteur, fourchette |
|---|---|
| 1 minute | entre 0,3 et 0,8 (donc moins longtemps) |
| 5 minutes | 1 : c'est la référence (avec 1 minute, les deux seuls intervalles réellement mesurés) |
| 10 minutes | entre 1,3 et 2,4 |
| 15 minutes | entre 1,6 et 3,7 |
| 30 minutes | entre 2,1 et 8,4 |
| 1 heure | entre 2,5 et 19 |

Avec la nouvelle idée (le cadre vérifie toutes les 5 minutes mais ne redessine l'écran que toutes les 15 minutes à 12 heures), la batterie devrait durer entre 1,5 et 2,9 fois plus longtemps si l'écran est redessiné toutes les 15 minutes, et entre 3,0 et 18 fois plus longtemps s'il ne l'est que toutes les 12 heures. Le détail de chaque ligne est dans `hardware/PACK-AUTONOMY.md` et dans `hardware/logs/autonomy-output.txt`. Le cadre 7,3 pouces (3000 mAh annoncés) donne des chiffres presque identiques, dans le même fichier.

## Pourquoi les fourchettes sont larges, surtout pour 15 minutes et 1 heure

Les intervalles de 10 minutes, 15 minutes, 30 minutes et 1 heure n'ont jamais tourné sur un cadre équipé pour mesurer. Leur fourchette est donc élargie volontairement, et voici pourquoi :

- aucune période de mesure n'a eu lieu à ces intervalles ;
- la reconnexion Wi-Fi sécurisée après un long sommeil n'a pas été testée ;
- l'horloge de veille du cadre retarde d'environ 0,5 %, et on ne l'a vérifié qu'à 1 minute et 5 minutes ;
- à ces intervalles, on suppose que l'image a presque toujours changé (un avion passe environ toutes les 30 secondes, d'après vous, le 3 novembre 2026). C'est une hypothèse, pas une mesure.

La largeur de cet élargissement est un choix, pas un calcul. Je l'ai fait croître avec la distance à 5 minutes.

Deux limites supplémentaires, dites franchement :

- Le calcul reproduit mal les trois périodes de mesure sur lesquelles il s'appuie : il prévoit parfois plus de deux fois trop de baisse de tension, parfois un quart de moins. Les fourchettes ci-dessus ne comptent pas cette erreur. Une valeur est donc moins sûre que sa fourchette ne le laisse croire.
- La tension d'une batterie ne baisse pas régulièrement. Sur les presque 4 semaines observées, elle baisse vite au début, presque pas pendant longtemps, puis vite à nouveau autour de 4000 mV. Ce qui a été mesuré dans une zone ne vaut pas forcément dans une autre.

## Pourquoi il n'y a pas de nombre de jours ni de mois

Pour passer du facteur à un nombre de jours, il faut une seule vraie valeur : le temps que met cette batterie à se vider complètement, à un intervalle connu. Alors chaque ligne du tableau se transforme en nombre de jours. Cette valeur n'existe pas encore. Je n'ai donc écrit aucun nombre de jours ou de mois, ni dans les documents ni dans les résultats.

## Ce qui manque, en une phrase chacun

1. **Une décharge complète de cette batterie** : le temps qu'elle met pour se vider, pendant l'essai de validation de batterie prévu, que nous partagerons avec cet essai.
2. **La tension en dessous de 3870 mV, jusqu'à l'arrêt à 3300 mV** : on ne l'a pas encore vue, la batterie est descendue seulement jusqu'à 3862 mV.
3. **Des périodes de mesure à 15 minutes et à 1 heure** : sans elles, ces lignes restent élargies.
4. **La consommation du cadre quand il dort** : on sait seulement qu'elle est petite, pas combien.

La batterie du cadre 7,3 pouces n'a aucune mesure de référence et reste relative.

## Où en est ce point

Il est clos « en attente de données », avec cette raison : le tableau donne des comparaisons entre intervalles avec leurs fourchettes, et pas de nombre de mois. C'est ce que nous avions convenu le 3 novembre 2026, et ce que vous avez confirmé le 7 décembre 2026. Rien n'est demandé de votre part maintenant.
