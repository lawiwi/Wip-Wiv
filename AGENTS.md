# Wip-Wiv: guía para agentes y colaboradores

## Proyecto
Aplicación de escritorio (Windows) para inventario y ventas de dos negocios físicos de ropa, calzado y accesorios (productos genéricos). Español, moneda COP. Carpeta/repositorio: InventarioPOS.

## Stack
Python, PySide6, SQLite, SQLAlchemy 2 (ORM), Alembic, pytest, Ruff, VS Code, GitHub Desktop.

## Decisiones fijas
- Un computador principal es el anfitrión autoritativo (base de datos y lógica). Otros equipos o el celular se conectarán más adelante mediante una API en red local o privada.
- NUNCA compartir el archivo SQLite por red o carpeta compartida.
- NO implementar sincronización offline entre bases independientes.
- NO hay conexión con la DIAN. El comprobante es interno e informal, con QR de token aleatorio y no sensible. Nunca llamarlo "factura legal" ni "factura electrónica".
- NO es e-commerce: sin carrito ni tarjetas de producto. Pantalla de ventas tipo comprobante, para teclado.
- La operación central de escritorio funciona sin Internet.

## Reglas técnicas obligatorias
1. Claves primarias UUID (UUIDv7) como texto. Usar `new_uuid()` de `app/infrastructure/utils.py`.
2. Fechas de auditoría en UTC (ISO 8601); la interfaz muestra hora de Colombia (`to_local`).
3. Dinero: entero COP o Decimal. Nunca float.
4. Registros de negocio: created_at, updated_at, created_by y, cuando corresponda, device_id/location_id (`AuditMixin`). Los registros inmutables no llevan updated_at.
5. No borrar físicamente: archivar/desactivar.
6. El libro de movimientos de inventario es la fuente de verdad. `inventory_balances` es caché reconstruible, actualizada en la misma transacción. Movimientos inmutables; los errores se corrigen con movimientos compensatorios; todo ajuste exige motivo.
7. Las líneas de venta guardan snapshots (descripción, variante, precio, costo, descuento, impuestos, total).
8. Numeración de comprobantes con prefijo por ubicación/dispositivo; token QR distinto del número visible.
9. Contraseñas con Argon2 o bcrypt. Permisos validados en servicios, no solo en la interfaz.
10. Auditoría inmutable de operaciones críticas.
11. SQLite con `foreign_keys=ON` y WAL. Copias con la API de respaldo de SQLite, no copiando la base activa.
12. Alembic con `render_as_batch=True`. Todo cambio de esquema = migración.
13. Capas: domain / repositories / services / ui / infrastructure. `services` y `repositories` NO importan Qt; `ui` no accede directamente a la base.
14. Datos reales, copias, imágenes y comprobantes en carpeta persistente fuera del código (`%APPDATA%\Wip-Wiv`, variable `WIPWIV_DATA_DIR`). `storage/` del proyecto es solo para pruebas.
15. Calidad: Ruff limpio, pytest en verde, logs a archivo, manejo global de excepciones en la UI.
16. Toda acción de servicio que requiera permiso llama `ctx.require("codigo.permiso")` con el `SessionContext` del usuario. Los permisos se definen en `app/domain/permissions.py`.
17. Los servicios devuelven DTOs (dataclasses), nunca objetos ORM, y abren su propia transacción con `session_scope`.
18. Toda operación crítica registra un evento con `record_event(...)` dentro de la MISMA transacción. `audit_events` es inmutable (triggers en la base): no modificar ni borrar.
19. Las pruebas de servicios usan la base creada con las migraciones reales (ver `tests/conftest.py`).
20. Las contraseñas de los empleados las asigna el propietario o el administrador y son fijas; el empleado no las cambia. Solo los roles con el permiso `account.change_password` pueden cambiar la suya.
21. No existen usuarios ni contraseñas fijas en el código. La recuperación de acceso se hace con `python -m app.tools.recover_access` en el computador principal.
22. Turnos: ingresar abre un turno y salir lo cierra (`app/services/shift_service.py`). Los turnos se guardan en UTC; las pantallas muestran hora de Colombia.
23. La interfaz es provisional: los cambios de estilo o de diseño NO tocan `domain`, `repositories` ni `services`. La lógica de negocio nunca va en `ui`.
24. Los textos de catálogos, nombres y búsquedas se comparan normalizados con `normalize_text` (sin mayúsculas, tildes ni espacios repetidos). Los valores de catálogo no se duplican.
25. El costo de productos y variantes solo se devuelve a quien tiene el permiso `reports.costs.view`.
26. Los productos tienen código automático (`P00001`) que es también su código de barras; las variantes tienen SKU único y el stock se controla por variante. Un código de barras identifica al producto y la variante se elige al vender. Una variante solo se elimina si nunca tuvo existencias (`variant_has_stock_records`); si no, se desactiva.
27. Los valores de catálogo no se eliminan si algún producto los usa; se reemplazan (`replace_value`) o se desactivan. Eliminar y reemplazar exigen `products.archive` y viven en la pantalla Catálogos, no en las de producto.
28. Los tipos de variante adicionales se resuelven con una plantilla derivada (`template_with_extras`, p. ej. "Ropa + Diseño"); color y talla siempre vienen de la plantilla base.
29. Un material (u otra propiedad) es una propiedad del producto si cambia costo, precio o proveedor (productos separados, p. ej. jogger de algodón perchado y jogger de bioto); es una variante si es una opción del mismo producto al mismo precio. La búsqueda mira ambas.
30. La entrada rápida por texto (`quick_entry_parser.py`) es lógica pura sin base de datos; el servicio solo resuelve los valores contra los catálogos del producto.

## Comandos (PowerShell, entorno virtual activo)
- Ejecutar: `python -m app.main`
- Pruebas: `pytest`
- Calidad: `ruff check . --fix` y `ruff format .`
- Migración nueva: `alembic revision --autogenerate -m "descripcion"`
- Aplicar migraciones: `alembic upgrade head`

## Forma de trabajo
- Trabajar solo en la entrega indicada; no anticipar funciones futuras.
- Inspeccionar archivos antes de modificarlos; no borrar ni reemplazar sin revisar.
- No hacer cambios en GitHub sin solicitud explícita.
- Explicar archivo, ubicación, código, propósito y prueba. Al terminar: resumen, cómo ejecutar, pruebas y pendientes.

## Entrega vigente
Entrega 3B-1 (pantallas de productos, variantes y buscador). Siguiente: 3B-2 (pantallas de catálogos y plantillas), 3C (entrada rápida por texto), Entrega 4 (inventario e ingreso de mercancía por lote) y 3D (etiquetas). Pendientes acordados en `docs/pendientes.md`.