#!/usr/bin/env bash
# v2.1.1 — Activa las compilaciones locales desde un directorio versionado y único.
set -Eeuo pipefail
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"

ACTION='--check'
VERSION=''
JOBS=''
DEBIAN_COMPATIBLE=false
DEB_DIR="${COREUTILS_DEB_DIR:-$REPO_ROOT/dist/packages}"
LOCAL_ROOT="${COREUTILS_LOCAL_ROOT:-${HOME:-}/.local/opt/gnu-coreutils}"
LOCAL_BIN_DIR="${COREUTILS_BIN_DIR:-${HOME:-}/.local/bin}"
GNU_BASE='https://ftp.gnu.org/gnu/coreutils'
GNU_KEYRING_URL='https://ftp.gnu.org/gnu/gnu-keyring.gpg'
GNU_SIGNING_FINGERPRINT='6C37DC12121A5006BC1DB804DF6FD971306037D9'
PACKAGE='coreutils'
DEBIAN_REVISION='99rafex1'
TEMP_DIR=''

die() { printf '✗ ERROR: %s\n' "$*" >&2; exit 1; }
info() { printf '→ %s\n' "$*"; }
cleanup() { [[ -z "$TEMP_DIR" ]] || rm -rf -- "$TEMP_DIR"; }

usage() {
  cat <<'EOF'
Uso:
  install_gnu_coreutils_linux.sh [--check|--status|--plan]
  install_gnu_coreutils_linux.sh --package [--version X.Y[.Z]] [--jobs N]
  install_gnu_coreutils_linux.sh --apply [--debian-compatible] [--version X.Y[.Z]] [--jobs N]

Descarga y verifica Coreutils. --apply instala los comandos en ~/.local/bin
para este usuario; no modifica /usr/bin. --package solo genera un DEB global.
COREUTILS_LOCAL_ROOT, COREUTILS_BIN_DIR y COREUTILS_JOBS permiten configurar rutas.
--debian-compatible habilita ACL, xattr, libcap, SELinux, OpenSSL, GMP y systemd.
EOF
}

parse_args() {
  local selected=false
  while (($#)); do
    case "$1" in
      --check|--status|--plan|--package|--apply)
        [[ "$selected" == false ]] || die 'selecciona una sola acción'
        ACTION="$1"
        selected=true
        ;;
      --version)
        (($# >= 2)) || die '--version requiere X.Y o X.Y.Z'
        VERSION="${2#v}"
        [[ "$VERSION" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]] ||
          die 'la versión debe tener formato X.Y o X.Y.Z'
        shift
        ;;
      --jobs)
        (($# >= 2)) || die '--jobs requiere un entero positivo'
        JOBS="$2"
        [[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || die '--jobs requiere un entero positivo'
        shift
        ;;
      --debian-compatible)
        DEBIAN_COMPATIBLE=true
        ;;
      --help|-h) usage; exit 0 ;;
      *) die "opción desconocida: $1" ;;
    esac
    shift
  done
  [[ -z "$VERSION" || "$ACTION" == --package || "$ACTION" == --apply ]] ||
    die '--version solo se usa con --package o --apply'
  [[ -z "$JOBS" || "$ACTION" == --package || "$ACTION" == --apply ]] ||
    die '--jobs solo se usa con --package o --apply'
  [[ "$DEBIAN_COMPATIBLE" == false || "$ACTION" == --apply || "$ACTION" == --plan ]] ||
    die '--debian-compatible solo se usa con --apply o --plan'
}

validate_environment() {
  local ID ID_LIKE VERSION
  [[ "$(uname -s)" == Linux ]] || die 'este script solo funciona en Linux'
  [[ -r /etc/os-release ]] || die 'no se puede leer /etc/os-release'
  # shellcheck disable=SC1091
  . /etc/os-release
  [[ "${ID:-}" == debian || " ${ID_LIKE:-} " == *' debian '* ]] ||
    die "se requiere Debian o una distribución compatible con APT (actual: ${ID:-desconocida})"
  if [[ "$ACTION" == --package ]]; then
    [[ "$DEB_DIR" == /* ]] || die 'COREUTILS_DEB_DIR debe ser una ruta absoluta'
    [[ ! -L "$DEB_DIR" ]] || die "no se acepta una ruta de salida simbólica: $DEB_DIR"
  fi
  if [[ "$ACTION" == --apply ]]; then
    [[ "$EUID" -ne 0 ]] || die '--apply instala en el usuario actual; no lo ejecutes con sudo'
    [[ "$LOCAL_ROOT" == /* && "$LOCAL_BIN_DIR" == /* ]] ||
      die 'COREUTILS_LOCAL_ROOT y COREUTILS_BIN_DIR deben ser rutas absolutas'
  fi
  command -v dpkg >/dev/null 2>&1 || die 'dpkg no está disponible'
  command -v dpkg-deb >/dev/null 2>&1 || die 'dpkg-deb no está disponible'
  command -v dpkg-query >/dev/null 2>&1 || die 'dpkg-query no está disponible'
}

latest_version() {
  local listing
  command -v curl >/dev/null 2>&1 || die 'curl es necesario para consultar el release estable'
  listing="$(curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --retry 3 "$GNU_BASE/")" || die 'no se pudo consultar el índice oficial de GNU'
  printf '%s\n' "$listing" |
    grep -oE 'coreutils-[0-9]+\.[0-9]+(\.[0-9]+)?\.tar\.xz' |
    sed -E 's/^coreutils-//; s/\.tar\.xz$//' |
    sort -V | tail -n 1
}

resolve_version() {
  if [[ -z "$VERSION" ]]; then
    VERSION="$(latest_version)"
  fi
  [[ "$VERSION" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?$ ]] ||
    die "no se pudo resolver una versión estable: ${VERSION:-vacía}"
}

show_status() {
  local ls_bin resolved version
  ls_bin="$LOCAL_BIN_DIR/ls"
  [[ -x "$ls_bin" ]] || { printf 'GNU Coreutils local=missing\n'; return 1; }
  resolved="$(readlink -f -- "$ls_bin" 2>/dev/null || true)"
  case "$resolved" in
    "$LOCAL_ROOT"/*/bin/ls|"$LOCAL_ROOT"/*/*/*/bin/ls) ;;
    *) printf 'GNU Coreutils local=missing\n'; return 1 ;;
  esac
  version="${resolved#"$LOCAL_ROOT"/}"
  version="${version%%/*}"
  printf 'GNU Coreutils local=%s\n' "$version"
  printf 'binario=%s\n' "$ls_bin"
}

check_build_tools() {
  local tool
  for tool in awk cp curl gcc gawk gpg gpgv grep install ln make mkdir msgfmt msgmerge mv perl readlink rm sed sort tar xgettext xz; do
    command -v "$tool" >/dev/null 2>&1 || die "falta la dependencia de compilación: $tool"
  done
  command -v dpkg-deb >/dev/null 2>&1 || die 'dpkg-deb no está disponible'
}

check_debian_compat_dependencies() {
  local package status
  local missing=()
  for package in libacl1-dev libattr1-dev libcap-dev libssl-dev libgmp-dev libsystemd-dev; do
    status="$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true)"
    [[ "$status" == 'install ok installed' ]] || missing+=("$package")
  done
  status=''
  for package in libselinux-dev libselinux1-dev; do
    status="$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true)"
    [[ "$status" == 'install ok installed' ]] && break
    status=''
  done
  [[ -n "$status" ]] || missing+=(libselinux-dev)
  ((${#missing[@]} == 0)) ||
    die "faltan dependencias para --debian-compatible; instala: sudo apt install ${missing[*]}"
}

build_coreutils() {
  local arch libc_version jobs source archive signature keyring fingerprint stage deb_name deb_path
  local configure_prefix staged_prefix version_root binary binary_name
  local -a configure_features
  jobs="${JOBS:-${COREUTILS_JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || printf '1')}}"
  [[ "$jobs" =~ ^[1-9][0-9]*$ ]] || die 'COREUTILS_JOBS debe ser un entero positivo'
  ((jobs <= 8)) || jobs=8

  archive="coreutils-${VERSION}.tar.xz"
  signature="${archive}.sig"
  source="$TEMP_DIR/coreutils-${VERSION}"
  keyring="$TEMP_DIR/gnu-keyring.gpg"
  stage="$TEMP_DIR/install-root"
  if [[ "$ACTION" == --package ]]; then
    arch="$(dpkg --print-architecture)"
    libc_version="$(dpkg-query -W -f='${Version}\n' "libc6:$arch" 2>/dev/null)" ||
      die 'no se pudo obtener la versión de libc6 para declarar las dependencias del DEB'
    configure_prefix='/usr'
    mkdir -p -- "$stage/DEBIAN" "$DEB_DIR"
  else
    if [[ "$DEBIAN_COMPATIBLE" == true ]]; then
      version_root="$LOCAL_ROOT/$VERSION/debian-compatible/${TEMP_DIR##*/}"
    else
      version_root="$LOCAL_ROOT/$VERSION/default/${TEMP_DIR##*/}"
    fi
    configure_prefix="$version_root"
    mkdir -p -- "$stage$configure_prefix" "$LOCAL_BIN_DIR"
  fi
  if [[ "$DEBIAN_COMPATIBLE" == true ]]; then
    configure_features=(--enable-acl --enable-xattr --enable-libcap --with-selinux \
      --with-openssl=yes --with-libgmp --with-systemd)
  else
    configure_features=(--disable-acl --disable-xattr --disable-libcap --without-selinux \
      --without-openssl --without-libgmp --without-systemd)
  fi
  staged_prefix="$stage$configure_prefix"

  info "descargando GNU Coreutils $VERSION desde ftp.gnu.org"
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --retry 3 \
    "$GNU_BASE/$archive" -o "$TEMP_DIR/$archive" || die 'no se pudo descargar el tarball oficial'
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --retry 3 \
    "$GNU_BASE/$signature" -o "$TEMP_DIR/$signature" || die 'no se pudo descargar la firma OpenPGP'
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --retry 3 \
    "$GNU_KEYRING_URL" -o "$keyring" || die 'no se pudo descargar el keyring oficial de GNU'

  fingerprint="$(gpg --show-keys --with-colons "$keyring" 2>/dev/null |
    awk -F: '$1 == "fpr" {print $10}' | grep -Fx "$GNU_SIGNING_FINGERPRINT" || true)"
  [[ "$fingerprint" == "$GNU_SIGNING_FINGERPRINT" ]] ||
    die 'el keyring de GNU no contiene la huella fijada para la firma de Coreutils'
  gpgv --keyring "$keyring" "$TEMP_DIR/$signature" "$TEMP_DIR/$archive" >/dev/null 2>&1 ||
    die 'la firma OpenPGP del tarball no es válida'

  tar -xJf "$TEMP_DIR/$archive" -C "$TEMP_DIR" || die 'no se pudo extraer el tarball'
  mkdir -p -- "$TEMP_DIR/build"
  info "configurando Coreutils $VERSION en $jobs procesos"
  (
    umask 022
    cd "$TEMP_DIR/build"
    "$source/configure" --prefix="$configure_prefix" \
      --infodir="$configure_prefix/share/info" \
      --libexecdir="$configure_prefix/libexec/coreutils" \
      --localedir="$configure_prefix/share/locale" "${configure_features[@]}"
    make -j "$jobs"
    make DESTDIR="$stage" install
  ) || die 'falló la compilación o instalación en el área temporal'

  [[ -x "$staged_prefix/bin/ls" && -x "$staged_prefix/bin/cp" && -x "$staged_prefix/bin/rm" ]] ||
    die 'la instalación temporal no contiene los comandos GNU esperados'
  if [[ "$ACTION" == --apply ]]; then
    mkdir -p -- "$version_root"
    cp -a -- "$staged_prefix/." "$version_root/"
    for binary in "$version_root"/bin/*; do
      [[ -x "$binary" ]] || continue
      binary_name="${binary##*/}"
      ln -sfn -- "$binary" "$LOCAL_BIN_DIR/$binary_name" ||
        die "no se pudo activar el comando local: $binary_name"
    done
    printf 'Instalado GNU Coreutils %s en %s\n' "$VERSION" "$version_root"
    printf 'Comandos locales enlazados en %s\n' "$LOCAL_BIN_DIR"
    return
  fi

  deb_name="${PACKAGE}_${VERSION}-${DEBIAN_REVISION}_${arch}.deb"
  deb_path="$TEMP_DIR/$deb_name"
  install -d -m 0755 "$stage/DEBIAN" "$stage/usr/share/doc/$PACKAGE"
  install -m 0644 "$source/COPYING" "$stage/usr/share/doc/$PACKAGE/copyright"
  cat > "$stage/DEBIAN/control" <<EOF
Package: $PACKAGE
Version: ${VERSION}-${DEBIAN_REVISION}
Section: utils
Priority: required
Architecture: $arch
Depends: libc6 (>= $libc_version)
Essential: yes
Maintainer: Rafex Scripts <rafex@users.noreply.github.com>
Description: Upstream GNU Coreutils latest stable release
 This package replaces the distribution-provided Coreutils commands with the
 upstream GNU release. A later distribution upgrade may replace this build.
EOF

  dpkg-deb --build --root-owner-group "$stage" "$deb_path" >/dev/null ||
    die 'dpkg-deb no pudo construir el paquete'
  dpkg-deb --info "$deb_path" >/dev/null || die 'el DEB generado no pasó la validación'
  mv -f -- "$deb_path" "$DEB_DIR/$deb_name"
  printf 'Paquete generado: %s/%s\n' "$DEB_DIR" "$deb_name"
}

main() {
  parse_args "$@"
  validate_environment

  case "$ACTION" in
    --check)
      show_status || die "$PACKAGE no está instalado"
      ;;
    --status)
      show_status || true
      ;;
    --plan|--package|--apply)
      resolve_version
      local arch deb_name
      arch="$(dpkg --print-architecture)"
      deb_name="${PACKAGE}_${VERSION}-${DEBIAN_REVISION}_${arch}.deb"
      info "versión estable objetivo: $VERSION (https://ftp.gnu.org/gnu/coreutils/)"
      info 'verificar firma OpenPGP con huella fijada de Pádraig Brady'
      if [[ "$ACTION" == --package ]]; then
        info 'generar un DEB que se instala globalmente como paquete coreutils'
        info "salida: $DEB_DIR/$deb_name"
      else
        info "instalar solo para $USER en $LOCAL_BIN_DIR y dejar intactos los comandos globales"
        if [[ "$DEBIAN_COMPATIBLE" == true ]]; then
          info 'habilitar ACL, xattr, libcap, SELinux, OpenSSL, GMP y systemd'
        else
          info 'compilar sin las integraciones opcionales de Debian'
        fi
      fi
      [[ "$ACTION" != --plan ]] || exit 0
      check_build_tools
      [[ "$DEBIAN_COMPATIBLE" == false ]] || check_debian_compat_dependencies
      TEMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/gnu-coreutils.XXXXXX")"
      trap cleanup EXIT
      build_coreutils
      ;;
  esac
}

main "$@"
