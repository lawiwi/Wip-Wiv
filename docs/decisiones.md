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
| 2026-12-21 | Contraseñas con Argon2; bloqueo de 5 minutos tras 5 intentos fallidos | Seguridad básica contra adivinación |
| 2026-12-21 | Auditoría inmutable mediante triggers de SQLite | La inmutabilidad la garantiza la base, no solo el código |
| 2026-12-21 | Solo el Propietario asigna el rol Propietario; siempre debe quedar uno activo | Evitar escalada de privilegios y pérdida de acceso |
| 2026-12-21 | Matriz de permisos inicial en `app/domain/permissions.py` (Propietario: todos; Administrador: todos menos roles.manage; Empleado: operación diaria sin costos) | Base editable de la Entrega 0 |
| 2026-12-21 | `devices` se pospone a la Entrega 8 y `number_sequences` a la 5/6 | No se necesitan todavía |
| 2026-12-21 | Contraseñas fijas asignadas por el propietario o administrador (sin cambio por el empleado) | Requisito del negocio |
| 2026-12-21 | Sin credenciales fijas en el código; recuperación con herramienta local y administrador de soporte | Una contraseña en el código sería una puerta trasera en todas las instalaciones |
| 2026-12-21 | Turnos: inicio al ingresar, fin al salir; llegada tarde = más de 10 min tras la hora de entrada, solo el primer ingreso del día | Control de horas y puntualidad |
| 2026-12-21 | Turno abandonado se cierra en el siguiente ingreso usando la última actividad registrada | Evitar horas infladas si el programa se cierra mal |
| 2026-12-22 | Nueva tabla `attributes` (propiedades reutilizables) entre catálogos y plantillas | Evitar repetir "Talla" o "Color" en cada plantilla |
| 2026-12-22 | Código de producto automático (P00001) y SKU de variante generado y único | Identificación simple y sin choques |
| 2026-12-22 | Sin importación Excel/CSV; la carga de inventario será por lote, con entrada rápida por texto | La mercancía llega en listas de texto; el Excel inicial resulta engorroso |
| 2026-12-22 | La búsqueda ignora palabras de relleno, tildes y plurales, y mira también el nombre de la plantilla | Responder "tenis talla 35 color negro" |
| 2026-12-22 | Turnos avanzados pasan a la Entrega 2.2 (ver `docs/pendientes.md`) | Se ligan al cierre de caja |
| 2026-12-22 | El buscador interpreta color, talla y precio: `negro 35`, `45k` (exacto), `<50k`, `>30k`, `30k-50k` | Búsqueda rápida sin escribir preguntas completas |
| 2026-12-22 | El costo solo lo ven y lo cambian quienes tienen `reports.costs.view` | Los empleados no ven costos |
| 2026-12-22 | El precio de una variante puede ser distinto al del producto (vacío = usa el del producto) | Tallas o colores con precio propio |
| 2026-12-23 | Código de barras por producto (el código del producto, Code128), con códigos adicionales opcionales del fabricante; la variante se elige al vender | Las prendas se etiquetan por producto; talla y color se escogen al vender |
| 2026-12-23 | Eliminar una variante solo si nunca tuvo existencias; en otro caso, desactivarla | Corregir errores sin romper el historial |
| 2026-12-23 | Costo y margen visibles en las listas solo con `reports.costs.view`; costo propio por variante | Control de costos por permiso |
| 2026-12-23 | Mantenimiento de catálogos en una pantalla aparte (Catálogos): renombrar, fijar, ordenar, eliminar si no está en uso y reemplazar | Mantener ligeras las pantallas de producto y evitar eliminaciones accidentales |
| 2026-12-23 | Reemplazar un valor se bloquea si dejaría dos variantes iguales en un producto | No mezclar existencias sin decisión del usuario |
| 2026-12-23 | Tipos de variante adicionales mediante una plantilla derivada ("Ropa + Diseño") | Reutiliza el motor de plantillas; color y talla siguen fijos |
| 2026-12-24 | Catálogos: caneca por fila para eliminar y asa (☰) para reordenar arrastrando; sin botones subir y bajar | Más rápido y habitual en otras pantallas |
| 2026-12-24 | La búsqueda también mira las propiedades del producto (material, origen) | Buscar "bioto" o "algodón" |
| 2026-12-24 | Una propiedad de la plantilla (p. ej. Material) puede pasar a ser variante al crear el producto | Un mismo producto puede venir en varios materiales |
| 2026-12-24 | Entrada rápida por texto: cantidad, color y talla en cualquier orden, valores nuevos con confirmación y control del total del lote | La mercancía llega en listas escritas por lotes |