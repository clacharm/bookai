# Changelog

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), SemVer.

## [Non publié]

### Ajouté

- Lecteur : **mode lecture** pour iPad et tablettes (par défaut sur écran tactile) : livre
  et notes en plein écran, balayage pour tourner les pages, notes en panneau en portrait,
  enregistrement automatique des notes.
- Lecteur : reprise à la dernière page (PDF) ou position (EPUB) lue sur l'appareil.

### Modifié

- Licence : AGPL v3 ou ultérieure, au lieu de MIT. Les versions jusqu'à la 1.8.1 restent sous MIT.

### Corrigé

- Compilation PDF : les très gros livres ne dépassent plus la mémoire de TeX (« TeX capacity
  exceeded »), réglage déjà appliqué à l'EPUB. Un `.latexmkrc` propre au livre reste prioritaire.
- Avancement : un statut inconnu dans `specs/avancement.json` n'écarte plus que son chapitre,
  au lieu de tout le fichier, et l'interface le signale. `a_ecrire` est lu comme `vide`.
- Notes de lecture : une note modifiée ailleurs depuis son ouverture n'est plus écrasée ;
  l'enregistrement est refusé (409) et le lecteur propose de réunir les deux versions.
- Lecteur EPUB : les pages sont recalées quand la largeur du volet change.
- Modèle « livre standard » : la bibliographie finale, vide jusque-là, réunit toutes les sources
  citées dans les chapitres (`\BibliographieGenerale`, définie dans le `livre.tex` du livre).

## [1.8.1] — 2026-12-22

### Documentation

- Guide : la tenue de `specs/avancement.json` à chaque session est décrite dans
  `_shared/specification_suivi_editorial.md`. Le programme est identique à la 1.8.0.

## [1.8.0] — 2026-12-22

### Ajouté

- **Avancement de la rédaction** : un camembert sur chaque fiche de la page Projets (vide, squelette,
  écrit, relu) et le détail par tome dans la vue d'ensemble. L'état des chapitres se déclare dans
  `specs/avancement.json` (un par livre ou par tome) ; sans ce fichier, il est estimé d'après les
  `.tex` et `suivi-redaction.md`.
- `bookai avancement voir | init [--tous] | statut 4-9 relu` pour lire, créer et tenir ce fichier.
- Bouton **📁 Ouvrir le dossier** à côté des boutons de lecture (vue d'ensemble d'un projet, fiche
  d'un tome, page d'une collection) : ouvre le dossier du livre ou du tome dans le Finder.

## [1.7.1] — 2026-12-20

### Corrigé

- `series new` et `series ajouter` n'emportent plus le travail des autres sessions dans le socle :
  seuls les `specs/`, `styles/` et marqueurs des collections que la commande vient de créer sont
  commités, avec le seul bloc généré du `.gitignore` (les autres modifications du `.gitignore`, de
  l'index et des autres collections restent locales ; commit fait sur un index temporaire).
- `--no-remote` vaut aussi pour le socle : commits locaux, rien n'est poussé.
- Le socle n'est jamais poussé par bookai s'il portait déjà des commits non poussés (ceux d'une
  autre session) : le commit de bookai reste local et le message le dit (`publish_inventory`,
  `publish_collection_specs`, donc aussi `consignes --maj --commit` et la GUI).

## [1.7.0] — 2026-12-14

### Ajouté

- Styles en cascade : une collection range ses fichiers LaTeX communs dans
  `<collection>/styles/`, versionné par le socle comme `specs/`. Chaque livre reçoit un lien
  relatif par fichier à côté de son document principal (chaque tome d'un projet multi-volume).
  `series new`, `series ajouter` et `series ranger` posent les liens ; `consignes --maj`
  les tient à jour pour tous les livres (et les commite avec `--commit`) ; `series check`
  signale les liens manquants ou cassés et les fichiers locaux qui masquent un style ;
  `AGENTS.md` liste les styles hérités. À nom égal, la sous-collection l'emporte sur la
  collection mère.
- Palette de collection : `<collection>/styles/livre-couleur.sty` donne la même palette à tous
  les tomes. Une copie identique dans un tome est remplacée par le lien, un nouveau tome reçoit
  le lien au lieu de la palette du gabarit ; une palette propre à un tome reste et est signalée.

## [1.6.9] — 2026-12-12

### Corrigé

- Projet en plusieurs tomes : la page du projet et la vue Projets affichent le nom de la
  collection (« Oldies but goodies ») au lieu du titre du tome 1.
- Mise à jour sur Linux : quand la dernière version publiée n'a pas encore de paquet pour la
  machine (rpm absent parce que construit plus tard), l'application propose la plus récente des
  versions plus neuves qui en a un, au lieu de déclarer l'installation impossible.

### Ajouté

- Workflow GitHub « Paquets Linux » : AppImage, deb et rpm construits et joints à la release à
  chaque tag (ou à la demande), sans passer par la Fedora. latex-correct, dont bookai dépend,
  est désormais public (github.com/clacharm/latex-correct).
- `scripts/release.sh` signale les paquets encore absents de la release (rpm, deb, AppImage, dmg).

## [1.6.8] — 2026-12-12

### Ajouté

- Vue Projets regroupée par collection et sous-collection, dans chaque dossier : une collection
  mère (Mathématiques, Architectures) montre ses sous-collections en encarts, puis viennent les
  collections simples et les livres isolés. La recherche porte aussi sur les noms de collection.
- Page d'une collection (`/collections/<nom>`), ouverte depuis son en-tête dans la vue Projets ou
  depuis la page d'un de ses livres : chaque livre et chaque tome, avec couverture, lecture et
  entrée dans le tome, et la compilation de toute la collection (PDF, liseuse ou EPUB), livre après
  livre, avec le bilan de chacun et un bouton pour s'arrêter.

### Modifié

- Page d'un projet à tomes : les boutons de compilation traitent tous les tomes (mode collection) ;
  la page d'un tome ne compile que ce tome.

### Corrigé

- Page d'un tome : la carte « Lire » (couverture, PDF, liseuse, EPUB, notes) y est de retour, et le
  titre affiche le tome et son titre plutôt que le nom du dossier.

## [1.6.7] — 2026-12-12

### Corrigé

- Compilation : biber reçoit un cache d'extraction privé et durable (`PAR_GLOBAL_TEMP`, dans
  `~/Library/Caches/bookai/biber` ou `~/.cache/bookai/biber`) au lieu du cache partagé de `$TMPDIR`,
  que macOS purge en partie et que plusieurs compilations simultanées se disputent ; biber y sortait
  en erreur sans message (« Error return from 'biber' »). Une valeur déjà définie est respectée.

## [1.6.6] — 2026-12-11

### Corrigé

- Page d'un projet à tomes : la carte « Lire » propose chaque tome ; ses boutons ouvraient le lecteur
  sans tome, d'où « Livre introuvable : <projet> ». Le lecteur ouvert sans tome passe au premier tome.
- Application de bureau : « Télécharger » copie le livrable dans Téléchargements par le serveur local et
  affiche le nom retenu (sans écraser un fichier existant) ; la fenêtre l'enregistrait jusqu'ici sans
  rien montrer. « Lecteur système » ouvre le PDF dans Aperçu, un lien vers un nouvel onglet n'y faisant rien.

## [1.6.5] — 2026-12-11

### Ajouté

- Consignes des agents : la section générée de `AGENTS.md` ajoute une partie « Reprise » qui renvoie aux
  fichiers de suivi du livre et des tomes (`suivi-redaction.md`, `journal-sessions.md`) et à la mémoire
  APMP locale `.apmp/HANDOVER.md` si elle existe ; un livre hors collection à consignes la reçoit aussi.

## [1.6.4] — 2026-12-10

### Modifié

- Application de bureau : le backend est livré en dossier dans les ressources de l'app (PyInstaller « onedir »)
  et non plus en un seul fichier à décompresser à chaque lancement ; il répond en 1 à 2 s au lieu de 6 à 10 s.

### Corrigé

- Application de bureau : la sortie du backend est écrite dans `serveur.log` (`~/Library/Logs/bookai/`,
  `~/.local/state/bookai/` sous Linux ; le lancement précédent reste dans `serveur.log.1`), avec la version,
  le port et le PATH de chaque essai. Un backend qui s'arrête avant d'être prêt est relancé une fois, sur un
  autre port ; au second échec, la page d'attente affiche l'erreur et la fin du journal tout de suite, au lieu
  d'attendre 90 s.

## [1.6.3] — 2026-12-10

### Ajouté

- Bibliothèque : un recueil de documents qui déclare des tomes (`[structure] volumes`) devient une série,
  une carte par tome (ex. APC et PAÉ en BUT GEII : un tome par formation, guide enseignant et fascicule
  étudiant) ; ses autres documents restent sur la page Documents. `compile-all` compile ses tomes.
- `book.toml` : `title` et `subtitle` d'un tome (`volumes = [{ dir, volume, title, subtitle }]`), quand son
  `.tex` construit le titre par une macro.

### Corrigé

- Bibliothèque : le document principal d'un tome se trouve aussi sous le nom de `[latex] main` (pas seulement
  `livre.tex` ou `main.tex`), comme à la compilation.
- Bibliothèque : un PDF au nom libre ne sert plus qu'à défaut de PDF nommé d'après le livre ; le plus récent
  du dossier (un kit, une traduction) ne remplace plus le livre (`car-hackers-handbook` affichait le PDF
  de sa traduction française).

## [1.6.2] — 2026-12-09

### Modifié

- Lecteur PDF : l'infobulle d'aide à la navigation (flèches, molette, balayage) ne s'affiche plus ; les commandes restent actives.

## [1.6.1] — 2026-12-09

### Ajouté

- Séries rangées sur disque (`specification_series.md` § 11) : un dossier par série
  (`[library] series_dir`, sinon dérivé du nom), contrôlé par `bookai series check` ;
  `bookai series ranger [--dry-run]` déplace les projets (refus si le dossier est utilisé,
  liens relatifs vers `_shared` recalculés et commités seuls, `projets.tsv` réécrit) ;
  `bookai socle update` déplace un clone rangé ailleurs au lieu de recloner.
- `bookai series new` (un dépôt par tome, ou `--un-depot` multi-volume ; `--groupe`,
  `--dir`) et `bookai series ajouter` (tome suivant, dans le dépôt multi-volume ou en
  nouveau dépôt).
- Sous-collections : `[library] parent_collection` (et `parent_dir`) ; rang et titre
  publié dans la sous-collection, collection mère sur la page de garde (`\LivreCollection`)
  et dans l'OPF (`belongs-to-collection` de type `set`), rangement
  `<collection mère>/<sous-collection>/<projet>`, encart « Mère › Sous-collection » dans la
  bibliothèque, `bookai series new --parent`.
- Consignes en cascade : `specs/` à chaque niveau (`_shared` → collection → sous-collection →
  livre → tome), `specs/` des collections versionnés par le socle (liste blanche générée du
  `.gitignore`), `bookai consignes [--contenu]`, `bookai consignes --maj [--commit]`
  (section générée de `AGENTS.md`/`CLAUDE.md`), encart dans la page Specs, `series new` crée
  les `specs/` de collection.
- Bibliothèque : une collection mère forme un encadré autour de ses sous-collections (vues
  couvertures et étagère) ; le panneau latéral « Dossiers » devient « Mots-clés ».
- Bibliothèque : encadrés de collection et de collection mère repliables, repliés par défaut
  (état gardé, tout déplié pendant une recherche).
- `[library] collection_rank` : rang d'une sous-collection dans sa collection mère (ordre de
  la bibliothèque, vérifié par `bookai series check`) ; `bookai series new --rang-collection`.

### Modifié

- Profondeur maximale d'un projet : 6 (série dans `Pedagogie/<niveau>/<diplôme>/`).
- La bibliothèque et le nom de dépôt proposé ignorent le dossier de série.
- Le livre standard trouve `_shared` dans n'importe quel dossier parent.

## [1.6.0] — 2026-12-09

### Ajouté

- Version étudiant d'un volume relié (`[library] student_pdf`, `student_task`, ou dans une
  entrée de `volumes`) : publiée sous « … (version étudiant) » par `compile-all` (tâche
  `[tasks]` lancée après le PDF enseignant, copie dans `--sortie`), bouton « Étudiant » dans
  la bibliothèque. Avertissements de cohérence des séries dans l'encart de chaque série
  (`GET /api/library/series-issues`).
- Traductions publiées (`specification_traductions.md`) : `[[translations]] title`,
  `subtitle` (titre publié, écrit sur la page de garde ; sinon lu dans `livre-<langue>.tex`
  et recopié dans book.toml), `collection` et `volume_word` (série traduite, même rang que
  l'original, `livre-serie-<langue>.tex`). PDF copié sous le titre publié ; `compile-all`
  compile les traductions après l'original et signale les incomplètes ; `bookai export epub
  --lang` ; OPF avec langue, `dc:source` (titre de l'original) et traducteur (« Traduction
  assistée par IA », rôle `trl`). Bibliothèque : pastilles de langue sur la carte de
  l'original, avancement, recherche par titre traduit.
- Séries (`specification_series.md`) : une seule notion pour les projets séparés et les
  tomes de projets multi-volume. Rang déclaré dans le book.toml (`[library] volume`, ou
  `volumes = [{ dir, volume, epub_main }]` ; un simple nom de dossier reste lu, rang
  deviné) et mot du rang (`[library] volume_word`). Tout volume de série est publié sous
  « Titre – Série – Tome N » avec la série dans l'OPF de l'EPUB, projets séparés compris.
  `livre-serie.tex` (`\LivreSerie`) écrit avant chaque compilation pour la page de garde.
  `epub_main` par tome. Bibliothèque triée par rang déclaré. `bookai series check`
  (rangs en double, manquants, mots différents) et `bookai series migrate [--dry-run]`.
- `[latex] epub_main` (book.toml) : source en texte de l'EPUB quand le document principal
  assemble des PDF (fascicule complet) ; utilisée par `compile-all --epub`, `bookai export
  epub` et le bouton EPUB.
- Réglages EPUB propres à un livre : bookai charge `livre-epub.cfg` (configuration tex4ht)
  s'il est trouvé, par exemple pour rendre en texte des macros dessinées en TikZ.
- `bookai compile-all --epub` : exporte aussi l'EPUB de chaque livre et tome (tex4ebook,
  EPUBCheck), après ses PDF. `--sortie DOSSIER` copie tous les PDF et EPUB produits dans un
  seul dossier, nommés d'après le titre de chaque livre (« Titre (2) » si deux titres se
  répètent). Les fascicules qui assemblent des PDF déjà compilés (`\includepdf`) n'ont pas
  d'EPUB : ils sont comptés à part au lieu d'échouer.

### Corrigé

- EPUB, post-correction : `<mo><mtext>div</mtext></mo>` (`\mathbin{\text{div}}`) ramené à
  `<mo>div</mo>` ; un `\multicolumn` de plus de 6 colonnes, que tex4ht laisse hors de sa
  cellule avec un `colspan` faux, est remis dans la cellule (colonnes du tableau moins les
  autres cellules de la ligne).
- Titre lu dans `\title{Titre\\ sous-titre}` : le retour à la ligne sépare le titre du
  sous-titre (titre publié « Du FPGA au silicium neuronal – … » au lieu du titre et du
  sous-titre collés), même règle pour les livres et leurs traductions.
- Séries : le nom de la série est cherché dans le titre casse comprise (« Bases de la
  robotique » ne contient pas la série « Robotique », qui est donc ajoutée au titre publié).
- EPUB : `\bra`, `\ket`, `\braket` (paquet braket) rendus en groupes ordinaires pour tex4ht.
  Un indice sur un `\mathinner` (`\bra{k}_B`) laissait la formule MathML ouverte et rendait
  invalide tout le chapitre (« /mo> » jusque dans des formules antérieures).
- Traduction : un paragraphe qui ouvre un groupe refermé dans un autre (`{\def\LTcaptype{none}`
  avant un longtable) n'est plus écarté pour « accolades déséquilibrées » : la traduction doit
  garder l'équilibre du source. Les fichiers générés par bookai (`livre-serie*.tex`) ne sont
  plus pris pour des sources à traduire.
- Bibliothèque : le PDF de la version étudiant n'est plus pris pour le PDF du livre (repli
  sur le PDF le plus récent du dossier) ; le PDF publié « Titre – Série – Tome N » est
  cherché en premier.
- `bookai export epub` : l'environnement du projet (`TEXINPUTS` de `[latex] texinputs`)
  n'était pas transmis à tex4ebook, et un tome dont le `.tex` principal ne s'appelle pas
  comme `[latex] main` était introuvable ; il est cherché comme dans `compile-all`.
- EPUB : dans un `longtable`, les filets de booktabs (`\toprule`, `\midrule`, `\bottomrule`)
  et `\addlinespace` faisaient perdre leur numéro de table aux lignes d'en-tête et de pied :
  leurs identifiants se répétaient d'une table à l'autre (576 erreurs EPUBCheck « Duplicate
  ID » sur « Informatique quantique »). Ils deviennent `\hline` (ou rien) dans l'EPUB.
- EPUB : une formule avec indice ou opérateur (`V_{\max}`) dans une légende de figure
  faisait échouer la conversion (tex4ht recopiait la légende pour `\nameref`).
- EPUB : un « / » dans le titre créait un sous-dossier dans `epub/` ; le nom de fichier est
  nettoyé comme celui des PDF.
- EPUB : avec `xcolor[table]`, les alignements d'amsmath (`aligned`, `align*`, `cases`,
  matrices…) faisaient boucler tex4ht (« TeX capacity exceeded »).
- EPUB : l'enveloppe de couleur du pilote dvisvgm de PGF est désactivée. Elle faisait
  boucler un `\color` dans un dessin TikZ imbriqué (« TeX capacity exceeded ») et laissait
  des groupes SVG ouverts : dvisvgm refusait la figure, absente de l'EPUB (25 figures
  perdues dans un seul fascicule).
- EPUB : un retour à la ligne (`\\`) dans un nœud TikZ hors environnement `tikzpicture`
  (`\tikz`, `circuitikz`) faisait encore boucler tex4ht avec `xcolor[table]`.
- EPUB : `\underline` dans une légende de figure (avec hyperref) faisait échouer la
  conversion (« Undefined control sequence » sur le `\label` suivant) : la configuration
  tex4ebook le rend robuste.
- EPUB : les balises HTML (`<span>`) que tex4ht laisse dans les formules MathML
  (`\texttt`, macros du livre en mode math) deviennent `<mtext>` ou sont retirées ;
  EPUBCheck refusait ces formules.
- EPUB : texte nu dans une formule MathML (`<math>32</math>`, `<mrow> U = …`), produit par
  tex4ht dans les fascicules BUT : découpé en `<mn>`, `<mi>`, `<mo>` (2 888 erreurs EPUBCheck
  ramenées à 53 sur le fascicule de programmation).
- Métadonnées EPUB : titre complet dans l'OPF (les tomes de vhdlia s'appelaient « Unnamed »
  sur la liseuse) et série avec le rang du tome (`belongs-to-collection` EPUB 3 et
  `calibre:series`, lus par Kobo et Livres pour ranger les tomes).
- Titre d'un tome (PDF titré, EPUB, dossier de sortie) : « Titre du tome – Série – Tome N »
  (« La machine mise à nu – L'Informatique : histoire, langages, pratiques – Tome 2 »). La
  série vient de `[library] collection`, sinon du nom du projet s'il est lisible ; elle
  n'est pas répétée quand le titre la contient (« Langage algorithmique – Tome 2 »). Le
  numéro vient du sous-titre, de `\title` ou du dossier du tome. Deux tomes au même titre
  de couverture n'écrasent plus leurs fichiers.
- EPUB : `xcolor[table]` et un `\\` dans un nœud TikZ faisaient boucler tex4ht (« TeX
  capacity exceeded ») : c'était le cas de tous les fascicules BUT.
- EPUB sur liseuse (Kobo) : le texte débordait de l'écran (corps limité à `80ch`, figures
  SVG de largeur fixe). Chaque feuille de style reçoit des règles pour liseuse : pleine
  largeur, images ramenées à l'écran, lignes de code qui reviennent à la ligne.
- EPUB d'un tome : les dossiers voisins du tome (`latex_styles`, autres tomes) sont visibles
  depuis la copie de travail de tex4ebook ; `../latex_styles/style.sty` n'y était pas trouvé.
- EPUB d'un gros livre : tex4ebook passait plus de 30 min par passe LaTeX à chercher des
  erreurs dans le journal (motif à coût quadratique de make4ht). bookai pose un fichier de
  construction qui fait la même vérification ligne par ligne : quelques centièmes de seconde.
- Titre d'un livre : les symboles mathématiques (`$\leftrightarrow$`, `$\times$`…) deviennent
  ↔, × dans les noms de fichier au lieu de laisser « $$ ».

### Modifié

- Bibliothèque : le message « à recompiler » de l'envoi vers Livres couvre aussi un PDF plus
  ancien que ses sources.

## [1.5.2] — 2026-12-06

### Ajouté

- **Bibliothèque : état des livres dans l'app Livres** (macOS). Une pastille sur chaque couverture
  indique si le livre y est déjà : 📚 ✓ à jour, 📚 ⟳ périmé (PDF recompilé depuis l'envoi),
  ×2 quand Livres en garde plusieurs copies. En mode « ☑ Sélectionner », « Périmés dans Livres »
  coche d'un clic tous les livres à renvoyer. Livres ne remplace jamais un livre (un renvoi crée
  « Titre 1.pdf ») : après l'envoi, bookai indique l'ancienne copie à supprimer dans Livres.
  Lecture seule, sur une copie, de la base de Livres (module `bookai.apple_books`, route
  `/api/library/books-status`).

### Corrigé

- Mise à jour depuis l'application : l'application ne se fermait pas avant le remplacement (sous
  macOS, la nouvelle version était installée mais l'ancienne restait ouverte, sans backend). Le
  sidecar PyInstaller tourne sous son propre chargeur : on remontait à ce chargeur au lieu de
  l'application. `app_process` remonte maintenant au premier ancêtre d'un autre exécutable.

## [1.5.1] — 2026-12-06

### Ajouté

- **Bibliothèque : bouton 📚 « Envoyer dans Livres »** sur chaque carte de livre ou de tome, et
  dans l'en-tête de la page du projet : le PDF part dans l'app Livres de macOS (puis sur l'iPad
  par iCloud) en un clic, sans passer par la sélection. Visible seulement quand le backend
  tourne sous macOS (`/api/health` → `books_export`). Un message signale l'envoi, l'absence de
  PDF compilé, ou un PDF plus ancien que ses sources (.tex, .bib, .sty, .cls) à recompiler.

### Modifié

- Modèle `.gitignore` des livres : `latex-correct.toml`, `*.synctex(busy)`,
  `*.bcf-SAVE-ERROR`, `*.listing` et `.texpadtmp/` ajoutés.

## [1.5.0] — 2026-12-06

### Ajouté

- **Mise à jour depuis l'application** (Réglages → Mise à jour) : « Rechercher une mise à
  jour » lit la dernière release GitHub (`clacharm/bookai`), compare sa version et, si elle
  est plus récente, propose de l'installer. Le paquet qui convient est choisi d'après
  l'installation : `.dmg` sur macOS (l'application se ferme, est remplacée dans
  `/Applications` puis relancée), `.rpm` par `pkexec dnf install` sur Fedora (mot de passe
  administrateur demandé), `.deb` par `apt-get`, AppImage remplacée en place. Lancé depuis les
  sources, bookai indique seulement la version disponible. Module `bookai.updater`
  (bibliothèque standard seulement, partagé avec garage et bibliotheque), routes
  `/api/update/check` et `/api/update/install`.
- `scripts/release.sh` : construit les paquets de la version taguée (AppImage, deb, rpm sur
  Fedora ; .dmg sur Mac) et les joint à la release GitHub, créée au premier passage avec la
  section du CHANGELOG pour notes.

## [1.4.2] — 2026-11-28

### Corrigé

- Traduction : les caractères spéciaux de LaTeX **ajoutés par le modèle** cassaient
  la compilation de `livre-fr.pdf` (« File ended while scanning use of \emph ») :
  « 10 % » français (le `%` mettait en commentaire la fin de la ligne, accolade
  fermante comprise) et entités HTML (« 1&#8239;300 $ »). Le texte du modèle est
  maintenant nettoyé avant la restauration des codes : entités HTML décodées,
  espaces insécables convertis (`\,` et `~`, sûrs en pdfLaTeX comme en
  LuaLaTeX), `% & # _ $ ~ ^` nus protégés (« 10 % » → `10~\%`). Une traduction
  dont le LaTeX reste incorrect (accolades déséquilibrées, `%` nu) est gardée
  « à revoir » avec la proposition et la raison, jamais écrite telle quelle ;
  même contrôle pour la retraduction d'un paragraphe et pour la correction à la
  main (refusée avec la raison, espaces collés convertis). Avant la compilation,
  `translate build` contrôle chaque paragraphe traduit : un paragraphe
  incorrect est laissé dans la langue d'origine et signalé (fichier, numéro de
  paragraphe, raison).

### Modifié

- Traduction : l'interface lance la traduction en **tâche de fond**
  (`POST …/translation/jobs`) avec suivi en direct : lot n/N, paragraphes
  traduits, coût cumulé, modèle en cours, barre de progression, bouton « Arrêter
  après ce lot » (`POST …/translation/job/stop`). Hors traduction, la page dit
  « Aucune traduction en cours » et montre la dernière exécution
  (`traduction/<langue>/derniere-execution.json` : dates, paragraphes par modèle,
  coût réel, raison de l'arrêt) avec, pour chaque lot refusé, le modèle qui l'a
  traduit à la place (« lot 16 : refusé par Claude Fable 5.2 → traduit par
  Claude Sonnet 5.5 »). Même bilan en fin de `bookai translate run`.

## [1.4.1] — 2026-11-28

### Ajouté

- Traduction : **lecture côte à côte** d'un chapitre, comme l'atelier de
  traduction de Bibliothèque : le chapitre entier en deux colonnes (original |
  traduction), un paragraphe par ligne, même hauteur et un seul défilement, LaTeX
  rendu lisiblement (titres, emphase, listes, code, figures en vignettes avec
  légende, tableaux, encadrés, notes), paragraphes non traduits marqués « VO »,
  passages non traduisibles (code, image seule) sur une ligne commune. Clic sur
  un paragraphe : ses actions (corriger, relu / à revoir, nouvelle proposition de
  l'IA avec choix du modèle et estimation, sites de traduction). Navigation par
  chapitre (‹ ›, liste) et clavier (↓/↑ ou j/k, Entrée, Échap, ←/→). La liste
  compacte des paragraphes et la comparaison des PDF restent disponibles (onglets).
  Rendu par `bookai.translation.render` (tolérant aux fragments déséquilibrés,
  texte échappé), route `GET /api/projects/{slug}/translation/document`.

## [1.4.0] — 2026-11-28

### Modifié

- Une seule version, celle de `pyproject.toml` : `scripts/sync_version.py` la recopie dans l'interface, l'application de bureau, Tauri et Cargo (lancé par `build-desktop.sh`, vérifié par un test).

### Ajouté

- **Import EPUB** (`bookai import-epub`, `POST /api/projects/import-epub`, bloc
  « Importer un EPUB » de la page Nouveau projet) : lecture de l'OPF (spine,
  métadonnées, couverture), XHTML strict ou tolérant, pandoc pour le LaTeX ;
  découpage en chapitres (liminaires, corps, annexes, fin), numéros retirés des
  titres et capitales ramenées à la casse du texte (sigles gardés), notes EPUB 3
  et notes « exposant + renvoi » → `\footnote`, figures et légendes « Figure 1-1: »
  voisines, renvois « Figure 1-2 » / « Table 4-4 » / « Chapter 5 » → `\ref`,
  tableaux à colonnes calculées, code en `codeblock` (fvextra), encadrés
  (tcolorbox), images nommées d'après leur légende et converties (SVG → PDF,
  WebP/GIF/BMP/TIFF → PNG, format lu dans les octets), index et sommaire
  écartés, rapport `import/rapport-import.md`. Le projet compile avec LuaLaTeX
  (style local `livre-import.sty`, repli DejaVu/FreeSerif pour les glyphes
  absents). Essai réel : *The Car Hacker's Handbook* (24 chapitres, 134 images,
  127 blocs de code) → 240 pages sans erreur.
- **Traduction d'un projet** (`bookai translate`, section 🌐 Traduire) :
  paragraphes LaTeX protégés par codes en ligne (`<x1/>`, `<g2>…</g2>`, contrôlés
  au retour), glossaire et fiche de style dans `traduction/<langue>/`,
  estimation avant envoi et plafond en dollars, lots enregistrés un à un
  (reprise), repli sur d'autres profils quand un modèle refuse, revue côte à
  côte (relu / à revoir, nouvelle proposition avec consigne, sites de
  traduction). Liens vers les
  consoles, tarifs et modèles des fournisseurs, modèles conseillés.
- Traduction : **choix du modèle** et non plus seulement du profil (modèles
  Claude conseillés et modèles réellement donnés par la clé, même clé et même
  adresse que le profil ; `model` dans les requêtes d'estimation, de traduction
  et de retraduction d'un paragraphe ; `--model` en CLI), tarifs du barème
  Claude ou saisis par l'auteur (modèle sans tarif connu refusé, jamais estimé
  à 0 $), repli sur Sonnet puis Haiku avec la même clé quand Fable ou Opus
  refuse. Panneau **« Modèle et coût »** : comparatif des coûts de la sélection
  pour chaque modèle conseillé (`POST …/translation/estimate/compare`), plafond
  prérempli à l'estimation + 20 %, « Traduire » grisé sans estimation pour le
  modèle et la sélection en cours, coût réel et raison d'arrêt après l'envoi ;
  modèle au choix et coût estimé avant l'envoi pour un paragraphe.
  `GET /api/translation/profiles/{id}/models` : modèles de la clé du profil.
- **Traduction dans le projet de l'original** : sources traduites dans
  `traduction/<langue>/` (même arborescence), document principal
  `livre-<langue>.tex` (même préambule, babel dans la langue cible, `\include`
  redirigés) compilé en `livre-<langue>.pdf` à côté de `livre.pdf` ;
  `[[translations]]` dans book.toml (langue, fichiers, modèles, date, avancement,
  marque). Paragraphes non traduits laissés dans la langue d'origine et marqués
  (couleur, « VO » en marge, ou rien) : le PDF compile toujours. Fichier traduit
  retouché à la main conservé et signalé. `bookai translate build [--no-compile]
  [--marque …]`, `bookai compile --translations`, `translations: true` de
  `/compile` et case « compiler aussi les traductions » (par défaut : l'original
  seul). Page **Comparer les PDF** (original et traduction côte à côte,
  défilement lié section par section grâce aux `\label` communs lus dans les
  `.aux`, liste « Aller à… ») ; liens vers les deux PDF et « Comparer » sur la
  fiche du projet. La copie séparée `<slug>-<langue>` n'est plus produite ; une
  copie existante est conservée et signalée.
- `ai_client.chat` : appel de modèle partagé par la révision IA et la
  traduction (refus détectés : Anthropic, OpenAI, API compatibles).

- Lecture d'un PDF : changement de page au clavier (flèches ← →, et Page
  précédente/suivante une fois au bord de la page), à la molette ou au balayage
  vertical en continuant à défiler au-delà du bas ou du haut de la page (on
  arrive alors en bas de la page précédente), et au balayage horizontal à deux
  doigts. Un geste ne tourne qu'une page, même avec l'inertie du trackpad ; le
  clavier est ignoré pendant la saisie d'une note. Demande notée en lecture.
- Lecture d'un PDF : les liens du PDF sont cliquables (table des matières,
  renvois `\ref`, URL). Un lien interne ouvre la page visée et la fait défiler
  jusqu'à la destination (titre de section) ; une URL s'ouvre à part.

- Lecture : panneau **✏️ Source LaTeX** à gauche du PDF (rétractable, notes à
  droite) : fichier et ligne de la page lue (SyncTeX, `lines` dans
  `/reading/page-sources`), éditeur LaTeX compact, Ctrl-S, et compilation à
  l'enregistrement (le fichier seul, ou le livre dans la version lue), PDF
  rechargé à la même page.
- Éditeur LaTeX : contrôle de structure en direct pour les `.tex` (accolades,
  `\begin`/`\end`, `\[ \]`, `\( \)`, `$`), sans fausse alerte sur les 2 004
  fichiers de `~/Mes_Livres` ; environnements de code du style ignorés.
- Lecture : **volets détachables** : un petit bouton ⧉ dans l'en-tête de chaque
  volet (source, PDF, notes) l'ouvre dans une fenêtre à part, pour un second
  écran ; la fenêtre principale masque le volet et propose « ↩ Rattacher » (le
  ↩ du volet détaché, ou fermer sa fenêtre, le rattache aussi). Page, fichier, portée,
  recompilations, note rechargée et synchronisation PDF ⇄ source restent liés
  entre fenêtres (BroadcastChannel, relais localStorage). Application de
  bureau : la fenêtre principale est créée par le code pour intercepter
  `window.open` (adresse du backend → fenêtre native ; adresse extérieure →
  navigateur par défaut) ; la fermer quitte l'application.
- Lecture : **synchronisation PDF ⇄ source** par SyncTeX (mode livre complet).
  Un clic ou une sélection dans le PDF ouvre le fichier et sélectionne la ligne
  correspondante ; déplacer le curseur dans la source amène le PDF à la page et
  encadre le passage. **Défilement lié** (case mémorisée) : faire défiler l'un
  fait défiler l'autre, le côté manipulé menant. Routes
  `/reading/synctex/view` et `/reading/synctex/edit` (outil `synctex` de TeX Live).
  Le suivi automatique de la source garde le fichier ouvert s'il figure sur la page.
- Révision IA en **dialogue** : la réponse s'affiche comme un échange (demande,
  réponse de l'IA adressée à l'auteur, consigne par consigne), et l'on peut
  répondre pour redemander autre chose (relance estimée puis envoyée,
  `POST …/reviews/{id}/followup`, conversation rejouée au modèle) ; différences
  à droite. Les consignes de « ## À traiter » sont numérotées dans la demande ;
  l'IA indique celles qu'elle a traitées (`handled`).
- Proposition acceptée : les consignes traitées passent de « ## À traiter » à
  « ## Traité », datées (« traité par l'IA (modèle), proposition acceptée ») ;
  la source est relue dans l'éditeur, la note rechargée, et le fichier ou le
  livre recompilé (comme à l'enregistrement).
- Lecture : largeur des trois volets (source, PDF, notes) réglable par des
  séparateurs à glisser (flèches au clavier, double-clic : par défaut),
  mémorisée ; le PDF n'est redessiné qu'à la fin du glissement.
- Réglages → IA : adresse pré-remplie au choix du fournisseur, bouton
  **↻ Charger les modèles** (`POST /api/settings/ai/models`) : Anthropic
  (`/v1/models` paginé : nom, contexte, sortie maximale), OpenAI (identifiants,
  modèles non textuels écartés), API compatibles et Ollama (modèles installés).
  Choisir un modèle remplit le profil, avec les tarifs publics de Claude (barème
  daté dans `ai_models.py`). La clé saisie peut servir avant l'enregistrement et
  n'est jamais renvoyée.
- Inventaire des commandes du style : `\newtcblisting`, `\NewTCBListing` et
  `\DeclareTCBListing` reconnus (environnements de code).

### Corrigé

- Lecture : changement de page au trackpad plus fiable. Un balayage enchaîné
  juste après le précédent est reconnu (fin de l'inertie détectée par
  ralentissement, pause plafonnée à 0,9 s) ; seuils abaissés (70 px au-delà du
  bord, 50 px en balayage horizontal) ; bords tolérants (Retina) ; balayage
  horizontal aussi quand la page déborde en largeur, une fois au bord.
- Demander à l'IA : la source à réviser et sa note de lecture apparaissent
  cochées dans « Fichiers envoyés » (elles étaient envoyées sans être montrées,
  la liste affichait « 0 fichiers ») ; le contexte ajouté s'y liste aussi.
- Éditeur LaTeX : la coloration syntaxique était absente en mode clair (le style
  par défaut de CodeMirror, déclaré en repli, est désactivé par classHighlighter) ;
  palette LaTeX ajoutée pour les classes `tok-*`.
- Orthographe Hunspell sur macOS : le dictionnaire est cherché aussi dans
  LibreOffice (`extensions/dict-fr/fr`), `~/Library/Spelling` et Homebrew, sous
  son nom régional puis court, et passé par son chemin complet (auparavant :
  « Can't open affix or dictionary files for fr_FR »).
- Lecture d'un PDF : en remontant à la molette ou au trackpad, l'arrivée en bas
  de la page précédente est immédiate (elle attendait la fin du rendu, d'où un
  à-coup).

## [1.3.0] — 2026-11-18

### Ajouté

- Versions du document principal (`[[latex.versions]]` du `book.toml`, ex. étudiant
  et enseignant avec les corrigés) : chaque version se compile par un wrapper
  (préambule puis `\input` du main, sources inchangées) et son PDF s'appelle
  `<titre> (<label>).pdf`. CLI : `bookai compile --version enseignant` ou
  `--version toutes`. Interface : boutons « 🎓 <version> » et « ⇉ Toutes les
  versions », grisés (avec la marche à suivre) quand le livre n'a pas de version.
- `bookai compile-all` : compilation séquentielle de la bibliothèque et de tous
  les tomes, avec `--root`, `--variant standard|ereader|both`, `--force` et
  `--dry-run`. Les erreurs sont récapitulées sans arrêter les autres livres ;
  les dépendances sont compilées une seule fois par projet. Les collections
  peuvent aussi comporter un livre assemblé et des tomes aux noms de sources distincts.

### Corrigé

- Les tomes sont publiés sous leur titre propre, en API, CLI et compilation
  avec logs en direct, y compris pour les PDF liseuse. La bibliothèque retrouve
  ces fichiers titrés ; `livre.pdf` reste conservé pour les compilations LaTeX.
- La CLI de compilation utilise le chemin principal configuré pour les tomes,
  ainsi que leur environnement TeX et leur délai de compilation.
- La publication remplace le PDF titré précédent sans avertissement inutile
  quand le nom ne diffère que par la casse sur un disque Mac insensible à la casse
  (par exemple `integra.pdf` et `INTEGRA.pdf` désignent déjà le même fichier).

## [1.2.0] — 2026-11-11

### Ajouté

- Lecture PDF avec navigation par page et bascule entre livre complet et
  compilation d'un fichier LaTeX isolé, dans le préambule du livre/tome.
- Notes Markdown par chemin de source (`specs/notes-sources/<source>.tex.md`),
  références de page dans les notes rapides et détection des sources par SyncTeX.
  Les pages à plusieurs sources proposent une sélection explicite ; les notes
  globales existantes restent disponibles.
- Profils IA dans les Réglages : Claude, OpenAI/Codex via Responses, Ollama
  local et API compatibles Chat Completions ; modèles, tarifs et limites réglables.
  Clés séparées des projets et masquées dans les réponses HTTP.
- Estimation sans appel fournisseur, sélection du contexte LaTeX à joindre,
  propositions persistantes avec diff et sources côte à côte, acceptation/refus.
  L'acceptation refuse d'écraser une source modifiée depuis la demande ; les
  réponses tronquées sont rejetées et l'original est conservé.

## [1.1.5] — 2026-11-10

### Ajouté

- **Application de bureau : les PDF s'ouvrent dans Aperçu.** La fenêtre Tauri
  ne crée pas d'onglet : les liens « 📄 Ouvrir » (compilation, documents,
  chapitre) ne faisaient rien. Nouvelle route `POST /projects/{slug}/open-pdf`
  qui lance le lecteur du système (Aperçu explicitement sur macOS) ; la vue Git
  s'ouvre dans la même fenêtre.

### Corrigé

- **Collections : un tome lisait le `livre.tex` de l'autre.** `TEXINPUTS`
  plaçait la racine du projet (recherche récursive) avant le dossier courant ;
  hors latexmk (EPUB via tex4ebook), `\input{livre}` depuis `tome-2/` trouvait
  `tome-1/livre.tex`. Le dossier courant passe désormais en tête.

## [1.1.4] — 2026-10-24

### Ajouté

- **Distants alignés sur l'inventaire** : à chaque mise à jour du socle (démarrage
  de bookai, bouton « Mettre à jour les projets »), les clones dont `origin`
  ne correspond plus à l'URL de `projets.tsv` sont repointés
  (`socle.realign_remotes`). Nécessaire après le transfert des dépôts de livres
  vers l'organisation GitHub `clacharm-livres` : la machine restée en arrière
  aurait réécrit l'inventaire avec les anciennes adresses.

## [1.1.3] — 2026-10-24

### Corrigé

- **« gh n'est pas installé » dans l'application de bureau** alors que `gh`
  est présent : lancée depuis GNOME ou le Finder, l'application hérite d'un
  PATH réduit sans `~/.local/bin`, Homebrew ni TeX Live. Le serveur complète
  maintenant son PATH au démarrage (`bookai.env.extend_path`) ; cela vaut
  aussi pour `glab`, `rclone`, `latexmk`.

## [1.1.2] — 2026-10-24

### Ajouté

- **Version visible** : l'en-tête de la GUI affiche « bookai 1.1.2 » (version
  du backend via `/api/health`), reprise dans le titre de l'onglet et de la
  fenêtre de l'application de bureau.

### Corrigé

- **Icônes de l'en-tête sous Linux** : le bouton des raccourcis clavier et le
  sélecteur de thème utilisent des SVG inline au lieu d'emoji ; sous WebKitGTK
  ces glyphes sortaient en gris monochrome ou en carré selon les polices.
- **Raccourcis selon la plateforme** : « Ctrl+Entrée » et « Ctrl + S » hors
  macOS (au lieu de ⌘), `frontend/src/lib/platform.ts`.

## [1.1.1] — 2026-10-22

### Corrigé

- **EPUB conforme EPUBCheck** : post-traitement des listes sans `<li>`,
  MathML 4 (`intent`, `stretchy`), propriété `mathml` déclarée dans l'OPF,
  `dc:creator` vide retiré (`bookai.epub_postfix`).

## [1.1.0] — 2026-10-22

Un nouveau projet est connu de toutes les machines dès sa création, et chaque
ouverture de bookai remet le socle à jour.

### Ajouté

- **Dépôt distant dès la création** : `bookai init` crée le dépôt distant
  selon les réglages Git et pousse (`--no-remote` pour s'en passer), comme le
  faisait déjà la GUI (case « Créer le dépôt distant », cochée par défaut).
  Sous un socle, `bookai init` tire d'abord le socle.
- **Inventaire commité et poussé automatiquement** : à la création d'un
  projet (CLI ou GUI), à la création ou au changement de son dépôt distant,
  `projets.tsv` est régénéré, commité (`inventaire : <projet>`) et poussé si
  le socle suit une branche. Réponse de création et messages Git l'indiquent.
- **Synchronisation du socle au démarrage** : `bookai serve` (donc l'app de
  bureau) tire le socle, clone les projets de l'inventaire absents du disque
  et pousse l'inventaire s'il a changé, en arrière-plan ; la GUI affiche ce
  qui a été récupéré (route `/api/socle/startup`). `BOOKAI_NO_AUTO_SYNC=1`
  désactive.
- **Build macOS de l'app de bureau** : `scripts/build-desktop.sh` sur un Mac
  produit `.app` et `.dmg` (bundles « all » selon la plateforme, sidecar avec
  le provider NSSpellChecker, patch libpython limité à Linux).

### Modifié

- `bookai.remote` (réglages Git effectifs, création du distant) partagé par la
  GUI et la CLI ; `socle.pull_summary` public.

## [1.0.0] — 2026-10-22

Première version stable : API du moteur latex-correct figée (v1, SemVer),
documentation utilisateur, paquets Python et application de bureau
publiée en release GitHub.

### Ajouté

- **Synchronisation entre machines (page Socle)** : « Mettre à jour les
  projets » tire le socle, clone à leur place les projets de l'inventaire
  absents du disque et régénère `projets.tsv` ; « Tirer tous les dépôts »
  lance `git pull --ff-only` dans chaque dépôt de projet qui suit une branche
  distante, avec le détail par projet (jamais de fusion implicite) ;
  « Nouveaux dépôts chez l'hébergeur » liste les dépôts du compte aux
  préfixes `livre-` / `peda-` absents de l'inventaire (livres créés sur une
  autre machine), propose l'emplacement local (inverse du nommage des dépôts)
  et les clone. Routes `/api/socle/update`, `/pull-all`, `/remote-new`,
  `/clone` ; commandes `bookai socle update | pull | nouveaux [--cloner]`.
- **Guide utilisateur** `docs/guide_utilisateur.md` : installation, premiers
  pas, tour de l'interface, correction, édition, compilation et exports,
  travail multi-machines, référence `book.toml` et CLI, dépannage.
- **Application de bureau (I7, Tauri 2)** : dossier `desktop/` — fenêtre
  native qui lance le backend Python embarqué (`bookai-server`, exécutable
  PyInstaller en sidecar) sur un port libre, attend qu'il réponde et affiche
  la GUI ; arrêt du backend à la fermeture. `scripts/build-desktop.sh`
  (GUI → sidecar → `tauri build`, bundles AppImage/deb/rpm), prérequis et
  limites dans `desktop/README.md` (LaTeX, hunspell, Java restent externes).
  Sous Linux, `WEBKIT_DISABLE_DMABUF_RENDERER=1` est posée si absente
  (WebKitGTK plante sinon sous Wayland + NVIDIA). Si la fenêtre meurt sans
  fermeture normale, le backend se termine seul (surveillance du pid de l'app
  transmis dans `BOOKAI_PARENT_PID`, en plus de l'amorce PyInstaller).
  Bundles AppImage, deb et rpm publiés en release GitHub.

### Modifié

- **latex-correct ≥ 1.0** : bookai n'utilise plus que l'API publique du
  moteur (plus aucun import de `latex_correct._internal`) ; dépendance
  `latex-correct>=1.0,<2`.
- **Paquet Python** : le wheel embarque l'interface compilée
  (`bookai/web/static`), publié sur la release GitHub ; statut
  « Production/Stable », URLs vers `github.com/clacharm/bookai`.
- **`bookai serve` sert la GUI compilée** (`src/bookai/web/static` produit
  par `scripts/build-gui.sh`, ou `frontend/dist`) : plus besoin de Vite pour
  utiliser bookai, `bookai serve --open` ouvre le navigateur. Routes de
  l'application monopage servies par `index.html`, API inchangée.

## [0.16.0] — 2026-10-22

### Ajouté

- **Éditeur LaTeX intégré (I8)** : CodeMirror 6 remplace les zones de texte
  brutes partout où l'on édite du LaTeX — coloration syntaxique, numéros de
  ligne, recherche/remplacement (`Ctrl-F`), accolades fermées, retour à la
  ligne, `Ctrl-S` pour enregistrer. Autocomplétion sur `\` avec les
  commandes du style et les commandes usuelles (`\section`, `\textbf`,
  `\begin{figure}`…).
- **Palette des commandes du style** : panneau latéral listant les commandes
  et environnements définis par les styles du livre (`livre-commun.sty`,
  `livre-couleur.sty`, macros du `livre.tex`…), groupés par fichier et par
  section du fichier, filtrables ; un clic insère l'extrait au curseur, le
  curseur se place dans le premier argument ou dans le corps de
  l'environnement. Module `bookai.latex_commands` (reconnaît `\newcommand`,
  `\providecommand`, `\newenvironment`, `\newtcolorbox`,
  `\lstnewenvironment`, `\newtheorem`, `\NewDocumentCommand`/`Environment` ;
  ignore les `\renew…` et les noms internes avec `@`) ; routes
  `/api/projects/{slug}/latex-commands` et `/api/shared/latex-commands`.
  Seuls les styles de `_shared/` réellement chargés par le livre sont pris.
- **Orthographe en ligne dans l'éditeur (I8b)** : le texte hors LaTeX d'un
  `.tex` est vérifié par LanguageTool 1,5 s après la dernière frappe, sans
  enregistrer ; les fautes sont soulignées en rouge, le survol propose les
  corrections (un clic remplace) et « toujours accepter » ajoute le mot à
  l'allowlist du livre. Bouton « 🔤 Orthographe » dans la barre de
  l'éditeur, état mémorisé. Module `bookai.spellcheck` : découpage en
  paragraphes et masquage du LaTeX par latex-correct, positions ramenées
  dans le source, allowlist (`latex-correct.toml`) et décisions
  (`.latex-correct/decisions.json`) respectées, arguments optionnels
  (`\printbibliography[heading=…]`) ignorés, cache par paragraphe (seul le
  paragraphe modifié est réanalysé), 4 requêtes LanguageTool en parallèle.
  Route `POST /api/projects/{slug}/spellcheck`. Deux moteurs au choix dans
  la barre de l'éditeur : **Hunspell** (orthographe seule, dictionnaire
  système `fr_FR`, un chapitre de 65 ko en moins d'une seconde, par défaut)
  et **LanguageTool** (orthographe + grammaire + typographie ; une requête
  coûte ~2 s quelle que soit sa taille, les paragraphes sont donc envoyés
  par blocs de 6 ko en parallèle : ~10 s pour un gros chapitre à froid,
  ~2 s après une modification ; le serveur Java démarre au premier appel,
  ~30 s). « Toujours accepter » retire le soulignement immédiatement.
- **Maths, TikZ, circuits, graphiques dans l'éditeur (I8c)** : la palette
  gagne des onglets ∑ Maths (equation/align/cases/matrices, fractions,
  sommes, intégrales, dérivées, symboles, unités siunitx), ✏️ TikZ (figure
  complète, chaîne de blocs, pile de couches, cycle, chronogramme, nœuds,
  flèches, accolades, cadres), ⚡ Circuits (circuitikz : diviseur, filtre
  RC, LED, AOP inverseur, pont de Wheatstone, transistor en commutation,
  capteur → ADC, composants `to[…]` et nœuds) et 📈 Graphiques (pgfplots :
  points, fonction, CSV, histogramme, deux séries, échelle log). Les
  extraits reprennent les couleurs du livre (`colPrincipal`, `colClair`…)
  et les bibliothèques chargées par `livre-commun.sty`. Menu « ➕ Insérer ▾ »
  dans la barre de l'éditeur avec les mêmes extraits ; l'autocomplétion
  sur `\` les propose (`\frac`, `\begin{align}`, `\begin{circuitikz}`…) et
  `to[` propose les composants circuitikz. `$0` dans un extrait place le
  curseur.
- **Page d'édition d'un fichier du livre** (`/projects/:slug/edit?file=…`) :
  bouton « ✏️ » dans les listes de fichiers `.tex` et sur les `.sty` du livre
  (page Apparence). La vue Correction (bouton « Éditer ») et la
  bibliothèque `_shared` utilisent le même éditeur.
- **Polish UI (U1–U4)** :
  - *Design system* : tokens de couleur (`@theme`), **mode sombre**
    (système / clair / sombre, bouton 🖥️/☀️/🌙 dans l'en-tête, préférence
    mémorisée, appliquée avant le premier rendu) obtenu en redéfinissant les
    variables Tailwind sous `[data-theme=dark]` : toutes les pages suivent,
    éditeur CodeMirror et rendu Markdown compris. Composants
    `src/components/ui` : Button, Badge, Card, Modal (focus piégé, Échap),
    ConfirmDialog, Spinner, Skeleton, EmptyState, PageHeader, Kbd.
  - *Navigation* : fil d'Ariane sous l'en-tête (Projets › livre › section ›
    fichier) et barre des sections du projet (Vue d'ensemble, Corriger,
    Éditer, Dashboard, Analyses, Audit, Dictionnaire, Décisions, Apparence,
    Specs, Doc, Documents, Git) ; en-tête fixe, contenu défilant.
  - *Dashboard des projets* : recherche (`?q=`, touche `/`), filtres par
    type et par état Git (modifs, à pousser, sans distant), tri, raccourcis
    « 3 avec modifs · 2 à synchroniser », squelettes de chargement.
  - *Vue correction* : diff mot à mot avant/après (survoler une suggestion
    la prévisualise), contexte étendu autour du paragraphe, mini-stats de
    session (acceptées, rejetées, ignorées, durée), raccourcis `e` (éditer),
    ←/→ (historique), Échap annule l'édition.
  - *Micro-interactions* : toasts animés (`aria-live`, type avertissement),
    confirmations modales à la place de `window.confirm` (notes, _shared,
    oubli des rejets), spinners et squelettes à la place des « Chargement… »,
    anneau de focus clavier, `aria-label` sur les boutons-icônes, aide des
    raccourcis clavier par `?` ou le bouton de l'en-tête.
- **Recherche plein texte (I4)** : page « 🔎 Rechercher » d'un projet
  (`/projects/:slug/search?q=`), texte ou expression régulière, casse, mot
  entier, extensions `.tex` / `.md` / `.bib` / `.sty` / `.toml` ; résultats
  groupés par fichier avec la ligne et l'occurrence surlignée ; un clic
  ouvre l'éditeur à la ligne (`/edit?file=…&line=N`), « corriger » ouvre la
  vue Correction au même endroit. Module `bookai.search`, route
  `GET /api/projects/{slug}/search` (dossiers cachés et `build/` ignorés,
  2 000 occurrences max, lignes très longues tronquées autour du résultat).
- **Aperçus dans l'éditeur (I8d)** : bouton « 👁 Aperçu » de la barre de
  l'éditeur. Curseur dans une formule (`$…$`, `\(…\)`, `\[…\]`, `equation`,
  `align`, `gather`…) : rendu **KaTeX** en direct dans un panneau flottant
  (indicatif : siunitx et les `\newcommand` simples du style sont
  approximés, l'API `latex-commands` renvoie désormais le corps des macros).
  Curseur dans un `tikzpicture` / `circuitikz` : **figure compilée** avec le
  préambule du livre (couleurs, bibliothèques TikZ, polices) via le package
  `preview` en `tightpage`, convertie en SVG et mise en cache dans
  `build/preview/` ; bouton « Compiler » ou mode automatique 1,5 s après la
  dernière frappe (~2 s par figure). Module `bookai.preview`, route
  `POST /api/projects/{slug}/preview-tikz`, erreurs LaTeX affichées.

### Corrigé

- Un `.sty` du livre en lien symbolique vers `_shared/` (cas de
  `livre-commun.sty`) ne s'écrit plus via le projet : l'écriture atomique
  aurait remplacé le lien par une copie et détaché silencieusement le livre
  du style partagé. L'API répond 409, la page Apparence renvoie vers la
  bibliothèque `_shared`.

## [0.15.0] — 2026-10-20

Lot « Git, Socle, Bibliothèque » : versionnement complet des livres et de
leur racine depuis l'interface, bibliothèque de lecture avec notes, projets
« recueil de documents », export EPUB 3, compilation fiabilisée.

### Ajouté

- **Page projet** : le bouton « Git » passe au rouge quand le local et le distant
  ne sont pas synchronisés (commits à pousser ou à récupérer, pas de distant,
  branche non suivie), à l'ambre s'il reste des modifications non commitées,
  vert sinon. `GitInfo` expose `ahead`, `behind` et `has_remote` ; la liste
  des projets expose `git_behind` et la carte affiche « ↓ n à récupérer ».
  L'écart est calculé sans réseau, relativement au dernier fetch.
- **Socle** : dépôt Git de la racine des livres (`~/Mes_Livres`), qui versionne
  `_shared/`, `_ressources/` et `projets.tsv` ; les livres en sont exclus par
  un `.gitignore` en liste blanche. Module `bookai.socle`, API `/api/socle`
  (statut, diff, commit, historique, consulter / récupérer / pousser,
  inventaire), page **« 🗄️ Socle »** (vue Git réutilisée + inventaire :
  à jour, projets sans distant, sans dépôt, non exclus), CLI
  `bookai socle status|inventaire`. `projets.tsv` (même format que
  `_outils/inventaire.sh`) est mis à jour à la création d'un projet, à
  l'initialisation de son dépôt et quand son distant change.
- **Dépôt d'un nouveau livre prêt à l'emploi** : la création (page « Nouveau
  projet » et `bookai init`) fait `git init` **et un premier commit** ; option
  « Créer le dépôt distant » (cochée par défaut) qui crée le dépôt selon les
  Réglages Git (ex. privé `clacharm/livre-<slug>` sur GitHub) et pousse. En cas
  d'échec, le projet est conservé et la vue Git s'ouvre pour réessayer.

- **Vue Git d'un projet** (`/projects/:slug/git`, ouverte dans un onglet dédié
  depuis la fiche projet) : branche et synchronisation avec le distant
  (commits à pousser / à récupérer), fichiers modifiés avec diff coloré,
  commit sélectif avec message, historique, Consulter / Récupérer (avance
  rapide uniquement) / Pousser, adresse du distant, création du dépôt distant
  chez GitHub (gh) ou GitLab (glab), initialisation d'un dépôt.
- **Réglages** (`/settings`, `~/.config/bookai/settings.toml`) : hébergeur par
  défaut, compte GitHub, serveur et espace GitLab, visibilité, préfixes de
  nommage, état des connexions gh/glab. Surcharge par projet dans `[git]` du
  book.toml (provider, owner, repo_name, visibility), modifiable depuis la vue
  Git sans perdre les commentaires (tomlkit).
- Tableau de bord : badges « ↑ N à pousser » et « sans distant ».

- **Projets « recueil de documents »** (supports de cours) : `[documents]`
  dans book.toml (motifs d'inclusion/exclusion, versions avec suffixe de PDF
  et préambule TeX, ex. étudiant / enseignant via
  `\PassOptionsToPackage{corrige}{lpmve}`), page **« Documents »** (liste par
  dossier, état de chaque PDF, compilation d'un document dans une version),
  `[tasks]` (commandes du projet lancées depuis bookai, ex. assembler les
  fascicules), `[latex] texinputs` (style à la racine visible partout : PDF,
  liseuse, chapitre, streaming, EPUB). PDF nommés comme par un Makefile
  `-jobname=<nom>_prof` : bookai et le Makefile restent interchangeables.

- **Export EPUB 3** (`variant: "epub"` sur `/compile`, bouton « 📖 EPUB »,
  CLI `bookai export epub [tome]`) : copie du dossier du main dans
  `build/epub/` (sources intactes), `tex4ebook -f epub3` avec une
  configuration embarquée (espace de noms MathML, étiquettes `\hyperref`
  sous babel-french) et une mémoire pdfTeX augmentée, post-correction
  (`bookai.epub_postfix` : légendes, liens locaux, ancres, liens imbriqués,
  `rowlines`, titre), validation EPUBCheck (`--json`) restituée dans la
  réponse et l'interface. Validé à 0 erreur sur deux livres complets.

### Modifié

- **Bibliothèque** : la vue « couvertures » présente les livres en matrice
  (grille qui remplit la largeur) au lieu d'une suite par ligne ; une
  collection reste un encart groupé qui garde ses tomes côte à côte et prend
  place dans la matrice comme un seul élément.
- `.gitignore` des nouveaux projets : `/epub/` (EPUB générés par
  `bookai export epub`) est exclu.
- Liste des projets construite en parallèle (commandes git par projet) :
  ~2 s au lieu de 3,6–6 s pour 30 projets.
- Scanner : profondeur maximale portée à 4 niveaux, pour le rangement
  pédagogique `Pedagogie/<niveau>/<diplôme>/<projet>`.

### Corrigé

- **Compilation** : un seul latexmk à la fois par projet. Deux compilations
  simultanées dans le même dossier (double clic, bouton relancé après un
  changement de page, `make` en parallèle de la GUI) produisaient des échecs
  fantômes : `.bcf` tronqué (`.bcf-SAVE-ERROR`), log et PDF écrits par deux
  processus, « code 1 » sans erreur dans le `.log`. La seconde demande reçoit
  maintenant un 409 « compilation déjà en cours » (POST, chapitre, documents
  et flux WebSocket), affiché tel quel dans l'interface.
- **Compilation** : la sortie complète de latexmk est conservée dans
  `build/latexmk-<main>.log` (le `.log` de pdflatex étant réécrit à chaque
  passe) et son chemin est indiqué en fin de résumé en cas d'échec.
- **Lanceurs** : `scripts/bookai-gui.sh` et `scripts/bookai-launcher.sh` ne
  codent plus le chemin du repo en dur (`/Users/.../PROJET_INFO/bookai`). Le
  repo est déduit de l'emplacement réel du script (symlinks résolus), sinon de
  `BOOKAI_PROJECT_ROOT`, sinon de `~/.config/bookai/project_root` ; message
  d'erreur explicite si aucun ne convient. Installation conseillée en symlink.
- Git ne remonte plus d'un projet sans `.git` vers un dépôt parent
  (`GIT_CEILING_DIRECTORIES` dans `bookai.git` et `bookai.gitops`) : un
  snapshot y aurait commité les modifications en attente du socle.
- **Délai d'attente des compilations dans l'interface** : 30 s par défaut
  (3 min pour un chapitre), alors qu'un livre de 860 pages compile en ~4 min à
  froid et ~1 min après modification : le bouton PDF abandonnait avant la fin.
  Délai commun `COMPILE_TIMEOUT_MS` = 1 h ; la limite réelle reste celle du
  serveur (`[latex].timeout`, réponse 504 explicite).

- **Projets imbriqués** : le scanner descend dans les dossiers de
  regroupement (ex. `Mes_Livres/Pedagogie/robotique_but2/`) jusqu'à 3
  niveaux, sans jamais descendre dans un projet ni dans `_*` / `.*`.
  Slug = chemin relatif avec `~` comme séparateur
  (`Pedagogie~robotique_but2`) ; les slugs de premier niveau sont
  inchangés. Nouveau champ `group` dans la liste et le détail ; le
  dashboard regroupe les projets par dossier.
- **Deux formats de `book.toml`** : en plus de `[project]`, bookai accepte
  le format fascicule (`[book]` : title, subtitle, authors, year, language
  + `[meta]` libre). Conversion en mémoire uniquement, le fichier n'est
  jamais réécrit ; `[project]` l'emporte si les deux sont présents.

### Sécurité

- Résolution slug → dossier centralisée dans `resolve_project_dir` (20
  routes) : refuse `..`, segments vides, dossiers ignorés, sortie de la
  racine par lien symbolique et `book.toml` situé dans un autre projet.
  Auparavant, seul le détail de projet vérifiait l'appartenance à la racine.

## [0.14.0] — 2026-06-10

### Ajouté

- **C6 — Répétitions & lisibilité** (onglet « Style & lisibilité » des
  Analyses) : par chapitre — mots surutilisés (densité/1000), répétitions
  rapprochées (fenêtre 12 mots, localisées → vue correction), % de phrases
  longues, lisibilité Flesch FR heuristique. Cache sur empreinte sources.
- **Dashboard projet** (spec §28, page `/dashboard`, bouton en tête des
  actions) : mots/chapitres, Git, dernière compilation, refs cassées,
  figures manquantes, TODO, répétitions, décisions mémorisées — chaque
  carte renvoie vers l'outil concerné. Réutilise les caches d'analyses.
- `.gitignore` des templates : exclut les artefacts bookai
  (`__chapter_preview_*`, `__ereader_*`, `*-ereader.pdf`).

## [0.13.0] — 2026-06-10

Lot « Livre & apparence » : compilation multi-cibles, pilotage du livre
(specs, palette), création de projet conforme à la convention Mes_Livres.

### Ajouté

- **L1 — Compilation multi-cibles** : livre entier ou chapitre seul, en
  PDF **standard** ou **liseuse** (option `ereader` de `livre-commun.sty`
  injectée par wrapper `\PassOptionsToPackage`, sans toucher aux sources ;
  PDF copié vers `<stem>-ereader.pdf`). Boutons « 🔨 PDF / 📱 Liseuse » sur
  la page projet + boutons par chapitre dans les listes de fichiers. Le PDF
  est exposé même si latexmk renvoie un code non nul (refs non résolues).
- **L2 — Page Apparence** : palette du livre (9 slots
  `\definecolor{colX}{HTML}{...}` de `livre-couleur.sty`) éditable avec
  color-pickers, slots inconnus refusés, écriture atomique ; liste des
  `.sty` projet/partagés (extension .sty/.cls autorisée à l'édition).
- **L3 — Page Specs du livre** rangée par type (ligne éditoriale & forme /
  style d'écriture / thème & contenu / suivi & rédaction) : fusion des
  spécifications `_shared` et du noyau imposé du projet, badge « manquant ».
- **L4 — Template « Livre standard »** (recommandé) : arborescence plate
  conforme (livre.tex, chapitres/, specs/...), styles copiés depuis
  `_shared` (fallbacks embarqués), specs pré-remplies depuis les modèles —
  **seule la spec du thème du livre reste à écrire**.
- Lanceurs : symlinks `bookai-gui` et `bookai` installés dans `~/bin`.
- README du dépôt entièrement réécrit (il datait du pré-développement).

## [0.12.0] — 2026-06-10

Lot « faciliter la correction » complet : analyses statiques actionnables,
UX de correction retravaillée, LLM local de bout en bout. Nécessite
`latex-correct >= 0.4.10`.

### Ajouté

- **Analyses statiques** (page `/analyze`, 3 onglets) : références cassées,
  labels orphelins, citations/figures manquantes, TODO/FIXME, cohérence
  terminologique. Filtres par type + regroupement par fichier (U1), sévérité
  error/info (M6), cache invalidé sur l'empreinte des sources (M5).
- **Warnings cliquables** (A2) : chaque problème ouvre la vue correction
  scrollée sur la bonne ligne (`?line=N`).
- **Dictionnaire technique éditable** (A4) : page `/allowlist`, termes
  jamais corrigés (latex-correct.toml `[terms].allow`).
- **Dropdown des modèles Ollama installés** (A4) + route `/api/ollama/models`.
- **Sélection → Reformuler** (U3) : bouton flottant sur sélection dans le
  source, proposition LLM dans une modale, protection des commandes LaTeX
  par tokens (validé en réel : `\emph` préservé avec qwen2.5:7b).
- **Streaming LLM** (M7) : la génération s'affiche au fil de l'eau pendant
  la session (message WS `llm_chunk`).
- **Toasts** (U4) : feedback visuel sauvegarde/snapshot/dictionnaire.

### Modifié

- **Sélection de texte dans le panneau source** : le clic ne vole plus la
  sélection en cours.
- **Segment fautif** : toutes les occurrences surlignées (U2), rouge pastel
  + soulignement ondulé + tooltip raison/suggestion au survol.

### Dépendances

- Requiert `latex-correct >= 0.4.10` (streaming `on_chunk`,
  `active_providers`).

## [0.11.3] — 2026-06-09

### Corrigé

- **`__version__` lu depuis les métadonnées du paquet** (`importlib.metadata`)
  au lieu d'être codé en dur — il était resté figé à `0.9.0` et faussait
  `/api/health`. Source de vérité unique : `pyproject.toml`.
- **CI : `LATEX_CORRECT_TAG` corrigé `v0.3.1` → `v0.4.9`.** Le job clonait
  latex-correct au tag v0.3.1, qui ne satisfait plus `>=0.4.9` → `uv sync`
  échouait. Tags `v0.4.x` créés côté latex-correct.
- **Ajout de `scripts/ci.sh`** (miroir exact de `.gitlab-ci.yml`) pour
  valider en local avant push.

### Dépendances

- Requiert `latex-correct >= 0.4.9`.

## [0.11.2] — 2026-06-09

### Modifié

- Requiert `latex-correct >= 0.4.8` : l'audit TeXtidote sélectionne
  désormais automatiquement un JDK compatible si le Java par défaut est
  trop ancien. L'audit fonctionne donc depuis la GUI sans réglage manuel
  de `JAVA_HOME`.

## [0.11.1] — 2026-06-09

### Corrigé

- Requiert `latex-correct >= 0.4.7` : le parser d'audit TeXtidote a été
  corrigé après validation contre le vrai binaire (codes ANSI, format
  `Suggestions: [...] (offset) "contexte"`, garde-fou erreur Java). L'audit
  renvoyait sinon « 0 avertissement » à tort.

## [0.11.0] — 2026-06-09

Début du lot « analyses globales ». Première pièce : l'audit TeXtidote
document-level. Nécessite `latex-correct >= 0.4.6`.

### Ajouté

- **Audit TeXtidote** (page `/projects/:slug/audit`). Analyse le `.tex`
  **entier** (structure, style, grammaire propres au LaTeX) — le vrai usage
  de TeXtidote, à la différence d'un provider par paragraphe qui ne ferait
  que dupliquer LanguageTool.
  - Backend : route `GET /api/projects/{slug}/audit` (s'appuie sur
    `latex_correct.audit.run_textidote_audit`). Renvoie `available=false`
    proprement si le binaire TeXtidote n'est pas installé.
  - Frontend : page `AuditView` (lancement à la demande, liste des
    avertissements localisés L:C + suggestions, message d'install si absent),
    lien depuis la page projet.

### Corrigé

- Le tooltip de la case **Picky** affirmait à tort couvrir « a/à, ce/se » :
  vérifié, a/à est détecté sans picky et ce/se ne l'est pas du tout. Reformulé
  en « règles strictes supplémentaires : typographie, espaces, tournures ».

### Dépendances

- Requiert `latex-correct >= 0.4.6`.

## [0.10.0] — 2026-06-08

Lot « correction riche, partie 1 » du programme cap qualité pré-v1.0. La
GUI exploite enfin tout le moteur : modes LLM, reformulation, config Ollama,
passes successives et revue groupée. Nécessite `latex-correct >= 0.4.5`.

### Ajouté

- **C1 — Sélecteur de mode de correction** (orthographe / style léger /
  reformulation). Le WebSocket forçait jusqu'ici `orthographe` : impossible
  de déclencher le style LLM depuis l'interface. Paramètre `mode` validé
  côté serveur et propagé à la session (hérité aussi par `reload_source`).
- **C2 — Mode reformulation** exposé dans le sélecteur (moteur :
  `latex-correct 0.4.4`).
- **C3 — Configuration LLM dans la GUI** : champs modèle Ollama + URL
  serveur (params WS `llm_model` / `llm_base_url`), et **indicateur
  provider vivant/mort** via un nouveau message WebSocket `provider_status`
  (lu depuis `session.dead_providers`, moteur `latex-correct 0.4.5`).
- **C4a — Passes successives multi-mode** : enchaîne
  orthographe → style léger → reformulation. Séquenceur 100 % client —
  chaque passe est une session interactive dont le `done` déclenche la
  suivante, qui relit le fichier déjà corrigé. Composant `MultiPassPanel`
  (config des passes + avancement live).
- **C4b — Revue groupée par paragraphe** : la modale de révision regroupe
  les corrections par paragraphe avec accept/reject en masse (`✓ tout` /
  `✗ tout` par paragraphe).

### Dépendances

- Requiert `latex-correct >= 0.4.5`.

## [0.9.1] — 2026-06-08

Lot 2 de stabilisation (quick wins). Clôture les dernières frictions
légères avant le programme « cap qualité » pré-v1.0 (correction riche +
polish UI, voir ROADMAP).

### Ajouté

- **I1 — Snapshot Git en 1 clic** sur ProjectDetail.
  - Backend : `git_snapshot()` (`git add -A` + `git commit`, retourne le
    hash court ou `None` si l'arbre est propre) et route
    `POST /api/projects/{slug}/snapshot` (message `wip <date>` horodaté
    Europe/Paris par défaut, `status="clean"` si rien à committer).
  - Frontend : client `snapshotProject()`, composant `SnapshotButton`
    (mutation + invalidation de la query projet pour rafraîchir le badge
    Git) câblé dans la section Actions.

### Modifié

- **F6 — Cmd+Enter dans la modale de révision.** `ReviewModal` écoute
  désormais un raccourci global : Cmd+Enter (macOS) / Ctrl+Enter valide
  et applique les corrections, Échap ferme. Indice visuel `⌘↵` sur le
  bouton de validation.

### Dépendances

- Requiert `latex-correct >= 0.4.3` (F4 — filtre faux positifs picky).

## [0.9.0] — 2026-05-25

Lot 1 de stabilisation post-v0.8 : trois frictions critiques (F1, F2,
F3) levees + une feature majeure (compilation chapitre par chapitre).
Cycle de travail percute par deux crashs API 529 successifs ; reprise
manuelle a petit pas, chaque sous-feature livree dans un commit isole.

### Ajoute
- **F1 — Edition source pendant correction sans redemarrer**
  - Backend : message WebSocket `reload_source` dans `correct_ws.py`.
    Quand l'utilisateur sauvegarde le `.tex` pendant une session, le
    serveur flush ce qui a deja ete accepte (mode legacy), reconstruit
    `Project` + `CorrectionSession` sur le contenu disque avec les
    memes parametres (providers, picky, scope) et repond `reloaded`.
  - Frontend : `handleSaveSource` envoie `reload_source` au lieu de
    fermer la session. Le panneau de controles reste actif.
- **F2 — Badge providers connexes sur un paragraphe**
  - `CorrectionPane` accepte une prop `otherProviders: string[]`.
  - Quand plusieurs providers (LT + nspell) commentent le meme
    paragraphe en cascade, une ligne discrete `ⓘ Aussi sur ce
    paragraphe : LanguageTool, nspell` apparait sous le titre
    `provider — message`. Calcul cote `CorrectionView` en scannant
    l'historique des suggestions deja recues.
- **F3 — Compilation latexmk streamee en temps reel**
  - Backend : nouveau WebSocket
    `/api/projects/{slug}/compile/stream` qui pipe stdout/stderr
    latexmk ligne par ligne via `asyncio.create_subprocess_exec`. Si
    le client se deconnecte, le sous-processus est `kill()`.
  - Frontend : composant `CompileLogs.tsx` (autoscroll, badge de
    statut). `PdfPane` accepte une prop optionnelle `streamSlug` qui
    bascule le bouton 'Recompile' en mode streaming et affiche le
    panneau de logs sous le PDF. A la fin d'un stream reussi, le
    viewer PDF est rafraichi automatiquement.
- **Compilation chapitre par chapitre (nouveau)**
  - Nouveau module `bookai.chapter_compile` :
    `extract_preamble()` + `compile_chapter()` qui genere un fichier
    `__chapter_preview_<hash>.tex` a cote du `main.tex` (preserve les
    chemins relatifs des `\input`), avec le preambule du main + un
    seul chapitre, puis lance latexmk. Le wrapper est conserve entre
    appels pour reutiliser les .aux/.toc.
  - Nouvelle route HTTP `POST /api/projects/{slug}/compile-chapter`
    (body : `{chapter, tome?}`). Garde-fou anti path-traversal.
  - UI : bouton `📄 Preview ce chapitre` dans la barre du haut de
    `CorrectionView`. Au clic, compile via wrapper et affiche le PDF
    du chapitre a la place du PDF principal. Badge `Preview chapitre`
    + bouton `↩ PDF complet` pour revenir.

### Modifie
- `compile_ws.py` : `try/except/pass` remplace par
  `contextlib.suppress(Exception)` (regle ruff SIM105).
- `src/bookai/__init__.py` et `pyproject.toml` : version 0.9.0.
- `frontend/package.json` : version 0.9.0.

### Connu
- L'agent Lot 1 lance initialement a crashe sur API Anthropic 529 a
  deux reprises. Tout le travail a ete repris manuellement, ce qui
  explique les nombreux commits isoles (un par sous-feature) plutot
  qu'un commit unique v0.9.0.

## [0.8.0] — 2026-05-24

Edition de la bibliotheque partagee **`~/Mes_Livres/_shared/`** depuis
la GUI. Cette bibliotheque contient les styles LaTeX communs
(`livre-commun.sty`, `livre-couleur-template.sty`, `livre-voss.sty`),
la bibliographie partagee (`references.bib`) et les modeles editoriaux
(`modele_*.md`, `specification_*.md`). Jusqu'a present ces fichiers
n'etaient visibles que sur le disque ; ils sont desormais browsables
et editables depuis une page dediee, sans avoir a ouvrir un terminal
ou un editeur externe.

### Ajoute
- **Backend** : nouveau module `src/bookai/web/routes/shared.py`
  exposant 5 endpoints sous `/api/shared/...` :
  - `GET /files` : liste recursive des fichiers textuels supportes
    (extensions `.sty`, `.bib`, `.md`, `.txt`, `.tex`, `.cls`, `.cfg`,
    `.toml`, `.yaml`, `.yml`). Retourne `[]` si `_shared/` est absent.
  - `GET /files/{path}/raw` : lecture UTF-8 d'un fichier.
  - `PUT /files/{path}/raw` : ecriture atomique (write `.tmp` puis
    rename) avec validation d'extension.
  - `POST /files` : creation d'un nouveau fichier (409 si conflit).
  - `DELETE /files/{path}` : suppression.

  Toutes les routes partagent un garde-fou `_resolve_file()` contre
  les path-traversal (`..` refuse via `Path.relative_to()`).
- **Frontend** : nouvelle page `SharedLibrary.tsx` accessible via
  `/shared`, avec un layout sidebar + main inspire de `DocsView` :
  - sidebar : fichiers groupes par categorie (Styles LaTeX,
    Bibliographies, Modeles Markdown, Snippets TeX, Configs, Autres) ;
  - main : rendu Markdown pour `.md`, `<pre>` pour les autres, mode
    edition par textarea pleine page avec sauvegarde atomique ;
  - actions : creer un nouveau fichier (via `prompt`), supprimer
    (avec confirmation).
- **Frontend** : 5 fonctions API dans `lib/api.ts`
  (`fetchSharedFiles`, `fetchSharedFileRaw`, `writeSharedFileRaw`,
  `createSharedFile`, `deleteSharedFile`) + hook
  `useSharedFiles` (TanStack Query).
- **Frontend** : bouton "Bibliotheque _shared" sur le Dashboard, a
  cote de "Nouveau projet".
- **Tests** : `tests/unit/test_web_shared.py` (10 tests) couvrant le
  scan, la lecture, l'ecriture, le rejet d'extension, la creation,
  les conflits, la suppression et le path-traversal.

## [0.7.0] — 2026-05-24

Création de projet bookai **depuis la GUI** via un système de templates
configurables. Plus besoin de quitter le navigateur ni de lancer
`bookai init` dans un terminal : depuis le dashboard, on choisit un
template (mono-livre, livre complet, collection multi-tomes, fascicule
pédagogique, vide), on règle les paramètres, et le projet est créé sur
disque sous `~/Mes_Livres/<slug>/`.

### Ajouté
- **Backend** : nouveau module `src/bookai/templates/registry.py` qui
  expose un registre `TEMPLATES` typé (`Template`, `TemplateParam`)
  avec 5 templates :
  - `mono-livre` : `sources/main.tex` simple (article LaTeX).
  - `livre-complet` : `\frontmatter` / `\mainmatter` / `\backmatter` +
    `\tableofcontents` + préambule riche (graphicx, amsmath, hyperref).
  - `collection` : N tomes (`tome-1`, …, `tome-N`) avec sous-dossiers
    `chapitres/`, `figures/`, `frontmatter/`, `backmatter/`, `annexes/`
    et `chapitres/chapitre-01.tex` pré-créé. N borné à [2, 20].
  - `fascicule-pedago` : livre + sous-dossiers `cm/`, `td/`, `tp/`.
  - `vide` : juste `book.toml` + `README.md`.
  Chaque template définit ses paramètres (`name`, `language`,
  `git_init`, et `n_tomes` pour la collection). Le fichier `book.toml`
  est généré directement, ce qui permet de gérer la clé `volumes` et
  les variantes `single-book` / `collection`.
- **Backend** : nouvelle route `src/bookai/web/routes/templates.py` :
  - `GET /api/templates` → liste les templates avec leur schéma de
    paramètres (utilisable pour générer dynamiquement un formulaire UI).
  - `POST /api/projects/create` → crée le projet sur disque. Valide le
    slug (`[a-z0-9_-]+` → 400), refuse si le répertoire existe déjà
    (409), refuse les templates inconnus (404), nettoie en cas d'échec
    de la génération (500).
- **Frontend** : nouvelle page `pages/CreateProject.tsx` accessible via
  `/new`. UI auto-générée à partir du schéma des paramètres du template
  sélectionné (radio, text, number, select, checkbox). Auto-dérive le
  slug depuis le nom (slugification). Invalide le cache TanStack
  `['projects']` après création et navigue vers le détail du projet.
- **Frontend** : bouton **« 🆕 Nouveau projet »** ajouté en haut du
  Dashboard (visible dans les deux états : liste vide et liste pleine).
- **Tests** : `tests/unit/test_web_templates.py` (6 tests) couvre la
  liste des templates, la création mono-livre, la création collection
  (3 tomes), les erreurs de slug invalide, de conflit, et de template
  inconnu.

### Modifié
- `src/bookai/web/server.py` : version FastAPI bumpée à `0.7.0`,
  inclut le nouveau router `templates`.
- `frontend/src/App.tsx` : route `/new` ajoutée (lazy-loaded).
- `frontend/src/lib/api.ts` : ajout des types `TemplateInfo`,
  `TemplateParamInfo`, `CreateProjectRequest`, `CreateProjectResponse`
  et des helpers `fetchTemplates`, `createProject`.

### Versions
- Bump `0.6.0` → `0.7.0` (pyproject, `__init__`, `server.py`,
  `frontend/package.json`).

## [0.6.0] — 2026-05-24

Page **Docs** par projet : navigation et visualisation des fichiers
Markdown (CLAUDE.md, prompts/, specs/, plans/, editorial/, memory/,
architecture/, README.md…), avec rendu Markdown propre et édition.

### Ajouté
- **Backend** : nouvelle route `GET /api/projects/{slug}/md-files`
  (modèle `routes/files.py:list_md_files`) qui liste tous les `.md` du
  projet récursivement. Filtre les répertoires `build/`,
  `node_modules/`, `.git/`, `.venv/`, `.latex-correct/`, `dist/` et
  tout répertoire caché. Réutilise les modèles `TexFileInfo` /
  `TexFilesResponse` pour éviter la duplication.
- **Frontend** : nouvelle page `DocsView` (`pages/DocsView.tsx`)
  accessible via `/projects/:slug/docs`. Layout sidebar gauche +
  zone principale. La sidebar groupe les `.md` par sous-dossier
  (`(racine)`, `specs/`, `prompts/`, etc.) avec auto-sélection
  prioritaire de `README.md` ou `CLAUDE.md`. La zone principale rend
  le Markdown avec `react-markdown` + `remark-gfm` (tables, tâches)
  + `rehype-highlight` (coloration syntaxique via `highlight.js` et
  thème `github.css`). Bouton **Éditer** qui bascule en textarea
  pleine hauteur ; bouton **Sauvegarder** (PUT atomique via
  l'endpoint `files/{path}/raw` existant) et **Annuler**.
- **Frontend** : hook `useMdFiles` (`hooks/useMdFiles.ts`) +
  `fetchMdFiles` dans `lib/api.ts` (TanStack Query, key
  `['md-files', slug, dir]`).
- **Frontend** : lien **📚 Documentation** dans la colonne Actions
  de `ProjectDetail`.
- **Style** : activation du plugin `@tailwindcss/typography` via
  `@plugin` (Tailwind 4) dans `index.css` pour le rendu `prose` des
  h1/h2/p/ul/code/blockquote dans la zone Markdown.
- **Dépendances frontend** : `react-markdown@^10`, `remark-gfm@^4`,
  `rehype-highlight@^7`, `highlight.js@^11`,
  `@tailwindcss/typography@^0.5`.

### Tests
- `tests/unit/test_web_files.py` : 2 tests pour `/md-files`
  (listage récursif avec exclusion de `build/`, 404 si projet
  inconnu).

## [0.5.4] — 2026-05-24

Modale de révision des corrections avant écriture (passage à un modèle
batch côté correction interactive).

### Ajouté
- **Backend** : le WebSocket `/correct` passe à un modèle **batch**. Au
  lieu d'appeler `session.accept()` immédiatement à chaque décision
  client, le serveur indexe les `SuggestionWithContext` envoyés
  (`swc_by_session_id`) et accepte deux nouveaux messages :
  - `{type: "decision", session_id, decision: "accept"|"reject"|"ignore",
    index?, text?}` : décision provisoire mémorisée sans application.
  - `{type: "apply_batch", decisions: [...]}` : liste finale des
    décisions (avec `action: "accept"|"reject"|"skip"`, `index`,
    `custom_text`). Le serveur appelle alors `accept`/`reject` pour
    chaque entrée puis `session.apply()`.
  En fin d'itération, le serveur envoie `{type: "await_batch", counts}`
  et attend l'`apply_batch` (ou un `quit` pour abandonner).
- **Frontend** : nouveau composant `ReviewModal.tsx` qui affiche toutes
  les corrections acceptées dans la session. Pour chaque entrée :
  case à cocher activer/désactiver, champ texte éditable (replacement
  custom), boutons pour basculer entre les autres suggestions du
  provider, badges « Tout activer / Tout désactiver ». Le bouton
  « 💾 Valider et appliquer (N) » envoie le batch final.
- **Frontend** : nouveau bouton **« 📋 Réviser et appliquer (N) »** dans
  `CorrectionControls`, remplace l'ancien « 💾 Sauver maintenant ».
  Visible uniquement quand des accepts sont en attente.
- **Frontend** : ouverture **automatique** de la modale lorsque la
  session atteint sa fin naturelle (réception d'`await_batch` avec au
  moins une correction en attente). Si aucune correction acceptée,
  envoi automatique d'un `apply_batch` vide pour clore proprement.
- **Types** : nouveaux messages `DecisionMsg`, `ApplyBatchMsg` et
  serveur `await_batch` dans `frontend/src/lib/ws.ts`. Le
  `SuggestionState` côté frontend stocke désormais le `session_id`.

### Changé
- **Frontend** : `CorrectionView.sendDecision` n'envoie plus
  `accept`/`reject`/`ignore` directs mais le nouveau message
  `decision`. Chaque accept (y compris édition manuelle) est ajouté à
  `pendingDecisions[]` côté React et reste révisable jusqu'à la
  validation.
- **Frontend** : à la réception de `done`, le source est rechargé
  depuis le disque si au moins une correction a été écrite.
- Bump version `0.5.3` → `0.5.4` (pyproject + `src/bookai/__init__.py`
  + `frontend/package.json` + `FastAPI(version=…)`).

### Compatibilité
- Le backend continue d'accepter les anciens messages `accept`,
  `reject`, `ignore`, `edit` et `save_now` (mode legacy). Dans ce
  mode, `session.accept()` est appelé immédiatement et `apply()` est
  flushé à la fin d'itération comme en v0.5.3. Cette compatibilité
  garantit que tous les tests existants passent sans modification.

## [0.5.3] — 2026-05-24

Trois améliorations de la vue de correction interactive :
sauvegarde mid-session, édition du source pendant correction,
éditeur visuel des décisions persistées.

### Ajouté
- **Backend** : le WebSocket `/correct` accepte un nouveau message
  client `{type: "save_now"}`. Le serveur flush les corrections déjà
  acceptées vers le fichier source (`session.apply`), envoie un
  message `{type: "saved", applied, accepted_so_far}` puis ferme la
  session (le snapshot interne est devenu obsolète après écriture).
- **Backend** : nouvelles routes `GET /api/projects/{slug}/decisions`
  et `PUT /api/projects/{slug}/decisions` pour lire et remplacer le
  contenu de `.latex-correct/decisions.json` (`ignored` +
  `accepted_terms`). Réponse typée par `DecisionsResponse`. Écriture
  atomique via fichier `.tmp` + rename.
- **Frontend** : nouveau bouton **« 💾 Sauver maintenant »** dans
  `CorrectionControls`, visible uniquement en mode `interactive`.
  Envoie `save_now` au serveur. Après réception de `saved`, le source
  est rechargé depuis le disque et un message de statut invite à
  relancer la correction.
- **Frontend** : nouvelle page `/projects/{slug}/decisions`
  (`DecisionsEditor.tsx`) qui affiche les suggestions rejetées et les
  termes acceptés mémorisés dans `decisions.json`. Permet de
  supprimer ligne par ligne et d'ajouter manuellement des termes
  acceptés, puis sauvegarde via `PUT`. Accessible depuis le panneau
  Actions de `ProjectDetail` (« ⚙ Décisions persistées »).

### Changé
- **Frontend** : le `SourcePane` est désormais toujours éditable
  (avant : `editable={!running}`). Un nouveau prop `sessionRunning`
  affiche un warning « Sauvegarder pendant une correction =
  redemarrer la session » lorsqu'une édition manuelle est en cours
  pendant une session WS active. `handleSaveSource` envoie
  automatiquement `quit` au WS après sauvegarde et met à jour le
  statut pour inviter à relancer.
- Bump version `0.5.2` → `0.5.3` (pyproject + `src/bookai/__init__.py`
  + `frontend/package.json` + `FastAPI(version=…)`).

### Tests
- 4 nouveaux tests dans `tests/unit/test_web_projects.py` pour les
  routes `GET/PUT /decisions` : 404 projet inexistant, GET vide,
  GET avec contenu, PUT round-trip (sur disque + via GET).

## [0.5.2] — 2026-05-24

Trois améliorations UX de la vue de correction interactive : pre-scan,
soulignement des suggestions dans le source, réinitialisation des rejets.

### Ajouté
- **Backend** : nouvelle route `DELETE /api/projects/{slug}/decisions`
  qui supprime le fichier `.latex-correct/decisions.json` du projet.
  Renvoie `{status: "ok", bytes_removed: N}` après suppression, ou
  `{status: "no-op"}` si le fichier n'existait pas. 404 si le projet
  est introuvable. Permet à l'utilisateur de re-proposer les
  suggestions précédemment rejetées.
- **Backend** : le WebSocket `/correct` accepte un nouveau query param
  `prescan: bool` (défaut `false`). En mode pre-scan, le serveur envoie
  toutes les suggestions sans attendre de décision client (pas de
  `receive_json` après chaque suggestion). Aucune correction n'est
  appliquée (`accepted = 0`). Le message `ready` contient désormais
  un champ `prescan: bool` pour information.
- **Frontend** : nouveau bouton **« 🔍 Analyse seule »** dans
  `CorrectionControls`, à côté de « Lancer la correction ». Lance une
  session WebSocket en mode `prescan` : le panneau central reste
  passif (badge « scan en cours »), les suggestions s'accumulent en
  `pending` dans l'historique, et la `SourceMinimap` se peuple
  progressivement. À la fin, l'utilisateur voit l'ensemble des fautes
  détectées et peut lancer une session interactive pour les traiter.
- **Frontend** : nouveau bouton **« 🗑 Oublier les rejets »** dans
  `CorrectionControls`. Confirmation `window.confirm` puis appel à
  `DELETE /api/projects/{slug}/decisions`. Status affiché dans la
  barre de statut.
- **Frontend** : `SourcePane` accepte un nouveau prop `allSuggestions:
  SuggestionMark[]`. Chaque ligne du source contenant une suggestion
  reçoit une bordure gauche colorée selon la décision (`pending`
  jaune, `reject` orange, `accept` vert, `ignore` gris). Les lignes
  des suggestions `pending` ont en plus un soulignement pointillé
  jaune. Le clic sur une ligne avec suggestion saute en lecture seule
  sur l'item d'historique correspondant (via le callback
  `onSuggestionClick`).

### Changé
- `CorrectionControls.running` passe de `boolean` à un nouveau type
  `RunningMode = false | 'interactive' | 'prescan'` pour distinguer
  les deux modes de session. Les contrôles sont désactivés tant
  qu'une session (quelconque) est active. Le bouton « Arrêter »
  affiche « Arrêter l'analyse » en mode prescan.
- Bump version `0.5.1` → `0.5.2` (pyproject + `src/bookai/__init__.py`
  + `frontend/package.json` + `FastAPI(version=…)`).

### Tests
- 3 nouveaux tests `tests/unit/test_web_projects.py` :
  - DELETE sur projet inexistant → 404
  - DELETE sans `decisions.json` → 200 `no-op`
  - DELETE avec fichier présent → 200 `ok` + fichier supprimé

## [0.5.1] — 2026-05-23

Améliorations UX de la vue de correction interactive (4 lots indépendants).

### Ajouté
- **Frontend (lot 1)** : raccourcis clavier globaux dans `CorrectionView`
  pendant qu'une suggestion est affichée. `a` accepte la suggestion par
  défaut, `1`-`9` accepte la Nème suggestion, `r` rejette (mémorisé),
  `i` ignore, `q` quitte la session. Les frappes sont ignorées si le
  focus est dans un `<input>` ou `<textarea>`, ou si une touche
  modificatrice (`Cmd`/`Ctrl`/`Alt`) est enfoncée. Légende discrète
  affichée dans `CorrectionPane`.
- **Frontend (lot 2)** : navigation manuelle dans l'historique des
  suggestions. `CorrectionView` garde un `HistoryItem[]` local avec la
  décision prise pour chaque suggestion (`pending` / `accept` / `reject`
  / `ignore`). Boutons « ← Précédent » / « Suivant → » dans
  `CorrectionPane`. En mode historique (lecture seule), les boutons
  d'action sont grisés et un badge « Lecture seule, décision : X »
  s'affiche. En mode live, « Suivant » équivaut à `ignore` (avance dans
  le flux WebSocket). Le `SourcePane` suit l'item affiché.
- **Frontend (lot 3)** : nouveau composant `SourceMinimap` — bande
  verticale de 3px collée au `SourcePane` avec une marque colorée par
  suggestion (rouge=pending, vert=accept, orange=reject, gris=ignore).
  Le clic sur une marque saute en lecture seule sur l'item d'historique
  correspondant ; la marque active reçoit un anneau bleu.
- **Frontend (lot 4)** : option « Recompile auto après N corrections
  acceptées » dans `CorrectionControls` (checkbox + sélecteur 1-100,
  défaut 10). `CorrectionView` compte les `accept` et déclenche
  `handleRecompile` quand le seuil est atteint, puis reset. Badge
  discret `↻ Auto-recompile X/N` dans le header de `CorrectionPane`
  pendant la session.

### Changé
- Bump version `0.5.0` → `0.5.1` (pyproject + `src/bookai/__init__.py`
  + `frontend/package.json` + `FastAPI(version=…)`).

### Notes
- Aucun changement backend : le WebSocket de correction reste
  séquentiel forward-only ; la navigation « ← Précédent » est
  uniquement en lecture seule côté frontend.

## [0.5.0] — 2026-05-23

Refonte UX majeure de la vue de correction interactive.

### Ajouté
- **Backend** : nouvelle route `PUT /api/projects/{slug}/files/{path:path}/raw`
  pour l'édition manuelle d'un fichier texte du projet. Écriture atomique
  (`.tmp` puis `rename`), restriction aux extensions `.tex/.md/.txt/.bib`,
  garde-fou path traversal.
- **Backend** : le WebSocket `/correct` accepte deux nouveaux query params
  `start_paragraph` et `end_paragraph` (-1 = jusqu'au bout). Le serveur
  filtre les suggestions hors-plage et enrichit le message `ready` avec
  `total_paragraphs` et `scope`.
- **Frontend** : nouveau composant `CorrectionControls` (cases à cocher
  providers `languagetool / macos / local-llm`, toggle `picky`, sélecteur
  de scope `tout / plage de paragraphes`, boutons « Lancer » / « Arrêter »).
- **Frontend** : `SourcePane` devient un éditeur — bouton « Éditer » qui
  bascule en `<textarea>`, indicateurs « modifié » / nb de lignes, boutons
  « Sauvegarder » / « Annuler », édition désactivée pendant une correction
  en cours.
- **Frontend** : `CorrectionView` ne démarre plus le WebSocket
  automatiquement à l'ouverture : l'utilisateur configure ses options
  puis clique « Lancer la correction ».
- **API client** : `writeFileRaw(slug, path, content)` dans `lib/api.ts`.
- **WS client** : `buildCorrectWsUrl` accepte `startParagraph` et
  `endParagraph`.
- 3 tests unitaires supplémentaires pour `PUT /files/.../raw` (succès,
  extension refusée, traversal refusé).

### Changé
- Bump version `0.4.1` → `0.5.0` (refonte UX, breaking côté workflow
  utilisateur : la correction ne démarre plus automatiquement).

## [0.4.1] — 2026-05-23

### Ajouté
- **Backend** : nouvelle route `GET /api/projects/{slug}/files/{path:path}/raw`
  qui retourne le contenu brut UTF-8 d'un fichier texte du projet (avec garde-fou
  contre le path traversal).
- **Backend** : nouvelle route `GET /api/projects/{slug}/pdf?path=...` qui sert
  un PDF compilé du projet (`media_type=application/pdf`).
- **Backend** : WebSocket `WS /api/projects/{slug}/correct?file=...&providers=...&picky=...`
  qui pilote une session interactive `latex_correct.CorrectionSession` :
  message `ready` puis flux `suggestion` ↔ `accept|reject|ignore|edit|quit`,
  message final `done` avec les stats (accepted/rejected/ignored/applied).
  L'édition manuelle valide la conservation des tokens LaTeX protégés.
- **Frontend (lot B3)** : page `/projects/:slug/correct?file=...` en
  3 panneaux (`SourcePane` source LaTeX avec scroll auto sur la ligne courante,
  `CorrectionPane` avec boutons numérotés des suggestions + édition manuelle,
  `PdfPane` avec rechargement après recompile). Connexion via `WebSocket` du
  navigateur, proxy Vite étendu avec `ws: true`.
- **Frontend** : `frontend/src/lib/ws.ts` (types `ServerMsg`/`ClientMsg` et
  helper `buildCorrectWsUrl`), helpers `fileRawUrl`/`pdfUrl`/`fetchFileRaw`
  ajoutés à `frontend/src/lib/api.ts`.
- **Frontend** : bouton « Corriger {main} » sur la page `ProjectDetail`
  pointant vers la nouvelle vue.
- 7 tests unitaires supplémentaires (`test_web_files.py`) couvrant à 100 %
  la nouvelle route `files.py` (raw, traversal refusé, pdf, mauvais type,
  fichier absent, projet absent, pdf absent).

### Modifié
- Bump version Python `0.4.0` → `0.4.1`, frontend `0.4.0` → `0.4.1`.
- `vite.config.ts` : `proxy./api.ws = true` pour proxifier le WebSocket
  vers le backend FastAPI.
- `FastAPI(version=...)` passé à `0.4.1`.

### Notes
- Couverture backend globale : 74 % (98 tests). Le WebSocket lui-même
  est validé par vérification e2e manuelle (test `wscat`-style en Python) ;
  les tests WS automatisés sont reportés ultérieurement.

## [0.4.0] — 2026-05-23

### Ajouté
- **Backend FastAPI** pour GUI navigateur (lot A de la refonte GUI en 3 lots).
  Nouveau module `bookai.web` :
  - `web/server.py` : factory `create_app()` FastAPI avec CORS configuré pour Vite (port 5175).
  - `web/settings.py` : dataclass `WebSettings` (host, port=8030, books_root, cors_origins).
  - `web/scanner.py` : `list_projects()` et `get_project_detail()` parcourant `~/Mes_Livres/`
    (ignore `_shared` et dossiers cachés).
  - `web/models.py` : modèles Pydantic v2 (`HealthResponse`, `ProjectSummary`, `ProjectDetail`,
    `VolumeInfo`, `GitInfo`, `CompileInfo`, `CompileRequest`, `CompileResponse`).
  - `web/routes/health.py` : `GET /api/health` (versions bookai + latex-correct).
  - `web/routes/projects.py` : `GET /api/projects` (liste), `GET /api/projects/{slug}` (détail).
  - `web/routes/compile.py` : `POST /api/projects/{slug}/compile` (latexmk, gère `--tome` pour multi-volume).
- Nouvelle commande CLI : `bookai serve [--host --port --root --reload]`.
  Lance uvicorn sur 127.0.0.1:8030 par défaut. Documentation OpenAPI auto-générée sur `/docs`.
- 7 tests unitaires supplémentaires (`test_web_health.py` + `test_web_projects.py`), TestClient
  FastAPI, fixtures `tmp_path` (pas d'I/O sur `~/Mes_Livres`).

### Modifié
- Bump version `0.3.3` → `0.4.0` (feature majeure : nouvelle API HTTP).
- Dépendances ajoutées : `fastapi>=0.110`, `uvicorn[standard]>=0.27`, `websockets>=12.0`
  (websockets en place dès maintenant pour le lot C : correction interactive).
- Dev deps : `httpx>=0.27` (requis par `fastapi.testclient.TestClient`).

### Notes
- Le frontend React (lot B) arrivera dans le répertoire `frontend/` (à venir).
- Le WebSocket de correction interactive (lot C) utilisera `websockets` déjà installé.

## [0.3.3] — 2026-05-23

### Ajouté
- `bookai correct --picky` : propage l'option `--picky` à
  `CorrectionSession` (latex-correct >= 0.4.1). Active le mode strict
  de LanguageTool (détection `a` → `à`, `ce` → `se`, accord de
  participes, etc.).

### Modifié
- Dépendance `latex-correct>=0.4.1,<1.0` (était `>=0.3.1`).

## [0.3.0] — 2026-05-23

### Ajouté
- `bookai analyze terminology` : analyse heuristique de cohérence terminologique
  (sans LLM). Détecte les variations de casse (`QAM`/`qam`/`Qam`) et les
  acronymes utilisés sans expansion plausible à proximité. Options : `--tome`,
  `--min-count`, `--top`, `--output rapport.md`.
- Module `bookai.analyze` : `analyze_terminology()`, `collect_text_from_project()`,
  `TerminologyReport`. Utilise l'API latex-correct (`collect_paragraphs`) pour
  extraire le texte naturel, avec fallback regex naïf si indisponible.
- 22 tests unitaires supplémentaires (`test_analyze.py` + `test_analyze_cmd.py`).

### Limitations connues
- `bookai analyze references` est reporté en v0.4.
- L'heuristique d'expansion d'acronyme est volontairement conservatrice :
  sur un texte technique riche (livre Radio, 1250 lignes), elle signale comme
  "potentiellement non définis" la plupart des acronymes du domaine (GPS, FM,
  GSM, etc.) — l'auteur peut filtrer via une allowlist dans une version future.

## [0.2.0] — 2026-05-22

### Ajouté
- `bookai check-clean` : vérifie que le dépôt Git courant est propre (exit 0 propre, 4 dirty).
- `bookai snapshot <message>` : crée un commit `git add -A && git commit -m` (sécurité pré-IA).
- `bookai sync-config` : génère `latex-correct.toml` depuis `book.toml` (dérivation unidirectionnelle).
- `bookai reformulate <file> --paragraph N --model M` : délégation à `latex-correct reformulate`.

### Modifié
- `bookai correct` : utilise désormais l'API Python publique de latex-correct (`Project`,
  `CorrectionSession`, `run_interactive_fix_loop`, `InteractiveOptions`, `InteractiveStats`)
  au lieu d'un subprocess. Supporte `--backup` et `--dry-run`. Lit `book.toml` pour la langue,
  auto-détecte `latex-correct.toml` et résout l'allowlist.
- Dépendance : `latex-correct >= 0.3.1` (nécessaire pour `run_interactive_fix_loop`).
- CI GitLab réactivée : clone `latex-correct` (`v0.3.1`) comme sibling via `CI_JOB_TOKEN`,
  jobs `lint` / `test:py312` / `test:py313` désormais bloquants (plus de `when: manual`).
- mypy : `latex_correct` est marqué `ignore_missing_imports` (pas de `py.typed` côté
  latex-correct pour l'instant).

### Supprimé
- `src/bookai/correct_runner.py` (remplacé par l'API).

### Limitations connues
- `bookai reformulate` délègue toujours via subprocess (latex-correct n'expose pas encore
  d'API publique pour reformulate ; à refactoriser en v0.3+).
- Pas de Windows.
- Pas de TUI.

## [0.1.0] — 2026-05-22

### Ajouté
- Scaffold projet Python 3.12+ basé sur `uv`, `hatchling`.
- Configuration Ruff (target py312, line-length 120), mypy strict, pytest+cov.
- 5 commandes CLI : `init`, `status`, `compile`, `correct`, `open pdf`.
- Modèles Pydantic v2 pour `book.toml`.
- Templates de génération de projet (arborescence 14+ répertoires).
- Hiérarchie d'exceptions custom (`BookaiError`, `ConfigError`, ...).
- Intégration avec `latex-correct` v0.2.0 (via subprocess en v0.1, refactor API en v0.2).
- Tests unitaires + e2e avec mocks complets.
- CI GitLab désactivée en v0.1 (réactivation v0.2 quand latex-correct sera installable proprement).
- README, ROADMAP.

### Limitations connues
- `bookai correct` utilise subprocess vers `latex-correct fix` (exception documentée).
- CI GitLab désactivée.
- Pas de Windows.
- Pas de TUI.
