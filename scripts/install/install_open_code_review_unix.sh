#!/usr/bin/env bash
# v1.0.0 — Instala o actualiza Open Code Review desde los releases oficiales.
set -Eeuo pipefail
umask 077

ACTION='--check'
INSTALL_DIR="${OCR_INSTALL_DIR:-${HOME}/.local/bin}"
REQUESTED_VERSION=''
INSTALLER_URL='https://open-codereview.ai/install.sh'
INSTALLER_TMP=''

die() { printf '✗ ERROR: %s\n' "$*" >&2; exit 1; }
info() { printf '→ %s\n' "$*"; }
cleanup_installer() {
  [[ -z "$INSTALLER_TMP" ]] || rm -f -- "$INSTALLER_TMP"
}

usage() {
  cat <<'EOF'
Uso:
  install_open_code_review_unix.sh [--check|--status|--plan]
  install_open_code_review_unix.sh --apply [--version X.Y.Z]

Instala o actualiza el comando ocr en ~/.local/bin sin usar sudo.
OCR_INSTALL_DIR permite elegir otro directorio absoluto de instalación.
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
  [[ "$INSTALL_DIR" == /* ]] || die 'OCR_INSTALL_DIR debe ser una ruta absoluta'
  [[ ! -L "$INSTALL_DIR" ]] || die "no se acepta un directorio de instalación simbólico: $INSTALL_DIR"
  if [[ -e "$INSTALL_DIR/ocr" || -L "$INSTALL_DIR/ocr" ]]; then
    [[ ! -L "$INSTALL_DIR/ocr" && -f "$INSTALL_DIR/ocr" ]] ||
      die "el binario instalado no es un archivo regular: $INSTALL_DIR/ocr"
  fi
}

binary_version() {
  "$INSTALL_DIR/ocr" version 2>&1 | head -n 1
}

main() {
  parse_args "$@"
  validate_environment
  case "$ACTION" in
    --check)
      [[ -x "$INSTALL_DIR/ocr" ]] || die "ocr no está instalado en $INSTALL_DIR"
      printf 'ocr=%s\n' "$(binary_version)"
      ;;
    --status)
      if [[ -x "$INSTALL_DIR/ocr" ]]; then
        printf 'ocr=%s\n' "$(binary_version)"
      else
        printf 'ocr=missing (%s/ocr)\n' "$INSTALL_DIR"
      fi
      ;;
    --plan)
      info "descargar el instalador oficial por HTTPS desde $INSTALLER_URL"
      info "instalar la versión ${REQUESTED_VERSION:-estable más reciente} en $INSTALL_DIR"
      info 'verificar el SHA-256 publicado por el release sin usar sudo'
      info 'instalar las skills de OCR globalmente para Codex, Claude Code y OpenCode'
      ;;
    --apply)
      command -v curl >/dev/null 2>&1 || die 'curl es necesario para --apply'
      for command_name in env mkdir npx sh mktemp rm; do
        command -v "$command_name" >/dev/null 2>&1 || die "falta el comando: $command_name"
      done
      mkdir -p -- "$INSTALL_DIR"
      INSTALLER_TMP="$(mktemp "${TMPDIR:-/tmp}/ocr-installer.XXXXXX")"
      trap cleanup_installer EXIT
      curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
        --retry 3 "$INSTALLER_URL" -o "$INSTALLER_TMP" || die 'no se pudo descargar el instalador oficial'
      sh -n "$INSTALLER_TMP" || die 'el instalador oficial no supera la validación de sintaxis'
      if [[ -n "$REQUESTED_VERSION" ]]; then
        env -u OCR_GITHUB_MIRROR OCR_VERSION="v${REQUESTED_VERSION}" \
          OCR_INSTALL_DIR="$INSTALL_DIR" PATH="$INSTALL_DIR:${PATH:-}" sh "$INSTALLER_TMP"
      else
        env -u OCR_GITHUB_MIRROR -u OCR_VERSION OCR_INSTALL_DIR="$INSTALL_DIR" \
          PATH="$INSTALL_DIR:${PATH:-}" sh "$INSTALLER_TMP"
      fi
      [[ -x "$INSTALL_DIR/ocr" ]] || die 'el instalador no creó el binario esperado'
      local installed_info installed_tag
      installed_info="$(binary_version)"
      [[ "$installed_info" =~ ^open-code-review[[:space:]]+v([0-9]+\.[0-9]+\.[0-9]+)([[:space:]]|$) ]] ||
        die "no se pudo obtener una versión estable para instalar las skills: $installed_info"
      installed_tag="v${BASH_REMATCH[1]}"
      printf 'Instalado: %s\n' "$installed_info"
      printf 'Configurando skills globales para Codex, Claude Code y OpenCode...\n'
      npx --yes skills add "alibaba/open-code-review@${installed_tag}" \
        --skill open-code-review --skill open-code-review-delegate \
        --global --agent codex --agent claude-code --agent opencode --yes ||
        die 'ocr quedó instalado, pero no se completó la integración de skills; vuelve a ejecutar --apply'
      printf 'Reinicia las sesiones de Codex, Claude Code y OpenCode para cargar las skills.\n'
      ;;
  esac
}

main "$@"
