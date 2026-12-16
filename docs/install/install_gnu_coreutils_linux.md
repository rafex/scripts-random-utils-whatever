---
title: install_gnu_coreutils_linux.sh
description: Compila y empaqueta GNU Coreutils como reemplazo del paquete Debian
tags:
  - instalación
  - GNU
  - Debian
---

# install_gnu_coreutils_linux.sh

Descarga, verifica y compila el release estable más reciente de GNU Coreutils,
lo empaqueta como actualización del paquete Debian `coreutils` y opcionalmente
lo instala con APT usando los nombres originales de los comandos.

- **Ruta:** `scripts/install/install_gnu_coreutils_linux.sh`
- **SO requerido:** Linux
- **Dependencias:** `bash`, `curl`, `gcc`, `gawk`, `gettext`, `gpg`, `gpgv`, `make`, `perl`, `tar`, `xz`, `dpkg`, `dpkg-deb`, `dpkg-query`; `apt-get` y `sudo` para `--apply`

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

- Debian o distribución derivada compatible con APT.
- Conexión HTTPS con `ftp.gnu.org`.
- Espacio temporal para descargar y compilar Coreutils.
- `gpg` y `gpgv` para validar la firma OpenPGP con la huella fijada del mantenedor.
- `gcc`, `make`, `tar` y `xz` para compilar el código fuente.
- `gettext` (`msgfmt`, `msgmerge`, `xgettext`) para construir los catálogos de traducción incluidos en el release.
- `gawk` y `perl` para generar archivos durante la compilación.
- `dpkg-deb` para crear el paquete local.
- `sudo` para instalarlo cuando no se ejecuta como root.

## Uso

```bash
just install-gnu-coreutils --check
just install-gnu-coreutils --plan
just package-gnu-coreutils
just install-gnu-coreutils --apply
just update-gnu-coreutils
```

El paquete se guarda por omisión en `dist/packages/`. Se llama `coreutils` y
ocupa rutas originales como `/usr/bin/ls`, `/usr/bin/cp` y `/usr/bin/rm`, por lo
que APT lo trata como reemplazo del paquete `coreutils` instalado. Los comandos
mantienen sus nombres habituales. Los manuales Info, catálogos de traducción y
`libstdbuf.so` usan directorios propios. Una actualización futura desde los
repositorios de la distribución puede sustituir esta compilación upstream.

## Opciones

| Opción | Alias | Descripción |
|---|---|---|
| `--check` | — | Comprueba si está instalada esta compilación y muestra su versión |
| `--status` | — | Muestra la versión instalada o `missing` |
| `--plan` | — | Consulta la versión estable y describe el paquete que se generaría |
| `--package` | — | Descarga, verifica, compila y genera el `.deb` sin instalarlo |
| `--apply` | — | Genera el `.deb` e instala/actualiza con APT |
| `--version X.Y[.Z]` | — | Fija una versión disponible en el servidor de GNU |
| `--jobs N` | — | Limita el paralelismo de compilación |
| `--help` | `-h` | Muestra la ayuda |

La versión del paquete DEB agrega la revisión `99rafex1` a la versión upstream
para que APT la distinga de una compilación normal de la distribución.

## Variables de entorno

| Variable | Predeterminado | Descripción |
|---|---|---|
| `COREUTILS_DEB_DIR` | `<repo>/dist/packages` | Directorio absoluto para guardar el `.deb` |
| `COREUTILS_JOBS` | Procesadores disponibles, máximo 8 | Número de procesos de compilación; `--jobs` tiene prioridad |

La versión indicada con `--version` prevalece sobre la resolución automática de
la última versión. `--jobs N` prevalece sobre `COREUTILS_JOBS`.

## Ejemplos

Generar el paquete estable más reciente sin instalarlo:

```bash
just package-gnu-coreutils
```

Instalar o actualizar el paquete estable:

```bash
just update-gnu-coreutils
```

Fijar versión, salida y paralelismo:

```bash
COREUTILS_DEB_DIR="$HOME/packages" COREUTILS_JOBS=4 \
  just install-gnu-coreutils --package --version 9.12
```

Instalar el `.deb` generado manualmente:

```bash
sudo apt-get install ./dist/packages/coreutils_9.12-99rafex1_amd64.deb
```

## Protecciones de seguridad

- Descarga por HTTPS desde el servidor oficial de GNU.
- Comprueba la firma OpenPGP del tarball con el keyring de GNU y una huella completa fijada.
- Construye en un directorio temporal y crea el paquete sin ejecutar `make install` sobre el sistema.
- El paquete declara `Essential: yes` y usa el nombre Debian `coreutils`, así APT actualiza el paquete dueño de los comandos en lugar de instalar archivos competidores.
- Reemplaza comandos esenciales del sistema como `ls`, `cp`, `rm`, `mv` y `chmod`; si la instalación se interrumpe o el paquete resulta incompatible, tareas administrativas pueden fallar.
- Aísla manuales Info, catálogos y bibliotecas auxiliares en rutas propias.
- Una actualización posterior de los repositorios puede reinstalar la compilación de la distribución. Vuelve a ejecutar `just update-gnu-coreutils` para recuperar el release upstream.
- `--package` no requiere root; `--apply` delega la instalación a APT y requiere privilegios administrativos.

## Fallos conocidos

### `la firma OpenPGP del tarball no es válida`

**Causa:** el tarball no coincide con la firma publicada o el keyring no contiene una firma válida del mantenedor esperado.

**Solución:** no instales el archivo; comprueba la conexión y vuelve a descargar desde `ftp.gnu.org`.

### `falta la dependencia de compilación: gcc` (o herramienta similar)

**Causa:** faltan herramientas necesarias para compilar Coreutils.

**Solución:** instala `build-essential`, `gettext`, `gnupg`, `gawk`, `perl`, `xz-utils` y `curl` desde APT y repite el comando.

### `APT no pudo instalar el DEB generado`

**Causa:** APT no pudo resolver dependencias o no se completó la autenticación administrativa.

**Solución:** revisa el error de APT y ejecuta `sudo apt-get install <ruta-al-deb>`.

### `APT reemplazó GNU Coreutils upstream con su propia versión`

**Causa:** el paquete se llama `coreutils` y las actualizaciones de la distribución pueden instalar otra versión del mismo paquete.

**Solución:** vuelve a ejecutar `just update-gnu-coreutils` después de actualizar el sistema.

## Changelog

### [Unreleased]

- Sin cambios pendientes.

### v1.0.0 — 2026-12-15

**feat:** crear e instalar GNU Coreutils reciente como paquete `.deb` para Debian.

- Verificar releases con OpenPGP.
- Construir `coreutils` como actualización del paquete Debian, usando los nombres originales de los comandos.
- Mantener manuales Info, traducciones y biblioteca auxiliar en rutas separadas.
