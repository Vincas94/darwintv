# Mission DarwinTV, tâche 3 : le lanceur d'Apple, l'écran en logiciel, puis le GPU

À faire lire à une nouvelle tâche Zcode dans le dépôt `/Users/anthony/dev/darwinTV` (« lis
NEXT_TASK.md à la racine et exécute cette mission en entier »), ou à coller tel quel.
Écrit le 2026-12-06 au soir : le projet a été fermé et publié, puis repris derrière deux portes
de sortie ([ADR 0012](docs/decisions/0012-resume-behind-two-gates.md)). Ce prompt vaut pour
plusieurs sessions ; `STATUS.md` compte les sessions dépensées sur la première porte.

Mis à jour le 2026-12-07 après la première session : G1a est passée, G1b ne l'est pas (section 2),
et l'étape 3 a changé de marche (section 4).

---

MISSION : FAIRE DÉMARRER LE LANCEUR D'APPLE SUR NOTRE NOYAU, PUIS L'INTERFACE DE tvOS 16.6
DESSINÉE PAR LE PROCESSEUR, PUIS PAR LE GPU DU PI 5 À TRAVERS MESA ; ET S'ARRÊTER PROPREMENT À
LA PORTE QUI N'EST PAS PASSÉE DANS SON BUDGET.

Tu travailles dans `/Users/anthony/dev/darwinTV` (branche `hil/pi5-bringup`), sur le Mac du banc.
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
  maintenant reste privé : l'arbre local et mon Forgejo (remote `forgejo`). **Ne pousse rien vers
  `github` ni `origin`** : ce qui est public l'est pour de bon.
- Noyau : `xnu-8796.141.3` + `patches/0001`–`0048`, construit sans KDK par
  `scripts/build-xnu.sh`, pages de 16 Kio, un seul CPU. Sous QEMU `virt` et sur le vrai Pi 5 il va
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
- Rien de cela n'a tourné sur le Pi 5. Sous QEMU, `locationd`, `mediaserverd` et `watchdogd`
  plantent en boucle (Q61, Q62) ; `PineBoard` et `backboardd` démarrent puis s'en vont. Aucun
  pilote : ni carte SD, ni RP1 (donc ni réseau ni USB), ni GPU.
- **La porte G1b n'est pas passée (2026-12-07, 00:57) : la racine de tvOS ne tient pas en RAM sur
  la carte.** Le chargeur prend désormais une racine derrière le payload, dans le ramdisk que
  charge le firmware (`5a7efb8`, `6c48e03`) : sous QEMU cette racine démarre tvOS, et sur le vrai
  Pi 5 il lit la région (`initrd: 0x0000000008000000+0x0000000000100000`). Mais le firmware ne
  charge son ramdisk que dans la banque basse (`ramfsaddr=0x40000000` : refusé avant tout
  transfert), soit environ 948 Mio de place, et le cache dyld de la racine fait à lui seul 1,59 Gio,
  que dyld refuse dès qu'un sous-cache manque ou est coupé ; pas de fichier creux sur HFS+, et un
  fichier compressé réclame un décompresseur que le noyau n'a pas (`unregistered type 8`). Détails
  et captures : `HIL_JOURNAL.md` (entrée du 2026-12-06, 23:55, à partir de 00:15), `docs/facts.md`
  (« The root of tvOS on the board »), Q59 et Q64. La règle anti-blocage a été appliquée : arrêt
  après cinq essais qui refusent le cache de la même façon.
- IPSW de tvOS 16.6 : `~/dev/darwintv-apple/`, hors du dépôt (un test refuse tout fichier Apple
  sous la racine, ignoré ou non). Son volume système fait 6,1 Go en APFS sensible à la casse,
  162 198 fichiers, cache partagé de 2 Go (`docs/facts.md`) : il ne tient pas dans les 4 Go du
  Pi 5. Une copie élaguée de 2,3 Go (`scripts/mktvosroot.sh`) est la racine sous QEMU ; pour le
  Pi 5, elle ne tient pas dans la banque basse, où le firmware met son ramdisk (Q59, Q64).
- Références clonées (ignorées) dans `third_party/refs/` : `make refs` les remet en place.
  ios-sweet (MIT, même tag XNU) a fait démarrer le `launchd` d'Apple jusqu'à l'écran d'accueil
  d'iOS : c'est la recette de la porte 1. HakiOS et UniXNU se lisent : les licences pièce par
  pièce sont dans la note sur le GPU. L'arbre Linux `raspberrypi/linux` au commit `c9052a63`
  (noté `R/` dans `docs/facts.md`) et le kit `UniXNU/XnuPrelink` au commit `34c8064` ne sont pas
  clonés par `make refs` : clone-les dans `third_party/refs/` quand tu en as besoin. Linux est
  sous GPL : il se lit, il ne se copie pas.
- **Deux cartes existent, et je les bouge moi-même.** Dans le Pi 5 : la nôtre (16 Go, `p1` FAT32
  « BOOT », `p2` HFS+ « TVOS », vide ; `configs/pi5/SD_CARD_README.txt`). Elle ne se réécrit que
  lorsqu'elle est dans le lecteur du Mac : pour itérer, passe par TFTP. Hors du Pi 5, rangée par
  moi : la carte NasPi, l'OS de mon NAS. Lis l'UART au début pour savoir quelle carte est en
  place ; avec la nôtre, `hil-power off` prend `--wait-sd 0`. Le payload de sa partition `BOOT`
  est périmé (le noyau du 2026-12-06 03:47, qui panique) : à réécrire à la prochaine passe dans le
  lecteur.
- Banc au départ : laissé neutre le 2026-12-07 à 00:57 (prise coupée, alias et MAC vérifiés ;
  PiKVM allumé ; service DHCP + TFTP désinstallé ; racine TFTP vide ; EEPROM inchangée ; notre
  carte dans le Pi 5). Vérifie-le. La montre du PiKVM est à l'heure UTC (quatre heures d'avance).
- Le harnais : `./hil_tools/hil`, `hil-power`, `hil-uart`, `hil-screen`, `hil-deploy`. `hil run`
  n'installe pas le service : une session commence par `hil setup`. `hil-uart --send` écrit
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
- **G1b, sur le Pi 5 — pas passée (essai du 2026-12-07).** La même chose. Il faut du stockage. Le
  choix a été fait et écrit (`HIL_JOURNAL.md`, 23:55 : une racine en RAM pour G1b, la carte pour
  G1c), puis mesuré : la racine de QEMU ne tient pas dans la banque basse. **Trois voies restent
  (Q59)** : (1) une racine d'environ 700 Mio dont les sous-caches inutiles sont des substituts
  compressés, avec dans le noyau un décompresseur de fichiers compressés (Q64) ; (2) l'APFS, où un
  fichier peut être creux (la chaîne de la voie B, porte B1) ; (3) la carte SD (SDHCI, le 0049 du
  plan), nécessaire de toute façon pour G1c. **Budget proposé pour G1b : trois sessions** (l'ADR
  0012 n'en fixe pas : à me faire confirmer ou changer). La voie (1) a droit à une session au plus.
- **G1c, sur le Pi 5** : une image de l'interface d'Apple (son écran de réglages initiaux ou son
  écran d'accueil) sur la sortie HDMI, dessinée par le processeur et capturée par le banc.
  **Budget proposé : quatre sessions** (l'ADR 0012 n'en fixe pas : à me faire confirmer).

**Porte 2 : le GPU à travers Mesa.**

- **G2a** : un programme à nous efface l'écran du Pi 5 par Mesa (`v3d` ou `v3dv`), avec un pilote
  du GPU dans notre noyau. Rien d'Apple là-dedans. Les premières mesures (Q56, Q57, Q58) peuvent
  être faites pendant la porte 1, par un sous-agent, quand le banc et l'arbre XNU sont libres.
- **G2b** : l'interface de tvOS est dessinée par CoreAnimation à travers un périphérique Metal à
  nous, au-dessus de Mesa. **Budget, fixé le 2026-12-07 puisque G1a est passée : six sessions pour
  la porte 2 en tout, G2a étant passée avant la fin de la troisième.** Si l'écran n'est pas effacé
  par Mesa à la fin de la troisième session, arrête-toi là, banc neutre et état écrit.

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

**3. Sur le Pi 5 : le stockage, puis G1b — c'est ici que la prochaine session reprend.** Un premier
essai est fait (2026-12-07, section 2) : la racine de QEMU ne tient pas dans la banque basse.
**Par quoi recommencer, sauf décision contraire de ma part : la voie (1), une session au plus.**
Dans l'ordre : (a) trouver dans le kernelcache le kext qui décompresse le type que
`ditto --hfsCompression` écrit sur ce volume (le type 8), et le prélier avec le kit comme le HFS+
l'a été (`scripts/build-tvos-qemu.sh`) ; (b) sous QEMU, par la voie du ramdisk (`qemu-ramfile.sh`,
à côté de l'IPSW), une racine d'environ 700 Mio où `.01`, `.09` et les petits sous-caches sont
entiers et où les douze autres sont des substituts de zéros, compressés, à leur taille logique ;
un démon qui ne lie que `.01` et `.09` sert de preuve (Q64) ; (c) sur le banc, `ramfsaddr` à
`0x08000000` ou plus bas (la racine doit finir avant `0x3f400000`), le chargeur construit pour
`0x80000` (`make -C bootloader BOARD=pi5 LOAD_ADDR=0x00080000 BUILD_NAME=pi5-0x80000`). G1b passe
si une ligne du journal de `launchd` montre un démon d'Apple qui tourne sur la carte. **Si le
décompresseur ne tourne pas dans le noyau à la fin de cette session, abandonne cette voie et
passe à la carte :** SDHCI (SPI 273 dans l'arbre, à lire sur la carte avant de le croire ; le
pilote de Linux `sdhci-brcmstb.c` se lit et ne se copie pas ;
`docs/research/2026-12-06-pi5-storage-pcie-rp1.md`) ; la racine de tvOS va sur `p2` quand j'ai
mis la carte dans le lecteur du Mac. Ne coupe ni ne supprime jamais un sous-cache du cache dyld :
dyld refuse alors tout le cache. Les CPU secondaires (0044) viennent quand quelque chose les
réclame, ou quand G1c est trop lente. En attendant le kext ou la carte, ce que l'étape 4 demande
sous QEMU (IOSurface, le framebuffer en logiciel, les rapports de plantage de Q61) se prépare
sans le banc.

**4. L'écran dessiné par le processeur (G1c).** `IOSurface` et `IOMobileFramebuffer` en rendu
logiciel (ios-sweet 0046, MIT), la taille de l'écran et l'identité `AppleTV5,3` dans l'ADT, la
recopie dans le framebuffer du chargeur (il est vivant sur HDMI, `docs/facts.md`), les réglages de
`launchd`, puis `backboardd` et `PineBoard`. **Règle, ici plus qu'ailleurs : pas de contournement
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
preuve : capture, journal), combien de sessions le budget de G1a a dépensées, et ce que tu me
recommandes (continuer, ou arrêter, et ce qu'il faudrait de ma part). Puis : ce qui a changé
(commits), ce qui marche sur QEMU, ce qui marche sur le vrai Pi 5 (avec les captures), ce qui
bloque et pourquoi, l'état exact du banc (prise, carte SD, EEPROM, racine TFTP, service), et ce
qui reste à décider.
