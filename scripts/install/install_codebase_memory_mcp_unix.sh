#!/usr/bin/env bash
# v1.0.0 — Instala o actualiza codebase-memory-mcp desde los releases oficiales.
set -Eeuo pipefail
umask 077

ACTION='--check'
BIN_DIR="${CBM_BIN_DIR:-${HOME}/.local/bin}"
REQUESTED_VERSION=''
INSTALLER_URL='https://raw.githubusercontent.com/DeusData/codebase-memory-mcp/main/install.sh'
INSTALLER_TMP=''

die() { printf '✗ ERROR: %s\n' "$*" >&2; exit 1; }
info() { printf '→ %s\n' "$*"; }
cleanup_installer() {
  [[ -z "$INSTALLER_TMP" ]] || rm -f -- "$INSTALLER_TMP"
}

usage() {
  cat <<'EOF'
Uso:
  install_codebase_memory_mcp_unix.sh [--check|--status|--plan]
  install_codebase_memory_mcp_unix.sh --apply [--version X.Y.Z]

Instala o actualiza el binario y registra MCP en Claude Code, Codex y OpenCode.
CBM_BIN_DIR permite elegir otro directorio absoluto de instalación.
EOF
}

parse_args() {
  local action_selected=false
  while (($#)); do
    case "$1" in
      --check|--status|--plan|--apply)
        [[ "$action_selected" == false ]] || die 'selecciona una sola acción'
        ACTION="$1"
        action_selected=true
        ;;
      --version)
        (($# >= 2)) || die '--version requiere X.Y.Z'
        [[ -z "$REQUESTED_VERSION" ]] || die '--version no puede repetirse'
        REQUESTED_VERSION="${2#v}"
        [[ "$REQUESTED_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] ||
          die 'la versión debe tener el formato X.Y.Z'
        shift
        ;;
      --help|-h) usage; exit 0 ;;
      *) die "opción desconocida: $1" ;;
    esac
    shift
  done
  [[ -z "$REQUESTED_VERSION" || "$ACTION" == --apply ]] ||
    die '--version solo se puede usar junto con --apply'
}

validate_environment() {
  [[ "$(uname -s)" == Linux || "$(uname -s)" == Darwin ]] ||
    die 'este instalador requiere macOS o Linux'
  [[ "$EUID" -ne 0 ]] || die 'ejecuta el instalador como usuario normal, no como root'
  [[ "$HOME" == /* && "$HOME" != / ]] || die 'HOME inválido'
  [[ "$BIN_DIR" == /* ]] || die 'CBM_BIN_DIR debe ser una ruta absoluta'
  [[ ! -L "$BIN_DIR" ]] || die "no se acepta un directorio de instalación simbólico: $BIN_DIR"
  if [[ -e "$BIN_DIR/codebase-memory-mcp" || -L "$BIN_DIR/codebase-memory-mcp" ]]; then
    [[ ! -L "$BIN_DIR/codebase-memory-mcp" && -f "$BIN_DIR/codebase-memory-mcp" ]] ||
      die "el binario instalado no es un archivo regular: $BIN_DIR/codebase-memory-mcp"
  fi
}

binary_version() {
  "$BIN_DIR/codebase-memory-mcp" --version 2>&1 | head -n 1
}

main() {
  parse_args "$@"
  validate_environment
  case "$ACTION" in
    --check)
      [[ -x "$BIN_DIR/codebase-memory-mcp" ]] || die "no está instalado en $BIN_DIR"
      printf 'codebase-memory-mcp=%s\n' "$(binary_version)"
      ;;
    --status)
      if [[ -x "$BIN_DIR/codebase-memory-mcp" ]]; then
        printf 'codebase-memory-mcp=%s\n' "$(binary_version)"
      else
        printf 'codebase-memory-mcp=missing (%s/codebase-memory-mcp)\n' "$BIN_DIR"
      fi
      ;;
    --plan)
      info "descargar el instalador oficial por HTTPS desde $INSTALLER_URL"
      info "instalar la versión ${REQUESTED_VERSION:-estable más reciente} en $BIN_DIR"
      info 'verificar SHA-256 y configurar el servidor MCP para Claude Code, Codex y OpenCode'
      ;;
    --apply)
      command -v curl >/dev/null 2>&1 || die 'curl es necesario para --apply'
      for command_name in bash env mkdir mktemp opencode rm; do
        command -v "$command_name" >/dev/null 2>&1 || die "falta el comando: $command_name"
      done
      mkdir -p -- "$BIN_DIR"
      INSTALLER_TMP="$(mktemp "${TMPDIR:-/tmp}/cbm-installer.XXXXXX")"
      trap cleanup_installer EXIT
      curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
        --retry 3 "$INSTALLER_URL" -o "$INSTALLER_TMP" || die 'no se pudo descargar el instalador oficial'
      bash -n "$INSTALLER_TMP" || die 'el instalador oficial no supera la validación de sintaxis'
      if [[ -n "$REQUESTED_VERSION" ]]; then
        PATH="$BIN_DIR:${PATH:-}" env -u CBM_DOWNLOAD_URL \
          CBM_DOWNLOAD_URL="https://github.com/DeusData/codebase-memory-mcp/releases/download/v${REQUESTED_VERSION}" \
          bash "$INSTALLER_TMP" --clients=claude,codex --dir "$BIN_DIR"
      else
        PATH="$BIN_DIR:${PATH:-}" env -u CBM_DOWNLOAD_URL bash "$INSTALLER_TMP" \
          --clients=claude,codex --dir "$BIN_DIR"
      fi
      [[ -x "$BIN_DIR/codebase-memory-mcp" ]] || die 'el instalador no creó el binario esperado'
      opencode mcp add --global codebase-memory-mcp -- "$BIN_DIR/codebase-memory-mcp" ||
        die 'codebase-memory-mcp quedó instalado, pero no se pudo registrar en OpenCode'
      printf 'Instalado: %s\n' "$(binary_version)"
      printf 'Reinicia las sesiones de Codex, Claude Code y OpenCode para cargar las integraciones.\n'
      ;;
  esac
}

main "$@"
