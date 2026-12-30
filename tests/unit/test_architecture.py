from __future__ import annotations

import ast
from importlib.util import resolve_name
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[2] / "src" / "morning_digest"

FORBIDDEN_DOMAIN_MODULES = {
    "csv",
    "http",
    "os",
    "pathlib",
    "sqlite3",
    "urllib",
    "morning_digest.adapters",
    "morning_digest.application",
    "morning_digest.bootstrap",
    "morning_digest.cli",
    "morning_digest.config",
    "morning_digest.ports",
}


def _imported_modules(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            package = ".".join(py_file.parent.relative_to(SRC_ROOT.parent).parts)
            module = resolve_name("." * node.level + (node.module or ""), package)
            found.add(module)
            found.update(f"{module}.{alias.name}" for alias in node.names)
    return found


def test_domain_layer_has_no_io_or_outer_layer_imports() -> None:
    domain_dir = SRC_ROOT / "domain"
    for py_file in sorted(domain_dir.rglob("*.py")):
        imports = _imported_modules(py_file)
        violations = [
            mod
            for mod in imports
            if any(mod == bad or mod.startswith(f"{bad}.") for bad in FORBIDDEN_DOMAIN_MODULES)
        ]
        assert not violations, f"{py_file.name} violates domain boundary: {violations}"


def test_application_layer_does_not_import_adapters_or_cli() -> None:
    app_dir = SRC_ROOT / "application"
    forbidden = ("morning_digest.adapters", "morning_digest.bootstrap", "morning_digest.cli")
    for py_file in sorted(app_dir.rglob("*.py")):
        imports = _imported_modules(py_file)
        violations = [
            mod
            for mod in imports
            if any(mod == bad or mod.startswith(f"{bad}.") for bad in forbidden)
        ]
        assert not violations, f"{py_file.name} violates application boundary: {violations}"


def test_ports_do_not_depend_on_implementations() -> None:
    imports = _imported_modules(SRC_ROOT / "ports.py")
    assert all(
        not name.startswith("morning_digest.") or name.startswith("morning_digest.domain.")
        for name in imports
    )


def test_adapters_do_not_start_the_application() -> None:
    for path in (SRC_ROOT / "adapters").rglob("*.py"):
        imports = _imported_modules(path)
        assert not any(
            name.startswith(
                ("morning_digest.application", "morning_digest.cli", "morning_digest.bootstrap")
            )
            for name in imports
        ), path.name
