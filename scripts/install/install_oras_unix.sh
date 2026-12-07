#!/usr/bin/env bash
# install_oras_unix.sh v1.0.0
set -euo pipefail

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

action="${1:---check}"
[[ $# -le 1 ]] || die 'se admite una sola opción'
case "$action" in
  --help|-h)
    printf '%s\n' 'Uso: install_oras_unix.sh [--check|--plan|--apply]' \
      'ORAS_BIN_DIR define el destino (predeterminado: ~/.local/bin).'
    exit 0 ;;
  --check|--plan|--apply) ;;
  *) die "opción desconocida: $action" ;;
esac

bin_dir="${ORAS_BIN_DIR:-$HOME/.local/bin}"
[[ "$bin_dir" == /* ]] || die 'ORAS_BIN_DIR debe ser una ruta absoluta'
if [[ "$action" == --check ]]; then
  [[ -x "$bin_dir/oras" ]] || die "ORAS no está instalado en $bin_dir"
  exec "$bin_dir/oras" version
fi

case "$(uname -s)" in
  Linux) os=linux ;;
  Darwin) os=darwin ;;
  *) die 'sistema operativo no soportado' ;;
esac
case "$(uname -m)" in
  x86_64|amd64) arch=amd64 ;;
  aarch64|arm64) arch=arm64 ;;
  armv7l) arch=armv7 ;;
  *) die 'arquitectura no soportada' ;;
esac
repo=https://github.com/oras-project/oras/releases
release="$(curl -fsSL --retry 3 -o /dev/null -w '%{url_effective}' "$repo/latest")"
tag="${release##*/}"
[[ "$release" == "$repo/tag/$tag" && "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] ||
  die "no se pudo resolver una versión estable: $release"
version="${tag#v}"
archive="oras_${version}_${os}_${arch}.tar.gz"
printf 'ORAS %s (%s/%s) → %s/oras\n' "$version" "$os" "$arch" "$bin_dir"
[[ "$action" == --apply ]] || exit 0

temporary="$(mktemp -d)"
staged=''
trap 'rm -rf -- "$temporary"; if [[ -n "$staged" ]]; then rm -f -- "$staged"; fi' EXIT
curl -fsSL --retry 3 "$repo/download/$tag/$archive" -o "$temporary/$archive"
curl -fsSL --retry 3 "$repo/download/$tag/oras_${version}_checksums.txt" -o "$temporary/checksums"
expected="$(awk -v file="$archive" '$2 == file || $2 == "*" file {print $1}' "$temporary/checksums")"
[[ "$expected" =~ ^[[:xdigit:]]{64}$ ]] || die "SHA-256 ausente o inválido para $archive"
if command -v sha256sum >/dev/null; then
  checksum="$(sha256sum < "$temporary/$archive")"
else
  checksum="$(shasum -a 256 < "$temporary/$archive")"
fi
[[ "${checksum%% *}" == "$expected" ]] || die "SHA-256 incorrecto para $archive"

tar -xOzf "$temporary/$archive" oras > "$temporary/oras"
mkdir -p -- "$bin_dir"
[[ ! -d "$bin_dir/oras" ]] || die "$bin_dir/oras es un directorio"
staged="$(mktemp "$bin_dir/.oras.XXXXXX")"
install -m 0755 "$temporary/oras" "$staged"
"$staged" version
mv -f -- "$staged" "$bin_dir/oras"
