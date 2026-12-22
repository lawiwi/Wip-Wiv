"""Catálogo de permisos y roles iniciales del sistema."""

OWNER_ROLE = "owner"
ADMIN_ROLE = "administrator"
EMPLOYEE_ROLE = "employee"

# código: (módulo, descripción)
PERMISSIONS: dict[str, tuple[str, str]] = {
    "dashboard.view": ("Panel", "Ver el panel principal"),
    "products.view": ("Productos", "Consultar productos"),
    "products.create": ("Productos", "Crear productos"),
    "products.edit": ("Productos", "Editar productos"),
    "products.archive": ("Productos", "Archivar productos"),
    "inventory.view": ("Inventario", "Consultar inventario"),
    "inventory.adjust": ("Inventario", "Ajustar existencias"),
    "inventory.transfer": ("Inventario", "Registrar traslados"),
    "sales.view": ("Ventas", "Consultar ventas"),
    "sales.create": ("Ventas", "Registrar ventas"),
    "sales.complete": ("Ventas", "Completar ventas"),
    "sales.cancel": ("Ventas", "Cancelar ventas"),
    "sales.discount": ("Ventas", "Autorizar descuentos"),
    "returns.create": ("Devoluciones", "Registrar devoluciones y cambios"),
    "returns.approve": ("Devoluciones", "Aprobar devoluciones"),
    "cash.open": ("Caja", "Abrir caja"),
    "cash.close": ("Caja", "Cerrar caja"),
    "cash.withdraw": ("Caja", "Registrar retiros de efectivo"),
    "cash.view": ("Caja", "Consultar caja"),
    "reports.view": ("Reportes", "Consultar reportes"),
    "reports.costs.view": ("Reportes", "Ver costos y márgenes"),
    "users.manage": ("Administración", "Administrar usuarios"),
    "roles.manage": ("Administración", "Administrar roles y permisos"),
    "audit.view": ("Administración", "Consultar la auditoría"),
    "shifts.view": ("Administración", "Consultar turnos y horas trabajadas"),
    "settings.manage": ("Administración", "Administrar la configuración y las ubicaciones"),
    "backups.manage": ("Administración", "Administrar copias de seguridad"),
    "account.change_password": ("Cuenta", "Cambiar la propia contraseña"),
}

_EMPLOYEE_PERMISSIONS = frozenset(
    {
        "dashboard.view",
        "products.view",
        "inventory.view",
        "sales.view",
        "sales.create",
        "sales.complete",
        "returns.create",
        "cash.open",
        "cash.close",
        "cash.view",
    }
)

# código de rol: (nombre, descripción, permisos)
DEFAULT_ROLES: dict[str, tuple[str, str, frozenset[str]]] = {
    OWNER_ROLE: ("Propietario", "Acceso total al sistema", frozenset(PERMISSIONS)),
    ADMIN_ROLE: (
        "Administrador",
        "Administra la operación, sin gestionar roles ni permisos",
        frozenset(PERMISSIONS) - {"roles.manage"},
    ),
    EMPLOYEE_ROLE: (
        "Empleado",
        "Operación diaria sin acceso a costos ni administración",
        _EMPLOYEE_PERMISSIONS,
    ),
}
