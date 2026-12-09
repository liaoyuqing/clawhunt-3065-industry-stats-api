"""一键跑齐：OpenAPI 落盘 → 迁移核对 → pytest → AC 证据 → HTTP 冒烟 → 仓库清单。

所有日志写入 docs/checks/，任何一步失败都会在最后的汇总里体现并且返回非零退出码。
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CHECKS = ROOT / "docs" / "checks"
SKIP_PARTS = {".git", "__pycache__", ".pytest_cache", ".venv", ".mypy_cache", ".ruff_cache"}
MANIFEST_EXCLUDE = {
    "docs/checks/manifest.sha256",
    "docs/checks/manifest-summary.log",
    "docs/checks/run-all.log",
    "docs/checks/anon-readability.log",
}


def banner() -> str:
    from scripts._db import build_engine, database_url, db_banner

    engine = build_engine(database_url())
    text = db_banner(engine)
    engine.dispose()
    return text


def sanitize(text: str) -> str:
    """日志不保留本机绝对路径：换一台机器复跑时路径必然不同，保留会污染证据。"""

    for raw in (str(ROOT), str(ROOT).replace("\\", "/")):
        text = text.replace(raw, "<repo>")
    return text


def run_step(name: str, argv: list[str], log_name: str) -> tuple[int, str]:
    CHECKS.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    proc = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, env=env)
    output = proc.stdout
    if proc.stderr.strip():
        output += "\n[stderr]\n" + proc.stderr
    output = sanitize(output)
    label = " ".join(Path(part).name if index == 0 else part for index, part in enumerate(argv))
    (CHECKS / log_name).write_text(
        f"cmd={label}\nexit={proc.returncode}\n\n{output}", encoding="utf-8", newline="\n"
    )
    return proc.returncode, output


def compute_manifest() -> tuple[int, int]:
    entries: list[tuple[str, int, str]] = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        if any(part in SKIP_PARTS for part in relative.parts):
            continue
        name = relative.as_posix()
        if name in MANIFEST_EXCLUDE or path.suffix == ".pyc":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.append((digest, path.stat().st_size, name))

    lines = [f"{digest}  {size:>7}  {name}" for digest, size, name in entries]
    manifest = CHECKS / "manifest.sha256"
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    total_bytes = sum(size for _, size, _ in entries)
    manifest_digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
    summary = [
        f"files={len(entries)}",
        f"total_bytes={total_bytes}",
        f"manifest=docs/checks/manifest.sha256",
        f"manifest_sha256={manifest_digest}",
        "sha256_hex_prefix16=" + " ".join(digest[:16] for digest, _, _ in entries),
        "",
    ]
    (CHECKS / "manifest-summary.log").write_text("\n".join(summary), encoding="utf-8", newline="\n")
    return len(entries), total_bytes


def main() -> int:
    steps: list[tuple[str, int, str]] = []
    logs: list[str] = []
    print(banner())

    code, _ = run_step("openapi", [sys.executable, "scripts/dump_openapi.py"], "openapi.log")
    steps.append(("openapi", code, "docs/checks/openapi.log"))

    if "postgresql" in banner():
        code, _ = run_step(
            "migration", [sys.executable, "scripts/check_migration.py"], "alembic.log"
        )
    else:
        code = 0
        (CHECKS / "alembic.log").write_text(
            "skipped: 当前连接不是 PostgreSQL，迁移核对只在 PG 上执行\n", encoding="utf-8", newline="\n"
        )
    steps.append(("alembic", code, "docs/checks/alembic.log"))

    code, _ = run_step("pytest", [sys.executable, "-m", "pytest", "-q"], "pytest.log")
    steps.append(("pytest", code, "docs/checks/pytest.log"))

    code, _ = run_step("ac-evidence", [sys.executable, "scripts/ac_evidence.py"], "ac-evidence.log")
    steps.append(("ac-evidence", code, "docs/checks/ac-evidence.log"))

    code, _ = run_step("http-smoke", [sys.executable, "scripts/smoke_http.py"], "http-smoke.log")
    steps.append(("http-smoke", code, "docs/checks/http-smoke.log"))

    files, total_bytes = compute_manifest()
    steps.append(("manifest", 0, "docs/checks/manifest.sha256"))

    failures = 0
    for name, code, log in steps:
        if code != 0:
            failures += 1
        logs.append(f"step={name} exit={code} log={log}")
    logs.append(f"files={files} total_bytes={total_bytes}")
    logs.append(f"manifest_sha256={hashlib.sha256((CHECKS / 'manifest.sha256').read_bytes()).hexdigest()}")
    logs.append(f"failures={failures}")
    (CHECKS / "run-all.log").write_text("\n".join(logs) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(logs))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())