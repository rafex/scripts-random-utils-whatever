---
title: project_sync_macos.py
description: Mantiene copias locales seleccionadas de proyectos Git y las concilia con Unison al montar el disco externo.
tags:
  - macos
  - unison
  - git
---

# project_sync_macos.py

Administra qué proyectos Git se mantienen físicamente en `~/Developer` y concilia esas copias con el repositorio del disco externo usando Unison.

- **Ruta:** `scripts/sync/project_sync_macos.py`
- **SO requerido:** macOS
- **Dependencias:** Python 3.11+, Unison, `diskutil`, `launchctl` (solo para el LaunchAgent)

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

- El disco externo debe estar montado y desbloqueado para inicializar, registrar, activar o conciliar proyectos.
- Unison debe estar instalado y accesible por `PATH`.
- Python 3.11 o superior, porque el script lee TOML con `tomllib` de la biblioteca estándar.
- Los proyectos registrados deben tener un directorio `.git`. Esta versión no admite worktrees enlazados donde `.git` sea un archivo.
- El volumen se identifica por su `VolumeUUID`; el nombre del volumen por sí solo no basta.

La configuración y base de datos se guardan en:

```text
~/Library/Application Support/rafex-project-sync/
├── config.toml
├── state.sqlite3
├── sync.lock
├── unison/
└── logs/
```

`config.toml` contiene rutas, UUID, ejecutable de Unison y límite local. `state.sqlite3` guarda el catálogo de proyectos, estados (`inactive`, `activating`, `active`, `evicting`) y último resultado. El script instalado se copia al mismo directorio de Application Support para que siga disponible con el disco externo desmontado.

## Uso

Inicializar desde el repositorio montado, instalar el CLI y LaunchAgent, registrar proyectos y activarlos. Después de activar los proyectos que necesitas localmente, cambia el enlace: `~/repository` apunta a `~/Developer`; las rutas mantienen su estructura relativa bajo ambas raíces.

```text
Volumen externo: /Volumes/apfs_ext_1tb/repository/<ruta>
Copia local:     ~/Developer/<ruta>
Enlace:          ~/repository -> ~/Developer
```

Después de inicializar, instalar el CLI local y LaunchAgent. El agente observa cambios en `/Volumes` y concilia proyectos activos al detectar el montaje del volumen configurado. También se puede ejecutar `project-sync sync` manualmente.

Para elegir proyectos, conecta el disco y abre la TUI con `project-sync tui` o `just project-sync-tui` desde este repositorio. Usa las flechas o `j`/`k` para moverte, `/` para buscar, espacio para marcar proyectos y Enter para confirmar. `q` o Escape cancela. Los proyectos activos aparecen en la lista y no se vuelven a seleccionar.

La TUI usa texto claro sobre negro y resalta la fila actual en amarillo. Si la terminal no admite colores, usa negrita e inversión de texto.

El límite predeterminado es **60 GB decimales** (`60000000000` bytes). En `config.toml`, `[limits].max_local_bytes` permite reducirlo. El gestor también comprueba el espacio libre real y estima el espacio temporal de Unison antes de activar o conciliar. Cuenta archivos, directorios y enlaces bajo la raíz local, incluidos los metadatos Git, redondeando al bloque local y considerando los bloques asignados. Reserva 64 MiB para operaciones y limita Unison a una transferencia simultánea. La lectura puede tardar en árboles grandes. El límite controla las operaciones del gestor, no las escrituras que hagan editores u otros programas directamente.

## Opciones

| Opción | Alias | Descripción |
|---|---|---|
| `init --external-root <ruta>` | — | Raíz del repositorio en el disco externo. Predeterminado: `/Volumes/apfs_ext_1tb/repository`. |
| `init --local-root <ruta>` | — | Raíz de copias locales. Predeterminado: `~/Developer`. |
| `init --repository-link <ruta>` | — | Enlace estable usado por proyectos. Predeterminado: `~/repository`. |
| `init --unison <comando>` | — | Ejecutable de Unison. Predeterminado: `unison`. |
| `init --link-local` | — | Cambia el enlace existente si apunta a la raíz externa, o lo crea si no existe. |
| `add <ruta-relativa>` | — | Registra un repositorio del volumen como inactivo; no copia archivos. |
| `activate <ruta-relativa>` | — | Sincroniza o reanuda la copia del proyecto bajo `~/Developer`. |
| `deactivate <ruta-relativa>` | — | Concilia primero y luego elimina solo la copia local; conserva la copia externa. |
| `sync [ruta-relativa]` | — | Concilia todos los proyectos activos o uno específico. |
| `list` | — | Muestra proyectos, estado y última conciliación. |
| `tui` | `just project-sync-tui` | Explora los repositorios del disco y permite seleccionar varios para copiarlos al local. |
| `status` | — | Muestra UUID, montaje, rutas y proyectos. |
| `link-local` | — | Cambia `~/repository` para que apunte a la raíz local configurada. |
| `install [--agent]` | — | Instala el CLI en `~/.local/bin/project-sync`; `--agent` instala el LaunchAgent. |
| `uninstall-agent` | — | Descarga y elimina el LaunchAgent; conserva configuración y base de datos. |

Las rutas de proyectos son relativas a `repository`, por ejemplo `github/rafex/mi-proyecto`. No se aceptan rutas absolutas ni segmentos `..`.

## Variables de entorno

| Variable | Uso |
|---|---|
| `HOME` | Resuelve `~/Developer`, `~/repository`, configuración e instalación local. |
| `PATH` | Busca el ejecutable de Unison y, al invocarlo, el CLI `~/.local/bin/project-sync`. |

No lee archivo `.env`. El proceso de Unison recibe internamente `UNISON` apuntando al directorio de archivos de estado bajo Application Support.

## Ejemplos

Inicializar con valores recomendados sin cambiar todavía el enlace existente:

```bash
just project-sync init
```

Instalar el comando local y el agente de montaje:

```bash
just install-project-sync
```

Registrar y activar los proyectos iniciales; luego actualizar el enlace:

```bash
project-sync add github/rafex/proyecto-a
project-sync activate github/rafex/proyecto-a
project-sync link-local
```

Seleccionar proyectos de forma interactiva:

```bash
project-sync tui
# Desde la raíz de este repositorio:
just project-sync-tui
```

Seleccionar y activar proyectos:

```bash
project-sync add github/rafex/proyecto-a
project-sync activate github/rafex/proyecto-a
project-sync add github/rafex/proyecto-b
project-sync activate github/rafex/proyecto-b
```

Conciliar manualmente, revisar estados o liberar espacio:

```bash
project-sync sync
project-sync list
project-sync deactivate github/rafex/proyecto-a
```

Configurar raíces explícitas:

```bash
python3 scripts/sync/project_sync_macos.py init \
  --external-root /Volumes/apfs_ext_1tb/repository \
  --local-root "$HOME/Developer" \
  --repository-link "$HOME/repository" \
  --link-local
```

## Protecciones de seguridad

- Solo concilia rutas de proyectos registradas; nunca recorre todo el disco ni la raíz completa del repositorio.
- Verifica el UUID del volumen antes de acceder al árbol externo.
- No sustituye un `~/repository` que no sea symlink al destino externo esperado.
- Rechaza symlinks como raíz de proyecto y comprueba que las rutas permanezcan bajo sus raíces configuradas.
- Detecta archivos `*.lock` bajo `.git` y no sincroniza durante operaciones Git activas.
- Unison mueve también los archivos de `.git`, pero no ejecuta merges ni entiende referencias Git; si ambas copias cambian el mismo archivo Git, el conflicto queda pendiente y no se libera la copia local.
- Unison se ejecuta en modo batch: propaga cambios no conflictivos y reporta código de salida distinto de cero para archivos omitidos o fallos. El gestor no elimina la copia local si la conciliación no terminó con código cero.
- Desactivar primero completa una conciliación satisfactoria. Solo entonces elimina la copia local y marca el proyecto inactivo. Al reactivarlo, Unison vuelve a inicializar su estado para copiar desde el externo sin interpretar la ausencia local como una orden de borrado.
- Un archivo de bloqueo evita ejecuciones simultáneas del gestor.
- El gestor impide operaciones que superen el límite local configurado o el espacio libre disponible; no permite configurar más de 60 GB.
- `deactivate` elimina de forma recursiva la copia local del proyecto registrado. Verifica que esté dentro de `~/Developer`; la copia externa no se borra.

## Fallos conocidos

### `No está montado el volumen esperado`

**Causa:** El disco no está desbloqueado/montado, o su UUID ya no coincide con el registrado.
**Solución:** Montar el volumen correcto y revisar `config.toml` si el disco fue reformateado.

### `Hay una operación Git activa o un lock pendiente`

**Causa:** Existe un archivo `*.lock` en `.git`, por ejemplo durante un commit o rebase.
**Solución:** Esperar a que Git termine. Si la operación ya terminó abruptamente, confirmar que no haya un proceso Git activo antes de retirar manualmente un lock obsoleto.

### Unison termina con código `1`

**Causa:** Unison omitió conflictos o archivos que requieren atención.
**Solución:** Revisar la salida y el log del proyecto, resolver el conflicto y ejecutar `project-sync sync` o `project-sync activate <ruta>` de nuevo.

### `parece ser un worktree Git enlazado`

**Causa:** El `.git` de la raíz es un archivo que apunta a metadatos fuera del proyecto.
**Solución:** Usar un clon Git normal bajo el repositorio externo.

## Changelog

### [Unreleased]
- Mejoras pendientes de release.

### v0.2.0 — 2026-12-16

**feat:** selección interactiva y límite de espacio local.

- TUI con búsqueda y selección múltiple de repositorios.
- Control de capacidad de 60 GB para activación y conciliación.

### v0.1.0 — 2026-12-15

**feat:** gestión local de proyectos con Unison.

- Configuración TOML y estado de proyectos en SQLite.
- Activación, conciliación automática al montar y liberación segura de copias locales.
- Instalador local y LaunchAgent para observar `/Volumes`.
