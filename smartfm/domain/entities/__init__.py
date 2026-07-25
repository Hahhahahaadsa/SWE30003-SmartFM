"""Aggregate roots.

Re-exported here so callers can write `from smartfm.domain.entities import Order, Invoice` instead
of one import line per class. Each aggregate has exactly one repository (docs/DECISIONS.md DD-01).
"""

from smartfm.domain.entities.branch import Branch
from smartfm.domain.entities.customer import Customer
from smartfm.domain.entities.driver import Driver
from smartfm.domain.entities.invoice import Invoice
from smartfm.domain.entities.order import Order
from smartfm.domain.entities.payment import Payment
from smartfm.domain.entities.quotation import Quotation
from smartfm.domain.entities.shipment import Shipment
from smartfm.domain.entities.user_account import UserAccount
from smartfm.domain.entities.vehicle import Vehicle
from smartfm.domain.entities.vehicle_assignment import VehicleAssignment

__all__ = [
    "Branch",
    "Customer",
    "Driver",
    "Invoice",
    "Order",
    "Payment",
    "Quotation",
    "Shipment",
    "UserAccount",
    "Vehicle",
    "VehicleAssignment",
]
