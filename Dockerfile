# Image du Vibe sandbox : Mistral Vibe dans un conteneur durci (docs/ARCHITECTURE.md).
FROM python:3.14-slim

# git/ripgrep/curl : outils que Vibe et les agents appellent ; build-essential : compilation de roues.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ripgrep curl ca-certificates build-essential \
    && rm -rf /var/lib/apt/lists/*

# uv, copie de l'image officielle.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

# Vibe installe hors de /root : le conteneur tourne sous un UID quelconque (--user UID:GID),
# qui doit trouver `vibe` dans le PATH et lire son environnement.
ENV UV_TOOL_DIR=/opt/uv-tools \
    UV_TOOL_BIN_DIR=/usr/local/bin
# VIBE_VERSION vide : derniere version ; sinon version epinglee (--upgrade relance le build sans cache).
ARG VIBE_VERSION=
RUN uv tool install "mistral-vibe${VIBE_VERSION:+==$VIBE_VERSION}" \
    && chmod -R a+rX /opt/uv-tools

# Point de montage du volume nomme (venv du projet + pythons de uv). Docker copie le proprietaire et les
# droits de ce dossier dans un volume neuf : sans lui le volume est root:root et un UID quelconque ne peut pas y ecrire.
RUN mkdir -m 1777 /venv
