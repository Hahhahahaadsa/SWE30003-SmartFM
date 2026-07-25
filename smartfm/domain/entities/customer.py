"""The `Customer` aggregate."""

from __future__ import annotations

from typing import Any

from smartfm.core.validation import Validator
from smartfm.domain.entity import Entity
from smartfm.domain.value_objects import Address


class Customer(Entity):
    """A business representative who engages ABC-Trans for shipment services.

    A2 assumption A1: customers are business entities (B2B), so the company name is the identifying
    field and the contact is a named person within it.

    A2 gives `Customer` the responsibilities *knows its quotations / orders / invoices / payments*.
    Under DD-01 those are no longer stored here -- they are derived by querying the relevant
    repository by `customer_id`. The association in the class diagram is unchanged; only its
    realisation moved. Storing four growing lists on a customer would mean loading a customer's
    entire trading history to display their name.
    """

    id_prefix = "CUS"

    def __init__(
        self,
        entity_id: str,
        company_name: str,
        contact_name: str,
        email: str,
        phone: str,
        address: Address,
    ) -> None:
        """Initialise a customer. All text fields are validated here, not by the caller."""
        super().__init__(entity_id)
        self.company_name = Validator.required_text(company_name, "Company name")
        self.contact_name = Validator.required_text(contact_name, "Contact name")
        self.email = Validator.email(email)
        self.phone = Validator.required_text(phone, "Phone number", max_length=20)
        self.address = address

    def update_contact_details(self, contact_name: str, email: str, phone: str) -> None:
        """Change the contact person's details.

        Supports the "change of mind" edit flow the marksheet requires evidence of (Area VI).
        """
        self.contact_name = Validator.required_text(contact_name, "Contact name")
        self.email = Validator.email(email)
        self.phone = Validator.required_text(phone, "Phone number", max_length=20)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "company_name": self.company_name,
            "contact_name": self.contact_name,
            "email": self.email,
            "phone": self.phone,
            "address": self.address.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Customer":
        """Rebuild a customer from a dictionary."""
        return cls(
            entity_id=data["id"],
            company_name=data["company_name"],
            contact_name=data["contact_name"],
            email=data["email"],
            phone=data["phone"],
            address=Address.from_dict(data["address"]),
        )
