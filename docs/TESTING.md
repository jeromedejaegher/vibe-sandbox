# Testing

Ce que les tests supposent et que les docstrings ne montrent pas. Commandes et emplacement des tests : `README.md` › Utilisation. Aucune couverture ne mesure `vibe-sandbox.sh` : un pourcentage de couverture des tests ne dirait rien du lanceur.

## Shared Mocks

- **Binaires stubs nommés par une variable d'environnement** : `vibe-sandbox.sh` est testé par ses surcharges d'environnement, jamais en l'éditant : `DOCKER`, `UNAME` (`Linux` ou `MINGW64_NT...`), `VIBE` (imprime une version), `CYGPATH`, `SCREEN` (journalise ses appels), `VIBE_SANDBOX_CMD` (la commande lancée dans le conteneur, `vibe` par défaut), `VIBE_SANDBOX_HOME` pour son home, `VIBE_SANDBOX_PROTECTED` pour les dépôts protégés, `VIBE_SANDBOX_IN_SCREEN=1` (saute l'étape screen) et `VIBE_SANDBOX_NO_SCREEN=1` (force le direct). Le stub imprime ses arguments, ce que le test vérifie (`tests/test_vibe_sandbox.py`).
- **Le monde factice** (`Sandbox` dans `tests/test_vibe_sandbox.py`) : le dépôt du lanceur, un dépôt ordinaire, un dépôt cible, un HOME, un Vibe home de l'hôte (`~/.vibe` avec `agents/`, `prompts/`, `config.toml` et `skills/`) et un home de sandbox, avec des dépôts extras, un worktree, un sous-module et un écrivain de `.vibe`. Le harnais est absent par défaut ; une variante en ajoute un pour les cas `harness=`. La copie du lanceur tourne contre lui avec les stubs ci-dessus.

## Test Scenarios

- **Refus** : le dépôt du lanceur, ses ancêtres et sous-dossiers, un dépôt listé dans `VIBE_SANDBOX_PROTECTED` (un ou plusieurs, séparés par `:`), `$HOME`, `/`, un dossier qui n'est pas un dépôt git, et les mêmes chemins pour chaque dépôt listé, `harness=` et `vibe_home=` ; doublon ou imbrication de deux montages ; dépôt listé chevauchant le harnais, la Vibe home ou la sandbox home.
- **Un dépôt ordinaire n'est pas refusé par défaut** : il se lance, avec l'avertissement `.env` quand il en a un.
- **Monde sans harnais** : `~/.vibe` seul lance la sandbox ; les skills, l'`AGENTS.md` et les prompts viennent du Vibe home de l'hôte ; aucun montage `/opt/harness`, aucune substitution de `{{OPENCODE_HARNESS_ROOT}}`.
- **Chemins** : `HOME` et `VIBE_HOME` valent ceux de l'hôte, la Sandbox home est montée à `$HOME/.vibe`, `agents` à `$HOME/.vibe/agents`, et aucun montage `config.toml`.
- **Copie de `config.toml`** : le fichier de la Sandbox home est créé une fois, au premier lancement, avec `default_agent` pris dans `default_agent=` de `<name>.vibe` (défaut `auto-approve`), garde les `skill_paths` et l'allowlist de l'hôte, et reste écrivable ; un fichier existant non vide est laissé tel quel, même sans `default_agent`, tandis qu'un fichier vide est remplacé ; une ligne `default_agent` indentée de l'hôte n'est pas dupliquée, et `default_agent=` refuse un nom invalide.
- **Arbre des skills** : `skills/code/<skill>/SKILL.md` et `skills/tool-expert/<skill>/SKILL.md` sont copiés tels quels ; `agents/` est pré-créé avec l'UID/GID de l'utilisateur.
- **Avertissements** : fichiers non suivis du dépôt principal et de chaque `rw-repo=` (sans suggestion d'action) ; `credential.helper` et URL de remote avec un secret dans `.git/config` ; `.env` d'un dépôt monté ; aucun ne bloque le lancement.
- **Worktree et sous-module** : acceptés, listés ou comme dépôt principal, sans contrôle de gitdir ; la protection `.git` ne couvre que le chemin direct.
- **`<name>.vibe`** : clé inconnue, chemin inexistant, `data=` refusé avec message de migration, `rw-repo=` absent ou sans le principal, nom nu, listes non expansées, montages RO/RW et protection `.git` des extras, worktree dedans/dehors, sous-module, listes et avertissements `.env` au démarrage, `.vibe` plus récent que le conteneur, `harness=`/`vibe_home=`/`default_agent=` surchargés, `~` étendu, valeurs rognées.
- **Screen** : rattachement quand la session existe (même sans conteneur), création quand elle manque, refus affichés avant screen, nom de session comparé littéralement, échec dans screen qui attend Entrée, conteneur sans session refusé, `--upgrade` rattaché avec avertissement, repli direct sans tty ou sans screen.
- **Copies** : aucun jeton `{{OPENCODE_HARNESS_ROOT}}` ni chemin de l'hôte dans les copies régénérées quand un harnais est configuré, sources liées copiées et non suivies, fichiers de harnais en lecture seule substitués, une session en cours laisse les copies intactes.
- **`install.sh`** (`tests/test_install.py`, HOME temporaire) : `~/.bashrc` créé avec l'alias, relance idempotente, ancien alias `vibe-sandbox` remplacé.
- **docker build et run** : la version de Vibe passée, le contexte de build, les arguments de run (Linux et Git Bash), l'identité git, `--upgrade`, le choix `-i`/`-it`.

## Never Mock

- **La Vibe sandbox** : la suite live (`VIBE_SANDBOX_LIVE=1`, `README.md` › Utilisation ; Docker requis, sautée sinon) lance le vrai conteneur avec des commandes à la place de `vibe` pour prouver les fichiers `.git` en lecture seule (dont le `.git/config.worktree` d'un `rw-repo=`), les montages extras, l'hôte caché, le volume venv et le cycle screen réel (sauté sans screen) ; elle lance aussi `vibe -p "List the names of the skills..."` pour prouver la découverte des skills de `~/.vibe/skills`, vérifie que `git push` échoue, et que `~/.vibe-sandbox/agents` et `config.toml` appartiennent à l'utilisateur. Le `DOCKER` stub des tests hors ligne ne montre que ce que le lanceur passe, jamais que la sandbox tient.
