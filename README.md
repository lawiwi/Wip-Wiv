# Wip-Wiv

Aplicación de escritorio para inventario y ventas de dos negocios. Consulta `AGENTS.md` para las reglas del proyecto.

## Puesta en marcha (Windows, PowerShell)
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
    alembic upgrade head
    python -m app.main