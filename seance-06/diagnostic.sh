#!/usr/bin/env bash
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

total=0
failures=0

check() {
  local label="$1"
  shift
  total=$((total + 1))
  if "$@" >/dev/null 2>&1; then
    printf '  [ok]  %s\n' "$label"
  else
    printf '  [!!]  %s\n' "$label"
    failures=$((failures + 1))
  fi
}

images_present() {
  local image
  for image in $(grep -E '^\s+image:' seance-06/monitoring/compose.monitoring.yml | awk '{print $2}'); do
    docker image inspect "$image" >/dev/null 2>&1 || return 1
  done
}

stack_up() {
  [ "$(docker compose -p demo -f compose.prod.yml ps --status running --services 2>/dev/null | wc -l)" -ge 4 ]
}

memory_available() {
  if command -v free >/dev/null 2>&1; then
    [ "$(free -m | awk '/^Mem:/ {print $7}')" -ge 1536 ]
  else
    docker run --rm alpine:3 sh -c 'free -m | awk "/^Mem:/ {exit (\$7 >= 1536) ? 0 : 1}"'
  fi
}

port_free() { ! (exec 3<>"/dev/tcp/127.0.0.1/$1"); }

printf 'Diagnostic, séance 6\n'
check "docker présent et moteur actif"                                      docker info
check "compose.prod.yml présent à la racine (séance 5)"                     test -f compose.prod.yml
check ".env présent à la racine"                                            test -f .env
check "stack de production demo en marche (4 services)"                     stack_up
check "réseau demo_default présent"                                         docker network inspect demo_default
check "/health/products répond via nginx (port 8080)"                       curl -fsS http://localhost:8080/health/products
check "images de la stack de monitoring présentes (docker pull)"            images_present
check "image aquasec/trivy:0.64.1 présente"                                 docker image inspect aquasec/trivy:0.64.1
check "au moins 1,5 Go de mémoire disponible"                               memory_available
check "port 3000 libre (Grafana)"                                           port_free 3000
check "port 9090 libre (Prometheus)"                                        port_free 9090
check "port 9093 libre (Alertmanager)"                                      port_free 9093
check "port 8025 libre (Mailpit)"                                           port_free 8025

printf '\n'
if [ "$failures" -gt 0 ]; then
  printf 'Bilan : %s/%s, %s point(s) à corriger.\n' "$((total - failures))" "$total" "$failures"
  exit 1
fi
printf 'Bilan : %s/%s, poste prêt.\n' "$total" "$total"
