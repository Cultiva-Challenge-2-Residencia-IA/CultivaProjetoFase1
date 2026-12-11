#!/usr/bin/env bash
# Atualiza a API na VPS para uma tag da imagem do GHCR e volta sozinho para a tag anterior se a nova não
# ficar saudável. Roda na VPS, chamado pelo workflow de deploy; serve também para o rollback à mão:
#   infra/atualizar.sh <tag> [imagem]
# A tag em uso fica em TAG_ATUAL e a anterior em TAG_ANTERIOR, ao lado de infra/ (~/cultiva).
set -euo pipefail

tag="${1:?uso: infra/atualizar.sh <tag> [imagem]}"
imagem="${2:-ghcr.io/cultiva-challenge-2-residencia-ia/cultiva-api}"
if ! [[ "$tag" =~ ^[A-Za-z0-9_.-]+$ ]]; then
  echo "Tag inválida: $tag" >&2
  exit 2
fi
raiz="$(cd "$(dirname "$0")/.." && pwd)"
compose=(docker compose -f "$raiz/infra/docker-compose.yml")
export CULTIVA_IMAGEM="$imagem"

# Espera o healthcheck do container da API. $1 = número de tentativas de 15 s.
# A subida leva cerca de 80 s com o índice pronto, mas o healthcheck do compose tolera até 10 min.
esperar_saudavel() {
  local id estado
  for _ in $(seq 1 "$1"); do
    id="$("${compose[@]}" ps -q api)"
    estado="$(docker inspect -f '{{.State.Health.Status}}' "$id" 2>/dev/null || echo ausente)"
    echo "estado: $estado"
    if [ "$estado" = healthy ]; then
      return 0
    fi
    if [ "$estado" = unhealthy ]; then
      return 1
    fi
    sleep 15
  done
  return 1
}

subir() {
  CULTIVA_TAG="$1" "${compose[@]}" up -d --no-build --remove-orphans
}

anterior="$(cat "$raiz/TAG_ATUAL" 2>/dev/null || true)"
if [ -z "$anterior" ] && docker image inspect cultiva-api:local >/dev/null 2>&1; then
  # Primeira vez com o GHCR: a imagem construída na VPS passa a ser o destino do rollback.
  docker tag cultiva-api:local "$imagem:pre-ghcr"
  anterior=pre-ghcr
fi

CULTIVA_TAG="$tag" "${compose[@]}" pull api
subir "$tag"

if esperar_saudavel 60; then
  if [ -n "$anterior" ] && [ "$anterior" != "$tag" ]; then
    echo "$anterior" > "$raiz/TAG_ANTERIOR"
  fi
  echo "$tag" > "$raiz/TAG_ATUAL"
  docker image prune -f > /dev/null
  echo "No ar: $tag"
  exit 0
fi

echo "A tag $tag não ficou saudável."
"${compose[@]}" logs --tail 80 api || true
if [ -n "$anterior" ] && [ "$anterior" != "$tag" ]; then
  echo "Voltando para $anterior."
  subir "$anterior"
  if esperar_saudavel 40; then
    echo "Voltou para $anterior."
  else
    echo "A tag anterior ($anterior) também não ficou saudável."
  fi
fi
exit 1
