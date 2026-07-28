"""Tests for BA2 -- Vehicle & Driver Assignment (T22/T23).

Covers resource allocation, assignment creation, manager approval/rejection, resource releasing,
shipment creation, tracking updates, and route handlers.
"""

from __future__ import annotations

import pytest

from smartfm.core.errors import AuthorizationError, ConflictError, NotFoundError, ValidationError
from smartfm.domain.enums import AssignmentStatus, OrderStatus, Role, ShipmentStatus, VehicleStatus, DriverStatus
from smartfm.domain.value_objects import Schedule
from tests.conftest import at, make_address, make_cargo, make_driver, make_user, make_vehicle, make_vehicle_type


@pytest.fixture
def assignment_ctrl(system):
    """The assignment controller wired to a temporary store."""
    return system.assignment_controller


class TestFindAvailableResources:
    def test_find_available_vehicles(self, assignment_ctrl, system):
        # We need a vehicle at BRN-0001
        order = system.order_controller.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=make_cargo(weight_kg=500.0),
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
        )
        vehicles = assignment_ctrl.find_available_vehicles("BRN-0001", order.id)
        assert len(vehicles) > 0
        assert all(v.branch_id == "BRN-0001" for v in vehicles)
        assert all(v.is_available for v in vehicles)

    def test_find_available_drivers(self, assignment_ctrl):
        drivers = assignment_ctrl.find_available_drivers("BRN-0001")
        assert len(drivers) > 0
        assert all(d.branch_id == "BRN-0001" for d in drivers)
        assert all(d.is_available for d in drivers)


class TestCreateAssignment:
    def test_create_assignment_success(self, assignment_ctrl, system):
        # Place and confirm an order first
        order = system.order_controller.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=make_cargo(weight_kg=500.0),
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001"
        )
        system.order_controller.confirm_order(order.id)

        # Find a vehicle and driver
        vehicles = assignment_ctrl.find_available_vehicles("BRN-0001", order.id)
        drivers = assignment_ctrl.find_available_drivers("BRN-0001")
        vehicle = vehicles[0]
        driver = drivers[0]

        asg = assignment_ctrl.create_assignment(
            order_id=order.id,
            vehicle_id=vehicle.id,
            driver_id=driver.id,
            requested_by_user_id="USR-0001",
        )

        assert asg.id.startswith("ASG-")
        assert asg.status is AssignmentStatus.PENDING_APPROVAL
        assert system.assignments.get(asg.id) is not None

        # Resources should be reserved (status set to ASSIGNED)
        assert system.vehicles.get(vehicle.id).status is VehicleStatus.ASSIGNED
        assert system.drivers.get(driver.id).status is DriverStatus.ASSIGNED

    def test_cannot_assign_for_unconfirmed_order(self, assignment_ctrl, system):
        order = system.order_controller.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=make_cargo(),
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
        )
        # Order is DRAFT, not CONFIRMED

        vehicles = system.vehicles.find(lambda v: v.branch_id == "BRN-0001")
        drivers = system.drivers.find(lambda d: d.branch_id == "BRN-0001")

        with pytest.raises(ConflictError):
            assignment_ctrl.create_assignment(
                order_id=order.id,
                vehicle_id=vehicles[0].id,
                driver_id=drivers[0].id,
                requested_by_user_id="USR-0001",
            )


class TestApproveAssignment:
    def test_approve_assignment_by_manager_success(self, assignment_ctrl, system):
        # 1. Place & confirm order
        order = system.order_controller.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=make_cargo(),
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001"
        )
        system.order_controller.confirm_order(order.id)

        # 2. Propose assignment
        vehicle = system.vehicles.find(lambda v: v.branch_id == "BRN-0001" and v.is_available)[0]
        driver = system.drivers.find(lambda d: d.branch_id == "BRN-0001" and d.is_available)[0]
        asg = assignment_ctrl.create_assignment(order.id, vehicle.id, driver.id, "USR-0001")

        # 3. Approve by hcm.manager (manager)
        schedule = Schedule(pickup_at=at(2, 8), delivery_at=at(2, 18))
        shipment = assignment_ctrl.approve_assignment(
            assignment_id=asg.id,
            approver_user_id="USR-0002",  # seeded branch manager
            schedule=schedule,
        )

        assert shipment.id.startswith("SHP-")
        assert shipment.status is ShipmentStatus.SCHEDULED
        assert system.assignments.get(asg.id).status is AssignmentStatus.APPROVED
        assert system.orders.get(order.id).status is OrderStatus.ASSIGNED

    def test_staff_cannot_approve_assignment(self, assignment_ctrl, system):
        order = system.order_controller.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=make_cargo(),
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001"
        )
        system.order_controller.confirm_order(order.id)
        vehicle = system.vehicles.find(lambda v: v.branch_id == "BRN-0001" and v.is_available)[0]
        driver = system.drivers.find(lambda d: d.branch_id == "BRN-0001" and d.is_available)[0]
        asg = assignment_ctrl.create_assignment(order.id, vehicle.id, driver.id, "USR-0001")

        schedule = Schedule(pickup_at=at(2, 8), delivery_at=at(2, 18))
        with pytest.raises(AuthorizationError):
            assignment_ctrl.approve_assignment(
                assignment_id=asg.id,
                approver_user_id="USR-0001",  # seeded branch staff, not manager
                schedule=schedule,
            )


class TestRejectAssignment:
    def test_reject_assignment_releases_resources(self, assignment_ctrl, system):
        order = system.order_controller.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=make_cargo(),
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001"
        )
        system.order_controller.confirm_order(order.id)
        vehicle = system.vehicles.find(lambda v: v.branch_id == "BRN-0001" and v.is_available)[0]
        driver = system.drivers.find(lambda d: d.branch_id == "BRN-0001" and d.is_available)[0]
        asg = assignment_ctrl.create_assignment(order.id, vehicle.id, driver.id, "USR-0001")

        # Proposed status: reserved
        assert system.vehicles.get(vehicle.id).status is VehicleStatus.ASSIGNED
        assert system.drivers.get(driver.id).status is DriverStatus.ASSIGNED

        assignment_ctrl.reject_assignment(asg.id, "USR-0002", "Driver on vacation")

        # Rejected status: released
        assert system.assignments.get(asg.id).status is AssignmentStatus.REJECTED
        assert system.vehicles.get(vehicle.id).status is VehicleStatus.AVAILABLE
        assert system.drivers.get(driver.id).status is DriverStatus.AVAILABLE


class TestRecordTrackingUpdate:
    def test_tracking_lifecycle_to_delivery_releases_resources(self, assignment_ctrl, system):
        # Setup approved assignment and shipment
        order = system.order_controller.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=make_cargo(),
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001"
        )
        system.order_controller.confirm_order(order.id)
        vehicle = system.vehicles.find(lambda v: v.branch_id == "BRN-0001" and v.is_available)[0]
        driver = system.drivers.find(lambda d: d.branch_id == "BRN-0001" and d.is_available)[0]
        asg = assignment_ctrl.create_assignment(order.id, vehicle.id, driver.id, "USR-0001")
        shipment = assignment_ctrl.approve_assignment(asg.id, "USR-0002", Schedule(at(2, 8), at(2, 18)))

        # Update to PICKED_UP
        assignment_ctrl.record_tracking_update(shipment.id, ShipmentStatus.PICKED_UP, "HCM Depot")
        assert system.shipments.get(shipment.id).status is ShipmentStatus.PICKED_UP

        # Update to IN_TRANSIT
        assignment_ctrl.record_tracking_update(shipment.id, ShipmentStatus.IN_TRANSIT, "Highway 1")
        assert system.shipments.get(shipment.id).status is ShipmentStatus.IN_TRANSIT
        assert system.orders.get(order.id).status is OrderStatus.IN_TRANSIT

        # Update to DELIVERED
        assignment_ctrl.record_tracking_update(shipment.id, ShipmentStatus.DELIVERED, "Customer Warehouse")
        assert system.shipments.get(shipment.id).status is ShipmentStatus.DELIVERED
        assert system.orders.get(order.id).status is OrderStatus.DELIVERED

        # Resources should be released!
        assert system.vehicles.get(vehicle.id).status is VehicleStatus.AVAILABLE
        assert system.drivers.get(driver.id).status is DriverStatus.AVAILABLE


class TestAssignmentRoutes:
    def test_queue_renders(self, signed_in_client):
        response = signed_in_client.get("/assignments/queue")
        assert response.status_code == 200
        assert b"Vehicle &amp; Driver Assignment" in response.data

    def test_assign_form_renders(self, signed_in_client):
        # We need a confirmed order for the test. Let's find ORD-0001 in seed data, but wait -- is it confirmed?
        # Let's check seed data. In PROJECT_STATUS: "3 orders, 3 invoices...". Let's use ORD-0001.
        # Actually, in the seeded dataset, ORD-0001 might not be confirmed. But let's check.
        # Let's request the page.
        response = signed_in_client.get("/assignments/ORD-0001/assign")
        assert response.status_code == 200
        assert b"Assign Resources" in response.data
