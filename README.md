# vibe-sandbox

Lance Mistral Vibe dans un conteneur durci, où seul le dépôt sur lequel l'agent travaille est accessible en écriture. Le reste de l'hôte est hors de portée ; le réseau est ouvert. Termes : `docs/CONTEXT.md` ; structure et modèle de risque : `docs/ARCHITECTURE.md`.

## Installation

Prérequis : Docker, `uv` pour les tests, et Vibe sur l'hôte (seulement pour donner sa version à l'image ; sans lui, la dernière).

```bash
uv sync
./install.sh   # ajoute l'alias vibe-sandbox à ~/.bashrc (relancer sans risque : l'alias est remplacé, jamais dupliqué)
```

Ensuite, `vibe-sandbox` remplace `./vibe-sandbox.sh` dans les commandes ci-dessous.

## Utilisation

```bash
./vibe-sandbox.sh <dépôt> [arguments de Vibe...]
./vibe-sandbox.sh --upgrade <dépôt>   # reconstruit l'image sans cache
```

Le conteneur s'appelle `vibe-<name>` ; un second lancement sur le même dépôt est refusé. Les arguments après le chemin vont à Vibe.

- **Session screen** : avec `screen` et un terminal, le lanceur s'exécute dans une session screen `vibe-<name>`. Une déconnexion SSH la détache ; relancer la même commande s'y rattache sans nouveau conteneur (`--upgrade` aussi, avec un avertissement). Un double ctrl+c quitte Vibe : le conteneur est supprimé et la session se termine. Détachement manuel : ctrl-a d (l'échappement est celui de screen, ctrl-a). Les refus et erreurs de configuration s'affichent dans votre terminal, avant screen ; un échec dans screen garde la fenêtre jusqu'à Entrée. Un conteneur sans session screen est refusé avec la commande `docker rm -f vibe-<name>` à lancer. Sans `screen` ou sans terminal, le lanceur s'exécute directement avec un avertissement ; `VIBE_SANDBOX_NO_SCREEN=1` force ce mode.

- **Clé, une fois** : `MISTRAL_API_KEY=<clé>` dans `~/.vibe-sandbox/.env` (mode 600). La clé de l'hôte est dans le keyring de l'OS, que le conteneur ne voit pas ; le lanceur refuse de démarrer sans ce fichier. L'agent peut la lire.
- **Vibe home de l'hôte** : la sandbox prend son Vibe home dans le `~/.vibe` de l'hôte — skills, agents, prompts, `config.toml` et `AGENTS.md` — et le monte à son propre chemin, si bien que les `skill_paths` du `config.toml` (`~/.vibe/skills/...`) se résolvent sans réécriture (montages : `docs/ARCHITECTURE.md` › Vibe sandbox). Le `config.toml` est créé une fois, au premier lancement, depuis `~/.vibe/config.toml` ; `default_agent` vient de `default_agent=` dans `<name>.vibe` (défaut `auto-approve`, personne ne peut approuver dans la sandbox). Ensuite il appartient à l'opérateur : la sandbox ne le réécrit pas (seul un fichier vide ou appartenant à root, reliquat d'une version antérieure, est remplacé), et Vibe peut y persister ses réglages. Pour appliquer un changement de `~/.vibe/config.toml` ou de `default_agent=`, supprimez `~/.vibe-sandbox/config.toml` ; il sera recréé au lancement suivant. L'allowlist reste telle quelle, elle ne sert qu'au smart approve. Un utilisateur Vibe classique, avec `~/.vibe` seul, lance la sandbox sans rien configurer.
- **Harnais optionnel** : `harness=` dans `<name>.vibe` monte un dépôt de skills et d'`AGENTS.md` en lecture seule sur `/opt/harness` et remplace les skills et l'`AGENTS.md` de `~/.vibe` ; vide par défaut. La mise à jour du harnais se fait sur l'hôte (`deploy.sh --target vibe` remplit `~/.vibe`) : la sandbox ne le modifie pas.
- **Par dépôt** : un fichier facultatif `<name>.vibe` à côté du dépôt (`~/code/mon-depot.vibe`, hors du montage), des lignes `clé=valeur` : `rw-repo=` (obligatoire dès que le fichier existe ; chemins absolus séparés par des espaces, dépôts montés en écriture ; doit lister le dépôt principal), `ro-repo=` (dépôts montés en lecture seule), `harness=` (facultatif, vide par défaut), `vibe_home=` (défaut `~/.vibe`), `default_agent=` (facultatif, `auto-approve` par défaut ; un nom d'agent : lettres, chiffres, `.`, `_`, `-`). Modèle : `project.vibe.example`. Une clé inconnue est refusée, et `data=` aussi (remplacé par `ro-repo=`) ; les chemins sont absolus (`~` accepté), sans espace ni motif `*`. Un worktree ou un sous-module est accepté, listé ou comme dépôt principal : son `.git` pointe dans le dépôt qui le possède, et la protection `.git` ne couvre que le chemin direct. Le lanceur affiche au démarrage les dépôts RW et RO et ce qui s'écarte des défauts. Un `.vibe` plus récent que le conteneur déclenche un avertissement au rattachement : fermez la session pour l'appliquer.
- **Avertissements** : le lanceur signale, sans bloquer, les fichiers non suivis du dépôt principal et de chaque `rw-repo=` (en écriture, non récupérables par git), le `.env` de chaque dépôt monté, et un `credential.helper` ou une URL de remote portant un secret dans le `.git/config` d'un dépôt monté. La sandbox ne monte ni `~/.gitconfig` ni `~/.git-credentials` : `git push` échoue, sauf si le `.git/config` du dépôt porte lui-même un secret — d'où l'avertissement.
- **Refusés** : le dépôt de la sandbox lui-même (et ses ancêtres et sous-dossiers), les dépôts listés dans `VIBE_SANDBOX_PROTECTED` (liste séparée par `:`, vide par défaut), `$HOME`, `/`, un dossier qui n'est pas un dépôt git, et les mêmes chemins pour chaque dépôt listé ; deux montages ne peuvent ni se répéter ni s'imbriquer (un montage imbriqué cacherait la protection `.git` de l'autre), et un dépôt listé ne peut chevaucher le harnais, la Vibe home ou la sandbox home. `harness` et `vibe_home` sont refusés comme les dépôts.
- **Dans le conteneur** : le dépôt au même chemin (Windows : `C:\a\b` en `/c/a/b`), le venv du projet dans le volume Docker `vibe-venv-<name>` (le `.venv` de l'hôte n'est jamais touché), `git commit`/`branch`/`checkout -b`/`stash` marchent, `git config`, `branch -m`/`-D`/`-u` et les hooks ne marchent pas (`.git/hooks`, `.git/config` et `.git/config.worktree` en lecture seule). Les fichiers créés, `~/.vibe-sandbox/agents` et `~/.vibe-sandbox/config.toml` appartiennent à votre utilisateur (Linux et macOS ; Docker Desktop mappe sous Windows).
- **Test** : `uv run pytest` (hors ligne) ; avec Docker, `VIBE_SANDBOX_LIVE=1 uv run pytest tests/test_vibe_sandbox.py` lance le vrai conteneur.
