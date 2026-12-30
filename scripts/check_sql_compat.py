#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static guard against unguarded MySQL-only SQL in non-test Console code.

Flags MySQL-specific SQL syntax inside Python string literals unless the
enclosing function explicitly branches on database vendor (`connection.vendor`
or Django's `as_mysql`) or carries an explicit `# sql-compat: mysql-only` tag.
"""
import ast
import re
import sys
from pathlib import Path
from typing import List, Tuple

SCAN_DIRS = ("console", "www", "openapi")
EXCLUDED_PARTS = {
    "migrations",
    "tests",
    "static",
    "alipay_direct",
    "mnssdk",
    "__pycache__",
}

# Only patterns that fail on SQLite 3.40 (Debian Bookworm) and are clearly SQL.
MYSQL_ONLY_PATTERNS: Tuple[Tuple[str, re.Pattern], ...] = (
    ("MODIFY COLUMN", re.compile(r"\bMODIFY\s+COLUMN\b", re.IGNORECASE)),
    ("COLLATE utf8mb4", re.compile(r"\bCOLLATE\s+utf8mb4", re.IGNORECASE)),
    ("CONVERT(... USING ...)", re.compile(r"\bCONVERT\s*\([^)]+\bUSING\s+utf8", re.IGNORECASE)),
    ("CAST(... AS SIGNED)", re.compile(r"\bCAST\s*\([^)]+\bAS\s+SIGNED\b", re.IGNORECASE)),
    ("CAST(... AS CHAR)", re.compile(r"\bCAST\s*\([^)]+\bAS\s+CHAR\b", re.IGNORECASE)),
    ("ON DUPLICATE KEY", re.compile(r"\bON\s+DUPLICATE\s+KEY\b", re.IGNORECASE)),
    ("SQL CONCAT()", re.compile(r"\b(?:SELECT|SET|WHERE|GROUP_CONCAT)\b[\s\S]*\bCONCAT\s*\(", re.IGNORECASE)),
    ("SHOW COLUMNS/INDEX", re.compile(r"\bSHOW\s+(?:FULL\s+)?(?:COLUMNS|INDEX|TABLES)\b", re.IGNORECASE)),
    ("INFORMATION_SCHEMA", re.compile(r"\bINFORMATION_SCHEMA\.", re.IGNORECASE)),
    ("DATE_FORMAT()", re.compile(r"\bDATE_FORMAT\s*\(", re.IGNORECASE)),
    ("UNIX_TIMESTAMP()", re.compile(r"\bUNIX_TIMESTAMP\s*\(", re.IGNORECASE)),
    ("ENGINE=InnoDB", re.compile(r"\bENGINE\s*=\s*InnoDB\b", re.IGNORECASE)),
)


def _should_scan(path: Path) -> bool:
    if path.suffix != ".py":
        return False
    name = path.name
    if name == "tests.py" or name.startswith("test_") or name.endswith(("_test.py", "_tests.py")):
        return False
    return not any(part in EXCLUDED_PARTS for part in path.parts)


def _function_is_vendor_guarded(func_node: ast.AST, source_lines: List[str]) -> bool:
    if isinstance(func_node, (ast.FunctionDef, ast.AsyncFunctionDef)) and func_node.name == "as_mysql":
        return True
    start = getattr(func_node, "lineno", 1) - 1
    end = getattr(func_node, "end_lineno", start + 1)
    snippet = "\n".join(source_lines[start:end])
    return (
        "connection.vendor" in snippet
        or "connections[" in snippet and ".vendor" in snippet
        or "DB_TYPE" in snippet
        or "DATABASE_TYPE" in snippet
        or "sql-compat: mysql-only" in snippet
    )


def scan_file(path: Path) -> List[Tuple[int, str, str]]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError:
        return []

    findings: List[Tuple[int, str, str]] = []

    def visit(node: ast.AST, guarded: bool) -> None:
        next_guarded = guarded
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            next_guarded = guarded or _function_is_vendor_guarded(node, lines)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            lineno = getattr(node, "lineno", 1)
            line_text = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
            if not next_guarded and "sql-compat: mysql-only" not in line_text:
                value = node.value
                for label, pattern in MYSQL_ONLY_PATTERNS:
                    if pattern.search(value):
                        preview = " ".join(value.strip().split())[:100]
                        findings.append((lineno, label, preview))
                        break
        for child in ast.iter_child_nodes(node):
            visit(child, next_guarded)

    visit(tree, False)
    return findings


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    all_findings: List[Tuple[Path, int, str, str]] = []
    for folder in SCAN_DIRS:
        base = repo_root / folder
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            if not _should_scan(path):
                continue
            for lineno, label, preview in scan_file(path):
                all_findings.append((path.relative_to(repo_root), lineno, label, preview))

    if all_findings:
        print("SQLite/MySQL SQL compatibility check failed:", file=sys.stderr)
        for rel, lineno, label, preview in all_findings:
            print("  {0}:{1}: [{2}] {3}".format(rel, lineno, label, preview), file=sys.stderr)
        print(
            "\nFix by using portable SQL/ORM or explicitly branching on `connection.vendor == 'mysql'`.",
            file=sys.stderr,
        )
        return 1

    print("SQL compatibility check passed: no unguarded MySQL-only SQL found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
