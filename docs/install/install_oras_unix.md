# install_oras_unix

Instala la última versión estable de ORAS CLI para trabajar con registros OCI.

- **Ruta:** `scripts/install/install_oras_unix.sh`
- **SO requerido:** macOS, Linux
- **Dependencias:** Bash, curl, tar, awk, install y sha256sum o shasum

## Índice

[Requisitos](#requisitos) · [Uso](#uso) · [Opciones](#opciones) · [Variables de entorno](#variables-de-entorno) · [Ejemplos](#ejemplos) · [Protecciones de seguridad](#protecciones-de-seguridad) · [Fallos conocidos](#fallos-conocidos) · [Changelog](#changelog)

## Requisitos

Acceso HTTPS a GitHub y permiso de escritura en el destino. El archivo debe estar disponible en el catálogo oficial para el sistema y la arquitectura del equipo.

## Uso

Ejecuta `just install-oras --apply` desde la raíz del repositorio.

## Opciones

| Opción | Alias | Descripción |
|---|---|---|
| `--check` | — | Muestra la versión instalada en el destino. Es la acción predeterminada. |
| `--plan` | — | Consulta la versión oficial y muestra el destino. |
| `--apply` | — | Descarga, verifica e instala ORAS. |
| `--help` | `-h` | Muestra la ayuda. |

## Variables de entorno

| Variable | Descripción |
|---|---|
| `ORAS_BIN_DIR` | Directorio absoluto de instalación. Tiene prioridad sobre `~/.local/bin`. |

## Ejemplos

```bash
just install-oras --plan
just install-oras --apply
just install-oras --check
ORAS_BIN_DIR="$HOME/bin" just install-oras --apply
```

## Protecciones de seguridad

Verifica el SHA-256 contra el archivo publicado por ORAS. Extrae solo el ejecutable y lo comprueba antes de reemplazar el destino.

## Fallos conocidos

### `ORAS no está instalado`

**Causa:** El ejecutable falta en el directorio de destino.

**Solución:** Ejecuta `just install-oras --apply` con el mismo valor de `ORAS_BIN_DIR`, si lo configuraste.

## Changelog

### [Unreleased]

- **feat:** instala ORAS CLI desde la última publicación oficial.
