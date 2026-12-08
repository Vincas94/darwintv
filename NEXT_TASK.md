# Mission DarwinTV, tâche 3 : le lanceur d'Apple, l'écran en logiciel, puis le GPU

À faire lire à une nouvelle tâche Zcode à la racine du dépôt (« lis
NEXT_TASK.md à la racine et exécute cette mission en entier »), ou à coller tel quel.
Écrit le 2026-12-06 au soir : le projet a été fermé et publié, puis repris derrière deux portes
de sortie ([ADR 0012](docs/decisions/0012-resume-behind-two-gates.md)). Ce prompt vaut pour
plusieurs sessions ; `STATUS.md` compte les sessions dépensées sur la première porte.

Mis à jour le 2026-12-07 après la deuxième session : G1a et G1b sont passées (section 2) et
l'étape 3 est faite (section 4). La troisième session ouvre l'étape 4 (G1c), dont le budget est
de six sessions (ADR 0012, deuxième amendement).

---

MISSION : FAIRE DÉMARRER LE LANCEUR D'APPLE SUR NOTRE NOYAU, PUIS L'INTERFACE DE tvOS 16.6
DESSINÉE PAR LE PROCESSEUR, PUIS PAR LE GPU DU PI 5 À TRAVERS MESA ; ET S'ARRÊTER PROPREMENT À
LA PORTE QUI N'EST PAS PASSÉE DANS SON BUDGET.

Tu travailles à la racine du dépôt (branche `hil/pi5-bringup`), sur le Mac du banc.
Tu me parles en français ; le code, les commits et la documentation du dépôt restent en anglais.
Commence par la section 1, puis vérifie l'état de départ (section 2) au lieu de le réciter.

## 1. Lis d'abord, dans cet ordre

1. `AGENTS.md` (les règles dures du dépôt), puis `STATUS.md` et `docs/ai-handoff.md`.
2. `docs/decisions/0012-resume-behind-two-gates.md` : les deux portes, leur budget, ce qui est
   décidé (`BNCH`, les licences, rien de public).
3. `docs/open-questions.md` : Q40 (à me demander le moment venu), Q59 à Q64 (ce que le boot de
   tvOS réclame encore, et la taille de la racine sur la carte), Q54 à Q58 (le banc et le GPU).
4. `docs/patches.md` : les correctifs appliqués (0001 à 0048), dont « Apple's launchd on a root
   of tvOS », et le plan.
5. La racine de tvOS : `docs/decisions/0011-the-root-for-tvos-two-roads.md` (la voie B et ses
   portes B0 à B3), `docs/research/2026-12-06-tvos-root-two-roads.md`, `docs/ipsw.md`, et
   `docs/research/2026-12-06-ios-sweet-notes.md` (la voie A : la recette de la racine, ce que
   `launchd` réclame, les réglages des tâches).
6. Quand tu arrives au GPU : `docs/research/2026-12-06-gpu-through-mesa.md`.
7. `HIL_JOURNAL.md` (les entrées du 2026-12-06) et `hil_tools/README.md` avant la première
   commande sur le banc.

## 2. Point de départ (vérifie-le avec `git log` et `make check`, ne le récite pas)

- Le projet a été fermé et publié le 2026-12-06 (fourche publique `elkir0/darwintv`, demande
  d'intégration `Vincas94/darwintv#13`, à `f6bd7b0`), puis repris le même soir. Ce que tu écris
  maintenant va sur mon Forgejo (remote `forgejo`). Le 2026-12-08, je l'ai fait publier une fois,
  en demande d'intégration séparée sur `Vincas94/darwintv` (ADR 0012, troisième amendement) ;
  **hors d'une telle demande de ma part, ne pousse rien vers `github` ni `origin`** : ce qui est
  public l'est pour de bon.
- Noyau : `xnu-8796.141.3` + `patches/0001`–`0068`, construit sans KDK par
  `scripts/build-xnu.sh`, pages de 16 Kio, un seul CPU. Depuis la troisième session : 0049, 0050
  et 0061 (la carte comme périphérique bloc et comme racine, son contrôleur SDHCI, la mesure du
  débit), 0051 à 0060 (l'écran en logiciel, depuis ios-sweet : `IOSurface`,
  `IOMobileFramebuffer`, une racine RAM inscriptible, un diagnostic de plantage, un échantillonneur
  de fils) et 0062 (un magasin de clés logiciel, `AppleKeyStore`, qui dit ce qu'il est ; depuis
  ios-sweet 0038). Sous QEMU `virt` et sur le vrai Pi 5 il va
  jusqu'au shell racine `dtv# ` (au banc : démarrage réseau par TFTP, bannière à +40 s, toute la
  RAM, console du noyau sur HDMI, interruption de réception de la console sur SPI 120 ;
  `STATUS.md`). Sous QEMU : `docs/building-xnu.md`, « Boot it under QEMU ».
- **La porte G1a est passée (2026-12-06 à 23:01, session 1 sur trois ou quatre).** Sous QEMU, le
  `launchd` de tvOS 16.6 est le processus 1 de notre noyau et lance les démons de tvOS
  (`docs/patches.md`, « Apple's launchd on a root of tvOS »). La voie prise : la voie A, avec le
  HFS+ fermé d'Apple prélié depuis le kernelcache (0043), puis les correctifs 0044 à 0048 (0048 :
  une politique `Sandbox` qui n'enferme rien). `BNCH`
  (Q53) et le nœud `/product` sont écrits ; la porte B1 de l'ADR 0011 reste en réserve, arrêtée
  au nœud `/options`. Avec la clé de panique des tâches renommée (`tools/tvosroot/nopanic.py`),
  le boot sous QEMU tourne cinq minutes : 49 démons lancés, `PineBoard` et `backboardd` démarrent
  puis s'en vont. La recette du boot : `scripts/mktvosroot.sh`, `scripts/build-tvos-qemu.sh`,
  `scripts/boot-tvos-qemu.sh`.
- **La porte G1b est passée (2026-12-07 à 07:59, session 2).** Sur le vrai Pi 5, le `launchd` de
  tvOS 16.6 est le processus 1 de notre noyau et ses démons tournent : à 106 s après la mise
  sous tension, `notifyd`, `configd`, `logd`, `remoted`, `mediaserverd` et
  `distnoted.xpc.daemon` sont `service state: running` ; à la fin d'une capture de 330 s,
  `notifyd`, `distnoted.xpc.daemon` et `timed` le sont encore (`HIL_JOURNAL.md`, entrée du
  2026-12-07, 07:59 ; `logs/uart_20261207-075924.log`, `-080926.log`). La voie : le firmware lit
  `payload.bin` depuis la partition FAT de notre carte (651 Mio en 29,5 s, après 49 s d'attente
  du réseau), et ce fichier porte le noyau prélié avec le HFS+ d'Apple et son décompresseur
  `AppleFSCompressionTypeZlib` (aucun correctif du noyau), puis une racine de tvOS réduite à
  616 Mio (`scripts/mktvosroot-g1b.sh`, `tools/tvosroot/dyldstub.py`) : le cache dyld garde neuf
  sous-caches, `.25` et `.26`, compressés ; `.07`, `.11` et `.19` sont des substituts ; hors du
  cache, seuls les fichiers de 1 Mio ou moins. Deux sessions pour G1b, la première ayant buté sur
  la taille de la racine. **Limites :** `logd` et `runningboardd` sont refusés par dyld dans une
  capture sur deux (leurs images sont dans les trois sous-caches substitués) ; la lecture de la
  carte dure 29,5 s, à une demi-seconde de la limite de 30 s que le firmware impose sur TFTP
  (Q66) ; une racine plus petite, par plages gardées, n'est pas atteinte (Q65) ; `PineBoard` et
  `backboardd` ne sont pas dans cette racine.
- Sous QEMU toujours, `locationd`, `mediaserverd` et `watchdogd` plantent en boucle (Q61, Q62,
  Q79). Depuis la troisième session : **le pilote de la carte lit la racine complète sur le Pi 5**
  (`TVOS` montée à +44,64 s, `hello` à +53,02 s) et **les services de l'écran sont dans le noyau**
  : sous QEMU, sur une racine RAM inscriptible, `backboardd` tient et présente (une image noire) ;
  sur le Pi 5, leurs quatre bandes de test sont sur HDMI (14:42). Mais rien de l'interface d'Apple
  n'a été dessiné (G1c, une session de six passée). Aucun pilote : ni RP1 (donc ni réseau ni USB),
  ni GPU.
- IPSW de tvOS 16.6 : `~/dev/darwintv-apple/`, hors du dépôt (un test refuse tout fichier Apple
  sous la racine, ignoré ou non). Son volume système fait 6,1 Go en APFS sensible à la casse,
  162 198 fichiers, cache partagé de 2 Go (`docs/facts.md`) : il ne tient pas dans les 4 Go du
  Pi 5. Une copie élaguée de 2,3 Go (`scripts/mktvosroot.sh`) est la racine sous QEMU ; pour le
  Pi 5, c'est la racine réduite de 616 Mio qui en dérive (`scripts/mktvosroot-g1b.sh`).
- Références clonées (ignorées) dans `third_party/refs/` : `make refs` les remet en place.
  ios-sweet (MIT, même tag XNU) a fait démarrer le `launchd` d'Apple jusqu'à l'écran d'accueil
  d'iOS : c'est la recette de la porte 1. HakiOS et UniXNU se lisent : les licences pièce par
  pièce sont dans la note sur le GPU. L'arbre Linux `raspberrypi/linux` au commit `c9052a63`
  (noté `R/` dans `docs/facts.md`) et le kit `UniXNU/XnuPrelink` au commit `34c8064` ne sont pas
  clonés par `make refs` : clone-les dans `third_party/refs/` quand tu en as besoin. Linux est
  sous GPL : il se lit, il ne se copie pas.
- **Deux cartes existent, et je les bouge moi-même.** Dans le Pi 5 : la nôtre (16 Go, `p1` FAT32
  « BOOT », `p2` HFS+ « TVOS » ; `configs/pi5/SD_CARD_README.txt`). Elle ne se réécrit que
  lorsqu'elle est dans le lecteur du Mac. Hors du Pi 5, rangée par moi : la carte NasPi, l'OS de
  mon NAS. Lis l'UART au début pour savoir quelle carte est en
  place ; avec la nôtre, `hil-power off` prend `--wait-sd 0`. Depuis le 2026-12-07 à 07:54, `BOOT`
  porte le chargeur pour `0x80000`, `config.txt` (`ramfsaddr=0x06000000`) et `payload.bin`
  (682 967 040 octets : le noyau et la racine de G1b) ; depuis 09:06 son `README.txt` est à jour
  et le `._payload.bin` est parti. **Depuis le 2026-12-07 à 09:04, `TVOS` porte la racine complète
  de tvOS 16.6**, celle de G1c : 7 528 020 Kio occupés, 162 197 fichiers, chacun du nom et de la
  taille de l'image `tvos-root-full.img`, les 28 fichiers du dossier du cache de dyld à la même
  empreinte
  (`HIL_JOURNAL.md`, l'entrée de 08:30). Copie par `ditto` depuis l'image montée en lecture seule :
  cette session n'a pas accès aux tranches brutes de la carte. **Le `payload.bin` de `BOOT` porte
  encore le noyau de G1b** (ni pilote de carte ni écran) : un démarrage depuis la carte donne la
  racine RAM de G1b ; tous les boots du pilote et de l'écran ont pris le noyau par TFTP. **`BOOT`
  est un volume FAT32 de 1 Gio** : un payload de 2,5 Gio pour la voie du ramdisk (Q66) demande une
  repartition, donc la carte au lecteur. **Changer la racine demande la carte
  dans le lecteur** : TFTP ne porte que 100 Mo ; le noyau seul (37 Mo) peut encore y passer.
  Le lecteur du Mac s'est figé une fois (08:32) : garde chaque appel à la carte d'un délai, et
  s'il ne répond plus, demande-moi de retirer la carte et de la remettre.
- **Banc au départ : laissé neutre le 2026-12-07 à 21:48:20** par Claude (prise coupée, racine TFTP
  vide, service désinstallé, EEPROM inchangée), après le boot de 21:40. **La carte DarwinTV est
  dans le Pi 5 depuis 21:40**, avec sur `TVOS` le trousseau de la voie 3 et la clé de panique
  renommée dans le cache de tâches (passe de 21:38 ; `configs/pi5/SD_CARD_README.txt`) ; `BOOT`
  n'a pas changé (son `payload.bin` est toujours le noyau jusqu'à 0062 : le noyau à couche vient
  par TFTP). Avant cela, il avait été laissé neutre le 2026-12-07 à 17:59 (prise coupée, alias et MAC vérifiés ;
  PiKVM allumé ; service DHCP + TFTP désinstallé ; racine TFTP vide, sans `kernel8.img` ; EEPROM
  inchangée ; la carte n'a reçu aucune écriture par le pilote, qui n'en envoie pas). Depuis que le
  service a été retiré par `hil setup --uninstall`, `hil setup --check` le lit `not-found` quand le
  banc est neutre : c'est l'état attendu. Vérifie-le. La carte DarwinTV a été éjectée du Mac à
  09:06, avec le payload de G1b sur `BOOT` et la racine complète sur `TVOS` : **elle est dans le
  Pi 5 depuis 09:12** (c'est moi qui la bouge : lis l'UART pour savoir quelle carte est en place,
  ou demande-moi). La montre du PiKVM est à l'heure UTC (quatre heures d'avance).
- Le harnais : `./hil_tools/hil`, `hil-power`, `hil-uart`, `hil-screen`, `hil-deploy`. `hil run`
  n'installe pas le service : une session qui démarre par TFTP commence par `hil setup`. Pour
  démarrer depuis la carte, le service reste désinstallé : le firmware renonce au réseau en 49 s.
  `hil run` laisse la prise allumée : `hil-power off --wait-sd 0` à la fin. `hil-uart --send` écrit
  exactement le texte donné : `\r` est Entrée et rien ne l'ajoute (le marqueur `>> sent` de la
  capture montre ce qui est parti). Les captures ne sont pas en UTF-8 : `LC_ALL=C grep -a`.
  `hil-deploy` charge un fichier en mémoire (180 s au plus) : un gros fichier passe par SSH en
  flux (`push-big.py`, à côté de l'IPSW : 2,66 Go en 323 s). Chaque essai de `config.txt` va dans
  son propre dossier, avec un fichier nommé `config.txt`.
- Le mot de passe de l'API du PiKVM est faible et je m'en fiche (banc local) : ne le signale plus.
- Environnement : `./scripts/bootstrap.sh && source .venv/bin/activate && make check` doit passer
  avant que tu changes quoi que ce soit.

## 3. Les portes, dans cet ordre

**Porte 1 : le lanceur d'Apple, puis l'écran dessiné par le processeur.**

- **G1a, sous QEMU — passée le 2026-12-06 à 23:01, en une session.** Le `launchd` de tvOS 16.6
  est le processus 1 de notre noyau et démarre un des démons d'Apple ; une ligne de son journal
  le prouve. **Budget : trois ou quatre sessions.**
  C'est une porte de sortie : si elle n'est pas passée dans ce budget, arrête-toi, laisse le banc
  neutre, écris l'état et ce qu'il faudrait pour passer. Ne continue pas « encore un peu ».
- **G1b, sur le Pi 5 — passée le 2026-12-07 à 07:59, en deux sessions** (la première a buté sur
  la taille de la racine). Le `launchd` de tvOS 16.6 est le processus 1 de notre noyau sur la
  carte et ses démons tournent : `(system/com.apple.notifyd [49]) <Notice>: service state:
  running` (`logs/uart_20261207-075924.log` ; `HIL_JOURNAL.md`, entrée du 07:59). **Budget
  proposé : trois sessions** (l'ADR 0012 n'en fixe pas) : passée en deux.
- **G1c, sur le Pi 5** : une image de l'interface d'Apple (son écran de réglages initiaux ou son
  écran d'accueil) sur la sortie HDMI, dessinée par le processeur et capturée par le banc.
  **Budget : six sessions**, fixé par Anthony le 2026-12-07 (ADR 0012, deuxième amendement) ;
  l'objectif qu'il nomme est `PineBoard` à l'écran, et une image de l'écran de réglages initiaux
  passe la porte comme le dit le critère. S'il n'y a rien de l'interface d'Apple sur la capture à
  la fin de la sixième session, arrête-toi là, banc neutre et état écrit.
  Ce que G1b a appris pour elle : `backboardd` et `PineBoard` lient douze sous-caches, le cache
  entier (1,59 Gio) ; la racine de G1c ne peut donc pas venir dans le ramdisk (616 Mio au plus,
  et leur lecture dure déjà 29,5 s). Il faut le pilote de la carte (SDHCI) ; la racine est sur
  `p2` depuis le 2026-12-07 à 09:04. **Une session de six est passée** (2026-12-07, 08:30 à
  15:00) : le pilote lit la racine sur le banc et les services de l'écran sont sur HDMI, mais
  l'image d'Apple n'est pas là (section 4, étape 4).

**Porte 2 : le GPU à travers Mesa.**

- **G2a** : un programme à nous efface l'écran du Pi 5 par Mesa (`v3d` ou `v3dv`), avec un pilote
  du GPU dans notre noyau. Rien d'Apple là-dedans. Les premières mesures (Q56, Q57, Q58) peuvent
  être faites pendant la porte 1, par un sous-agent, quand le banc et l'arbre XNU sont libres.
- **G2b** : l'interface de tvOS est dessinée par CoreAnimation à travers un périphérique Metal à
  nous, au-dessus de Mesa. **Budget, fixé le 2026-12-07 puisque G1a est passée : six sessions pour
  la porte 2 en tout, G2a étant passée avant la fin de la troisième.** Si l'écran n'est pas effacé
  par Mesa à la fin de la troisième session, arrête-toi là, banc neutre et état écrit.
- **G2a est passée le 2026-12-08 à 06:07, dans la session 1 de la porte 2.** Sur le Pi 5,
  `dtv-v3d-clear` (lancé par `launchd` depuis la carte) efface l'écran HDMI en `3080ff` par le
  pilote `v3d` de Mesa, notre libdrm (`tools/gpu/dtvdrm/`) et notre pilote `DtvV3D` (`dtvgpu=1
  dtvfb_hold=1`) : 7,8 ms. Q56 est close, Q57 à moitié (la ligne du cœur), Q58 répondue pour le GPU
  (`HIL_JOURNAL.md`, l'entrée de 01:30). Il reste cinq sessions pour G2b. L'auteur laisse le mur
  de FairPlay en place (Q40, 2026-12-08).
- **G2b, étapes 1 à 4 de l'ADR 0013 passées le 2026-12-08** (session 1 de la porte 2) : sous
  QEMU à 10:45 par `softpipe`, puis sur le Pi 5 à 16:58 par `v3d` : `backboardd` compose l'écran de
  démarrage de tvOS (le logo et sa barre) sur le GPU, montré sur HDMI (`HIL_JOURNAL.md`, les
  entrées de 06:40 et de 14:20 ; `docs/facts.md`). Rien n'est commité de cette étape : les patchs
  Mesa 0007 et 0008, les changements de `libdtv-air` pour `v3d` (emplacements d'UBO, élargissement,
  E/S laissées à `v3d`, sondes `RWA_PROBE`), ceux du bundle (familles, journal de Mesa, sondes),
  le script de la carte, et côté noyau `dtvmetal=2` et la ligne `dtv kill:`. Le noyau du Pi 5 porte
  le scaler de la session `Setup`, que l'auteur n'a pas encore accepté en patch. Au-delà de l'écran
  de démarrage, `Setup` attend `lockdownd`, qui attend FairPlay (Q40) : le mur reste en place.

Pour chaque porte : QEMU avant le matériel, et un constat qui n'est pas passé s'écrit aussi
précisément qu'un constat passé.

## 4. Le travail, par étapes (ne saute pas une étape sans me le dire)

**Départ.** Lis, vérifie l'état (section 2), `make check`, état du banc sur l'UART. Note dans
`HIL_JOURNAL.md` où en est le budget de G1a (la ligne de `STATUS.md`), et mets-la à jour à la fin.

**1. `BNCH` (Q53) — fait (session 1).** Écris la propriété dans l'ADT (`tools/adt`), 48 octets à nous, avec leur
source dans `docs/facts.md`. Un boot sous QEMU. Puis suis ce que `AppleImage4` demande ensuite,
un boot à la fois (la porte B1 de l'ADR 0011) ; ferme la ligne Q53 avec le boot qui passe.

**2. Jusqu'au `launchd` d'Apple, sous QEMU (G1a) — fait (session 1), par la voie A et le HFS+ du kernelcache.** Deux voies sont décrites dans l'ADR 0011 :
la voie B (les kexts d'Apple préliés, APFS d'Apple, un pilote de disque pour QEMU, l'image système
de l'IPSW comme racine) et la voie A (une racine HFS+ copiée depuis le volume système, avec les
correctifs d'ios-sweet : HFS+, AMFI avec droits, politique sandbox, les réglages de `launchd`).
Prends celle qui mène le plus vite à G1a et écris pourquoi dans `HIL_JOURNAL.md`. Un correctif =
un commit = un boot ; chaque correctif porté garde son numéro d'origine et sa licence (ADR 0010) ;
ce qu'un projet sans licence a montré est réécrit.

**3. Sur le Pi 5 : le stockage, puis G1b — fait (sessions 1 et 2), par la carte.** Ce qui a été
mesuré et fait est dans la section 2 et dans `HIL_JOURNAL.md` (entrées du 2026-12-06, 23:55, et
du 2026-12-07, 06:25) : TFTP plafonne le ramdisk à 100 Mo (le firmware termine une lecture 30 s
après sa demande) ; l'arbre du firmware reste à `0x2efec200` ; le kext de compression d'Apple se
prélie sans correctif ; le ramdisk à `ramfsaddr=0x06000000` porte le noyau et une racine de
616 Mio, lue de la carte en 29,5 s. **Le pilote SDHCI** (le 0049 du plan) est écrit et **vérifié sur le banc le 2026-12-07 à 13:46**
(session 3 : patches 0049, 0050 et 0061 ; le SPI 273 de l'arbre est le bon) : la carte est
identifiée à +44,44 s, `TVOS` montée à +44,64 s, `hello` à +53,02 s ; 4,01 Mio/s, un bloc par
CMD17, en PIO, sans écriture. La racine de tvOS est sur `p2` depuis 09:04. QEMU ne modèle pas ce
contrôleur : le pilote est prouvé sur le matériel seul, derrière un faux sous QEMU pour la couche
bloc. Ce qui reste de cette étape : **M4** (la vitesse : blocs multiples, DMA, le mode high speed,
et une écriture si un jour il en faut une) et `mount -P 1` (Q70). Deux questions restent ouvertes
sur la voie prise (Q65, Q66), et Q82 à Q86 sur le pilote. Les CPU secondaires (0044) viennent quand quelque chose les réclame, ou quand G1c est trop
lente.

**4. L'écran dessiné par le processeur (G1c) — en cours depuis la troisième session (2026-12-07,
08:30).** *Où en est la quatrième session (2026-12-07, 21:50 ; reprise par Claude à 21:05) : deux
sessions de six sont passées, la porte n'est pas franchie. Ce qui marche :*
- **sur le Pi 5, depuis la racine de la carte, toutes les tâches de démarrage passent et `backboardd`
  présente sur HDMI** (21:46, `logs/uart_20261207-214048.log` : `System Keybag loaded` à +76,08 s,
  `Early boot complete` à +89,35 s, première image de `backboardd` à +324,57 s ; aucune panique en
  422 s). L'image est noire, comme sous QEMU, tant que la migration tourne. Ce qui l'a permis :
  la couche d'écriture en RAM (patches 0063 et 0064, `dtv_cow=1 dtv_root_rw=1` : rien n'est écrit
  sur la carte), le trousseau de la voie 3 et la clé de panique renommée dans le cache de tâches
  sur `TVOS` (passe de 21:38), et `launchd_unsecure_cache=1` (sans lui `launchd_cache_loader`
  réclame un service AMFI d'Apple que notre noyau n'a pas : `docs/facts.md`, "The root of the card
  writable in memory") ;
- **le pilote de la carte lit la racine complète sur le Pi 5** (13:46, `logs/uart_20261207-134637.log` :
  `hello` à +53,02 s ; 4,01 Mio/s ; cinq boots de lecture sans erreur, puis un bloc refusé en CRC
  à 25 MHz où le pilote est revenu seul à 12,5 MHz, Q86 ; pareil aux boots du soir, sans conséquence) ;
- **les services de l'écran sont dans le noyau** (patches 0051 à 0060, depuis ios-sweet, `bb1a284`) :
  `IOSurface` et `IOMobileFramebuffer` sur le framebuffer que le chargeur remet, une racine RAM
  inscriptible (`dtv_root_rw=1`), un diagnostic de plantage (`dtvcrash=1`), un échantillonneur de
  fils (`dtvsample=`). **Sur le Pi 5, leurs quatre bandes de test sont sur HDMI** (14:42,
  `logs/screen_20261207-144207.jpg` : blanc, bleu, vert, rouge, plein cadre) ;
- **sur une racine de la carte, `launchd` passe ses tâches de démarrage jusqu'à `keybag`** : le
  `fsck` d'Apple passe seul ; `mount -P 1` et `mount -P 2` sont répondus par un programme de nous
  posé en `/sbin/mount` (Q70, `796d68b` ; tvOS 16.6 n'a pas de shell, donc un programme et non
  les deux scripts du port d'OnePlus) ; sur le Pi 5 à 19:39, `fips: all tests PASSED` à +75,31 s
  (`logs/uart_20261207-193858.log`), comme sous QEMU, ligne pour ligne. Les droits de la racine
  sont redevenus ceux du volume d'Apple sur la carte (Q89).

*Ce qui bloque (la nuit du 2026-12-07, reprise par Claude) :*
- **le mur : FairPlay, avant l'écran de réglages initiaux (Q40).** Sous QEMU, avec ce que la nuit a
  posé (les vrais propriétaires dans l'image, `tools/tvosroot/hfsowners.py` ; 0065, 0066 ; ton
  identifiant de machine, `tools.payload pack --machine-identifier`), `PineBoard` passe la migration
  et lance `Setup` (`com.apple.purplebuddy`, l'écran de réglages initiaux, qui compterait pour G1c).
  Le fil principal de `Setup` attend `lockdownd` (`lockdown_enable_wireless_pairing` → `recvfrom`),
  dont le fil principal attend la réponse d'une partie obfusquée qui nomme FairPlay, pendant que
  `fairplayd.T2` sort avec 0 toutes les 30 s (84 fois en 15 min). FrontBoard tue `Setup` après 20 s
  (0x8badf00d) ; avec `FBDisableWatchdog`/`BKNoWatchdogs` (préférences de test, sur une copie
  d'image QEMU seulement) il n'est plus tué et reste en attente. **Passer ce mur, c'est faire
  répondre FairPlay ou faire sauter cet appel à `lockdownd` : un contournement de DRM, qu'`AGENTS.md`
  interdit. Je ne l'ai pas fait ; c'est ta décision** (`docs/facts.md`, « What `Setup` waits on ») ;
- **la carte n'a pas encore les vrais propriétaires** : il faut `sudo`, la carte au lecteur :
  `sudo scripts/tvosroot-card-owners.sh --reference <volume système de l'IPSW monté> --apply`
  (le volume est monté en lecture seule à `~/dev/darwintv-apple/notes-t3/s4/own/mnt-ipsw` tant que le
  Mac ne redémarre pas) ; sans eux `accountsd` ne peut pas écrire son répertoire sur le banc ;
- `watchdogd` (Q62) et `mediaserverd` (signal 11, Q61) meurent en boucle, sans bloquer.

*Ce qui n'est plus un mur :* la taille de `BOOT` (ancien mur 3) : la fenêtre du ramdisk du
firmware est de 653 Mio, aucune racine d'interface ne vient par le ramdisk, quelle que soit la
carte ; la racine vient par la carte (Q66, clos). Et `mount -P 1` (ancien mur 1) est répondu.

La suite, dans l'ordre : **ta décision sur FairPlay (Q40)** ; la passe `sudo` des propriétaires
de la carte ; puis sur le banc, avec le noyau jusqu'à 0067 et ton identifiant, voir si `Setup` est
lancé sur le vrai Pi 5 (le banc de 23:50 échantillonne `Setup`, `lockdownd` et `PineBoard`).
Sans décision : M4 (DMA, mode high speed) ; un GICv3 pour QEMU sous `-accel hvf` (QEMU à la vitesse
du M4 : `hvf` refuse le GICv2) ; Q95.
Sont faits : `IOSurface` et
`IOMobileFramebuffer` en rendu logiciel (ios-sweet 0046, MIT), l'échelle de l'écran dans l'ADT
(`/chosen/display-scale`, Q74), la recopie dans le framebuffer du chargeur (il est vivant sur HDMI,
`docs/facts.md`). **Règle, ici plus qu'ailleurs : pas de contournement
d'activation ni de DRM.** ios-sweet marque son appareil « activé » localement (ce qu'il appelle
Hactivation) : ça se lit, ça ne se porte pas. Si tvOS bloque sur son activation ou ses réglages
initiaux, écris ce que disent les journaux de `Setup.app`, `mobileactivationd` et `PineBoard`
(Q40) et demande-moi avant d'écrire le moindre état local. L'écran de réglages initiaux compte
pour G1c.

**5. Le GPU (G2a, puis G2b).** Dans l'ordre de la note de recherche :
- les mesures : le GPU répond-il à l'horloge laissée par le chargeur (Q56), ses interruptions
  (Q57), l'IOMMU (Q58). Q56 se lit depuis le chargeur, où un plantage ne coûte qu'un cycle : un
  accès à un bloc sans horloge peut suspendre le bus. La sonde en lecture seule du chargeur existe
  (l'entrée de 10:16 du journal). **L'horloge du GPU reste celle que donne le firmware : pas
  d'overclocking.** Poser `start4.elf` et `fixup4.dat` (raspberrypi/firmware `d38af811`) sur la
  racine TFTP avec leur `config.txt` est autorisé si Q56 le réclame ;
- le pilote du GPU dans notre noyau : les registres du hub, la MMU du GPU, la soumission d'un
  travail, sa fin par interruption (0041 donne les SPI) ; les noms de registres viennent des
  en-têtes de Mesa, le comportement du pilote de Linux, les adresses de l'arbre lues sur la
  carte ;
- Mesa compilé pour Darwin (`v3d` ou `v3dv`), ses requêtes portées à notre pilote ;
- un périphérique Metal que le Metal de tvOS 16.6 accepte (ce que HakiOS a mesuré des quatre
  méthodes et du protocole privé est dans l'en-tête de son `metal_driver.m`) ;
- CoreAnimation dessine par le GPU : ses bibliothèques Metal passées par le traducteur de shaders,
  comme HakiOS les balaye.

## 5. Le banc HIL : ce que tu fais seul, et ce qui t'arrête

Pré-autorisé, sans me demander :

- **Pi 5 cible** : déploiement des fichiers de boot sur la racine TFTP du PiKVM, `config.txt`,
  `start4.elf` et `fixup4.dat` compris, cycles d'alimentation, redémarrages. L'EEPROM a été
  écrite une fois (le 2026-12-05, `BOOT_ORDER=0xf12`, réseau puis carte SD) : c'est fait, et
  c'était la seule écriture autorisée.
- **Pi 4 PiKVM** : pose d'une clé SSH, outils, lecture du port série, captures HDMI,
  configuration statique de `eth0`, un service dnsmasq DHCP + TFTP lié à `eth0` uniquement.
- **Prise Kasa du Pi 5** : celle que nomment `KASA_ALIAS` et `KASA_MAC` dans `hil_tools/hil.env`
  (et aucune autre prise).
- **Notre carte DarwinTV** : la réécrire quand je l'ai mise dans le lecteur du Mac (la préparer,
  la formater, y mettre payloads et racine).
- **Sur un OS du Pi 5, par SSH** (celui de la carte NasPi si elle est revenue) : lecture
  d'informations, `rpi-eeprom-config` en lecture, arrêt propre (`poweroff`).
- **Dépôt** : commits signés (`git commit -s`), `HIL_JOURNAL.md`, et pousse sur mon Forgejo privé
  (remote `forgejo`).

Arrête-toi et demande-moi (obligatoire) : toucher à la carte NasPi (la réécrire, la
repartitionner, `dd` compris : c'est l'OS et les services de mon NAS) ; toucher aux services du
NAS ; toute écriture EEPROM, y compris `rpi-eeprom-update` et revenir à `0xf461` ; fuses OTP ;
tensions PMIC, overclocking, changer l'horloge du GPU ; modifier la box ou une autre machine du
LAN ; piloter une autre prise ; brancher ou débrancher un câble, une carte (décisions physiques :
c'est moi qui bouge le matériel) ; créer un compte en ligne ; **écrire le moindre état
d'activation ou de réglage initial de tvOS (Q40)** ; pousser du code ou un message vers un dépôt
qui n'est pas le mien, ou vers la fourche publique (`github`) ; publier quoi que ce soit.

Règles du harnais : quatre outils non interactifs dans `./hil_tools/` (`hil-power`, `hil-uart`,
`hil-screen`, `hil-deploy`) ; aucun secret ni adresse dans un script commité (tout vient de
`./hil_tools/hil.env`, gitignoré) ; tu ne modifies jamais mes fichiers SSH globaux ; `hil-uart`
est lancé au moins 4 s avant d'agir sur la prise ; un cycle coupe au moins 3 s ; `hil-power`
vérifie l'alias et la MAC de la prise.

État neutre du banc en fin de travail, chaque fois : le service DHCP + TFTP est désinstallé
(`./hil_tools/hil setup --uninstall`), la racine TFTP est vide (`./hil_tools/hil-deploy --empty` :
plus aucun `kernel8.img` ni armstub), et la prise est coupée (`./hil_tools/hil-power off
--wait-sd 0` avec notre carte dans le Pi 5). Si un jour la carte NasPi est revenue dans le Pi 5,
l'ancienne règle s'applique de nouveau : un `poweroff` propre du NAS avant de couper, et un
dernier boot qui montre `NasPi login:`. Ne lance jamais `rpi-eeprom-update -a` ni la mise à jour
de firmware proposée par l'OS du NAS : le paquet installé est plus récent que le chargeur et
flinguerait une nouvelle version.

## 6. Méthode

- **QEMU avant le matériel.** Ce qui ne se teste pas sous QEMU se dit explicitement, avec le test
  matériel exact.
- **Les règles d'`AGENTS.md` sont des règles dures** : jamais de binaire Apple dans git (l'IPSW,
  ses extraits et tout ce qui en sort reste hors du dépôt, dans `~/dev/darwintv-apple/`), pas de
  contournement d'activation ni de DRM, rien ne parle aux serveurs Apple, aucun fait matériel
  inventé (chaque adresse, IRQ ou registre a sa ligne dans `docs/facts.md` avec source et
  confiance ; un fait de confiance `C` a sa question et son test dans `docs/open-questions.md`),
  un changement logique par correctif exporté par `git format-patch`, `make check` vert, un test
  pour tout nouveau code Python hôte.
- **Licences (ADR 0010 et 0012)** : Mesa se copie avec sa notice ; le pilote Linux (GPL) se lit et
  se réécrit ; la première génération de HakiOS est APSL-2.0 pour son périphérique Metal et MIT
  pour son traducteur de shaders : le traducteur se porte avec sa notice, le périphérique
  s'utilise comme composant à part sous sa licence ou se réécrit d'après son en-tête ;
  `metal2vulkan` (GPL ou LGPL) n'entre ni dans le noyau ni dans un fichier du dépôt. En cas de
  doute sur une licence, demande-moi.
- **Boucle** : état de l'art (les notes de recherche) → hypothèse → correctif et build → QEMU →
  `hil-deploy` → `hil-uart` → `hil-power cycle` → `hil-screen` → analyse → `HIL_JOURNAL.md`,
  `docs/facts.md`, `docs/open-questions.md`, `CHANGELOG.md`, `STATUS.md`. Commits Conventional,
  petits, signés `-s`.
- **Anti-blocage** : après 5 échecs consécutifs sur le même panic ou le même blocage, arrête de
  patcher à l'aveugle : compare avec les sources Linux du Pi 5 et les portages de référence,
  instrumente, écris-le dans `docs/open-questions.md`. Et si tu vois que le budget d'une porte
  sera dépassé, arrête-toi à la fin de la session en cours avec un état propre.
- **Sous-agents** : je veux que le travail lourd soit délégué (modèles : `complex-task` pour le
  noyau, les pilotes, le débogage ; `simple-task` pour les recherches ciblées, la doc, une
  commande connue). Une nuit a déjà épuisé le quota de 5 h : donne à chaque agent une tâche
  étroite (objectif, fichiers, règles, vérification, format du compte rendu), interdis-lui de
  committer, et ne confie le banc (une ressource exclusive) ni l'arbre XNU qu'à un seul agent à
  la fois, toi seul coordonnant. Les constructions complètes de XNU et les boots ne se font pas en
  boucle sans raison.
- **Fin de session** : banc neutre (ci-dessus), `make check` vert, tout committé et poussé sur
  `forgejo` (et rien d'autre), Pi 5 éteint, `NEXT_TASK.md`, `STATUS.md` et `docs/ai-handoff.md`
  à jour.

## 7. Rapport final

D'abord, en termes simples et sans jargon : où en est chaque porte (passée ou non, avec sa
preuve : capture, journal), combien de sessions chaque porte a dépensées, et ce que tu me
recommandes (continuer, ou arrêter, et ce qu'il faudrait de ma part). Puis : ce qui a changé
(commits), ce qui marche sur QEMU, ce qui marche sur le vrai Pi 5 (avec les captures), ce qui
bloque et pourquoi, l'état exact du banc (prise, carte SD, EEPROM, racine TFTP, service), et ce
qui reste à décider.
