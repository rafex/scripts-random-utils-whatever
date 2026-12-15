---
title: install_open_code_review_unix.sh
description: Instalar y actualizar Open Code Review desde los releases oficiales
tags:
  - instalación
  - code-review
  - cli
---

# install_open_code_review_unix.sh

Instala o actualiza el CLI `ocr` de Open Code Review desde el instalador y los
releases oficiales de Alibaba en macOS y Linux.

- **Ruta:** `scripts/install/install_open_code_review_unix.sh`
- **SO requerido:** macOS, Linux
- **Dependencias:** `bash`, `curl`, `env`, `mkdir`, `mktemp`, `rm`, `sh`, `shasum` o `sha256sum`

______________________________________________________________________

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

- macOS o Linux en arquitectura x86_64/amd64 o ARM64.
- Ejecutar como usuario normal; no se usa `sudo`.
- `curl` y acceso HTTPS a `open-codereview.ai` y GitHub durante `--apply`.
- `git >= 2.41` para usar OCR en repositorios.
- El instalador oficial requiere `shasum` o `sha256sum` para validar el release.

## Uso

```bash
just install-open-code-review --check
just install-open-code-review --plan
just install-open-code-review --apply
just install-open-code-review --status
```

La actualización usa el mismo instalador:

```bash
just update-open-code-review
```

## Opciones

| Opción | Alias | Descripción |
|---|---|---|
| `--check` | — | Comprueba el binario instalado y muestra su versión |
| `--status` | — | Muestra la versión instalada o indica que falta |
| `--plan` | — | Describe la instalación sin descargar ni escribir |
| `--apply` | — | Instala o actualiza desde el release estable |
| `--version X.Y.Z` | — | Instala una versión específica junto con `--apply` |
| `--help` | `-h` | Muestra la ayuda |

## Variables de entorno

| Variable | Uso |
|---|---|
| `HOME` | Directorio base del usuario |
| `OCR_INSTALL_DIR` | Destino del binario; predeterminado: `~/.local/bin` |
| `TMPDIR` | Ubicación temporal del instalador descargado |
| `PATH` | El instalador informa si el destino no está disponible en el PATH; no lo modifica |

Si se especifica `--version`, esta tiene prioridad sobre la versión estable más
reciente. `OCR_INSTALL_DIR` define el destino independientemente de la versión.
El script no carga archivos `.env`.

## Ejemplos

### Instalación recomendada

```bash
just install-open-code-review --apply
```

### Versión específica

```bash
just install-open-code-review --apply --version 1.14.14
```

### Actualizar

```bash
just update-open-code-review
```

### Instalar en otro directorio

```bash
OCR_INSTALL_DIR="$HOME/bin" just install-open-code-review --apply
```

## Protecciones de seguridad

- Descarga el instalador oficial por HTTPS y valida su sintaxis antes de ejecutarlo.
- El instalador upstream comprueba el SHA-256 publicado con cada release antes de instalar el binario.
- Instala en un directorio del usuario sin usar `sudo`.
- Rechaza ejecución como root y rutas administradas que sean enlaces simbólicos.
- No configura proveedores LLM, credenciales ni integraciones de agentes.

La comprobación de sintaxis no autentica el instalador descargado; su código se
ejecuta con los permisos del usuario actual.

## Fallos conocidos

### `no se pudo descargar el instalador oficial`

**Causa:** no hay conexión HTTPS con `open-codereview.ai` o el servidor devolvió un error.

**Solución:** comprueba la conexión y vuelve a ejecutar `--apply`.

### `no está instalado en ~/.local/bin`

**Causa:** `--check` se ejecutó antes de instalar `ocr` o se usó otro destino.

**Solución:** ejecuta `--apply` o define el mismo `OCR_INSTALL_DIR` usado durante la instalación.

### `checksum mismatch`

**Causa:** el binario descargado no coincide con el checksum publicado por el release.

**Solución:** no uses el archivo; revisa la conexión y repite la descarga más tarde.

## Changelog

### [Unreleased]

- Sin cambios pendientes.

### v1.0.0 — 2026-12-15

**feat:** añadir instalación y actualización de Open Code Review.

- Integrar el instalador upstream con validación de checksum y destino de usuario.
