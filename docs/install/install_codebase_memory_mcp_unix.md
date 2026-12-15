---
title: install_codebase_memory_mcp_unix.sh
description: Instalar y actualizar codebase-memory-mcp desde los releases oficiales
tags:
  - instalación
  - mcp
  - codebase-memory
---

# install_codebase_memory_mcp_unix.sh

Instala o actualiza `codebase-memory-mcp` desde el instalador y los releases
oficiales de DeusData en macOS y Linux.

- **Ruta:** `scripts/install/install_codebase_memory_mcp_unix.sh`
- **SO requerido:** macOS, Linux
- **Dependencias:** `bash`, `curl`, `env`, `mkdir`, `mktemp`, `rm`; herramientas del sistema para extraer el release y `sha256sum` o `shasum` para verificarlo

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
- `curl` y acceso HTTPS a GitHub durante `--apply`.
- El instalador oficial valida SHA-256 antes de activar el binario.

## Uso

```bash
just install-codebase-memory-mcp --check
just install-codebase-memory-mcp --plan
just install-codebase-memory-mcp --apply
just install-codebase-memory-mcp --status
```

La actualización usa el mismo instalador idempotente:

```bash
just update-codebase-memory-mcp
```

## Opciones

| Opción | Alias | Descripción |
|---|---|---|
| `--check` | — | Comprueba el binario instalado y muestra su versión |
| `--status` | — | Muestra la versión instalada o indica que falta |
| `--plan` | — | Describe la instalación sin descargar ni escribir |
| `--apply` | — | Instala o actualiza desde el release estable |
| `--version X.Y.Z` | — | Instala una versión estable específica junto con `--apply` |
| `--help` | `-h` | Muestra la ayuda |

## Variables de entorno

| Variable | Uso |
|---|---|
| `HOME` | Directorio base del usuario |
| `CBM_BIN_DIR` | Destino del binario; predeterminado: `~/.local/bin` |
| `TMPDIR` | Ubicación temporal del instalador descargado |
| `PATH` | El instalador upstream puede agregar `~/.local/bin` a `~/.bashrc` para que el comando quede disponible en shells futuros |

Si se especifica `--version`, esta tiene prioridad sobre la versión estable más
reciente. `CBM_BIN_DIR` define el destino independientemente de la versión.
El script no carga archivos `.env`.

## Ejemplos

### Instalación recomendada

```bash
just install-codebase-memory-mcp --apply
```

### Versión específica

```bash
just install-codebase-memory-mcp --apply --version 0.13.0
```

### Actualizar

```bash
just update-codebase-memory-mcp
```

### Instalar en otro directorio

```bash
CBM_BIN_DIR="$HOME/bin" just install-codebase-memory-mcp --apply
```

## Protecciones de seguridad

- Descarga el instalador solo por HTTPS y valida su sintaxis antes de ejecutarlo.
- Usa el instalador oficial, que verifica el SHA-256 del archivo de release antes de instalarlo.
- Omite la configuración automática de clientes MCP (`--skip-config`).
- Rechaza ejecución como root y rutas administradas que sean enlaces simbólicos.
- El instalador del proveedor activa el binario y coordina la actualización del daemon.
- `--skip-config` omite la configuración de clientes; el instalador upstream puede agregar el directorio de destino a `~/.bashrc`.

La comprobación de sintaxis no autentica el instalador descargado; su código se
ejecuta con los permisos del usuario actual.

## Fallos conocidos

### `no se pudo descargar el instalador oficial`

**Causa:** no hay conexión HTTPS con GitHub o el servidor devolvió un error.

**Solución:** comprueba la conexión y vuelve a ejecutar `--apply`.

### `no está instalado en ~/.local/bin`

**Causa:** `--check` se ejecutó antes de instalar el binario o se usó otro destino.

**Solución:** ejecuta `--apply` o define el mismo `CBM_BIN_DIR` usado durante la instalación.

### `el SHA-256 ... no coincide`

**Causa:** el archivo descargado no coincide con el checksum publicado por el release.

**Solución:** no uses el archivo; revisa la conexión y repite la descarga más tarde.

## Changelog

### [Unreleased]

- Sin cambios pendientes.

### v1.0.0 — 2026-12-15

**feat:** añadir instalación y actualización de codebase-memory-mcp.

- Integrar el instalador upstream con validación de checksum y sin configuración automática de clientes.
