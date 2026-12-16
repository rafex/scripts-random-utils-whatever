---
title: install_albert_upstream_linux.sh
description: Compila Albert v35.1.0 upstream en el espacio del usuario y lo configura como launcher principal de i3.
tags:
  - instalación
  - albert
  - i3
---

# install_albert_upstream_linux.sh

Compila la etiqueta oficial `v35.1.0` de Albert y coloca el resultado bajo
`~/.local` (binario, librería, plugins y recursos), sin tocar el paquete de
APT que gestiona [install_albert_linux.sh](install_albert_linux.md). Con
`--i3-shortcut`, configura Albert en `Super+Space`, conserva Ulauncher como
alternativa en `Super+U`, inicia Albert en la sesión actual y deja la
configuración lista para futuras sesiones de i3.

Alternativa a `install_albert_linux.sh` cuando el paquete publicado en el
repositorio OBS oficial tiene dependencias que Debian sid todavía no
satisface (ver [Fallos conocidos](#fallos-conocidos) del otro script):
compilar aquí mismo enlaza el binario contra las bibliotecas que
realmente están instaladas en esta máquina, evitando ese desfase de
versiones por completo.

- **Ruta:** `scripts/install/install_albert_upstream_linux.sh`
- **SO requerido:** Linux (Debian)
- **Dependencias:** bash, git, CMake, Ninja/Make, un compilador C++,
  dependencias de desarrollo de Qt6, y `sudo` únicamente para instalar
  esas dependencias vía APT.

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

El instalador está pensado para Debian. Requiere conexión para clonar el
código oficial de Albert (y sus ~30 submódulos: `i18n`, `lib/QHotkey`,
`lib/QNotification` y cada `plugins/<nombre>`) durante `--apply`, y
espacio para las fuentes y la compilación bajo
`~/.local/share/rafex/albert/`.

La compilación fija la etiqueta oficial `v35.1.0` y comprueba que el
commit obtenido coincide exactamente con
`21d0b78dafc53d3ea9aebd139b26bf1ae8ea115b`. El resultado se instala
completo (binario, `libalbert`, plugins y recursos) bajo `~/.local` vía
`cmake --install`, así que no requiere `sudo` para el paso de
instalación en sí — solo para las dependencias de compilación que falten.

Las dependencias de compilación son las mismas que usa el Dockerfile
oficial de CI (`.docker/ubuntu.Dockerfile` en `albertlauncher/albert`),
con dos ajustes de nombre verificados en vivo contra Debian sid: el
paquete se llama `qt6-svg-dev` (no `libqt6svg6-dev`), y no hace falta
`libqt6opengl6-dev` porque en Debian esos encabezados ya vienen
provistos por `qt6-base-dev`.

## Uso

```bash
just install-albert-upstream --check
just install-albert-upstream --plan
just install-albert-upstream --apply
just install-albert-upstream --apply --i3-shortcut
just install-albert-upstream --status
```

En el perfil ThinkPad, `Super+Space` abre Albert y `Super+U` abre Ulauncher.

## Opciones

| Opción | Alias | Descripción |
|---|---|---|
| `--check` | — | Comprueba Debian, dependencias y rutas sin modificar (default). |
| `--plan` | — | Muestra origen, commit, rutas y paquetes faltantes sin escribir. |
| `--apply` | — | Instala dependencias faltantes, clona/actualiza las fuentes, compila e instala en `~/.local`. |
| `--i3-shortcut` | — | Solo junto con `--apply`: agrega el bloque administrado de Albert, usa `Super+Space` para abrirlo, recarga i3 e inicia Albert. Ulauncher queda en `Super+U`. |
| `--status` | — | Muestra versión, commit local e i3 sin modificar. |
| `--help` | `-h` | Muestra la ayuda. |

## Variables de entorno

| Variable | Descripción |
|---|---|
| `XDG_DATA_HOME` | Cambia dónde viven las fuentes y la compilación; por defecto `~/.local/share`. |
| `XDG_CONFIG_HOME` | Determina dónde se comprueba el perfil i3; por defecto `~/.config`. |

No se leen archivos `.env` ni se aceptan credenciales.

## Ejemplos

### Forma recomendada: inspeccionar antes de compilar

```bash
just install-albert-upstream --check
just install-albert-upstream --plan
just install-albert-upstream --apply
```

### Instalar y probar desde i3

```bash
just install-albert-upstream --apply --i3-shortcut
# En i3: Super+Space abre Albert; Super+U abre Ulauncher.
```

### Comprobación posterior

```bash
just install-albert-upstream --status
~/.local/bin/albert --version
```

## Protecciones de seguridad

- Solo `--apply` modifica el equipo.
- `sudo` se usa únicamente para `apt-get update`/`apt-get install` de
  dependencias de compilación faltantes; la compilación y la instalación
  en sí corren como usuario normal, sin `sudo`.
- El script rechaza ejecutarse como root.
- El origen Git debe ser exactamente
  `https://github.com/albertlauncher/albert.git`, las fuentes deben
  estar limpias (`git status --porcelain`, ignorando submódulos) y la
  etiqueta `v35.1.0` debe resolver exactamente al commit
  `21d0b78dafc53d3ea9aebd139b26bf1ae8ea115b` antes de compilar.
- Instala exclusivamente bajo `~/.local` (vía `CMAKE_INSTALL_PREFIX`);
  nunca toca `/usr`, el paquete de APT que gestiona
  `install_albert_linux.sh`, ni ningún archivo fuera de ese árbol.
- Sin `--i3-shortcut`, no modifica i3 ni inicia Albert.
- `--i3-shortcut` solo administra su bloque marcado, respalda el archivo
  i3 y rechaza modificarlo si `Super+Space` ya tiene otra asignación.
- El bloque de i3 inicia Albert con el backend X11 (`--platform xcb`) en
  cada sesión; `Super+Space` usa `albert toggle` para alternar su ventana.
- `Super+U` queda para `ulauncher-toggle` como launcher alternativo.

## Fallos conocidos

### `la compilación no produjo build/bin/albert`

**Causa:** faltan dependencias de desarrollo, el checkout no corresponde
a `v35.1.0`, o CMake/Ninja terminaron con error (revisa la salida
completa de `cmake --build`, suele señalar qué plugin falló).

**Solución:** ejecuta `--check` para confirmar qué paquetes faltan, y
`--plan` para ver el commit y las rutas antes de reintentar. No inicies
el binario hasta que `--status` muestre `v35.1.0`.

### `commit inesperado para v35.1.0`

**Causa:** la etiqueta remota cambió, el checkout local fue alterado, o
el origen no es el repositorio oficial de `albertlauncher/albert`.

**Solución:** no fuerces la compilación. Conserva el árbol en
`~/.local/share/rafex/albert/` para inspección y revisa la etiqueta en
el repositorio oficial antes de actualizar el commit fijado en este
script.

### El paquete de APT y el binario compilado coexisten con resultados distintos

**Causa:** `install_albert_linux.sh` (OBS) y este script instalan en
rutas distintas (`/usr/bin/albert` vs `~/.local/bin/albert`); si algún
día ambos quedan instalados, `~/.local/bin` suele resolver primero en
`$PATH` — `--status` avisa de esta coexistencia.

**Solución:** no es un error; decide cuál prefieres con
`command -v albert` y ajusta `$PATH` u orden de instalación según
convenga. Ninguno de los dos scripts desinstala al otro.

### `Super+Space ya está asignado en i3`

**Causa:** el instalador detectó una asignación existente fuera del bloque
que administra para Albert.

**Solución:** elige otro atajo manualmente o libera `Super+Space` en
`~/.config/i3/config` y vuelve a ejecutar `--apply --i3-shortcut`.

### `error while loading shared libraries: libalbert.so`

**Causa:** el ejecutable no encuentra la biblioteca local instalada bajo
`~/.local/lib`.

**Solución:** vuelve a ejecutar `just install-albert-upstream --apply` para
regenerar el RPATH e instalar el binario con la ruta relativa a `~/.local`.

## Changelog

### [Unreleased]

### v1.2.0 — 2026-12-16

**feat:** Albert pasa a ser el launcher principal del perfil i3 ThinkPad.

- Asigna `Super+Space` a Albert y conserva Ulauncher en `Super+U`.
- Migra el bloque de prueba anterior al bloque administrado de Albert.

### v1.1.1 — 2026-12-16

**fix:** configura el RPATH para las bibliotecas instaladas en `~/.local`.

- Hace que Albert encuentre `libalbert` y sus plugins al ejecutarse fuera del
  árbol de compilación.

### v1.1.0 — 2026-12-16

**feat:** configuración opcional de Albert para probarlo en i3.

- Agrega `--i3-shortcut` con binding `Super+U` y autostart X11, sin cambiar
  el launcher principal `Super+Space`.
- Inicia Albert en la sesión actual y respalda la configuración i3 antes de
  modificarla.
