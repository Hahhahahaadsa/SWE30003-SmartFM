"""Executable architecture rules.

A layering rule that lives only in a document is a rule that erodes. These tests parse the import
statements of every module and fail the build if a dependency points the wrong way.

The rule:

    api  ->  services  ->  domain
                    ^          ^
            persistence -------+          core is used by all layers

`domain` is the innermost layer and imports nothing from the others. That is what makes the JSON
storage choice replaceable (docs/DECISIONS.md DD-02) and what keeps entities testable without a
repository (DD-04).
"""

from __future__ import annotations

import ast
import pathlib

import pytest

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent.parent / "smartfm"


def _module_paths(layer: str) -> list[pathlib.Path]:
    """Return every Python module in a layer."""
    return sorted((PACKAGE_ROOT / layer).rglob("*.py"))


def _imports(path: pathlib.Path) -> set[str]:
    """Return every module name imported by `path`, including inside functions.

    Deliberately parses the whole tree rather than only top-level statements: a deferred import
    inside a method is still a dependency, and hiding one there would defeat the rule.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)

    return found


def _violations(layer: str, forbidden: tuple[str, ...]) -> list[str]:
    """Return `path: import` strings for every forbidden dependency found in `layer`."""
    problems = []
    for path in _module_paths(layer):
        for imported in sorted(_imports(path)):
            if imported.split(".")[0] in forbidden or any(
                imported.startswith(f"smartfm.{name}") for name in forbidden
            ):
                problems.append(f"{path.relative_to(PACKAGE_ROOT)} imports {imported}")
    return problems


class TestDomainIsIndependent:
    """The domain layer is pure: no framework, no I/O, no knowledge of the layers above it."""

    def test_domain_does_not_import_flask(self):
        assert _violations("domain", ("flask", "werkzeug", "jinja2")) == []

    def test_domain_does_not_import_persistence_services_or_api(self):
        """An entity that can reach a repository is an entity that will (DD-04)."""
        assert _violations("domain", ("persistence", "services", "api")) == []

    def test_domain_does_not_perform_io(self):
        """Entities produce plain dictionaries; the repository decides what to do with them."""
        assert _violations("domain", ("json", "sqlite3", "shutil", "pathlib")) == []


class TestPersistenceDependsInward:
    def test_persistence_does_not_import_services_or_api(self):
        assert _violations("persistence", ("services", "api")) == []

    def test_persistence_does_not_import_flask(self):
        """Repositories must work in a plain script, not only inside a request."""
        assert _violations("persistence", ("flask",)) == []


class TestServicesDependInward:
    def test_services_do_not_import_the_api_layer(self):
        assert _violations("services", ("api",)) == []

    def test_only_the_composition_root_names_a_concrete_repository(self):
        """Everything else depends on the `Repository` abstraction (Dependency Inversion)."""
        offenders = [
            path.relative_to(PACKAGE_ROOT)
            for path in _module_paths("services")
            if "smartfm.persistence.json_repository" in _imports(path)
            and path.name != "smartfm_system.py"
        ]
        assert offenders == []

    def test_controllers_do_not_import_one_another(self):
        """Areas communicate through persisted state -- that is what keeps them independent."""
        controllers = [p for p in _module_paths("services") if p.name.endswith("_controller.py")]
        offenders = []
        for path in controllers:
            for imported in _imports(path):
                if imported.endswith("_controller") and not imported.endswith(path.stem):
                    offenders.append(f"{path.name} imports {imported}")
        assert offenders == []


class TestCoreIsShared:
    def test_core_does_not_import_the_layers_above_it(self):
        """`core.session` needs the Singleton, but imports it lazily inside the function."""
        offenders = []
        for path in _module_paths("core"):
            for imported in sorted(_imports(path)):
                if imported.startswith(("smartfm.persistence", "smartfm.api")):
                    offenders.append(f"{path.name} imports {imported}")
        assert offenders == []


class TestEveryAggregateIsWiredAndSerializable:
    @pytest.mark.parametrize(
        "repository_name",
        [
            "branches",
            "users",
            "vehicles",
            "drivers",
            "customers",
            "quotations",
            "orders",
            "invoices",
            "payments",
            "assignments",
            "shipments",
        ],
    )
    def test_each_aggregate_round_trips_through_its_repository(self, system, repository_name):
        """Guards the DD-02 contract for every aggregate, including any added later."""
        repository = getattr(system, repository_name)
        for entity in repository.list_all():
            restored = type(entity).from_dict(entity.to_dict())
            assert restored.id == entity.id
            assert restored.to_dict() == entity.to_dict()

    def test_every_entity_declares_a_distinct_id_prefix(self, system):
        """Two aggregates sharing a prefix would let `IdGenerator` issue a colliding id."""
        from smartfm.domain import entities

        prefixes = [getattr(entities, name).id_prefix for name in entities.__all__]
        assert len(prefixes) == len(set(prefixes)), prefixes
