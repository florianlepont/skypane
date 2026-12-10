# Période de redessin : ce que vous verrez sur l'écran (en français)

Le réglage est construit côté serveur et dans l'application, mais pas encore en ligne. Ce texte vous donne ce qu'il faut pour décider, avant toute mise en ligne ; la dernière partie, « La mise en service et le test », est le pas-à-pas. Les chiffres viennent de rejeux sur des périodes déjà enregistrées (deux jours chacune) ; ce sont des estimations hautes, pas des promesses.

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

## La mise en service et le test

Le test se fait sur **les deux cadres en parallèle**, le petit (7,3 pouces) et le grand (13,3 pouces), avec pour chacun une vérification toutes les 5 min et un rafraîchissement de l'image toutes les 1 h. Chaque cadre a sa propre fenêtre de 48 h, sa prévision et son résultat. Rien n'est lancé par moi : la mise en ligne et les réglages sont vos gestes ; je lis seulement le résultat.

**Mes prévisions, écrites avant le test.** Sur 48 h, la tension du petit cadre devrait baisser d'environ 0,22 mV par heure, dans une fourchette de 0,17 à 0,43 mV par heure. Celle du grand cadre devrait baisser d'environ 0,17 mV par heure, dans une fourchette de 0,13 à 0,36 mV par heure. Ce sont des **prévisions**, des estimations relatives de la baisse de tension, pas des mesures de courant, et je ne donne aucun chiffre en mAh. Pour comparaison, le petit cadre a baissé de 0,75 mV par heure avec des vérifications et des redessins toutes les 5 min, et le grand cadre de 0,48 mV par heure. Ces prévisions sont enregistrées dans le dépôt avant que vous allumiez quoi que ce soit ; le test les confirmera ou non.

**Hypothèse de la prévision du grand cadre : il GARDE ses heures calmes pendant toute la fenêtre** (de 23 h 30 à 6 h, heure de Paris, il ne se réveille pas du tout). Si vous coupiez ses heures calmes, la prévision ne vaudrait plus : il faudrait m'en prévenir avant, pour que j'en enregistre une nouvelle.

### 1. Ce qui change et ce que vous verrez

- Pendant le test, chaque cadre vérifie toujours toutes les 5 min, mais son écran ne change qu'au plus une fois par heure. Entre deux redessins, il montre un avion plus ancien : sur les fenêtres rejouées, environ 89 % des changements d'image ne sont jamais affichés avec 1 h, sur les deux cadres. C'est voulu.
- Un changement de réglage dans l'application (thème, mise en page) apparaît en un réveil, soit au plus 5 min.
- Les heures calmes, l'écran éteint et l'écran « batterie vide » fonctionnent comme aujourd'hui : le grand cadre garde les siennes, le petit n'en a pas.
- Rien n'est installé sur le cadre : pas de nouveau logiciel embarqué.

### 2. Mettre en ligne (seulement si ce n'est pas déjà fait)

Je vous dis d'abord si la version en ligne contient déjà le réglage. Si oui, passez à l'étape 3. Sinon :

1. Ouvrez le dépôt sur GitHub, onglet **Actions**, puis le flux **Deploy to production**.
2. Cliquez sur **Run workflow**, gardez la branche **main** et saisissez dans la case de confirmation les 7 premiers caractères du dernier commit de **main** (je vous les donne au moment voulu, et le champ de contrôle CI si le flux le demande).
3. Lancez, puis approuvez l'étape **production** quand GitHub vous la propose.
4. Attendez que le flux soit vert. Je vérifie le résultat en lecture seule.

Cette mise en ligne envoie tout ce qui est déjà fusionné sur **main**, y compris la compression des images côté serveur. Elle ne change rien pour un cadre qui ne l'a pas demandée : il reçoit exactement les mêmes images qu'avant. Je ne lance jamais ce flux moi-même.

### 3. Allumer le réglage sur chacun des deux cadres

Faites les étapes ci-dessous **pour chaque cadre**, l'un après l'autre. Chaque cadre a son propre début de fenêtre.

1. Ouvrez l'application de réglage du cadre (petit, puis grand).
2. Dans la carte « Intervalle de réveil », vérifiez que l'intervalle est **5 min** (changez-le sinon).
3. Dans la liste « Rafraîchissement de l'image », choisissez **1 h**. La phrase sous la liste doit dire qu'un nouvel avion apparaît au plus tard après 1 h, et un changement de réglage au plus tard après 5 min.
4. Enregistrez.
5. **Notez l'heure exacte** de l'enregistrement de ce cadre et dites-la-moi : c'est le début de ses 48 h. Vous me donnez donc deux heures, une par cadre (« petit cadre : heure X », « grand cadre : heure Y »).
6. Sur le grand cadre, ne touchez pas à ses heures calmes : elles restent allumées.

Les deux fenêtres de 48 h peuvent se chevaucher : les deux cadres sont indépendants, vous pouvez donc allumer les deux le même jour, à des heures différentes.

### 4. Facultatif : vérifier qu'un changement de réglage passe tout de suite

Changez le thème, attendez le réveil suivant (au plus 5 min), vérifiez que le nouveau thème est affiché, puis remettez le thème d'origine.

### 5. Pendant 48 h, ne rien changer sur chaque cadre

Ne touchez ni aux réglages, ni à la batterie, ni au câble de charge d'un cadre pendant les 48 h de sa fenêtre. Une recharge ou un redémarrage fausserait la mesure ; si une recharge est nécessaire, elle se fait **avant** de commencer. Aucune mesure du logiciel embarqué ni session sur banc ne doit chevaucher une fenêtre : la vérification sur banc et la mise à jour des trois changements attendent les deux résultats du test.

### 6. Le chemin du retour

À tout moment, sur chaque cadre : dans la liste « Rafraîchissement de l'image », choisissez **Désactivé** et enregistrez. Au réveil suivant, le cadre montre l'avion le plus récent et se comporte comme avant.

### Comment le résultat est jugé

Chaque cadre est jugé séparément, une fois par cadre, avec sa propre prévision et son propre enregistrement de référence. Deux contrôles. Le premier est le comptage : le cadre doit se réveiller toutes les 5 min et redessiner une fois par heure **active**, chacun à 10 % près. Une heure active est une heure de la journée (heure de Paris) où le même cadre a redessiné au moins une fois pendant son enregistrement de référence (5 min / 5 min). Le petit cadre ne change jamais d'image la nuit, et le grand cadre ne se réveille pas pendant ses heures calmes : ils ne peuvent pas redessiner alors, quelle que soit la période, et la nuit n'est donc pas comptée (pour le grand cadre, les heures actives sont de 6 h à 23 h). Les heures actives sont lues dans les données par l'outil, jamais choisies à la main, et il les affiche. Si le comptage est faux, le résultat est « rejeté », quelle que soit la baisse de tension. Le second contrôle est la baisse de tension, comparée à ma prévision et à l'enregistrement de référence ; il n'a pas changé.

## Résultat du test

Les deux cadres sont jugés **démontrés**, chacun contre sa propre référence et sa propre prédiction (exports et sorties du juge dans `hardware/logs/redraw-period-*`).

| Cadre | Fenêtre (UTC) | Prédit (mV/h) | Observé (mV/h) | Référence (mV/h) | Réveils par heure de jour | Redessins par heure active | Verdict |
|-------|---------------|---------------|----------------|------------------|---------------------------|----------------------------|---------|
| 13,3 pouces | 7 déc. 21 h 28 au 9 déc. 21 h 28 | 0,173 (0,135 à 0,358) | 0,021 (-0,004 à 0,047) | 0,483 | 11,89 | 1,03 | démontré |
| 7,3 pouces | 7 déc. 22 h 42 au 9 déc. 22 h 42 | 0,216 (0,166 à 0,428) | 0,202 (0,176 à 0,227) | 0,753 | 11,93 | 0,93 | démontré |

Ce sont des estimations relatives de tension, pas un courant ni des mAh, et elles ne donnent pas d'autonomie en mois. Le grand cadre est démontré parce que sa baisse est inférieure à la référence de plus des deux demi-largeurs. Sa fourchette observée est sous la fourchette prédite. Le petit cadre l'est par les deux règles.

Ce qui s'est passé pendant les fenêtres:

- Le petit cadre avait ses heures calmes activées par erreur: pas de réveil d'environ 23 h 03 à 23 h 36 (Paris) le 7 décembre. Sa fenêtre a été relancée à son premier réveil normal après le redémarrage (22 h 42 UTC).
- Le grand cadre a gardé ses heures calmes (23 h 30 à 6 h) tout le temps, comme prévu: environ 6 h 25 sans réveil chaque nuit.
- Les deux cadres tournaient en fw-v1.2.2 pendant les fenêtres de test et en fw-v1.2.1 pendant leurs références. La comparaison à la référence porte donc aussi cette différence de micrologiciel.
- Le 9 décembre à 20 h 24 UTC, un déploiement a déplacé l'historique du grand cadre vers son propre fichier. Les réveils ont continué toutes les 5 minutes sans trou.
- Deux autres déploiements ont eu lieu pendant les fenêtres (8 décembre 20 h 41 UTC et 9 décembre 12 h 29 UTC) pour d'autres travaux; les réveils sont restés toutes les 5 minutes sur les deux cadres et le rythme des redessins n'a pas changé à ces moments.
