#!/usr/bin/env bash
# Verifica que contexto use el último mensaje del modelo de la sesión, ignorando subagentes,
# y calcule el porcentaje sobre la ventana real (archivo de sesión, env/settings o modelo).
set -u
dir="$(cd "$(dirname "$0")" && pwd)"
script="$dir/../skills/handoff-clear/scripts/contexto"
fail=0

check() {
  local name="$1" expected="$2"
  shift 2
  local got
  got=$(env "$@" python3 "$script" 2>/dev/null) || {
    echo "FAIL ($name): salió con error"
    fail=1
    return
  }
  if [ "$got" != "$expected" ]; then
    echo "FAIL ($name): esperaba '$expected', salió '$got'"
    fail=1
  fi
}

check_fail() {
  local name="$1"
  shift
  if env "$@" python3 "$script" >/dev/null 2>&1; then
    echo "FAIL ($name): tenía que fallar"
    fail=1
  fi
}

# Casos existentes
check "sesion-1 (1M por modelo)" "31 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-1
check_fail "sin transcript" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=no-existe

# Ventana por archivo de sesión (400k -> 200k/400k = 50 %)
check "archivo context-window 400k" "50 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-400k

# Respaldo por env: CLAUDE_CODE_MAX_CONTEXT_TOKENS y CLAUDE_CODE_DISABLE_1M_CONTEXT
check "env CLAUDE_CODE_MAX_CONTEXT_TOKENS" "62 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-1 CLAUDE_CODE_MAX_CONTEXT_TOKENS=500000
check "env CLAUDE_CODE_AUTO_COMPACT_WINDOW" "78 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-1 CLAUDE_CODE_AUTO_COMPACT_WINDOW=400000
check "env CLAUDE_CODE_DISABLE_1M_CONTEXT=1" "50 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-200k CLAUDE_CODE_DISABLE_1M_CONTEXT=1
check "env CLAUDE_CODE_DISABLE_1M_CONTEXT=1 sobre modelo 1M" "50 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-sin-modelo CLAUDE_CODE_DISABLE_1M_CONTEXT=1

# Respaldo por modelo (200k)
check "modelo 200k" "50 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-200k

# Sin datos de ventana -> falla
check_fail "sin ventana ni modelo" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-sin-modelo

# Evento assistant sintético (<synthetic>) no pisa uso ni modelo
check "ignora assistant sintético" "31 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-synthetic

# CLAUDE_CODE_AUTO_COMPACT_WINDOW como techo sobre cualquier env/modelo
check "DISABLE_1M_CONTEXT=1 + AUTO_COMPACT_WINDOW=100000" "100 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-200k \
  CLAUDE_CODE_DISABLE_1M_CONTEXT=1 CLAUDE_CODE_AUTO_COMPACT_WINDOW=100000
check "MAX_CONTEXT_TOKENS + AUTO_COMPACT_WINDOW como techo" "100 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-200k \
  CLAUDE_CODE_MAX_CONTEXT_TOKENS=500000 CLAUDE_CODE_AUTO_COMPACT_WINDOW=100000
check "archivo context-window gana sobre AUTO_COMPACT_WINDOW" "50 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-400k \
  CLAUDE_CODE_AUTO_COMPACT_WINDOW=100000

# Archivo context-window corrupto (UnicodeDecodeError) -> cae a respaldo
check "context-window no decodificable cae a respaldo" "50 %" \
  CLAUDE_CONFIG_DIR="$dir/fixtures" CLAUDE_CODE_SESSION_ID=sesion-ventana-corrupta

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
ln -s "$dir/fixtures/projects" "$tmp/projects"
mkdir -p "$tmp/context-window"

# context-window con dígito unicode no entero (ValueError en int()) -> cae a respaldo
printf '²\n' > "$tmp/context-window/sesion-200k"
check "context-window ValueError cae a respaldo" "50 %" \
  CLAUDE_CONFIG_DIR="$tmp" CLAUDE_CODE_SESSION_ID=sesion-200k
rm -f "$tmp/context-window/sesion-200k"

# settings.json corrupto o sin forma de objeto -> sin env
printf '[]' > "$tmp/settings.json"
check "settings.json no objeto se trata como sin env" "50 %" \
  CLAUDE_CONFIG_DIR="$tmp" CLAUDE_CODE_SESSION_ID=sesion-200k

printf '{"env": ["bad"]}' > "$tmp/settings.json"
check "settings.json con env no objeto se trata como sin env" "50 %" \
  CLAUDE_CONFIG_DIR="$tmp" CLAUDE_CODE_SESSION_ID=sesion-200k

printf '\377\376' > "$tmp/settings.json"
check "settings.json no decodificable se trata como sin env" "50 %" \
  CLAUDE_CONFIG_DIR="$tmp" CLAUDE_CODE_SESSION_ID=sesion-200k

[ $fail = 0 ] && echo "OK"
exit $fail
