# Mission DarwinTV, tâche 2 : de « XNU démarre sur le Pi 5 » à tvOS

À faire lire à une nouvelle tâche Zcode dans le dépôt `/Users/anthony/dev/darwinTV` (« lis
NEXT_TASK.md à la racine et exécute cette mission »), ou à coller tel quel.
Écrit le 2026-12-06 après la première nuit sur le banc et l'enquête sur les autres portages ;
mis à jour le même jour à 11:05 (le shell du Pi 5, l'entrée série vérifiée, le harnais, les
 correctifs 0035 et 0036 validés sur le banc, la sonde, le chargeur corrigé, l'étude de C et
 l'ADR 0011, le framebuffer du chargeur lu sur le banc et la porte B0 ; 12:20).

---

MISSION : FAIRE TOURNER tvOS 16.6 (PineBoard) SUR UN RASPBERRY PI 5, À PARTIR DE L'ÉTAT ACTUEL
DE DARWINTV, AVEC LE BANC HIL EXISTANT ET EN RÉUTILISANT CE QUE LES AUTRES PORTAGES ONT DÉJÀ RÉSOLU.

Tu travailles dans `/Users/anthony/dev/darwinTV` (branche `hil/pi5-bringup`), sur le Mac du banc.
Tu me parles en français ; le code, les commits et la documentation du dépôt restent en anglais.

## 1. Lis d'abord, dans cet ordre

1. `AGENTS.md` (règles du dépôt), puis `STATUS.md` et `docs/ai-handoff.md` : l'état réel.
2. `docs/facts.md` et `docs/open-questions.md`.
3. `docs/patches.md` : les 34 correctifs appliqués et le plan à partir de `0035`.
4. `docs/research/2026-12-06-comparable-projects.md`, puis les trois notes du même jour
   (`…-ios-sweet-notes.md`, `…-xnu-on-pi-pi5-notes.md`, `…-hakios-unixnu-notes.md`).
5. `docs/decisions/0010-port-from-the-ecosystem.md` : la décision qui change la méthode.
6. `docs/ipsw.md` et `HIL_JOURNAL.md` (les entrées du 2026-12-05 23:20 et du 2026-12-06 : la
   nuit sur le banc, la carte à nous, son premier boot, puis le shell et l'entrée série à 09:20
   et 09:45).
7. `hil_tools/README.md` avant la première commande sur le banc.

## 2. Point de départ (vérifie-le avec `git log` et `make check`, ne le récite pas)

- Branche `hil/pi5-bringup`, une quarantaine de commits au-dessus de `Vincas94/darwintv`
  (`main` = `625d968`).
  Le dépôt de sauvegarde est mon Forgejo privé : le remote `forgejo`
  (`http://forgejo:3000/anthony/darwintv.git`, les deux branches). Pousse-y `hil/pi5-bringup`
  après chaque étape (`git push forgejo hil/pi5-bringup`). Rien n'est public : pas de GitHub,
  jamais vers `Vincas94/darwintv` (l'URL de push de `origin` est désactivée).
- Noyau : `xnu-8796.141.3` + `patches/0001`–`0036`, construit sans KDK par `scripts/build-xnu.sh`
  (`MACHINE_CONFIGS=BCM2712`, pages de 16 Kio, GICv2). Sous QEMU `virt` il démarre jusqu'à un shell
  racine en 0,55 s (`tools/init/rootfs.img`). **Sur le vrai Pi 5 il va jusqu'au shell racine
  `dtv# ` depuis le 2026-12-06 09:43** (boot réseau TFTP, chargeur à `0x80000`, FP/SIMD activés
  par le chargeur) : avec l'image FAT de 27 Mo, bannière à +40 s, `launchd`, fork, exec, tube,
  threads, puis le prompt ; avec le seul `dtv-init`, bannière à +27 s et une ligne toutes les
  2 s. Q36 est fermée : le processus 1 mourait d'un SIGBUS parce que le noyau laisse `sp` aligné
  sur 8 octets alors qu'il en contrôle l'alignement sur 16 ; l'entrée de `tools/init`
  (`dtv_start.S`, que `init.c` partage depuis) l'aligne. Un seul CPU ; l'interrupt du timer et, depuis 18:46, celui de réception de la
  console (`0041`, `0042` : une SPI du BCM2712 prise par notre GIC sur le vrai matériel ; la
  ligne du UART est SPI 120 sur la carte, pas les 121 des arbres, Q54), toute la RAM de la carte donnée au noyau depuis 12:50 (Q37 fermée : `mem 0xfd000000`,
  255 606 pages libres, le trou de 12 Mio retenu par `0039` ; `dtv-page` a écrit et relu
  2,5 Gio, 163 840 pages, 0 erreur, à 13:44), aucun pilote (SD, HFS+, HID, RP1) ; la console du
  noyau est sur HDMI depuis 14:07 (le chargeur lit le framebuffer dans `/chosen/log`).
  **`0035` (validé au banc à 10:41 avec un chargeur construit avant `bcf4ffc`, qui n'active rien :
  bannière à +25,8 s)** met l'`isb` dans le noyau après l'écriture de `CPACR_EL1` ; le chargeur garde
  son activation. **`0036` (10:43)** donne au noyau un PRNG à lui (porté de ios-sweet 0014, MIT) :
  la ligne `kernel PRNG:` paraît sur le Pi 5. Aucune source d'entropie n'est mesurée (Q49).
- IPSW de tvOS 16.6 : `/Users/anthony/dev/darwintv-apple/AppleTV5,3_16.6_20M73_Restore.ipsw` (hors du dépôt, 3 887 550 686
  octets, SHA-256 conforme à celui publié), plus son dossier `extract/` (image système, arbre matériel,
  kernelcache). Son volume système est de l'APFS : aucun pilote publié ne le lit, il faut en
  copier les fichiers dans une racine HFS+ à nous. L'identité de la cible est dans `docs/ipsw.md`
  (`target-type J42d`, `target-sub-type J42dAP`, `model AppleTV5,3`).
  **Lu le 2026-12-06** (`docs/research/2026-12-06-tvos-root-two-roads.md`) : le kernelcache se
  décode (`complzss`), c'est un préliage statique de 150 kexts, construit depuis `xnu-8796.143.1`
  et non depuis notre épinglage ; son volume système fait 6,1 Go (APFS sensible à la casse, cache
  partagé de 2 Go), 97 % de ses entrées sont à root:wheel. **ADR 0011** (proposée, à me faire
  confirmer) : la voie B (les kexts d'Apple préliés par le kit XnuPrelink) est essayée derrière
  quatre portes B0 à B3, la voie A (ADR 0010, point 5) reste entière tant que B2 n'est pas passée.
- Références clonées (ignorées) dans `third_party/refs/` : `make refs` les remet en place.
  ios-sweet (MIT, même tag XNU, 81 correctifs, iOS 16.7.16 non modifié jusqu'à l'écran d'accueil
  sur un téléphone) est la source des correctifs à porter ; xnu-on-pi (aucune licence) est la
  référence pour le matériel du Pi 5 ; HakiOS et UniXNU sont à lire.
- Artefacts figés dans `build/xnu-pi5/` (noyaux `kernel.release.bcm2712.step1` à `step4`,
  `payload.step4b.bin`, `payload.step5b.bin` (le même avec l'entrée alignée : il tourne),
  `payload.step5.bin` (le noyau et l'image FAT : le shell), `loader8.step2c-0x80000.img` (le
  chargeur qui a démarré XNU), `stub-payload.bin`, `probe-payload.bin`), les ensembles de boot
  `build/netboot/pi5-step5b` et `pi5-step5` (chargeur figé, payload, `config.txt`, DTB) ;
  de la tâche 2 : les noyaux `kernel.release.bcm2712.step6a-0035` et `step6b-0036`, leurs
  payloads `payload.step6a-0035-pi5.bin` et `payload.step6b-0036-pi5.bin`, les ensembles
  `build/netboot/pi5-step6a-0035-prefp` (chargeur sans FP, `/tmp/dtv-A0/loader8.prefp-0x80000.img`),
  `pi5-step6b-0036` et `pi5-probe`, et
  captures UART dans `logs/` (gitignorés ; les lire avec `LC_ALL=C grep -a`, elles ne sont pas
  en UTF-8).
- **Deux cartes existent, et je les bouge moi-même.** Dans le Pi 5 depuis la matinée du
  2026-12-06 : la nôtre (16 Go, `HIL_JOURNAL.md`, entrées de 08:10 et 09:09 ;
  `configs/pi5/SD_CARD_README.txt`) : `p1` FAT32 « BOOT » avec le chargeur à `0x80000`, le
  payload du premier boot XNU, le DTB, `config.txt` (`configs/pi5/config-sdcard.txt`), quatre
  payloads en réserve et le VideoCore (`start4.elf`, `fixup4.dat`) dans un sous-dossier ;
  `p2` HFS+ « TVOS », vide, pour la racine. Son premier boot est prouvé (09:09) : le même que le
  boot réseau, 46 s plus tard. Elle ne se réécrit que lorsqu'elle est dans le lecteur du Mac :
  pour itérer, passe par TFTP. Hors du Pi 5, rangée par moi : la carte NasPi, l'OS de mon NAS.
  Lis l'UART au début pour savoir quelle carte est en place ; avec la nôtre, `hil-power off`
  prend `--wait-sd 0`.
- Banc au départ (vérifié le 2026-12-06 à 10:45, même état) : prise coupée (alias et MAC vérifiés), PiKVM
  allumé, service DHCP + TFTP désinstallé, **racine TFTP vide** (`hil-deploy --empty`, avec son
  test : les quatre fichiers périmés de la première nuit ont été supprimés à 09:45). La montre
  du PiKVM est à l'heure UTC (quatre heures d'avance sur celle du banc).
  **Le fil d'entrée série du connecteur debug (TX de l'adaptateur vers RX du Pi 5, UART10) est
  en place et vérifié (10:07)** : Q38 est fermée. `hil-uart --send TEXT --at SEC` (et les mêmes
  options sur `hil run`) écrit TEXT sur le port SEC secondes après le début de la capture, `\r`
  étant traduit par Entrée ; la capture garde le port en exclusif, c'est donc elle qui écrit.
  Exemple qui a tourné : `hil run --settle 4 --wait-sd 0 --send 'dtv-fork\r' --at 52`. Le prompt
  de l'image FAT arrive 41 s après la mise sous tension par TFTP. `--expect` ne lit que les
  lignes du Pi, jamais les lignes `>> sent`.
  Le mot de passe de l'API du PiKVM est faible et je m'en fiche (banc local) : ne le signale plus.
- Environnement : `./scripts/bootstrap.sh && source .venv/bin/activate && make check` doit passer
  avant que tu changes quoi que ce soit.

## 3. Le travail, par étapes (dans cet ordre ; ne saute pas une étape sans me le dire)

**Fait le 2026-12-06 avant 11:05** : A (le shell du Pi 5, Q36), A0.3 (`hil-uart --send`, Q38),
le `hil-deploy --empty` de A0.2, A0.1 et le chargeur de A0.2 (Q39 fermée à 10:58 : la réservation
de 55 octets est dans le trou au-dessus de la première banque, jamais dans la plage donnée au
noyau ; le lecteur hérite désormais des cellules, et le chargeur affiche `cells`, `/psci` (`smc`),
les quatre cœurs `0x0` à `0x300`, `uart intid: 153`, `memory total 0xff400000`,
`secondaries entered: 0`), la sonde en lecture seule (Q5 fermée ; `fb4753d`), les correctifs
`0035` et `0036` de B, validés sur le banc (`fcb05e9`, `a4526b6`), l'étude de C et l'ADR 0011
(`9879dc6`), B0 de la voie B (`2cfa3c7`, `ba1136c` : `0037` et `0038` donnent au kit XnuPrelink
ses deux exports ; sur l'hôte il émet une image préliée de 9 kexts sans liaison non résolue ;
l'empaqueteur accepte un noyau dont les kexts ne sont pas sous son en-tête). **Fait avant 13:10** :
Q37 fermée (`4c1b472`, `54449e5`, `ae11ded`, `b379255` : `0039` retient les pages de
`/chosen/reserved-ranges`, le chargeur élargit la fenêtre au sommet de la banque haute et remplit
la propriété, `tools.payload pack --upper-bank` ; au banc à 12:50, `mem 0xfd000000`,
`ram end 0x100000000`, `vm_page_bootstrap: 255606 free pages`,
`reserved ranges: 1, 768 pages withheld`, shell qui répond : `logs/uart_20261206-124956.log`) et
`0040` (`b5d8954` : la fenêtre glissée atteint les kexts au-dessus de `__PRELINK_INFO` ; sous
QEMU un kext prélié exécute son module start), **B1 arrêté** (`071fd2e` : avec `0040` un kext
prélié exécute son module start ; `AppleImage4` panique quatre fois de suite pour des faits de
`/chosen` ; trois sont apportés avec les valeurs de l'arbre de l'IPSW, chacun prouvé par un boot
(`crypto-hash-method`, `mix-n-match-prevention-status`, le nœud `manifest-properties`) ; le
quatrième, `BNCH`, le haché du nonce de démarrage, n'a aucune source dans l'IPSW : rien n'a été
écrit, la porte n'est pas passée, Q53 est une décision d'Anthony), **E1 fait** (`87fcbe5`,
`ba9a534` : `dtv-page` écrit et relit 2,5 Gio au banc ; le chargeur lit le framebuffer dans le
journal du chargeur de l'EEPROM, `/chosen/log`, qui est fait d'enregistrements de 12 octets
d'en-tête et de texte, et remplit `boot_args.Video` ; au banc à 14:05 le journal du démarrage est
sur HDMI, à 14:07 la console du noyau y est, tapée depuis le Mac, à 14:10 le chargeur suit le
firmware à 16 bpp : `logs/screen_20261206-140543.jpg`, `-140727.jpg`, `-140959.jpg`),
**interruptions des pilotes fait entre 16:26 et 18:47** (`0041` : l'entrée d'IRQ donne chaque
SPI au gestionnaire installé pour son numéro ; `0042` : la réception du PL011 alimente la
console, avec `uartirq=0` pour rester sondée ; prouvé sous QEMU puis au banc à 18:46 :
`armed: INTID 152`, `receive interrupt taken (INTID 152)`, `logs/uart_20261206-184520.log`.
Trouvé au banc en dix boots : la ligne d'interruption du UART est **SPI 120** sur la carte,
alors que l'arbre du firmware et celui de Linux disent 121 (Q54 : à lire sous Raspberry Pi OS) ;
le lecteur de la console tourne interruptions masquées, donc un `printf` depuis lui panique.
`Board.uart_spi` dans `tools/adt` porte le numéro ; `scripts/apply-patches.sh` repaired (il
reconnaît la série appliquée quand un correctif touche les lignes d'un autre, 6 tests). Un
pilote lié au noyau prend sa SPI par `pe_gicv2_configure()`, `pe_gicv2_install()`,
`pe_gicv2_enable()` ; le contrôleur IOKit reste planifié (0043), les lignes du plan sont
décalées de deux à partir de 0044 ; SDHCI est 0049 et lit son numéro sur la carte d'abord).

**A0. Le chargeur et le harnais, avant le noyau.** Trois travaux :
(1) Q39 : le chargeur affiche une réservation du firmware (`0x3fd23240+0x37` par TFTP,
`0x3fd233a0+0x37` depuis la carte : son adresse bouge avec le mode de boot) et donne quand même
au noyau une plage qui va jusqu'au bout de la banque. Cause lue le 2026-12-06 : `usable_ram_end()`
(`bootloader/src/boot.c`) lit les enfants de `/reserved-memory` avec deux cellules de taille par
défaut, `fdt_report()` (`fdt.c`) avec celles de la racine ; dans l'arbre du firmware le nœud
n'en déclare pas, la réservation tient en trois cellules, et `usable_ram_end()` n'en voit aucune.
Correctif : une seule fonction qui résout les cellules par héritage, pour les deux. Reste à
10:15 : relire le correctif, sa reproduction sous QEMU avec un arbre synthétique et son test,
puis un boot sur le banc qui montre `ram end: 0x3fd23240`.
(2) Préparer les CPU secondaires et les interruptions côté chargeur, comme la référence :
tester le « park » par Affinity1, lire la méthode PSCI et le `reg` des CPU dans l'arbre du
firmware, prendre l'INTID de l'UART dans cet arbre, additionner les banques de `/memory` et
afficher le total. **Fait** : la racine TFTP se vide avec `hil-deploy --empty` (commit
`0863a77`, premier passage réel à 09:45, 15 tests).
(3) **Fait** : `hil-uart --send TEXT --at SEC` (29 tests hors ligne), l'écriture prouvée sur le
PiKVM à 10:01, le fil vérifié de bout en bout à 10:03 et 10:07, documenté dans
`hil_tools/README.md`.

**A. Le shell sur le vrai Pi 5 (Q36) : fait** (commit `d0e9a60`, 09:43). La piste était la bonne,
avec un écart : le processus 1 du banc est `dtv-init` (`tools/init/init.c`), qui avait un point
d'entrée en C et ne passait pas par `dtv_start.S`. Le noyau active le contrôle d'alignement de
`sp` (`SCTLR_EL1.SA0`) et `exec` ne l'aligne que sur 8 octets : le premier accès à la pile
fallait en SIGBUS. `dtv_start.S` aligne maintenant `sp` et garde l'original pour lire
`argc`/`argv`, et `init.c` prend ce point d'entrée. Sur le banc : `dtv# ` à +40,6 s, puis
`dtv-fork` et `dtv-echo` tapés depuis le Mac (`HIL_JOURNAL.md`, entrées de 09:20 et de 09:45).

**B. Le noyau, en portant depuis ios-sweet (ADR 0010).** Un correctif = un commit = un boot QEMU,
et un boot sur le banc à chaque étape matérielle. L'ordre de travail est la colonne « Ported
from » du plan de `docs/patches.md` et la section 8 de la note ios-sweet : `0035` le `isb` après
l'activation FP/SIMD dans `start.s` ; le PRNG du noyau (ios-sweet 0014) ; HFS+ avec les droits
et l'écriture (0026, 0029, 0031, 0052) ; AMFI avec droits (0035, 0036, 0038) qui remplace notre
0029 ; AES et SHA (0020, 0032, 0033) ; AppleKeyStore et le watchdog (0038, 0040, 0045) ; la
politique sandbox (0050, 0064) ; les rapports de plantage (0043, 0044, 0066) ; les interruptions
pour les pilotes ; l'affichage (0046, 0056) ; HID (0058) ; les CPU secondaires par PSCI
(0018, 0065, 0078) en dernier. Deuxième source, sur notre propre tag :
`Inokinoki/xnu-bcm2711-hackintosh` (Apache-2.0, Pi 4), dont les correctifs répondent un à un à
notre plan (PRNG 0021, CPU de boot en `IOCPU` 0023, SHA 0028–0029, HFS+ 0035, carte SD 0038,
contrôleur GIC-400 0040). Chaque correctif porté garde le numéro d'origine et sa licence dans son
message et dans `patches/README.md` ; ce qu'un projet sans
licence a montré est réécrit, et ses adresses restent des faits de confiance `C` jusqu'à ce que
le device tree, une datasheet ou une capture série les confirment.

**C. La racine tvOS.** D'abord une étude courte, écrite dans `docs/research/` : UniXNU prélève les
kexts d'Apple depuis le kernelcache de l'IPSW avec sa trust cache, ce qui donne à la fois APFS,
les droits, corecrypto et le sandbox, là où notre 0029 refuse tout droit ; c'est peut-être une
voie plus courte qu'une racine reconstruite. Sinon : monter l'image système en lecture seule
(`docs/ipsw.md`), en copier les
fichiers dans une racine HFS+ (`tools/rootfs/`), avec le `launchd` d'Apple, le cache dyld partagé
et les ajustements d'ios-sweet (`tools/mkiosroot.sh`, `sweet-root-tweaks.py`,
`patch-launchd-plist.py`) adaptés à tvOS 16.6 ; écrire l'identité `AppleTV5,3` dans l'ADT. Sous
QEMU : `launchd` d'Apple démarre. Puis sur le Pi 5 (la racine ne tient pas dans un disque RAM :
stockage réel nécessaire, voir D).
Règle, ici plus qu'ailleurs : **pas de contournement d'activation ni de DRM**. ios-sweet marque
son appareil « activé » localement (ce qu'il appelle Hactivation) : ça se lit, ça ne se porte
pas. Si tvOS bloque sur son activation ou sa configuration initiale, écris ce que disent les
journaux de `Setup.app`, `mobileactivationd` et `PineBoard` (Q40) et demande-moi avant d'écrire
le moindre état local.

**D. La mémoire et le stockage.** Donner la banque haute de 3 Gio au noyau (Q37 : la référence
xnu-on-pi ne la donne pas non plus, c'est à nous de la résoudre) ; SDHCI pour la
microSD (SPI 273, `sdhci-brcmstb.c`, `docs/research/2026-12-06-pi5-storage-pcie-rp1.md`) ; la
racine tvOS sur `p2` (« TVOS ») de notre carte, remplie quand je l'ai mise dans le lecteur du Mac.

**E. L'affichage, puis PineBoard.** Un pilote du noyau pour le framebuffer du chargeur de
l'EEPROM, puis IOSurface/IOMobileFramebuffer en rendu logiciel ; les événements HID ; lancer
`PineBoard.app`. **Lu sur le banc le 2026-12-06 entre 11:07 et 11:21** : `start4.elf` et
`fixup4.dat` posés à la racine TFTP ne sont pas chargés (le chargeur de l'EEPROM démarre
`kernel8.img` lui-même) ; lui-même met en place un framebuffer et l'annonce sur l'UART
(`FB0 disp 1 … 1920x1080 stride 7680 base 0x3f400000` par TFTP, `stride 3840 base 0x3f800000`
depuis la carte) ; il reste vivant sur HDMI après la passation (le stub de test y a peint quatre
bandes, `logs/screen_20261206-111148.jpg`) ; l'arbre ne le décrit pas (base = fin de la première
banque ` /memory`, deux observations : Q50 ; la profondeur suit `framebuffer_depth` de
`config.txt` ; le journal du chargeur est dans l'arbre : `/chosen/log`, `0x3ff23000`, 512 Kio,
dans le trou). La mailbox du VideoCore n'est donc pas nécessaire pour un affichage.
**Fait le 2026-12-06 entre 13:43 et 14:19 (E1)** : sans correctif noyau. Lu dans le noyau :
`initialize_screen` (`osfmk/console/video_console.c`) prend `v_baseAddr` pour une adresse physique
si son bit 0 est à un et mappe le framebuffer lui-même ; `v_display` à zéro donne la console de
texte ; la console va soit à la série soit à l'écran selon le bit 0 de `serial=` (un seul à la
fois), le bit 1 gardant l'entrée série. Le journal du chargeur n'est pas du texte : un en-tête
`GOLV`, puis des enregistrements de 12 octets d'en-tête (heure en µs, options, `0x00010000`) et de
texte, collés les uns aux autres (cinq boots pour l'apprendre : `docs/facts.md`, « The log of the
bootloader »). Le chargeur lit l'enregistrement `FB0 …` (`fdt_fb_from_log`), refuse un framebuffer
que le noyau pourrait allouer, et remplit `Video` (`ba9a534`). Avec `serial=3` l'écran montre le
journal du début du boot puis la console reste sur la série ; avec `serial=2` la console du noyau
est sur HDMI et la ligne série garde l'entrée. À 16 bpp le texte est cyan (disposition des pixels
que XNU ne peint pas comme il faut). Reste pour E : un pilote du noyau pour qu'un programme
dessine (IOSurface, IOMobileFramebuffer en rendu logiciel), la disposition à 16 bpp ou forcer
32 bpp, HID, puis PineBoard.

Critère de fin de mission : l'écran d'accueil de tvOS sur la sortie HDMI du Pi 5, capturé par le
banc. Si tu n'y arrives pas, un état honnête, documenté et committé vaut mieux qu'un écran noir :
dis ce qui bloque et ce qu'il faudrait (matériel, câblage, décision de ma part).

## 4. Le banc HIL : ce que tu fais seul, et ce qui t'arrête

Pré-autorisé, sans me demander :

- **Pi 5 cible** : déploiement des fichiers de boot sur la racine TFTP du PiKVM, cycles
  d'alimentation, redémarrages. L'EEPROM a été écrite une fois (le 2026-12-05, `BOOT_ORDER=0xf12`,
  réseau puis carte SD) : c'est fait, et c'était la seule écriture autorisée.
- **Pi 4 PiKVM** : pose d'une clé SSH, outils, lecture du port série, captures HDMI,
  configuration statique de `eth0`, un service dnsmasq DHCP + TFTP lié à `eth0` uniquement.
- **Prise Kasa du Pi 5** : celle que nomment `KASA_ALIAS` et `KASA_MAC` dans
  `hil_tools/hil.env` (et aucune autre prise).
- **Notre carte DarwinTV** (16 Go : « BOOT » et « TVOS ») : la réécrire quand je l'ai mise dans
  le lecteur du Mac (la préparer, la formater, y mettre payloads et racine).
- **Sur un OS du Pi 5, par SSH** (celui de la carte NasPi si elle est revenue) : lecture
  d'informations, `rpi-eeprom-config` en lecture, arrêt propre (`poweroff`).
- **Dépôt local** : branche dédiée, commits signés (`git commit -s`), `HIL_JOURNAL.md`, et
  pousse sur mon Forgejo privé (remote `forgejo`).

Arrête-toi et demande-moi (obligatoire) : toucher à la carte NasPi (la réécrire, la
repartitionner, `dd` compris : c'est l'OS et les services de mon NAS) ; toucher aux services du
NAS ; toute écriture EEPROM, y compris `rpi-eeprom-update` et revenir à `0xf461` ; fuses OTP ;
tensions PMIC ou overclocking ; modifier la box ou une autre machine du LAN ; piloter une autre
prise ; brancher ou débrancher un câble, une carte (décisions physiques : c'est moi qui bouge le
matériel) ; créer un compte en ligne ; pousser du code vers un dépôt qui n'est pas le mien.

Règles du harnais : quatre outils non interactifs dans `./hil_tools/` (`hil-power`, `hil-uart`,
`hil-screen`, `hil-deploy`) ; aucun secret ni adresse dans un script commité (tout vient de
`./hil_tools/hil.env`, gitignoré) ; tu ne modifies jamais mes fichiers SSH globaux ; `hil-uart`
est lancé au moins 4 s avant d'agir sur la prise ; un cycle coupe au moins 3 s ; `hil-power`
vérifie l'alias et la MAC de la prise.

État neutre du banc en fin de travail, chaque fois : le service DHCP + TFTP est désinstallé
(`./hil_tools/hil setup --uninstall`), la racine TFTP est vide
(`./hil_tools/hil-deploy --empty` : plus aucun `kernel8.img` ni armstub), et la prise est coupée (`./hil_tools/hil-power off --wait-sd 0` avec notre carte dans
le Pi 5). Si un jour la carte NasPi est revenue dans le Pi 5, l'ancienne règle s'applique de
nouveau : un `poweroff` propre du NAS avant de couper, et un dernier boot qui montre
`NasPi login:`. Ne lance jamais `rpi-eeprom-update -a` ni la mise à jour de firmware proposée
par l'OS du NAS : le paquet installé est plus récent que le chargeur et flinguerait une nouvelle
version.

## 5. Méthode

- **QEMU avant le matériel.** Ce qui ne se teste pas sous QEMU se dit explicitement, avec le test
  matériel exact.
- **Les règles d'`AGENTS.md` du dépôt sont des règles dures** : jamais de binaire Apple dans git
  (l'IPSW, ses extraits et tout ce qui en sort reste hors du dépôt, dans `~/dev/darwintv-apple/` : un test refuse tout `.ipsw`, `.dmg` ou `.im4p` sous la racine, ignoré ou non), pas de
  contournement d'activation ni de DRM, rien ne parle aux serveurs Apple, aucun fait matériel
  inventé (chaque adresse, IRQ ou registre a sa ligne dans `docs/facts.md` avec source et
  confiance), un changement logique par correctif exporté par `git format-patch`, `make check`
  vert, un test pour tout nouveau code Python hôte.
- **Boucle** : état de l'art (les notes de recherche) → hypothèse → correctif et build → QEMU →
  `hil-deploy` → `hil-uart` → `hil-power cycle` → `hil-screen` → analyse → `HIL_JOURNAL.md`,
  `docs/facts.md`, `docs/open-questions.md`, `CHANGELOG.md`, `STATUS.md`. Commits Conventional,
  petits, signés `-s`.
- **Anti-blocage** : après 5 échecs consécutifs sur le même panic ou le même blocage, arrête de
  patcher à l'aveugle : compare avec les sources Linux du Pi 5 et les portages de référence,
  instrumente, écris-le dans `docs/open-questions.md`.
- **Sous-agents** : je veux que le travail lourd soit délégué (modèles : `complex-task` pour
  le noyau, les pilotes, le débogage ; `simple-task` pour les recherches ciblées, la doc, une
  commande connue). La nuit dernière a épuisé le quota de 5 h à 06:48 : donne à chaque agent une
  tâche étroite (objectif, fichiers, règles, vérification, format du compte rendu), interdis-lui
  de committer, et ne confie le banc (une ressource exclusive) qu'à un seul agent à la fois, toi
  seul coordonnant. Les constructions complètes de XNU (1,5 min) et les boots ne se font pas en
  boucle sans raison.
- **Fin de mission** : banc neutre (ci-dessus), `make check` vert, tout committé et poussé sur
  `forgejo`, Pi 5 éteint.

## 6. Rapport final

Ce qui a changé (commits), ce qui marche sur QEMU, ce qui marche sur le vrai Pi 5 (avec les
captures), ce qui bloque et pourquoi, l'état exact du banc (prise, carte SD, EEPROM, racine TFTP,
service), et ce que tu me conseilles de changer au banc ou au matériel.
