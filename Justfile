# =============================================================================
# Justfile — Task Runner
# Responsabilidad: lanzar scripts del repositorio desde la raíz.
# NO construye ni empaqueta. Para eso usar: make
# =============================================================================

import 'just/install.just'
import 'just/macos.just'
import 'just/hardware.just'
import 'just/dev.just'
import 'just/network.just'
import 'just/display.just'
import 'just/system.just'
import 'just/backup.just'
import 'just/sync.just'

# Listar todas las tareas disponibles
default:
    @just --list --unsorted
