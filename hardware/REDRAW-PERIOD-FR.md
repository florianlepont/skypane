# Période de redessin : ce que vous verrez sur l'écran (en français)

Rien n'est encore construit. Ce texte vous donne ce qu'il faut pour décider, avant toute mise en ligne. Les chiffres viennent de rejeux sur des périodes déjà enregistrées (deux jours chacune) ; ce sont des estimations hautes, pas des promesses.

## Ce que fait le réglage

Aujourd'hui, à chaque réveil, le cadre vérifie s'il y a un nouvel avion et redessine l'écran s'il y en a un. Le dessin de l'écran est ce qui coûte le plus de batterie. Le nouveau réglage sépare deux choses : la **vérification** (le cadre se réveille et regarde) et le **redessin** (l'écran change vraiment). Avec une période de redessin de 1 h par exemple, le cadre continue de vérifier à son rythme, mais l'écran ne change qu'au plus une fois par heure.

Par défaut, le réglage est désactivé : rien ne change tant que vous ne l'allumez pas.

## Ce que vous verrez sur l'écran

Entre deux redessins, l'écran montre un avion plus ancien. Un avion passe environ toutes les 30 secondes (chiffre que vous m'avez donné). Donc, quand la période est longue, la plupart des avions ne sont jamais affichés. C'est voulu : c'est le prix de l'économie.

Rejeu sur 2 jours, de 6 h à 23 h 30 (heure de Paris). « Jamais affichés » : part des changements d'image qui n'arrivent jamais sur l'écran. « Âge » : depuis combien de temps l'image sur l'écran a été dessinée (maximum, puis moyenne).

Cadre 13,3 pouces (fenêtre du 4 au 6 décembre 2026) :

| Période | Redessins retirés | Jamais affichés | Âge max. / moyen |
|---------|------|------|------------|
| 15 min | 64,0 % | 64,0 % | 26,9 min / 6,3 min |
| 30 min | 81,5 % | 81,2 % | 43,0 min / 14,4 min |
| 1 h | 89,5 % | 89,2 % | 64,3 min / 28,0 min |
| 2 h | 94,5 % | 94,2 % | 122,3 min / 56,9 min |
| 3 h | 96,0 % | 95,7 % | 179,5 min / 84,6 min |
| 6 h | 97,8 % | 97,5 % | 359,9 min / 166,3 min |
| 12 h | 98,8 % | 98,5 % | 718,4 min / 399,7 min |

Cadre 7,3 pouces (fenêtre du 2 au 4 décembre 2026) :

| Période | Redessins retirés | Jamais affichés | Âge max. / moyen |
|---------|------|------|------------|
| 15 min | 62,8 % | 62,8 % | 61,0 min / 7,5 min |
| 30 min | 80,3 % | 79,9 % | 61,0 min / 14,9 min |
| 1 h | 89,0 % | 88,7 % | 96,5 min / 29,8 min |
| 2 h | 93,9 % | 93,5 % | 166,8 min / 59,8 min |
| 3 h | 95,8 % | 95,5 % | 179,9 min / 84,1 min |
| 6 h | 97,7 % | 97,4 % | 359,2 min / 168,3 min |
| 12 h | 98,7 % | 98,4 % | 727,4 min / 318,3 min |

Ces chiffres sont des **rejeux** (calcul sur ce qui s'est vraiment passé). L'âge maximum dépasse parfois la période : c'est quand le cadre a manqué des réveils.

Ce qui ne change pas :

- un changement de réglage dans l'application (thème, mise en page) apparaît en un réveil, sans attendre la fin de la période ;
- les heures calmes, l'écran éteint et l'écran « batterie vide » fonctionnent comme aujourd'hui ;
- à la fin de la période, l'écran montre l'avion le plus récent, pas le plus ancien.

## Ce que ça peut économiser

C'est une estimation **relative** (comparaison de la baisse de tension de la batterie), pas une mesure de courant. Les redessins retirés sont du **calcul** : ci-dessus, jusqu'à 90 % avec 1 h.

Mesures déjà faites sur vos cadres, en millivolts perdus par heure :

- cadre 13,3 pouces : 1,617 (vérification toutes les 60 s, redessin toutes les 5 min), 0,212 (60 s, redessin toutes les 60 min), 0,483 (5 min et 5 min) ;
- cadre 7,3 pouces : 0,627 (60 s, redessin 60 min) contre 0,753 (5 min et 5 min).

À lire ainsi : avec une vérification toutes les 60 s, les vérifications elles-mêmes coûtent le plus, donc une longue période de redessin économise peu. Elle économise beaucoup quand le cadre vérifie toutes les 5 min ou plus. L'intervalle de réveil compte donc autant que la période.

## Les deux questions

Je vous les poserai une par une, plus tard. La mise en ligne elle-même sera demandée à part, avec le coût visible rappelé.

**Question 1 : la forme du réglage.**

- Recommandé : une courte liste de choix nommés (Désactivé, 15 min, 30 min, 1 h, 2 h, 3 h, 6 h, 12 h). Simple, et chaque choix a été rejoué ci-dessus.
- Autre option : un nombre libre de minutes, entre 5 min et 12 h.
- Autre option : votre propre définition.

**Question 2 : un seuil de batterie.**

- Recommandé : pas de seuil séparé. Les protections actuelles (batterie faible, batterie vide) continuent de jouer, et une longue période économise justement de l'énergie quand la batterie est basse.
- Autre option : couper la période sous 3700 mV, comme le fait l'essai actuel du serveur (plus de redessins quand la batterie est basse).
- Autre option : une autre valeur.
