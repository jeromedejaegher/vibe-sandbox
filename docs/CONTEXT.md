# Context

## Glossary

**Vibe sandbox** — Le conteneur d'une session Vibe interactive, sur n'importe laquelle des machines de l'opérateur : le dépôt sur lequel elle travaille est en écriture, le reste de l'hôte est hors de portée, le réseau est ouvert et la sandbox ne porte pas de credentials git. Elle protège l'hôte des gestes malheureux dans un fichier non gitté et des actions malheureuses sur un serveur git, pas du code du dépôt, que l'opérateur relit avant de l'exécuter ou de le pousser. Un conteneur par dépôt, nommé `vibe-<name>` ; un second lancement sur le même dépôt est refusé.
  _Avoid_: « sandbox » seul (le mot désigne aussi le bac à sable des agents Hermes), « conteneur Vibe » quand le sujet est la protection de l'hôte.

**Fichier non gitté** — Un fichier que git ne peut pas restaurer : un fichier de l'hôte hors dépôt, un fichier non suivi du dépôt, ou une métadonnée git non versionnée (`.git/config`, `.git/hooks`, `.git/config.worktree`).
  _Avoid_: « fichier non versionné » (ambigu avec la version de l'application).

**Action serveur git** — Une action qui modifie un serveur git partagé : push, force-push, branche ou tag distant, merge request, ticket, release.
  _Avoid_: « action distante » (trop vague), « push » quand le sujet est l'ensemble des actions.

**Sandbox session** — Une Vibe sandbox en cours d'exécution, attachée au terminal de l'opérateur ; elle se rattache au lancement suivant après une déconnexion SSH.
  _Avoid_: « screen » quand le sujet est la session elle-même.

**Sandbox home** — `~/.vibe-sandbox/`, le home Vibe de la sandbox : la clé, les logs, l'historique, les copies régénérées des skills et de l'`AGENTS.md` (du Vibe home de l'hôte, ou du harnais s'il est configuré) et des prompts du Vibe home de l'hôte, et le `config.toml` créé une fois. Jamais le `~/.vibe` de l'hôte en écriture.
  _Avoid_: « home Vibe » pour le `~/.vibe` de l'hôte.

**Vibe home de l'hôte** — `~/.vibe/`, le home Vibe de l'opérateur sur l'hôte : la source par défaut des skills, agents, prompts, `config.toml` et `AGENTS.md` de la sandbox. À distinguer de la Sandbox home.
  _Avoid_: « home Vibe » seul (ambigu avec la Sandbox home).

**Harnais** — Un dépôt optionnel de skills et d'`AGENTS.md`, monté en lecture seule dans la sandbox ; absent par défaut. Le harnais est une source, pas le home Vibe de la sandbox.
  _Avoid_: « opencode_harness » quand le sujet est la source optionnelle, « harness » (anglicisme).

**Protected repository** — Un dépôt que le lanceur refuse de monter : le dépôt de la sandbox elle-même (pour que l'agent ne puisse pas desserrer sa propre sandbox), et tout dépôt listé dans `VIBE_SANDBOX_PROTECTED` ; ses ancêtres et sous-dossiers sont refusés aussi.
  _Avoid_: « dépôt interdit », « blacklist ».

**Main repository** — Le dépôt sur lequel la sandbox est lancée ; toujours monté en lecture-écriture.
  _Avoid_: « dépôt cible », « projet » quand le sujet est le montage.

**Extra repository** — Un dépôt listé dans la configuration par dépôt, monté en lecture seule ou en lecture-écriture.
  _Avoid_: « dépôt secondaire », « data » (l'ancien nom du dossier monté).

**Per-repository configuration** — Le fichier facultatif `<name>.vibe` à côté d'un dépôt, hors du montage, qui liste les dépôts supplémentaires en lecture seule et en lecture-écriture, et peut changer le harnais, le Vibe home de l'hôte ou l'agent par défaut (`default_agent=`).
  _Avoid_: « config du projet » (le projet a son propre `pyproject.toml`).
