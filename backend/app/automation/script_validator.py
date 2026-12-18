"""Script safety validator ensuring AI-generated Playwright scripts are read-only/safe."""

import ast
from typing import Tuple


_FORBIDDEN_MODULES = {"os", "subprocess", "sys", "shutil", "socket", "ctypes", "importlib"}
_FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "open", "system", "popen"}


def validate_playwright_script(script: str) -> Tuple[bool, str]:
    """Statically inspect AI-generated Python/Playwright code via AST before storage or execution.

    Rejects arbitrary shell execution, filesystem tampering, or dangerous builtins.
    """
    if not script or not script.strip():
        return True, "Empty script (step-based execution will be used)."

    if len(script) > 25_000:
        return False, "Script exceeds maximum safe length (25KB)."

    try:
        tree = ast.parse(script)
    except SyntaxError as exc:
        return False, f"Script syntax error: {exc}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod in _FORBIDDEN_MODULES:
                    return False, f"Forbidden module import detected: '{root_mod}'."
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".")[0]
            if root_mod in _FORBIDDEN_MODULES:
                return False, f"Forbidden module import detected: '{root_mod}'."
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_CALLS:
                return False, f"Forbidden function call detected: '{node.func.id}'."
            if isinstance(node.func, ast.Attribute) and node.func.attr in {
                "system",
                "popen",
                "rmdir",
                "unlink",
                "remove",
            }:
                return False, f"Forbidden attribute call detected: '{node.func.attr}'."

    return True, "Validated safe Playwright script."
