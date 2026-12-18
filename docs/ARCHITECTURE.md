# Architecture

Le Vibe sandbox est un lanceur bash et une image Docker : un conteneur par session, où seul le dépôt sur lequel l'agent travaille est accessible en écriture. Ce fichier décrit les montages, le home Vibe, les copies et le réseau.

## Stack

- **Bash** : `vibe-sandbox.sh`, le seul code exécuté sur l'hôte à chaque session, et `install.sh`, lancé une fois.
- **Docker** : le conteneur de la session.
- **Image `python:3.14-slim`** : git, ripgrep, curl, build-essential, `uv`, et Mistral Vibe installé par `uv tool install` hors de `/root`, pour qu'un UID quelconque trouve `vibe` dans son `PATH`.
- **pytest, ruff** : les tests seulement ; le dépôt n'a pas de code Python hors `tests/`.

## Entry Points

- `./vibe-sandbox.sh [--upgrade] <dépôt> [arguments de Vibe...]` (`vibe-sandbox.sh`) : le point d'entrée de la session.
- `./install.sh` (`install.sh`) : ajoute à `~/.bashrc` l'alias `vibe-sandbox` vers le lanceur, idempotent.

## Directory Tree

- `vibe-sandbox.sh` : le lanceur.
- `install.sh` : l'installation de l'alias.
- `Dockerfile` : l'image.
- `project.vibe.example` : le modèle de `<name>.vibe`.
- `tests/` : la suite hors ligne et la suite live.
- `docs/` : ces documents.

## Overview

Le lanceur est le seul composant actif : il enchaîne les refus, la lecture du `<name>.vibe`, le contrôle du conteneur, la session screen, la régénération des copies partagées, `docker build` puis `docker run`. L'image n'apporte que Vibe et ses outils ; tout ce que le conteneur voit vient des montages que le lanceur calcule.

## Vibe sandbox

État au 2026-12-15. Sources : `vibe-sandbox.sh`, `Dockerfile` ; termes : `docs/CONTEXT.md` › Vibe sandbox, Sandbox home, Vibe home de l'hôte, Harnais, Protected repository, Per-repository configuration ; usage : `README.md`.

- **Un conteneur par session**, par `docker run` (pas de Compose : chaque montage est calculé au lancement). Le conteneur s'appelle `vibe-<name>` ; un second lancement sur le même dépôt est refusé avant de toucher aux copies partagées.
- **Session screen** : côté hôte, le lanceur se ré-exécute (`VIBE_SANDBOX_IN_SCREEN=1`) dans une session screen `vibe-<name>`, après les refus, le parsing du `.vibe` et le contrôle du conteneur (leurs messages restent dans le terminal de l'opérateur). Une session existante est rattachée (`screen -d -r <pid>.vibe-<name>`, nom comparé littéralement), même sans conteneur ; un conteneur sans session est refusé avec la commande `docker rm -f`. Sortir de Vibe supprime le conteneur et termine la session. Sans `screen` ou sans tty, ou avec `VIBE_SANDBOX_NO_SCREEN=1`, le lanceur s'exécute directement avec un avertissement. L'image ne change pas.
- **Même chemin que l'hôte** : dans le conteneur, `HOME` vaut le `$HOME` de l'hôte et `VIBE_HOME` vaut `$HOME/.vibe` ; la Sandbox home (`~/.vibe-sandbox`) est montée à `$HOME/.vibe`, et un `tmpfs` couvre le reste de `$HOME`. Le dépôt principal et les dépôts listés gardent leur chemin absolu d'hôte (sous Windows : `C:\a\b` monté en `/c/a/b`). Un seul chemin, quel que soit le lancement : les `skill_paths` du `config.toml` de l'hôte (`~/.vibe/skills/...`) se résolvent dans la Sandbox home, sans réécriture.
- **Seuls le dépôt principal et les dépôts `rw-repo=` sont en écriture.** Le reste de l'hôte n'est pas monté : ni `$HOME`, ni le `~/.vibe` de l'hôte. Les dépôts listés dans `<name>.vibe` (`ro-repo=` en lecture seule, `rw-repo=` en écriture, chemins absolus, `rw-repo=` listant le principal) sont montés à leur chemin ; chacun subit les refus du principal. Deux montages ne peuvent ni se répéter ni s'imbriquer : un montage imbriqué cacherait la protection `.git` de l'extérieur.
- **Protection de `.git`** : dans le dépôt, `.git/hooks` (créé s'il manque), `.git/config` et `.git/config.worktree` (s'il existe) sont montés en lecture seule ; la même protection s'applique à chaque dépôt `rw-repo=`. Ce sont des fichiers non gittés qui exécutent du code ou changent le comportement de git. Un worktree ou un sous-module est accepté, listé ou comme dépôt principal : son `.git` pointe dans le dépôt qui le possède, et les contrôles de gitdir ont disparu (une évasion délibérée est hors périmètre). Seul le chemin direct est protégé (risque accepté : `docs/ARCHITECTURE.md` › Vibe sandbox).
- **Sandbox home** : `~/.vibe-sandbox/`, montée à `$HOME/.vibe` en écriture (logs, historique, `trusted_folders.toml`, et `.env` avec `MISTRAL_API_KEY`). À chaque lancement, le lanceur y régénère `skills/` et `AGENTS.md` — depuis le harnais s'il est configuré, sinon depuis le Vibe home de l'hôte — et `prompts/` depuis `$VIBE_HOME_SRC/prompts`, en déréférençant les liens et en remplaçant `{{OPENCODE_HARNESS_ROOT}}` et le chemin du harnais par `/opt/harness` quand un harnais est configuré. Il y crée `config.toml` une fois, au premier lancement, depuis `$VIBE_HOME_SRC/config.toml`, avec `default_agent` pris dans `default_agent=` de `<name>.vibe` (défaut `auto-approve`) ; les `skill_paths` et l'allowlist restent tels quels. Un `config.toml` existant n'est jamais réécrit : il appartient à l'opérateur, et Vibe peut y persister ses réglages ; pour le rafraîchir, l'opérateur le supprime. Seul un `config.toml` vide ou appartenant à root — reliquat de l'ancien montage en lecture seule — est traité comme absent et remplacé. `agents/` vient de `$VIBE_HOME_SRC/agents`, monté en lecture seule à `$HOME/.vibe/agents` ; ce point de montage est pré-créé avec l'UID/GID de l'utilisateur, et un `agents/` appartenant à root est réparé ou signalé : aucun artefact root.
- **Harnais optionnel** : `harness=` est vide par défaut ; renseigné, le lanceur monte le harnais en lecture seule sur `/opt/harness` et prend ses skills et son `AGENTS.md` à la place de ceux du Vibe home de l'hôte. Le harnais n'est pas une seconde source d'agents : `agents/` vient toujours de `$VIBE_HOME_SRC/agents`, jamais du harnais.
- **Avertissements** : avant `docker run`, le lanceur liste les fichiers non suivis du dépôt principal et de chaque `rw-repo=` (`git ls-files --others --exclude-standard`, plafonné à dix lignes par dépôt) et inspecte le `.git/config` de chaque dépôt monté ; il avertit sans jamais refuser. Liste et sens des avertissements : `README.md` › Utilisation › Avertissements.
- **Venv du projet** : dans le volume Docker `vibe-venv-<name>` (`UV_PROJECT_ENVIRONMENT=/venv/env`, les pythons d'uv à côté), pour ne jamais lire ni écrire le `.venv` de l'hôte.
- **Durcissement** : `--cap-drop ALL`, `no-new-privileges`, `--read-only` avec des `tmpfs` pour `/tmp`, `$HOME` et `/var/tmp`, limites de pid et de mémoire, `--user` de l'hôte sous Linux et macOS (Docker Desktop mappe sous Windows).
- **Réseau** : le bridge Docker par défaut, ouvert (pas de proxy, pas d'Allowlist, le LAN joignable). Le conteneur ne porte que la clé Mistral, le dépôt principal et les dépôts listés ; il ne porte aucun credential git, donc `git push` échoue, sauf si le `.git/config` du dépôt porte lui-même un secret, ce dont le lanceur avertit. Le modèle de risque est celui de `docs/ARCHITECTURE.md` › Vibe sandbox.
- **Image** : elle suit la version de Vibe de l'hôte (`--build-arg`, reconstruite quand elle change).
