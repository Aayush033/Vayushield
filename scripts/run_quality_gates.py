"""Run quality gates and capture execution logs to artifacts/verification/."""

import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
VERIFY_DIR = ROOT_DIR / "artifacts" / "verification"
VERIFY_DIR.mkdir(parents=True, exist_ok=True)

commands = [
    ("compileall.txt", [sys.executable, "-m", "compileall", "-q", "app", "tests", "scripts"]),
    ("pytest_results.txt", [sys.executable, "-m", "pytest", "-v", "--tb=short"]),
    ("coverage.txt", [sys.executable, "-m", "pytest", "--cov=app", "--cov-report=term-missing"]),
    ("ruff_check.txt", [sys.executable, "-m", "ruff", "check", "app", "tests", "scripts"]),
    ("ruff_format.txt", [sys.executable, "-m", "ruff", "format", "--check", "."]),
    ("mypy.txt", [sys.executable, "-m", "mypy", "app", "tests"]),
    ("radon.txt", [sys.executable, "-m", "radon", "cc", "app", "-s", "-a"]),
    ("js_check.txt", ["node", "-c", "static/js/app.js"]),
]

all_passed = True
for outfile_name, cmd in commands:
    print(f"[*] Running: {' '.join(cmd)}")
    result = subprocess.run(
        cmd,
        cwd=ROOT_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out_path = VERIFY_DIR / outfile_name
    out_path.write_text(result.stdout, encoding="utf-8")
    print(f"    Status: code {result.returncode} -> written to {outfile_name}")
    if result.returncode != 0:
        print(f"    [WARN/FAIL] {outfile_name} exited with non-zero code {result.returncode}")
        # print first few lines of output
        lines = result.stdout.splitlines()[:10]
        for line in lines:
            print(f"      {line}")
        all_passed = False

if all_passed:
    print("\n[SUCCESS] All quality gates passed successfully!")
else:
    print("\n[NOTICE] Some quality gates had warnings or failures. See logs above.")
