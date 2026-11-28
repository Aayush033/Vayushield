"""Tests for Review ZIP Packaging and Manifest Consistency.

Covers:
- Exclusion rules (.venv, .git, .env, DB, keys, credentials)
- Preservation of permitted config templates (.env.example)
- Secret detection scanning
- Verification that manifest file count matches archive entries exactly
- Integrity check with ZipFile.testzip()
"""

import zipfile
from pathlib import Path

from scripts.create_review_zip import (
    MANIFEST_FILE,
    OUTPUT_ZIP,
    build_review_zip,
    scan_file_for_secrets,
    should_exclude_path,
)


def test_should_exclude_path_rules() -> None:
    """Verify exclusion and preservation rules for file paths."""
    # Excluded directories
    assert should_exclude_path(Path(".venv/lib/python3.14/site-packages/os.py")) is True
    assert should_exclude_path(Path(".git/HEAD")) is True
    assert should_exclude_path(Path("app/__pycache__/main.cpython-314.pyc")) is True
    assert should_exclude_path(Path(".pytest_cache/v/cache/nodeids")) is True

    # Excluded sensitive and database files
    assert should_exclude_path(Path(".env")) is True
    assert should_exclude_path(Path(".env.local")) is True
    assert should_exclude_path(Path("vayushield.db")) is True
    assert should_exclude_path(Path("data.sqlite3")) is True
    assert should_exclude_path(Path("private_key.pem")) is True
    assert should_exclude_path(Path("certs/server.key")) is True
    assert should_exclude_path(Path("gcp_service_account.json")) is True
    assert should_exclude_path(Path("review.zip")) is True

    # Permitted files
    assert should_exclude_path(Path(".env.example")) is False
    assert should_exclude_path(Path(".gitignore")) is False
    assert should_exclude_path(Path("app/main.py")) is False
    assert should_exclude_path(Path("static/js/app.js")) is False


def test_scan_file_for_secrets(tmp_path: Path) -> None:
    """Verify secret scanning catches leaked credentials."""
    clean_file = tmp_path / "clean.py"
    clean_file.write_text("x = 42\n", encoding="utf-8")
    assert scan_file_for_secrets(clean_file) == []

    dirty_file = tmp_path / "dirty.py"
    dirty_file.write_text("API_KEY = 'AIza" + ("B" * 35) + "'\n", encoding="utf-8")
    findings = scan_file_for_secrets(dirty_file)
    assert len(findings) == 1
    assert "Potential secret pattern matched" in findings[0]


def test_zip_generation_and_manifest_synchronization() -> None:
    """Build the review ZIP and verify absolute manifest synchronization."""
    build_review_zip()

    assert OUTPUT_ZIP.exists()
    assert MANIFEST_FILE.exists()

    with zipfile.ZipFile(OUTPUT_ZIP, "r") as zf:
        # 1. Archive integrity check
        bad_file = zf.testzip()
        assert bad_file is None

        # 2. Extract namelist and manifest content
        entries = zf.namelist()
        manifest_text = MANIFEST_FILE.read_text(encoding="utf-8")

        # 3. Exact matching count
        assert f"Total Files: {len(entries)}" in manifest_text

        # 4. No forbidden entries in ZIP
        for e in entries:
            for forbidden in [".venv/", ".git/", ".env", ".db", ".sqlite", "__pycache__/"]:
                if forbidden in e:
                    assert ".env.example" in e, f"Forbidden item in ZIP: {e}"

        # 5. Manifest inside ZIP must be identical to external manifest
        manifest_in_zip = zf.read("VayuShield_AI/artifacts/zip_manifest.txt").decode("utf-8")
        assert manifest_in_zip.replace("\r\n", "\n") == manifest_text.replace("\r\n", "\n")


def test_final_review_zip_generation_and_strict_exclusions() -> None:
    """Targeted Test: Build the final review ZIP and verify absolute manifest synchronization & exclusions."""
    from scripts.create_final_review_zip import (
        MANIFEST_FILE as FINAL_MANIFEST,
    )
    from scripts.create_final_review_zip import (
        OUTPUT_ZIP as FINAL_ZIP,
    )
    from scripts.create_final_review_zip import (
        build_final_review_zip,
    )
    from scripts.create_final_review_zip import (
        should_exclude_path as final_should_exclude,
    )

    # Verify exclusion of previous review directory
    assert final_should_exclude(Path("artifacts/previous_review/old.zip")) is True
    assert final_should_exclude(Path(".venv/bin/python")) is True
    assert final_should_exclude(Path(".env")) is True

    build_final_review_zip()

    assert FINAL_ZIP.exists()
    assert FINAL_MANIFEST.exists()

    with zipfile.ZipFile(FINAL_ZIP, "r") as zf:
        # 1. Integrity check
        bad_file = zf.testzip()
        assert bad_file is None

        entries = zf.namelist()
        manifest_text = FINAL_MANIFEST.read_text(encoding="utf-8")

        # 2. No duplicate paths
        assert len(entries) == len(set(entries))

        # 3. Exact matching count
        assert f"Total Files: {len(entries)}" in manifest_text

        # 4. Strictly no forbidden entries or nested zip archives
        for e in entries:
            assert not e.endswith(".zip"), f"Nested zip found: {e}"
            for forbidden in [
                ".venv/",
                ".git/",
                ".env",
                ".db",
                ".sqlite",
                "__pycache__/",
                ".coverage",
                "previous_review/",
            ]:
                if forbidden in e:
                    assert ".env.example" in e, f"Forbidden item in ZIP: {e}"

        # 5. All 7 reports must be present
        report_files = [
            "01_executive_release_report.md",
            "02_security_report.md",
            "03_code_quality_report.md",
            "04_problem_alignment_report.md",
            "05_accessibility_report.md",
            "06_performance_report.md",
            "07_handover_instructions.md",
        ]
        for rep in report_files:
            assert any(f"artifacts/reports/{rep}" in e for e in entries), f"Missing report: {rep}"

        # 6. Verification logs must be present
        assert any("artifacts/verification/" in e for e in entries)
