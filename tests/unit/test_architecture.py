from __future__ import annotations

import ast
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
}


def _imported_modules(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_domain_layer_has_no_io_or_outer_layer_imports() -> None:
    domain_dir = SRC_ROOT / "domain"
    for py_file in sorted(domain_dir.glob("*.py")):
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
    for py_file in sorted(app_dir.glob("*.py")):
        imports = _imported_modules(py_file)
        violations = [
            mod
            for mod in imports
            if any(mod == bad or mod.startswith(f"{bad}.") for bad in forbidden)
        ]
        assert not violations, f"{py_file.name} violates application boundary: {violations}"
