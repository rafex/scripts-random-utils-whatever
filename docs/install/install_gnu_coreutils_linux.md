---
title: install_gnu_coreutils_linux.sh
description: Instala GNU Coreutils en el usuario actual y puede generar un DEB global
tags:
  - instalación
  - GNU
  - Debian
---

# install_gnu_coreutils_linux.sh

Descarga, verifica y compila el release estable más reciente de GNU Coreutils.
`--apply` instala los comandos con sus nombres habituales para el usuario actual,
sin modificar la instalación global. `--package` genera por separado un DEB global.

- **Ruta:** `scripts/install/install_gnu_coreutils_linux.sh`
- **SO requerido:** Linux
- **Dependencias:** `bash`, `curl`, `gcc`, `gawk`, `gettext`, `gpg`, `gpgv`, `make`, `perl`, `tar`, `xz`; `dpkg`, `dpkg-deb`, `dpkg-query` para `--package`

---

## Índice

- [Requisitos](#requisitos)
- [Uso](#uso)
- [Opciones](#opciones)
- [Variables de entorno](#variables-de-entorno)
- [Ejemplos](#ejemplos)
- [Protecciones de seguridad](#protecciones-de-seguridad)
- [Fallos conocidos](#fallos-conocidos)
- [Changelog](#changelog)

## Requisitos

- Linux; Debian o derivada compatible con APT para generar el DEB opcional.
- Conexión HTTPS con `ftp.gnu.org`.
- Espacio temporal para descargar y compilar Coreutils.
- `gpg` y `gpgv` para validar la firma OpenPGP con la huella fijada del mantenedor.
- `gcc`, `make`, `tar` y `xz` para compilar el código fuente.
- `gettext` (`msgfmt`, `msgmerge`, `xgettext`) para construir los catálogos de traducción.
- `gawk` y `perl` para generar archivos durante la compilación.
- Para la variante compatible con Debian: `libacl1-dev`, `libattr1-dev`, `libcap-dev`, `libselinux-dev` (en algunas versiones `libselinux1-dev`), `libssl-dev`, `libgmp-dev` y `libsystemd-dev`.
- `dpkg-deb` y `dpkg-query` solo para la opción `--package`.
- `~/.local/bin` debe aparecer antes que `/usr/bin` en `PATH` para que el shell elija las versiones locales. El instalador no cambia archivos de configuración del shell.

## Uso

```bash
just install-gnu-coreutils --check
just install-gnu-coreutils --plan
just install-gnu-coreutils --apply
just install-gnu-coreutils-compatible
just update-gnu-coreutils
just package-gnu-coreutils
```

`--apply` guarda cada compilación en un directorio único bajo
`~/.local/opt/gnu-coreutils/<versión>/<perfil>/` y enlaza los comandos
(`ls`, `cp`, `rm`, etc.) desde `~/.local/bin`. Los comandos locales
tienen prioridad para este usuario; los archivos y paquetes globales quedan
intactos. En esta máquina `~/.local/bin` ya está antes que `/usr/bin` en `PATH`.

`--package` genera un DEB `coreutils` en `dist/packages/`. Instalar ese DEB con
APT sí reemplaza los comandos globales; la acción `--apply` no usa el DEB ni APT.

## Opciones

| Opción | Alias | Descripción |
|---|---|---|
| `--check` | — | Comprueba si existe la instalación de usuario y muestra su versión |
| `--status` | — | Muestra la versión local activa o `missing` |
| `--plan` | — | Consulta la versión estable y describe el destino de la acción |
| `--package` | — | Descarga, verifica, compila y genera el DEB global sin instalarlo |
| `--apply` | — | Instala o actualiza para el usuario actual; no requiere root |
| `--debian-compatible` | — | Activa ACL, xattr, libcap, SELinux, OpenSSL, GMP y systemd; requiere `--apply` |
| `--version X.Y[.Z]` | — | Fija una versión disponible en el servidor de GNU |
| `--jobs N` | — | Limita el paralelismo de compilación |
| `--help` | `-h` | Muestra la ayuda |

La revisión del DEB se llama `99rafex1` para distinguirlo de una compilación de
la distribución.

## Variables de entorno

| Variable | Predeterminado | Descripción |
|---|---|---|
| `COREUTILS_LOCAL_ROOT` | `~/.local/opt/gnu-coreutils` | Raíz de las versiones compiladas para el usuario |
| `COREUTILS_BIN_DIR` | `~/.local/bin` | Directorio de enlaces de comandos locales |
| `COREUTILS_DEB_DIR` | `<repo>/dist/packages` | Directorio absoluto para guardar el DEB global |
| `COREUTILS_JOBS` | Procesadores disponibles, máximo 8 | Procesos de compilación; `--jobs` tiene prioridad |

La versión indicada con `--version` prevalece sobre la resolución automática de
la última versión. `--jobs N` prevalece sobre `COREUTILS_JOBS`.

## Ejemplos

Instalar la versión estable para el usuario actual, sin `sudo`:

```bash
just install-gnu-coreutils --apply
```

Actualizar la instalación local:

```bash
just update-gnu-coreutils
```

Instalar o actualizar con las integraciones habilitadas como en Debian:

```bash
just install-gnu-coreutils-compatible
```

La variante usa las opciones `--enable-acl`, `--enable-xattr`, `--enable-libcap`,
`--with-selinux`, `--with-openssl=yes`, `--with-libgmp` y `--with-systemd`.
En Debian estas opciones requieren los paquetes de desarrollo indicados arriba.
Instálalos si hace falta con:

```bash
sudo apt install libacl1-dev libattr1-dev libcap-dev libselinux-dev libssl-dev \
  libgmp-dev libsystemd-dev
```

Generar el DEB global sin instalarlo:

```bash
just package-gnu-coreutils
```

Elegir la versión, rutas locales y paralelismo:

```bash
COREUTILS_LOCAL_ROOT="$HOME/.local/opt/gnu-coreutils" \
COREUTILS_BIN_DIR="$HOME/.local/bin" COREUTILS_JOBS=4 \
  just install-gnu-coreutils --apply --version 9.12
```

## Protecciones de seguridad

- Descarga por HTTPS y verifica la firma del tarball con una huella OpenPGP fijada.
- `--apply` rechaza ejecutarse como root y solo escribe bajo las rutas locales configuradas.
- Mantiene cada versión compilada en su propio directorio y apunta `~/.local/bin` a ella.
- La variante compatible exige que estén instaladas todas las dependencias `-dev`; si falta alguna, termina antes de descargar y compilar.
- No modifica `/usr/bin`, el paquete `coreutils` de Debian ni la configuración del shell.
- `--package` solo crea el DEB. Si se instala manualmente con APT, reemplaza de forma global el paquete esencial `coreutils`.

## Fallos conocidos

### `los comandos locales todavía muestran la versión de Debian`

**Causa:** `~/.local/bin` no aparece antes de `/usr/bin` en `PATH`, o Bash conserva una ruta cacheada.

**Solución:** antepone `~/.local/bin` a `PATH` y ejecuta `hash -r` en Bash.

### `la firma OpenPGP del tarball no es válida`

**Causa:** el tarball no coincide con la firma publicada o el keyring no contiene una firma válida del mantenedor esperado.

**Solución:** no instales el archivo; comprueba la conexión y vuelve a descargar desde `ftp.gnu.org`.

### `falta la dependencia de compilación: gcc` (o herramienta similar)

**Causa:** faltan herramientas necesarias para compilar Coreutils.

**Solución:** instala `build-essential`, `gettext`, `gnupg`, `gawk`, `perl`, `xz-utils` y `curl` desde APT y repite el comando.

## Changelog

### [Unreleased]

- Sin cambios pendientes.

### v2.1.1 — 2026-12-15

**fix:** instalar cada compilación en un directorio único antes de activar sus enlaces.

- Evitar reemplazar un ejecutable mientras está en ejecución durante una actualización local.

### v2.1.0 — 2026-12-15

**feat:** añadir una variante local con las integraciones de Debian.

- Habilitar ACL, xattr, libcap, SELinux, OpenSSL, GMP y systemd.
- Añadir la tarea `install-gnu-coreutils-compatible`.

### v2.0.0 — 2026-12-15

**feat:** instalar los comandos de GNU Coreutils solo para el usuario actual.

- Enlazar los nombres originales desde `~/.local/bin` y conservar intacta la instalación global.
- Mantener la generación opcional del DEB global.
