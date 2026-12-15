---
title: install_codebase_memory_mcp_unix.sh
description: Instalar y actualizar codebase-memory-mcp desde los releases oficiales
tags:
  - instalación
  - mcp
  - codebase-memory
---

# install_codebase_memory_mcp_unix.sh

Instala o actualiza `codebase-memory-mcp` desde los releases oficiales de
DeusData y registra su servidor MCP en Claude Code, Codex y OpenCode.

- **Ruta:** `scripts/install/install_codebase_memory_mcp_unix.sh`
- **SO requerido:** macOS, Linux
- **Dependencias:** `bash`, `curl`, `env`, `mkdir`, `mktemp`, `opencode`, `rm`; herramientas del sistema para extraer el release y `sha256sum` o `shasum` para verificarlo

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
- Los clientes objetivo se configuran en el usuario actual si están disponibles.
- `opencode` CLI es necesario para registrar el servidor en OpenCode.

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
| `--plan` | — | Describe la instalación y la integración sin descargar ni escribir |
| `--apply` | — | Instala/actualiza el binario y configura MCP para Claude Code, Codex y OpenCode |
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
- Limita la configuración a Claude Code y Codex; registra OpenCode con `opencode mcp add` para respetar el esquema v2.
- Rechaza ejecución como root y rutas administradas que sean enlaces simbólicos.
- El instalador del proveedor activa el binario y coordina la actualización del daemon.
- Escribe las entradas MCP, skills e instrucciones administradas por upstream en Claude Code y Codex; usa la CLI nativa para OpenCode.
- El instalador upstream puede agregar el directorio de destino a `~/.bashrc`.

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

### `Connection closed: MCP server process exited with code 0`

**Causa:** OpenCode puede conservar el estado de una sesión MCP que el instalador upstream detuvo durante la actualización.

**Solución:** reinicia la sesión de OpenCode y comprueba la conexión con `opencode mcp list`.

## Changelog

### [Unreleased]

- **feat:** configurar automáticamente las integraciones MCP para Claude Code, Codex y OpenCode.
- **fix:** registrar OpenCode con su CLI nativa para soportar el esquema v2.

### v1.0.0 — 2026-12-15

**feat:** añadir instalación y actualización de codebase-memory-mcp.

- Integrar el instalador upstream con validación de checksum.
