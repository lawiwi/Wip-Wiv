# Registro de decisiones

| Fecha | Decisión | Motivo |
|---|---|---|
| 2026-12-20 | Un solo computador principal con la base de datos | Simplicidad y consistencia del inventario |
| 2026-12-20 | Sin sincronización offline entre bases | Es la parte más compleja; se evita |
| 2026-12-20 | Sin integración con la DIAN; comprobante interno con QR | Alcance del negocio |
| 2026-12-20 | UUIDv7 como texto en SQLite (con alternativa manual si Python no trae `uuid.uuid7`) | Identificadores únicos sin depender de la versión de Python |
| 2026-12-20 | Inventario como libro de movimientos | Auditoría, anulaciones y reconstrucción |
| 2026-12-20 | Alembic con render_as_batch y convención de nombres | SQLite limita ALTER TABLE |
| 2026-12-20 | Versiones fijadas en `requirements-lock.txt` y rangos en `pyproject.toml` | Entorno reproducible |
| 2026-12-20 | Datos reales en `%APPDATA%\Wip-Wiv` | Separar datos y código |