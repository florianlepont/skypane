# Fiche pas à pas pour le propriétaire : mesurer l'énergie d'un réveil (en français)

Cette fiche explique, étape par étape, ce que vous avez à faire pour la mise à jour de test du cadre. Elle est en français simple. Vous n'avez besoin d'aucune compétence technique. Si quelque chose ne se passe pas comme prévu, arrêtez-vous et écrivez-moi dans le chat. Ne devinez pas.

Règles qui valent pour toute la fiche :

- **C'est vous qui décidez et qui cliquez.** Je ne fusionne rien, je ne crée aucune version, je n'approuve aucune étape sur GitHub, je ne planifie aucune installation, je ne branche rien sur le cadre et je ne mets rien en ligne à votre place.
- **Ne me donnez jamais de secret.** Ne collez et ne tapez dans le chat aucun mot de passe, aucune clé, aucun jeton (« token »). Je n'en ai pas besoin. Si un écran vous en demande un, arrêtez-vous et écrivez-moi.
- **Vous pouvez vous arrêter après n'importe quelle étape.** Rien ne force à aller jusqu'au bout.

Quelques mots :

- **Réveil** (ou **visite**) : le moment où le cadre se réveille, appelle le serveur, puis se rendort. Entre deux réveils, il dort.
- **Version du logiciel** (« firmware ») : le programme qui tourne dans le cadre. Une version s'appelle par exemple `fw-v1.0.2`.
- **Tag** : une étiquette qui donne son nom à une version dans GitHub. Pousser un tag, c'est annoncer « voici une nouvelle version ».
- **Pull request** : la proposition de changement sur GitHub. La « fusionner », c'est l'accepter.
- **Export** : la liste des réveils (heure, tension de la batterie, version, et maintenant les durées de chaque phase du réveil). Lecture seule.
- **mV** : millivolt, l'unité de la tension de la batterie. 3500 mV est une batterie très basse.

Ce qui est **vérifié** (je l'ai lu dans les fichiers du projet) est dit tel quel. Ce qui est **supposé** ou **non encore vérifié** est dit aussi.

---

## Partie A : mise à jour de test, mesurer ce que le cadre consomme à chaque réveil

### 1. Ce qui change, ce qui ne change pas, ce que ça coûte

**Ce qui change.** À chaque réveil, le cadre enverra en plus un petit message de chiffres : combien de temps a duré chaque phase du réveil précédent (démarrage, Wi-Fi, demande de l'image, téléchargement, dessin sur l'écran). Le serveur les range dans l'historique, à côté de la tension de la batterie.

**Ce qui ne change pas.** Rien de ce que le cadre affiche, ni quand il se réveille :

- le dessin de l'écran est le même ;
- l'intervalle entre deux réveils est le même ;
- les heures calmes, l'écran éteint et la protection quand la batterie est presque vide fonctionnent comme avant ;
- le cadre ne fait aucune demande de plus au serveur, et n'écrit rien de plus dans sa mémoire permanente (les chiffres restent dans une petite mémoire qui tient pendant le sommeil).

Cela, je l'ai vérifié en relisant le code. Je n'ai **pas** pu le mesurer sur le vrai cadre : le coût réel de ces ajouts n'est pas mesuré. D'après la relecture, il est négligeable.

**Ce que ça coûte.**

- La mise à jour elle-même consomme, une seule fois, à peu près l'équivalent de trois rafraîchissements d'écran de batterie. C'est une estimation de ma part, pas une mesure.
- Pendant la mise à jour, la page Health montrera un petit trou dans la tension de la batterie et un nouveau numéro de version. C'est normal.
- Le test de l'ancienne batterie ne doit plus être en cours. Selon votre propre règle, la fenêtre de mesure de 3600 secondes doit être terminée avant de commencer.

**Ce que les chiffres pourront dire, et ce qu'ils ne diront peut-être pas.**

- Pour calculer l'énergie d'un réveil, il faut une période de mesure d'au moins 14 jours avec le même intervalle. Avant cela, je peux montrer les durées mesurées par le cadre, mais pas une énergie.
- Le modèle peut **refuser** de donner un chiffre d'énergie. C'est un résultat possible, pas une panne. Il est probable, parce que l'image change presque à chaque réveil chez vous : les réveils se ressemblent trop pour séparer les causes. Dans ce cas il dit exactement quelle donnée manque, par exemple une seconde période de 14 jours avec un autre intervalle. Je vous le demanderai alors, et c'est vous qui déciderez.
- Tous les chiffres d'énergie sont des estimations faites à partir de la tension et des durées, sur la capacité annoncée de la batterie. Ce ne sont pas des mesures de courant.

### 2. Avant de commencer : trois vérifications

Rien ne commence tant que ces trois points ne sont pas réglés.

1. **Le bilan du 7 novembre 2026 est fait.** *Vous* me confirmez dans le chat que le bilan est terminé et que la fenêtre de mesure de 3600 secondes est fermée. Si vous voulez quand même faire la mise à jour pendant cette fenêtre, vous me le dites clairement : c'est votre choix, mais les chiffres de la fenêtre ne seront plus comparables.
2. **Le programme du cadre n'a pas encore été compilé pour la puce du cadre dans mon environnement de travail.** Je n'ai pas pu lancer la compilation ici (le service qui sert à compiler n'était pas disponible). Les tests qui n'ont pas besoin du cadre passent, mais ce n'est pas la même chose. *Moi*, je regarde le résultat de la compilation faite par GitHub (le contrôle appelé « Firmware Build »). *Vous ne créez aucune version tant que ce contrôle n'est pas vert.* S'il est rouge, j'explique pourquoi et je corrige, et on attend.
3. **La batterie du cadre est au-dessus de 3500 mV** sur la page Health. À 3500 mV ou moins, le cadre refuse la mise à jour (étape 6). *Vous* notez la tension affichée et la version actuelle du cadre, c'est-à-dire la ligne « Sur le cadre : … » de la page Mise à jour (c'est la version à laquelle on reviendra en cas de souci, étape 8).

Conseil, qui est aussi la règle de travail retenue : ne branchez pas la nouvelle batterie de remplacement le même jour. Ainsi, les données de cette batterie restent bien à part. Dites-moi si vous préférez autrement.

### 3. D'abord le serveur (rien ne change encore sur le cadre)

Le serveur doit savoir ranger les nouveaux chiffres **avant** que le cadre les envoie.

1. *Vous* : ouvrez la pull request sur GitHub et lisez-la. Le texte dit ce qui change. Si une phrase vous inquiète, demandez-moi.
2. *Vous* : si vous êtes d'accord, cliquez sur le bouton vert de fusion (« Merge pull request »), puis confirmez. Moi, je ne le fais pas.
3. *Vous* : GitHub lance alors une mise en ligne du serveur qui attend votre accord. Dans GitHub, ouvrez l'onglet **Actions**, cliquez sur la ligne la plus récente du flux « CI », puis cliquez sur le bouton **Review deployments** (« examiner les déploiements »), cochez **production** et validez. Les noms exacts des boutons viennent de GitHub, pas du projet : s'ils sont un peu différents chez vous, dites-moi ce que vous voyez. Cette étape met en ligne le **serveur seulement**. Rien n'arrive au cadre.
4. *Moi* : une fois la mise en ligne terminée, je lis l'export par le service de réseau de la plateforme. Je ne vois jamais le jeton, vous ne me le donnez pas. J'attends de voir les treize nouvelles colonnes, **vides** pour tous les anciens réveils (par exemple `wake_seq` vaut « null »). Si l'accès à l'export n'est pas disponible, je vous le dis ; il ne faut rien me coller.
5. *Moi* : je vous dis « le serveur est prêt » ou ce qui ne va pas. On ne passe à l'étape suivante que sur « prêt ».

### 4. La porte de signature (une version du programme du cadre)

Chaque version doit être signée, sinon le cadre la refuse. La clé de signature reste dans GitHub : ni vous ni moi ne la voyons ni ne la manipulons.

1. *Moi* : je propose le numéro de la nouvelle version, plus grand que la dernière publiée (le serveur refuse un numéro plus petit ou égal). Le format est `fw-v` suivi de trois nombres, par exemple `fw-v1.0.3`. *Vous* validez le numéro.
2. *Vous* : créez le tag sur la version fusionnée de la branche principale (`main`). Si vous préférez, dites-moi « donne-moi la commande » : je vous écris les deux lignes exactes à copier dans le Terminal. Elles ne contiennent aucun secret. Je ne les lance pas moi-même.
3. *Vous* : GitHub démarre la fabrication et la signature. Elle attend **votre** accord. Dans l'onglet **Actions**, ouvrez la ligne du flux de la version (fichier `firmware-release`), cliquez sur **Review deployments**, cochez **firmware-signing** et validez. Seul le relecteur désigné, c'est-à-dire vous, peut le faire. C'est voulu.
4. *Moi* : je regarde que la fabrication et la vérification de la signature réussissent. S'il y a une erreur, je vous l'explique et rien n'est publié.

### 5. La porte de mise en ligne (rendre la version disponible)

1. Quand la signature réussit, GitHub lance de lui-même une dernière mise en ligne, qui attend encore votre accord.
2. *Vous* : dans **Actions**, ouvrez la nouvelle ligne du flux « CI » qui vient d'apparaître, cliquez sur **Review deployments**, cochez **production** et validez.
3. Résultat : la version est **disponible** sur la page Mise à jour. Rien n'est installé : le cadre ne change pas tant que vous ne le demandez pas (étape suivante).

### 6. Installer la version depuis la page Mise à jour

1. *Vous* : ouvrez le site de réglage, puis la page **Mise à jour** (dans le groupe « Avancé »). Elle montre une carte **« Mise à jour disponible »** avec un bouton **« Installer fw-v… »**. Dessous, la liste **« Versions »** montre toutes les versions publiées.
2. *Vous* : cliquez sur **Installer**. Une page de confirmation demande « Installer le firmware … ? » et dit que le cadre téléchargera la version à son prochain réveil, vers une heure donnée. Pendant les heures calmes, elle dit « à la fin des heures calmes ». Pour renoncer, il y a **Annuler**.
3. *Vous* : confirmez. La carte passe à **« Mise à jour planifiée »**. Tant que le cadre ne s'est pas réveillé, un bouton **Annuler** reste disponible.
4. *Le cadre* installe la version à son prochain réveil, donc au plus tard après un intervalle. L'écran montre brièvement une page « mise à jour en cours », puis redevient normal. Le cadre garde la nouvelle version seulement après un premier contact réussi avec le serveur ; sinon il revient tout seul à l'ancienne.
5. **Si la batterie est à 3500 mV ou moins**, le cadre **refuse** la mise à jour pour ne pas risquer de s'éteindre en route (c'est vérifié dans le programme : « à ou en dessous de 3500 mV »). La version reste l'ancienne. Je n'ai pas vérifié s'il réessaie tout seul aux réveils suivants : si rien ne se passe après deux ou trois réveils, dites-le-moi, on rechargera ou on attendra.

### 7. Comment savoir que ça a marché

1. *Vous* : au prochain réveil, la page **Health** affiche le **nouveau numéro de version**, et la carte de la page Mise à jour dit **« Le cadre est à jour »**. Dites-moi « le cadre est à jour » et le numéro que vous voyez.
2. *Moi* : je lis l'export (par le service de réseau de la plateforme, sans que vous ayez rien à coller, et sans mot de passe ni jeton). Je cherche des durées plausibles dans `wake_seq`, `boot_ms`, `wifi_ms` et les colonnes `prev_…`.
3. **Normal** : le premier réveil après la mise à jour n'a pas encore les chiffres du réveil précédent, c'est normal. Après une mise à jour, le cadre redémarre au lieu de dormir, donc il n'a rien à raconter sur le réveil d'avant. Je vérifie donc avec le **deuxième** réveil après l'installation. Une case vide sur le premier n'est pas une panne.
4. *Moi* : je contrôle aussi que le cadre garde ses chiffres pendant le sommeil (un réveil ultérieur doit citer le numéro du réveil précédent). Si oui, je vous dis « les chiffres arrivent bien ».
5. Ensuite, l'énergie ne se calcule pas tout de suite : il faut la période d'au moins 14 jours évoquée plus haut.

### 8. Le chemin du retour

Revenir à la version d'avant est permis et sans danger : les anciennes versions restent toutes sur le serveur.

1. *Vous* : sur la même page **Mise à jour**, ouvrez la ligne de la version d'avant dans la liste **« Versions »** (celle que vous avez notée à l'étape 2, par exemple `fw-v1.0.2` si c'est bien elle ; je n'ai pas pu vérifier le nom exact dans les fichiers du projet, d'où votre note). Le bouton discret s'appelle **« Revenir à fw-v… »**. Cliquez dessus, puis confirmez.
2. Le cadre fait le retour à son prochain réveil, comme pour une installation. Il garde les mêmes règles, dont le refus à 3500 mV ou moins.
3. **Si la nouvelle version démarre mal toute seule**, le cadre revient de lui-même à l'ancienne. La page Mise à jour montre alors **« Firmware rétabli »** ou **« Échec de l'installation »**. Dans ce cas, ne faites rien de plus et écrivez-moi.
4. **Si le cadre affiche un écran d'erreur ou ne se réveille plus** : ne le débranchez pas et n'essayez rien. Dites-moi ce que vous voyez et depuis quand. En dernier recours, il existe une remise du programme par le câble USB. C'est une opération délicate, que je ne vous ferai suivre pas à pas **que si vous me le demandez**. Elle n'a normalement pas lieu d'être : les contrôles de signature et le retour automatique existent justement pour l'éviter.

### Récapitulatif : qui fait quoi

| Étape | Qui |
|-------|-----|
| Confirmer le bilan du 7 novembre et la fenêtre fermée | vous |
| Vérifier que la compilation GitHub est verte | moi |
| Fusionner la pull request | vous |
| Approuver la mise en ligne du serveur (« production ») | vous |
| Vérifier les nouvelles colonnes vides dans l'export | moi |
| Créer le tag de la version | vous (je peux écrire la commande) |
| Approuver la signature (« firmware-signing ») | vous |
| Approuver la mise en ligne de la version (« production ») | vous |
| Cliquer sur Installer dans la page Mise à jour | vous |
| Revenir à l'ancienne version si besoin | vous |
| Lire l'export et dire si les chiffres sont plausibles | moi |

Dans tous les cas : aucun mot de passe, aucune clé et aucun jeton ne passe par le chat.

---

## Partie B : comment on saura si les changements ont marché

Cette partie ne vous demande rien. Elle explique comment les résultats seront jugés, avant que quoi que ce soit ne soit construit. Les questions, une à la fois, viendront plus tard, au moment où il faudra y répondre. Ce qui est **mesuré** est dit tel quel. Ce qui est **calculé** ou **supposé** est dit aussi.

Quelques mots :

- **Lot** : les trois changements qui partent ensemble dans une seule mise à jour du cadre.
- **Durée rapportée par le cadre** : le temps que le cadre note lui-même pour chaque phase de son réveil. Ce n'est ni une énergie ni un courant.
- **Tension** : la tension de la batterie, en mV. Elle baisse un peu chaque heure. On compare la vitesse de cette baisse.

### 1. Trois changements, une seule mise à jour, un seul jugement

Trois changements doivent réduire ce que le cadre consomme quand il redessine l'écran :

1. **Image compressée.** Le serveur envoie l'image dans une forme plus petite, que le cadre décompresse. Sur les 138 écrans mesurés, l'image compressée fait toujours moins d'un cinquième de la taille d'origine. C'est une mesure faite sur mon poste de travail, que je refais dans l'environnement de test officiel avant de m'en servir pour une décision. Le temps gagné sur le cadre n'est **pas encore mesuré**.
2. **Canal Wi-Fi retenu.** Le cadre se souvient du canal de votre box et le cherche en premier. Il ne retient pas l'adresse de la box, seulement le canal.
3. **Attente de l'écran moins coûteuse.** Pendant que l'écran se dessine, le cadre attend environ 31 secondes. Aujourd'hui, il reste pleinement éveillé pendant cette attente. Le but est de le laisser se reposer.

Ces trois changements arrivent **ensemble**, dans **une seule** mise à jour, et ils sont jugés **une seule fois**. Vous avez choisi cela le 7 décembre 2026. La règle de jugement est écrite **avant** la construction, pour que personne, moi compris, ne puisse la changer après avoir vu les chiffres.

### 2. Les trois résultats possibles

Le jugement porte sur le lot entier, cadre par cadre. Il y a trois résultats :

- **Démontré.** Au moins une des trois mesures (durée du réveil avec dessin, durée du Wi-Fi, vitesse de baisse de la tension) montre un gain net, et rien n'a mal tourné. Le lot reste en place.
- **Non démontré.** Aucune mesure ne montre de gain net. Le lot ne reste pas : les trois changements sont retirés (voir 3).
- **Rejeté.** Quelque chose a mal tourné : plus d'échecs qu'avant, un échec d'un genre nouveau, plus de nouvelles tentatives Wi-Fi, un dessin plus long, un redémarrage inattendu, une image fausse sur l'écran à votre vérification, ou une mesure qui s'aggrave. Le lot est retiré, même si une autre mesure semblait bonne.

Parfois, la règle **refuse** de conclure : trop peu de réveils, une période trop courte, ou un réglage qui a changé en cours de route. Un refus n'est pas un résultat. Il compte comme « non démontré » pour la suite.

### 3. Un changement qui ne fait rien

Je ne mesure pas chaque changement séparément. Si un des trois ne fait rien, il reste en place avec les autres, tant que le lot est démontré. Son effet seul n'est jamais annoncé. Vous avez accepté cette conséquence.

Si le lot **n'est pas** démontré, ou s'il est rejeté, je prépare une **dernière mise à jour** qui retire les trois changements. Le cadre revient alors à son comportement d'avant.

### 4. Un jour avec, un jour sans

Pendant la mesure, le lot agit un jour sur deux : jour avec (les jours impairs du calendrier UTC), jour sans (les jours pairs). Le cadre le décide tout seul, avec son horloge. Ainsi, les deux moitiés vivent les mêmes semaines, le même trafic aérien et le même niveau de batterie. La comparaison est plus propre.

La mesure dure au moins quatre jours (deux avec, deux sans) et au plus quatorze. Pendant ce temps, ne changez ni l'intervalle de réveil, ni les heures calmes, ni la période de redessin, et ne rechargez pas la batterie. Un changement ou une recharge au milieu rendrait la mesure inutilisable.

**C'est pourquoi une dernière mise à jour suit toujours**, quel que soit le résultat. Elle ne mesure rien. Si le lot est démontré, les trois changements restent actifs **tous les jours**. S'il ne l'est pas, ils sont retirés. Je vous le rappellerai au moment de décider de la mise à jour du lot.

Ce que cette méthode peut voir en quatre jours : un gain d'environ 25 à 30 % de la baisse de tension sur le grand cadre, d'environ 15 à 20 % sur le petit. C'est une **supposition** de calcul, pas un résultat. Un gain plus petit ne sera pas démontré par la tension (les deux mesures de durée restent possibles).

### 5. Avant la mise à jour du lot : un essai sur le petit cadre

L'attente de l'écran moins coûteuse peut se faire de deux façons. Les deux sont construites et vérifiées sur ordinateur, et les deux sont **éteintes** par défaut :

- **Le sommeil léger** : le cadre dort pendant l'attente et l'écran le réveille quand il a fini.
- **Le processeur ralenti** : le cadre reste éveillé mais tourne moins vite pendant l'attente.

Avant la mise à jour du lot, vous ferez un **essai sur le petit cadre** (7,3 pouces), avec une image d'essai. L'essai est réussi si :

- vous voyez au moins **trois rafraîchissements de suite corrects** (image entière, bonnes couleurs, pas de rayures, pas d'image à moitié dessinée) ;
- le dessin ne dure pas plus de **0,3 seconde** de plus que d'habitude (environ 31 secondes) ;
- le cadre ne redémarre pas tout seul et continue de se réveiller normalement pendant **au moins une heure**.

On essaie **d'abord le sommeil léger**. S'il échoue, on essaie le processeur ralenti, de la même façon. **Si aucun des deux ne réussit, la mise à jour du lot ne contient que les deux autres changements** (image compressée et canal Wi-Fi). Je vous le dirai au moment de décider. Si vous préférez ne pas faire l'essai, le lot ne contient pas non plus de changement de l'attente.

Si l'essai échoue parce que l'image est mal téléchargée ou que l'écran garde l'ancienne image, ce n'est pas la faute de l'attente : on s'arrête, je corrige, et on refait l'essai.

### 6. La période de redessin est testée à part

La **période de redessin** est l'idée du 11 novembre : le cadre vérifie souvent s'il y a du nouveau, mais l'écran n'est redessiné qu'à la fin d'une période que vous choisissez. Elle change le **nombre** de redessins. Si on la mesurait en même temps que le lot, elle cacherait les autres effets. Elle est donc testée **à part et avant** le lot, sur le petit cadre, et sa mesure ne se mélange jamais avec celle du lot sur le même cadre. Le réglage que vous laissez à la fin de son essai reste le même pendant toute la mesure du lot.

Elle est jugée par une prévision écrite d'avance (la baisse de tension attendue, avec sa fourchette), puis par une mesure de 48 heures. Son résultat décide seulement de ce réglage, jamais du lot.

Ce qu'elle coûte : entre deux redessins, l'écran montre un avion un peu plus ancien. Je vous donnerai la limite haute de ce retard, calculée sur les vraies données, avant que vous décidiez.

### 7. Chaque mise en ligne est votre action

Rien ne part sans vous. Comme pour la Partie A : je ne fusionne rien, je ne crée aucune version, je n'approuve aucune étape à votre place. **Vous** approuvez chaque porte (signature, puis mise en ligne) et **vous** cliquez sur Installer. Il n'y a jamais plus d'une mise à jour du cadre en cours à la fois. Aucune mise à jour, aucun essai ni aucun changement de réglage n'a lieu pendant une mesure ouverte sans votre accord.

Le petit cadre est installé en premier. Le grand cadre ne l'est qu'après **trois rafraîchissements corrects** sur le petit cadre, un jour où le lot agit. À chaque installation, vous regardez les trois premiers rafraîchissements sur l'écran et vous me dites s'ils sont corrects.

### 8. L'attente du petit cadre, et pourquoi je recommande de l'inclure

Aujourd'hui, pendant qu'un écran de 7,3 pouces se dessine, le processeur tourne à pleine vitesse pendant environ 31 secondes sans rien faire d'utile. D'après ma lecture du code, une attente d'un seul « tic » de l'horloge lui permettrait de se reposer entre deux vérifications. Le gain d'énergie n'est **pas mesuré**. La durée du dessin ne peut pas baisser : seule la consommation pendant cette durée peut baisser, et elle ne se voit que dans la baisse de tension.

**Ma recommandation :** inclure cette attente dans le lot, avec les deux autres changements. Elle fait partie de l'attente moins coûteuse de la partie 1. Le prix de cette inclusion est le même que pour les autres : si le lot est démontré, il reste en entier, sans qu'on sache lequel a aidé. La question vous sera posée, seule, au moment où elle devra être tranchée. Si vous préférez ne pas l'inclure, vous le direz alors.

### 9. Les batteries

- Le cadre accepte une installation seulement si la batterie est à **3700 mV ou plus**. À **3500 mV ou moins**, il la refuse.
- Le petit cadre perd environ **18 mV par jour**. Il devrait atteindre 3700 mV vers la **mi-décembre 2026**. Le grand cadre perd environ 12 mV par jour. Ce sont des ordres de grandeur, pas des garanties.
- Une **recharge** coupe une mesure (les 24 heures qui suivent sont écartées). Elle est donc placée **juste avant** une installation, jamais au milieu d'une mesure.
- Avant d'installer, je vous donnerai la tension de chaque cadre, un plan de recharge et la marge de batterie pour toute la durée de la mesure du lot (jusqu'à quatorze jours).

### Récapitulatif de la Partie B

| Sujet | Ce qui est décidé |
|-------|-------------------|
| Les trois changements | une seule mise à jour, un seul jugement |
| Résultats | démontré, non démontré, rejeté ; un refus compte comme non démontré |
| Un changement qui ne fait rien | il reste avec les autres, jamais mesuré seul |
| Lot non démontré ou rejeté | une dernière mise à jour retire les trois |
| Méthode | un jour avec, un jour sans ; une dernière mise à jour suit toujours |
| Attente de l'écran | essai sur le petit cadre : sommeil léger, puis processeur ralenti, sinon rien |
| Période de redessin | testée à part, avant le lot |
| Mises en ligne | votre action, avec votre approbation à chaque porte |

---

## Partie C : le test sur le petit cadre, avant la mise à jour

Cette partie vous guide pour l'essai de la Partie B, section 5. Je vous la donne **une étape à la fois** dans le chat, et j'attends votre réponse avant la suivante. Ici, tout est réuni pour que vous puissiez la relire d'avance.

Les mêmes règles que plus haut valent ici : **c'est vous qui décidez et qui branchez**. Je ne fabrique, ne signe, n'installe ni ne branche rien. Vous pouvez vous arrêter après n'importe quelle étape. Ne tapez aucun mot de passe ni aucune clé dans le chat.

Quelques mots :

- **Image de test** : une version du programme du cadre, fabriquée pour l'essai, dans laquelle le changement à vérifier agit à **chaque** réveil. Elle s'appelle par exemple `fw-v1.2.2-bench1`. Elle n'est jamais publiée.
- **Sommeil léger** : pendant que l'écran se dessine, le processeur s'endort et l'écran le réveille quand il a fini.
- **Processeur ralenti** : le processeur reste éveillé mais tourne moins vite pendant le dessin.
- **Câble** : le câble USB-C entre votre Mac et le petit cadre.

### 1. Pourquoi ce test

L'attente de l'écran peut se rendre moins coûteuse de deux façons (voir la Partie B, section 5). Avant de mettre l'une d'elles dans la mise à jour des deux cadres, on la regarde d'abord sur le **petit** cadre, tout seul, sous vos yeux, avec le câble branché. On commence par la plus sûre, le **sommeil léger**. Le processeur ralenti ne sert que si le sommeil léger échoue pour une raison qui lui est propre.

Le test dit si l'écran se dessine correctement. Il ne dit pas combien d'énergie on économise : cela, c'est la mesure de la mise à jour, plus tard.

### 2. Ce qu'il faut, et combien de temps

**Ce qu'il faut :**

- votre Mac, avec Docker lancé, et le câble USB-C ;
- le **petit** cadre (7,3 pouces) seulement. **Le grand cadre ne se branche jamais au Mac pour ce test** : laissez-le accroché, il continue de vivre normalement ;
- la clé de signature que vous utilisez pour une version (la même, voir l'étape 6) ;
- l'étiquette du petit cadre, pour comparer son adresse matérielle (l'étape 7).

**Ce qui doit être vrai avant de commencer.** Je vous dis, dans le chat, que ces quatre points sont réunis, puis je vous demande « go ou attendre » :

1. la fenêtre de mesure du réglage de redessin du petit cadre est fermée, et le réglage est resté dans son état final au moins 48 heures ;
2. le changement du serveur pour l'image compressée est en ligne (sinon, étape 3) ;
3. aucune autre mise à jour du cadre n'est en cours ;
4. le contrôle GitHub de la branche principale est vert pour les deux cartes.

**Combien de temps.** Environ **2 h 15** avec une seule image de test :

| Moment | Durée |
|--------|-------|
| copie propre et fabrication de l'image (étapes 4 et 5) | 15 à 25 min (la fabrication n'est pas mesurée) |
| signature (étape 6) | 5 min |
| installation par câble (étape 7) | 10 min |
| regarder trois rafraîchissements et laisser le cadre vivre (étapes 8 et 9) | au moins 1 h |
| remettre la version publiée (étape 11) | 15 min |
| marge | 15 min |

Si la première image ne passe pas et qu'il faut la seconde (étape 10), comptez environ **1 h 45** de plus, donc jusqu'à environ 4 h en tout. La plus grande partie est de l'attente : une heure où vous n'avez rien à faire d'autre que regarder l'écran de temps en temps.

**Pour avoir trois rafraîchissements sans attendre.** Le cadre vérifie toutes les 5 minutes, mais il ne redessine qu'une fois par heure si l'image n'a pas changé. Si vous changez l'**allure des départs** (page **Style** du site de réglage, bouton « Modifier », par exemple la couleur principale, puis « Enregistrer »), l'image change : le cadre la redessine à son prochain réveil, dans les 5 minutes qui suivent. Notez votre allure d'aujourd'hui pour la remettre à la fin. C'est le seul réglage que vous touchez. Les noms des pages et des boutons viennent du site : s'ils sont un peu différents chez vous, dites-moi ce que vous voyez. **Ne changez ni la vérification toutes les 5 minutes, ni la période de redessin d'une heure, ni les heures calmes** pendant le test.

**Ce que cela change pour les mesures.** Le cadre change de version deux fois (l'image de test, puis la version publiée) et se recharge par le câble. Je le note : la mesure de la mise à jour commence après, avec ces heures écartées.

### 3. Mettre en ligne le changement du serveur (seulement si je vous dis qu'il ne l'est pas encore)

Le serveur doit savoir envoyer l'image compressée aux cadres qui la demandent. Pour un cadre qui ne la demande pas, ce changement ne modifie rien. **Sauter cette étape si je vous ai écrit que le serveur est déjà à jour.**

1. *Vous* : dans GitHub, onglet **Actions**, flux **Deploy to production**, bouton **Run workflow**. Il demande les sept premiers caractères de la dernière version de la branche principale : je vous les donne dans le chat (et, si besoin, l'autre case).
2. *Vous* : quand la ligne attend votre accord, cliquez sur **Review deployments**, cochez **production**, validez.
3. *Moi* : je ne lance jamais cette mise en ligne. Quand elle est finie, je compare la version en ligne avec le changement et je vous dis « le serveur est prêt ».

### 4. Préparer une copie propre

On fabrique l'image de test dans une copie neuve du projet, pour ne pas toucher à votre copie de travail. Elle n'a pas les étiquettes de version : une étiquette `fw-v…` existe déjà chez vous pour la version publiée, et on ne doit pas la déplacer.

Dans le Terminal, depuis votre copie du projet, ligne par ligne (je vous réécris les lignes avec le bon nom de version au moment du test) :

```bash
mkdir -p ~/skypane-bench/images
git clone --no-tags --branch main "$(git remote get-url origin)" ~/skypane-bench/clean
cd ~/skypane-bench/clean
git tag fw-v1.2.2
git describe --tags --exact-match
grep -c SKYPANE_BENCH_PANEL_WAIT firmware/build.sh
```

Ce qu'il faut voir : `fw-v1.2.2` (ou le nom de la dernière version publiée que je vous aurai donné), puis un nombre égal ou supérieur à 1. Sinon, arrêtez-vous et dites-le-moi.

### 5. Fabriquer l'image de test

Toujours dans `~/skypane-bench/clean` :

```bash
SKYPANE_BOARD=second SKYPANE_PROFILE=dev SKYPANE_BENCH_PANEL_WAIT=light-sleep SKYPANE_RELEASE_TAG=fw-v1.2.2 SKYPANE_VERSION_LABEL=bench1 firmware/build.sh
```

Cela prend un moment. Ce qu'il faut voir vers le début : `Firmware version: fw-v1.2.2-bench1`, et à la fin : `Artifact:` suivi du chemin de `skypane.bin`. Si la commande s'arrête sur une erreur, copiez-moi les dernières lignes dans le chat (elles ne contiennent aucun secret).

### 6. La signer sur le Mac

L'image doit être signée avec **la même clé que pour une version publiée**, jamais avec une autre : ainsi le cadre continue d'accepter les mises à jour publiées. La signature se fait dans le même conteneur que la fabrication, sans réseau, avec la clé en lecture seule. Remplacez `CHEMIN_DE_LA_CLE` par le chemin complet de votre fichier de clé (lisible par vous seul) :

```bash
KEY=CHEMIN_DE_LA_CLE
chmod 600 "$KEY"
docker run --rm --network none -u "$(id -u):$(id -g)" -v "$PWD/firmware/build-second-dev:/in:ro" -v "$HOME/skypane-bench/images:/out" -v "$KEY:/key.pem:ro" espressif/idf:v5.3.1 espsecure.py sign_data --version 2 --keyfile /key.pem --output /out/bench1-signed.bin /in/skypane.bin
docker run --rm --network none -u "$(id -u):$(id -g)" -v "$HOME/skypane-bench/images:/out:ro" -v "$PWD/firmware/signing/skypane-signing-pubkey.pem:/pub.pem:ro" espressif/idf:v5.3.1 espsecure.py verify_signature --version 2 --keyfile /pub.pem /out/bench1-signed.bin
cp ~/skypane-bench/images/bench1-signed.bin firmware/build-second-dev/skypane.bin
```

La deuxième commande doit dire que la signature est valide. Si vous avez dû déchiffrer la clé pour cette étape, **supprimez la copie déchiffrée tout de suite** (`rm -P` suivi de son chemin), comme pour une version. Les avertissements sur `espsecure.py` ou `sign_data` sont sans gravité. Je ne vois jamais la clé et vous ne me la donnez pas.

### 7. L'installer par câble

Cette étape écrit le nouveau programme dans le cadre. **Elle ne touche ni au Wi-Fi, ni à l'adresse du serveur, ni à l'inscription du cadre** : il n'y a aucune étape de préparation ni de remise à zéro. N'utilisez surtout pas la page « Préparer un cadre » de la console : elle efface la configuration.

1. *Vous* : repérez le port avant de brancher : `ls /dev/cu.usbmodem*`. Branchez **le petit cadre seulement**, puis relancez la même commande : la nouvelle ligne est le port du petit cadre. Si rien n'apparaît, débranchez et rebranchez le câble : un cadre endormi n'a pas de port visible.
2. *Vous* : affichez la liste des fichiers que le script va écrire, et vérifiez-la :

   ```bash
   python3 -c "import json; print(json.dumps(json.load(open('firmware/build-second-dev/flasher_args.json'))['flash_files'], indent=1))"
   ```

   Il doit y avoir **quatre lignes** exactement : les décalages `0x0`, `0x8000`, `0xf000` et `0x20000` (le chargeur, la table des partitions, les données de mise à jour et le programme). S'il y en a une de plus, ou un autre décalage, **arrêtez-vous** et dites-le-moi : rien ne doit écrire dans la configuration ni dans le secret du cadre.
3. *Vous* : lancez l'installation, avec le port trouvé à l'étape 1 :

   ```bash
   unset SKYPANE_BENCH_PUBKEY
   export SKYPANE_PROFILE=dev
   firmware/flash-second.sh /dev/cu.usbmodemXXXX
   ```

   Le script affiche l'adresse matérielle de la puce (« Chip MAC ») **avant** d'écrire quoi que ce soit, puis la demande en retour. **Comparez-la à l'étiquette du petit cadre.** Si elle est la même, tapez-la. Sinon, appuyez seulement sur Entrée : le script refuse et n'écrit rien. Si vous avez déclaré l'adresse ou le port du grand cadre dans votre profil, le script les refuse aussi. **Ne m'envoyez pas cette adresse.**
4. Le script vérifie la signature, écrit les fichiers, relit le programme et finit par `SUCCESS`. Le cadre redémarre. **Le câble reste branché** : la batterie se recharge pendant le test, c'est normal et voulu (sa tension monte, je le sais).

Si le script dit qu'il ne peut pas lire la puce, débranchez, rebranchez, relancez tout de suite. Si `esptool` ou `espsecure.py` est introuvable, dites-le-moi.

Avant d'aller plus loin, **regardez la page Versions** (la page « Mise à jour » de la Partie A) : aucune mise à jour ne doit y être planifiée pour le petit cadre. Si une carte « Mise à jour planifiée » est là, cliquez sur **Annuler** et dites-le-moi. Aucune offre n'arrive pour l'image de test dans le cas normal : le serveur ne propose jamais une version plus ancienne ou du même numéro que celle que le cadre fait tourner, hors planification.

### 8. Regarder trois rafraîchissements

Dans les minutes qui suivent l'installation, le cadre redessine l'écran. Un dessin dure environ une demi-minute, pendant laquelle l'écran change plusieurs fois de couleur : c'est normal.

1. Regardez le premier rafraîchissement jusqu'au bout. Si l'écran ne bouge pas en 10 minutes, passez à la suite.
2. Quand il est fini, changez l'allure des départs dans **Style** (étape 2). Au réveil suivant (5 minutes au plus), le cadre redessine. Regardez-le.
3. Recommencez une fois : trois rafraîchissements en tout.

À chaque fois, vérifiez : **l'image est entière**, **les couleurs sont justes**, **pas de rayures**, **pas d'image à moitié dessinée**, **ce n'est pas l'ancienne image qui reste**. Puis écrivez-moi : « sommeil léger : correct » ou « pas correct » en disant ce que vous avez vu (quel rafraîchissement, quel défaut). Remettez votre allure d'origine, et laissez le cadre vivre : le test dure **au moins une heure** depuis l'installation, sans que vous touchiez à rien.

### 9. Ce que je vérifie de mon côté

Je lis l'export (par le service de réseau de la plateforme, sans que vous colliez rien, et sans mot de passe ni jeton). Si ce service n'est pas disponible, je vous demanderai le fichier fait comme dans la fiche `FIELD-VALIDATION-FR.md` (« Faire l'export »), jamais un jeton. Je regarde :

- la **durée de dessin** de chaque redessin du test : elle doit rester à moins de 0,3 seconde de la durée habituelle du petit cadre (31,171 secondes) ;
- le **résultat du téléchargement** de chaque image (l'image compressée s'est bien chargée) ;
- les **redémarrages** : aucun redémarrage anormal (chien de garde, plantage) ;
- la **régularité** des réveils pendant au moins une heure ;
- la **version** du cadre : elle doit afficher l'image de test.

Je vous donne ensuite le résultat selon la règle fixée d'avance : **réussi** (le sommeil léger est dans la mise à jour), **échec de téléchargement ou de vérification** (on s'arrête : c'est un défaut à corriger avant la mise à jour, pas un défaut de l'attente), ou **autre échec** (étape 10).

### 10. Si le premier essai ne passe pas

Seulement si l'échec ne vient pas du téléchargement, on essaie le processeur ralenti, avec les **mêmes étapes** 5 à 9, en changeant trois mots : dans la ligne de fabrication, `light-sleep` devient `reduced-clock` et `bench1` devient `bench2`, et dans les lignes de signature, `bench1-signed.bin` devient `bench2-signed.bin`. Si cette image ne passe pas non plus, la mise à jour ne contient que l'image compressée et le canal Wi-Fi. Je vous le dis alors, au moment de décider.

### 11. Remettre la version publiée

Quel que soit le résultat, le petit cadre ne reste pas sur une image de test : on remet la version publiée, aussi par câble, avec le même script, en mode « production ». Le script lit un dossier de fabrication : on y range les fichiers de la version publiée (récupérés sur GitHub). Le script en vérifie la signature avant d'écrire. Toujours dans `~/skypane-bench/clean` (le cadre reste branché) :

```bash
mkdir -p ~/skypane-bench/release
gh release download fw-v1.2.2 --pattern 'bootloader-*' --pattern 'partition-table-*' --pattern 'ota_data_initial-*' --pattern 'skypane-seeed-ee04-7in3-spectra6-*.bin' --dir ~/skypane-bench/release
mkdir -p firmware/build-second/bootloader firmware/build-second/partition_table
cp firmware/build-second-dev/flasher_args.json firmware/build-second/flasher_args.json
cp ~/skypane-bench/release/bootloader-fw-v1.2.2.bin firmware/build-second/bootloader/bootloader.bin
cp ~/skypane-bench/release/partition-table-fw-v1.2.2.bin firmware/build-second/partition_table/partition-table.bin
cp ~/skypane-bench/release/ota_data_initial-fw-v1.2.2.bin firmware/build-second/ota_data_initial.bin
cp ~/skypane-bench/release/skypane-seeed-ee04-7in3-spectra6-fw-v1.2.2.bin firmware/build-second/skypane.bin
unset SKYPANE_BENCH_PUBKEY
export SKYPANE_PROFILE=prod
firmware/flash-second.sh /dev/cu.usbmodemXXXX
```

Même contrôle que l'étape 7 : l'adresse matérielle à comparer avec l'étiquette et à taper, puis `SUCCESS`. Ensuite, le cadre redémarre sur la version publiée et vous pouvez **débrancher le câble**. Je confirme dans l'export, au réveil suivant, que la version publiée est revenue, et j'écris l'heure.

Quand c'est fait, nettoyez :

```bash
cd ~
rm -rf ~/skypane-bench/clean ~/skypane-bench/release ~/skypane-bench/images
```

La copie neuve contient l'étiquette locale : elle disparaît avec elle. Si vous aviez déchiffré la clé de signature, vérifiez qu'il n'en reste aucune copie.

### 12. Le chemin du retour

À n'importe quelle étape, si quelque chose vous paraît anormal (une image bizarre, un écran d'erreur, un cadre qui ne se réveille plus, un message que vous ne comprenez pas) :

1. arrêtez-vous, ne faites rien de plus ;
2. dites-moi ce que vous voyez et depuis quand ;
3. remettez la version publiée avec les lignes de l'étape 11. Cela marche aussi si le cadre ne démarre plus : débranchez et rebranchez le câble pour que le port apparaisse, puis lancez le script.

Le cadre ne reste jamais sur l'image de test. Les anciennes versions publiées restent toutes disponibles.

### Récapitulatif : qui fait quoi

| Étape | Qui |
|-------|-----|
| Dire « go », « attendre » ou « pas de test » | vous |
| Vérifier les quatre conditions de départ | moi |
| Mettre en ligne le changement du serveur, si besoin | vous (je ne le lance jamais) |
| Copie propre et fabrication de l'image de test | vous (j'écris les lignes) |
| Signer l'image avec votre clé | vous |
| Installer par câble, comparer et taper l'adresse matérielle | vous |
| Regarder trois rafraîchissements et me répondre | vous |
| Lire l'export et appliquer la règle | moi |
| Remettre la version publiée par câble | vous |
| Confirmer dans l'export que la version publiée est revenue | moi |

Dans tous les cas : aucun mot de passe, aucune clé et aucun jeton ne passe par le chat, et l'adresse matérielle de la puce reste sur votre écran.

---

## Partie D : la mise à jour avec les trois changements

Cette partie vous guide pour la vraie mise à jour : les trois changements ensemble, sur le petit cadre d'abord, puis sur le grand. Je vous la donne **une étape à la fois** dans le chat, et j'attends votre réponse avant la suivante. Ici, tout est réuni pour que vous puissiez la relire d'avance.

Les mêmes règles que plus haut valent ici : **c'est vous qui décidez et qui cliquez**. Je ne fusionne rien, je ne crée aucune étiquette de version, je ne signe rien, je ne mets rien en ligne, je n'installe rien. Je regarde seulement les résultats, en lecture. Vous pouvez vous arrêter après n'importe quelle étape. Ne tapez aucun mot de passe ni aucune clé dans le chat.

Quelques mots :

- **Les trois changements** : l'image compressée (le cadre télécharge moins), le canal Wi-Fi retenu (le cadre retrouve plus vite le Wi-Fi) et l'attente de l'écran moins coûteuse (le processeur ralenti pendant que l'écran se dessine).
- **Jour « avec »** : un jour où les trois changements agissent. C'est un jour sur deux : le jour change à minuit UTC (1 h du matin à Paris l'hiver, 2 h l'été) et les jours impairs du calendrier du serveur sont « avec ». Les jours « sans », les trois changements dorment : le cadre fait comme avant. Je vous dis toujours les dates exactes.
- **Fenêtre de mesure** : la période pendant laquelle on compare les jours « avec » et les jours « sans » sur un cadre. Elle commence 3 heures après l'installation et dure de 4 jours au minimum à 14 jours au maximum.
- **Tag** et **pull request** : comme dans la Partie A.

### 1. Ce qui change, ce qui ne change pas, ce que ça coûte

**Ce qui change.** Sur chaque cadre, les jours « avec » :

- le cadre demande l'image sous forme compressée, puis la décompresse avant de la dessiner ;
- le cadre cherche le Wi-Fi d'abord sur le canal de sa dernière connexion réussie (il ne retient que le numéro du canal, rien qui identifie votre réseau) ;
- le processeur tourne moins vite pendant que l'écran se dessine.

**Ce que la version contient en plus.** Elle part de la branche principale : elle emporte donc aussi le travail de diagnostic déjà fusionné depuis la version précédente :

- un journal de diagnostic, envoyé au serveur à **chaque** réveil, tous les jours (il ne dépend pas des jours « avec » et « sans ») ;
- un enregistrement des réveils ratés, que le cadre garde en mémoire ;
- une simulation de batterie faible, qui sert aux tests et ne sert à rien en usage normal.

Ce choix a été fait le 11 décembre 2026 : une seule mise à jour pour les trois changements et pour ce diagnostic. **Ce que ça coûte compte dans le résultat** : le coût du journal de diagnostic fait partie de ce que la mesure juge, et il n'y a pas de verdict à part pour lui. Comme il agit tous les jours, il pèse autant les jours « avec » que les jours « sans » ; je ne pourrai donc pas dire ce qu'il coûte tout seul.

**Ce qui ne change pas.** L'image affichée, l'intervalle entre deux réveils, le fait de ne pas redessiner une image qui n'a pas changé, les heures calmes, l'écran éteint et la protection quand la batterie est presque vide.

**Ce que ça coûte.**

- Une seule fois par cadre : le réveil de l'installation.
- Tant que les jours alternent : **un redessin de plus par cadre à chaque minuit UTC**, parce que l'image envoyée change de format et qu'une image qui change est redessinée.
- Pendant la mesure, jusqu'à 14 jours par cadre : **rien ne doit changer sur les cadres** (étape 12).
- Une dernière petite mise à jour suivra **dans tous les cas**, à la fin de la mesure : elle garde les trois changements tous les jours si la mesure les confirme, ou les retire sinon. Elle ne mesure rien. Je vous la proposerai à ce moment-là.

**Ce que je ne sais pas encore.** Le test du petit cadre a montré que l'écran se dessine bien et que le cadre se réveille normalement avec le processeur ralenti. Il n'a **pas** montré d'économie d'énergie : c'est le but de la mesure. Le grand cadre n'a jamais été testé de cette façon : c'est pour cela qu'il passe après le petit, et que vous regardez son écran aussi (étape 11).

### 2. Avant de commencer

Rien ne commence avant que vous ayez répondu à **une** question, que je vous pose dans le chat avec tous les faits : « go », « attendre » ou « stop ». Les faits que je vous donne :

- la batterie de chaque cadre, et si elle suffit pour 14 jours de mesure ;
- si un cadre doit être rechargé **juste avant** son installation (jamais pendant la mesure : une charge casse la mesure) ;
- qu'aucune fenêtre de mesure n'est ouverte et qu'aucune autre mise à jour n'est en cours ;
- le numéro de la nouvelle version (il doit être plus grand que le dernier publié : le serveur refuse un numéro plus petit ou égal) ;
- le changement d'attente de l'écran retenu, la forme de la mesure (jours « avec » et « sans » en alternance) et le résultat du contrôle GitHub des deux cartes ;
- tout ce que contient d'autre la version, si elle contient autre chose que les trois changements.

Ce qu'il vous faut pour les étapes suivantes : le Mac avec Docker lancé, l'outil `gh` connecté à GitHub, une copie complète du projet avec les étiquettes, et le fichier de votre clé de signature.

### 3. Fusionner la pull request

1. *Vous* : ouvrez la pull request sur GitHub et lisez-la. Elle ne change que les réglages des deux cartes, les notes et le fichier de mesures du test du petit cadre. Si une phrase vous inquiète, demandez-moi.
2. *Vous* : si vous êtes d'accord, cliquez sur le bouton vert « Merge pull request », puis confirmez. Moi, je ne le fais pas.
3. *Moi* : je vérifie que la fusion est faite et je vous donne les sept premiers caractères de la dernière version de la branche principale.

### 4. Créer le tag

Je vous écris les lignes exactes, avec le bon numéro et le bon commit. Je ne les lance jamais. Elles ne contiennent aucun secret. Dans le Terminal, depuis votre copie du projet, une ligne à la fois :

```bash
git fetch origin
git tag fw-vX.Y.Z COMMIT
git push origin fw-vX.Y.Z
```

`fw-vX.Y.Z` et `COMMIT` sont remplacés par le numéro et par les sept caractères que je vous donne dans le chat. Ne remplacez rien d'autre. Ne fusionnez rien d'autre avant la fin de l'étape 5.

### 5. Attendre la fabrication sur GitHub

1. *Vous* : dans GitHub, onglet **Actions**, ouvrez la ligne du flux **Firmware release** pour votre tag. Elle fabrique les deux cartes. **Elle ne signe rien et ne met rien en ligne**, et elle n'attend pas d'accord de votre part.
2. *Moi* : je regarde le résultat en lecture et je vous dis « fabrication réussie » ou ce qui ne va pas. S'il y a une erreur, rien n'est publié.
3. Les fichiers fabriqués restent **14 jours** sur GitHub : il faut signer avant.

### 6. Signer sur le Mac

La clé reste sur votre Mac. Ne la collez jamais dans le chat. Dans le Terminal, depuis votre copie complète du projet, remplacez `CHEMIN_DE_LA_CLE` par le chemin de votre fichier de clé (lisible par vous seul : `chmod 600`).

**D'abord l'essai à blanc.** Il fait tout sauf publier :

```bash
scripts/fw_publish_signed.py fw-vX.Y.Z --key-file CHEMIN_DE_LA_CLE --dry-run
```

Ce qu'il faut lire : les lignes de contrôle (le tag est sur la branche principale, la fabrication de GitHub correspond, les fichiers sont tous là, les signatures sont valides) et le texte des notes de version. Je ne connais pas les mots exacts qu'il affiche : si une ligne vous paraît un problème, ou si la commande s'arrête sur une erreur, copiez-moi les dernières lignes dans le chat (elles ne contiennent aucun secret) et **ne passez pas à la suite**.

**Ensuite, seulement si l'essai s'est bien passé, la signature réelle :**

```bash
scripts/fw_publish_signed.py fw-vX.Y.Z --key-file CHEMIN_DE_LA_CLE
```

Elle affiche les notes, puis publie la version sur GitHub (sept fichiers). Elle vous demande ensuite si elle doit lancer la mise en ligne du serveur. Répondez `y` si vous êtes prêt à faire l'étape 7 tout de suite, sinon `n` : l'étape 7 le fait alors à la main. Si vous avez déchiffré la clé pour cette étape, **supprimez la copie déchiffrée tout de suite** (`rm -P` suivi de son chemin).

### 7. Approuver la mise en ligne

1. *Vous* : si le script a proposé la mise en ligne et que vous avez répondu `y`, elle est lancée. Sinon, dans GitHub, onglet **Actions**, flux **Deploy to production**, bouton **Run workflow** : il demande les sept premiers caractères de la dernière version de la branche principale (je vous les donne).
2. *Vous* : quand la ligne attend votre accord, cliquez sur **Review deployments**, cochez **production**, validez. Cette mise en ligne apporte aussi tout ce qui est déjà fusionné pour le serveur : aucun de ces changements ne modifie les mesures.
3. Résultat : la version est **disponible** sur la page **Versions** du site de réglage. **Rien n'est installé.** **Ne cliquez surtout pas sur « Promouvoir »** : cela l'offrirait tout seul aux cadres.
4. *Moi* : je regarde, en lecture, que la mise en ligne est finie et que la version est listée, puis je vous dis « prêt pour le petit cadre ».

### 8. Installer sur le petit cadre d'abord

1. *Vous* : ouvrez le site de réglage, puis la page **Versions**, choisissez le petit cadre, cliquez sur **Installer** à côté de la nouvelle version, puis confirmez. Un bouton **Annuler** reste disponible tant que le cadre ne s'est pas réveillé. Les noms des pages et des boutons viennent du site : s'ils sont un peu différents, dites-moi ce que vous voyez.
2. **Règle de la batterie.** Le site ne propose l'installation que si le cadre a annoncé **au moins 3700 mV** à son dernier réveil. À **3500 mV ou moins**, le cadre **refuse** la mise à jour pour ne pas risquer de s'éteindre. Si l'une de ces règles vous bloque, je vous dis s'il faut recharger **avant** et combien de temps ; ne rechargez jamais sans que je vous l'aie dit.
3. *Le cadre* installe la version à son prochain réveil, donc au plus tard après un intervalle, puis redémarre. Il garde la nouvelle version seulement après un premier contact réussi avec le serveur.
4. *Moi* : je lis l'export (sans que vous ayez rien à coller), je confirme la nouvelle version, **je note l'heure d'installation** et je vous donne l'heure où la fenêtre de mesure du petit cadre commence (3 heures plus tard).

### 9. Regarder trois rafraîchissements, un jour « avec »

1. *Moi* : je vous dis quel est le prochain jour « avec » (la date) et à partir de quelle heure de Paris le regarder.
2. *Vous* : ce jour-là, regardez le petit cadre au moment où il redessine l'écran. Un dessin dure environ une demi-minute, et l'écran change plusieurs fois de couleur : c'est normal.
3. À chaque rafraîchissement, vérifiez : **l'image est entière**, **les couleurs sont justes**, **pas de rayures**, **pas d'image à moitié dessinée**, **ce n'est pas l'ancienne image qui reste**.
4. Il vous faut **trois** rafraîchissements corrects. Si l'image n'a pas changé d'elle-même assez vite, dites-le-moi : je vous dirai si on la force en changeant l'allure des départs dans **Style** (comme dans la Partie C), et je le note.
5. *Vous* : écrivez-moi « petit cadre : correct » ou « pas correct » en disant ce que vous avez vu.
6. *Moi* : je lis l'export : la durée du dessin ne doit pas dépasser de plus de 0,3 seconde la durée habituelle du petit cadre (31,171 secondes), aucun redémarrage anormal, les réveils réguliers.

### 10. Seulement ensuite, installer sur le grand cadre

Je vous dis « go pour le grand cadre » **seulement si** les trois rafraîchissements du petit cadre sont corrects, la durée de dessin est dans la limite et il n'y a aucun redémarrage anormal. Sinon, **le grand cadre n'est pas installé** : voir l'étape 13.

1. *Vous* : même geste qu'à l'étape 8, sur le grand cadre : page **Versions**, choisir le grand cadre, **Installer**, confirmer.
2. La même règle de batterie vaut (3700 mV pour la proposition, refus à 3500 mV ou moins). Le grand cadre a des heures calmes (de 23 h 30 à 6 h, heure de Paris) : si la page de confirmation dit « à la fin des heures calmes », l'installation se fait le matin, c'est normal.
3. *Moi* : je confirme la nouvelle version dans l'export, je note l'heure d'installation et l'heure du début de la fenêtre de mesure du grand cadre (3 heures plus tard).

### 11. Regarder trois rafraîchissements sur le grand cadre, un jour « avec »

Comme à l'étape 9, sur le grand cadre : je vous donne le jour « avec », vous regardez trois rafraîchissements (image entière, couleurs justes, pas de rayures, pas d'image à moitié dessinée, pas d'ancienne image) et vous m'écrivez « grand cadre : correct » ou « pas correct ». Un dessin du grand cadre dure aussi un moment, avec plusieurs changements de couleur : c'est normal. Je lis l'export comme à l'étape 9. Je ne connais pas encore la durée habituelle exacte du grand cadre : je compare avec sa durée d'avant la mise à jour.

### 12. Pendant la mesure : ne rien changer

La mesure dure de 4 jours au minimum à **14 jours au maximum** par cadre. Pendant ce temps :

- **ne changez rien sur les cadres** : ni l'intervalle de vérification, ni la période de redessin, ni les heures calmes, ni l'allure des départs sans me le dire ;
- **ne rechargez pas** la batterie, sauf si je vous le demande : une charge casse la mesure ;
- ne lancez aucune autre mise à jour.

Si l'écran vous paraît anormal, ou si le cadre ne se réveille plus : arrêtez-vous et écrivez-moi tout de suite, puis voyez l'étape 13. Quand la mesure d'un cadre sera possible à juger, je vous le dis ; ensuite, la dernière petite mise à jour (étape 1) suit dans tous les cas.

### 13. Le chemin du retour

Revenir à la version d'avant est permis et sans danger : les anciennes versions restent disponibles. À n'importe quelle étape, si l'écran paraît anormal, ou si le cadre redémarre de façon inhabituelle :

1. arrêtez-vous, ne faites rien de plus et **n'installez pas le grand cadre** s'il ne l'est pas encore ;
2. *Vous* : sur la page **Versions**, ouvrez la ligne de la version d'avant (celle que je vous aurai donnée à l'étape 2, par exemple `fw-v1.2.2`), cliquez sur **« Revenir à fw-v… »**, puis confirmez. Le cadre fait le retour à son prochain réveil, avec les mêmes règles de batterie (refus à 3500 mV ou moins) ;
3. *Vous* : dites-moi ce que vous avez vu et depuis quand ; la suite à donner (corriger ou abandonner) est **votre** décision, que je vous demanderai ensuite ;
4. si la nouvelle version démarre mal toute seule, le cadre revient de lui-même à l'ancienne ; la page Versions montre alors « Firmware rétabli » ou « Échec de l'installation » ;
5. si le cadre ne se réveille plus ou affiche un écran d'erreur : ne le débranchez pas et n'essayez rien d'autre ; écrivez-moi. La remise de la version par le câble USB existe (Partie C, étape 11), et je ne vous la fais suivre que si vous me le demandez.

### Récapitulatif : qui fait quoi

| Étape | Qui |
|-------|-----|
| Ce qui change et ce que ça coûte | moi (j'explique), vous (vous lisez) |
| Poser la question « go, attendre ou stop » avec les faits | moi |
| Répondre « go », « attendre » ou « stop » | vous |
| Fusionner la pull request | vous |
| Écrire les lignes du tag | moi |
| Créer le tag et le pousser | vous |
| Regarder la fabrication sur GitHub | moi (en lecture) |
| Signer sur le Mac, essai à blanc puis signature réelle | vous |
| Approuver la mise en ligne (« production ») | vous |
| Installer sur le petit cadre | vous |
| Lire l'export, noter l'heure d'installation | moi |
| Regarder trois rafraîchissements, un jour « avec » | vous |
| Dire « go pour le grand cadre » | moi |
| Installer sur le grand cadre | vous |
| Ne rien changer pendant la mesure | vous |
| Revenir à la version précédente si besoin | vous |

Dans tous les cas : aucun mot de passe, aucune clé et aucun jeton ne passe par le chat.

## Partie E : le résultat des trois changements

**Ce qui a été comparé.** Depuis la mise à jour fw-v1.2.3 du 11 décembre, chaque cadre a fait les trois changements un jour sur deux, et pas l'autre jour, pendant les mêmes semaines. L'outil de mesure compare les jours « avec » aux jours « sans », avec la règle fixée avant la mise à jour.

**Pourquoi la mesure est trop courte.** Le 14 décembre, une autre mise à jour (fw-v1.2.6, pour d'autres travaux) est arrivée sur les deux cadres. Chaque nouvelle version change d'autres choses dans le cadre, donc la règle ne compte que les jours passés sur fw-v1.2.3 : environ deux jours et demi par cadre, alors qu'il en faut au moins quatre. Le petit cadre a en plus été reflashé et remis à zéro plusieurs fois pour d'autres essais. Vous avez choisi le 18 décembre de conclure avec ces données, sans nouvelle période de mesure.

**Le résultat sur chaque cadre.**

- Grand cadre (13,3 pouces) : « non démontré ». Le temps de connexion Wi-Fi est le même les jours avec et sans ; pour le temps éveillé et pour la batterie, il n'y a pas assez de jours pour conclure.
- Petit cadre (7,3 pouces) : « refusé », c'est-à-dire que l'outil n'a pas assez de données pour juger quoi que ce soit.
- Sur les deux cadres, aucun signal d'alarme : image juste (vous l'avez vérifié le 12 décembre), même durée d'affichage, aucun réveil raté, aucun redémarrage anormal.

**Ce qu'on voit quand même, sans que ce soit une preuve.** Sur le grand cadre, du 11 au 18 décembre, un réveil qui change l'image dure en médiane 36,2 secondes les jours « avec » contre 37,3 secondes les jours « sans », soit environ une seconde de moins, presque entièrement grâce au téléchargement de l'image, environ six fois plus court (0,5 s au lieu de 3 s). Ces chiffres mélangent plusieurs versions et ne permettent pas de dire combien de batterie on gagne : ce sont des durées annoncées par le cadre, pas une mesure de courant.

**Ce qui reste sur chaque cadre.** La règle de départ disait d'éteindre les trois changements s'ils n'étaient pas prouvés. Vous avez décidé le 18 décembre de les garder, tous les jours, sur les deux cadres : ils ne font aucun mal et raccourcissent le téléchargement. C'est noté comme votre décision, pas comme une économie démontrée.

## Partie F : la dernière mise à jour, les réglages définitifs

| Cadre | Les trois changements | Les jours alternés |
|-------|-----------------------|--------------------|
| Grand cadre | restent allumés, tous les jours | supprimés |
| Petit cadre | restent allumés, tous les jours | supprimés |

Le réglage « vérifier toutes les 5 minutes, redessiner au plus une fois par heure » a été prouvé à part sur les deux cadres et ne change pas.

La prochaine version du firmware enlève seulement les jours alternés. Le petit redessin de minuit, qui venait de l'alternance, disparaît aussi. Comme vous l'avez demandé, je publie et je signe cette version sur votre Mac dès que le contrôle GitHub est vert, sans attendre votre « oui », puis vous l'installez sur les cadres depuis la page **Versions** quand vous voulez. Le retour à la version d'avant reste possible comme en Partie D.

## Bilan

**Ce qui a été essayé.** Trois changements dans le cadre, mesurés ensemble : une image compressée, plus rapide à télécharger ; un raccourci pour retrouver le canal Wi-Fi ; une attente plus économe pendant que l'écran se dessine. Avant cela, le réglage « vérifier souvent, redessiner rarement » a été mesuré à part.

**Ce qui reste.** Les trois changements restent allumés tous les jours sur les deux cadres, par votre décision, car ils ne font aucun mal et la mesure n'a pas pu conclure. Pour l'attente de l'écran, c'est l'horloge ralentie qui est gardée : l'autre façon (le sommeil léger) coupait le dessin avant la fin lors de l'essai sur le petit cadre. Le réglage « vérifier toutes les 5 minutes, redessiner au plus une fois par heure » est prouvé sur les deux cadres et reste.

**Ce que ça économise.** Démontré : rien de chiffrable pour les trois changements. Observé : environ une seconde de moins par réveil qui change l'image, grâce au téléchargement. Ce sont des durées annoncées par le cadre, pas une mesure de la batterie.

**Ce qui reste à savoir.** Le tableau d'autonomie compare les réglages de réveil entre eux ; il ne dit pas encore combien de temps tient une charge. Il faut pour cela une décharge complète, et les mesures envoyées par les cadres des testeurs après la livraison. C'est prévu pour une prochaine version.

Après la dernière mise à jour de la Partie F, aucune autre mise à jour du firmware n'est prévue pour ce travail.
