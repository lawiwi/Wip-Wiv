"""Agrupa los servicios de la aplicación para pasarlos a la interfaz."""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.bootstrap_service import BootstrapService
from app.services.catalog_admin_service import CatalogAdminService
from app.services.catalog_service import CatalogService
from app.services.location_service import LocationService
from app.services.product_service import ProductService
from app.services.quick_entry_service import QuickEntryService
from app.services.shift_service import ShiftService
from app.services.template_service import TemplateService
from app.services.user_service import UserService


@dataclass(frozen=True)
class Services:
    bootstrap: BootstrapService
    auth: AuthService
    users: UserService
    locations: LocationService
    audit: AuditService
    shifts: ShiftService
    catalogs: CatalogService
    catalog_admin: CatalogAdminService
    templates: TemplateService
    products: ProductService
    quick_entry: QuickEntryService


def build_services(factory: sessionmaker[Session]) -> Services:
    return Services(
        bootstrap=BootstrapService(factory),
        auth=AuthService(factory),
        users=UserService(factory),
        locations=LocationService(factory),
        audit=AuditService(factory),
        shifts=ShiftService(factory),
        catalogs=CatalogService(factory),
        catalog_admin=CatalogAdminService(factory),
        templates=TemplateService(factory),
        products=ProductService(factory),
        quick_entry=QuickEntryService(factory),
    )
