# Administrar copias locales y conciliarlas con Unison.
# Uso desde el repo montado: just project-sync init
project-sync *args:
    python3 scripts/sync/project_sync_macos.py {{args}}

# Seleccionar proyectos externos para copiar al disco local.
project-sync-tui:
    python3 scripts/sync/project_sync_macos.py tui

# Instalar el CLI local y el LaunchAgent que observa /Volumes.
# Ejecutar después de project-sync init.
install-project-sync:
    python3 scripts/sync/project_sync_macos.py install --agent
