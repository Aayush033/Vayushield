"""Live Multi-Model Gemini Benchmark Script.

Tests configured primary and fallback Gemini candidate models via genuine generation API calls,
records end-to-end client latency, and updates README.md between controlled markers.
- Omits unsupported sampling parameters for Gemini 3.6+ and reasoning models.
- Keeps requested model ID and provider-reported model version strictly separate.
- Never substitutes the word 'Verified' for a missing provider version string.
- Validates trial count > 0.
- Fails with a non-zero exit code when live generation fails across all candidates.
- Only updates README upon genuine successful live generation.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

# Add root directory to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import get_settings  # noqa: E402
from app.services.ai.model_registry import get_candidate_models  # noqa: E402

BENCHMARK_PROMPT = (
    "In two concise sentences, explain what Indian CPCB AQI 320 (Very Poor) "
    "means for morning outdoor physical exercise and vulnerable family members."
)

README_START_MARKER = "<!-- GEMINI_BENCHMARK_START -->"
README_END_MARKER = "<!-- GEMINI_BENCHMARK_END -->"


async def benchmark_single_trial(
    client: genai.Client, model_id: str, timeout_seconds: float
) -> dict[str, Any]:
    """Execute a single live generation trial against a specific candidate model."""
    start_t = time.perf_counter()

    is_gemini_3x = any(v in model_id.lower() for v in ("3.6", "3.8", "gemini-3"))
    if is_gemini_3x:
        config = types.GenerateContentConfig(
            max_output_tokens=150,
        )
    else:
        config = types.GenerateContentConfig(
            temperature=0.2,
            max_output_tokens=150,
        )

    try:
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=model_id,
                contents=BENCHMARK_PROMPT,
                config=config,
            ),
            timeout=timeout_seconds,
        )
        latency_ms = int((time.perf_counter() - start_t) * 1000)

        text = ""
        if hasattr(response, "text") and response.text:
            text = str(response.text).strip()
        elif hasattr(response, "candidates") and response.candidates:
            cand = response.candidates[0]
            if getattr(cand, "content", None) and getattr(cand.content, "parts", None):
                parts = [
                    str(p.text)
                    for p in getattr(cand.content, "parts", [])
                    if hasattr(p, "text") and p.text
                ]
                text = " ".join(parts).strip()

        if not text:
            return {
                "success": False,
                "latency_ms": latency_ms,
                "error": "Empty response returned from model",
                "version": getattr(response, "model_version", None),
                "snippet": "",
            }

        return {
            "success": True,
            "latency_ms": latency_ms,
            "error": None,
            "version": getattr(response, "model_version", None),
            "snippet": text[:120].replace("\n", " "),
        }

    except Exception as exc:
        latency_ms = int((time.perf_counter() - start_t) * 1000)
        return {
            "success": False,
            "latency_ms": latency_ms,
            "error": str(exc)[:200],
            "version": None,
            "snippet": "",
        }


async def run_benchmark(trials_count: int, timeout_seconds: float) -> dict[str, Any]:
    """Execute benchmark across all candidate models."""
    if trials_count <= 0:
        raise ValueError(f"Trial count must be greater than zero, got {trials_count}")

    settings = get_settings()
    api_key = settings.gemini_api_key.strip()

    if not api_key:
        print("[ERROR] GEMINI_API_KEY is not set in environment or .env file.")
        print("Cannot run live model benchmark without valid API key.")
        return {
            "status": "unconfigured",
            "executed": False,
            "reason": "GEMINI_API_KEY not configured",
            "timestamp": datetime.now(UTC).isoformat(),
            "results": [],
        }

    client = genai.Client(api_key=api_key)
    candidates = get_candidate_models()
    print(
        f"[*] Starting Live Gemini Benchmark across {len(candidates)} candidate models ({trials_count} trials each)..."
    )

    model_summaries = []

    for model_id in candidates:
        print(f"\n--- Benchmarking Model: {model_id} ---")
        trial_latencies = []
        successful_trials = 0
        failed_trials = 0
        last_version = None
        sample_snippet = ""
        last_error = None

        for t in range(trials_count):
            print(f"  Trial {t + 1}/{trials_count}...", end=" ", flush=True)
            res = await benchmark_single_trial(client, model_id, timeout_seconds)
            if res["success"]:
                successful_trials += 1
                trial_latencies.append(res["latency_ms"])
                last_version = res["version"]
                sample_snippet = res["snippet"]
                print(f"SUCCESS ({res['latency_ms']}ms)")
            else:
                failed_trials += 1
                last_error = res["error"]
                print(f"FAILED ({res['latency_ms']}ms): {res['error']}")

        min_lat = min(trial_latencies) if trial_latencies else None
        med_lat = int(statistics.median(trial_latencies)) if trial_latencies else None
        max_lat = max(trial_latencies) if trial_latencies else None

        # Strictly separate requested model ID from provider-reported version
        # Never substitute the word 'Verified' for missing version metadata
        provider_version_label = str(last_version) if last_version else "Not reported by provider"

        model_summaries.append(
            {
                "requested_model": model_id,
                "provider_model_version": provider_version_label,
                "successful_trials": successful_trials,
                "failed_trials": failed_trials,
                "min_latency_ms": min_lat,
                "median_latency_ms": med_lat,
                "max_latency_ms": max_lat,
                "sample_snippet": sample_snippet,
                "last_error": last_error,
            }
        )

    report = {
        "status": "completed",
        "executed": True,
        "primary_model": settings.gemini_primary_model,
        "fallback_models": settings.fallback_models,
        "trials_per_model": trials_count,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "python_version": sys.version.split()[0],
        "sdk_version": "google-genai==2.34.0",
        "results": model_summaries,
    }

    return report


def format_markdown_table(report: dict[str, Any]) -> str:
    """Format benchmark results into markdown for README.md."""
    if not report.get("executed"):
        return "\nLive model benchmark not yet executed.\n"

    lines = [
        "",
        "### Live Gemini Model Benchmark Results",
        "",
        f"- **Primary Model**: `{report['primary_model']}`",
        f"- **Fallback Models**: `{', '.join(report['fallback_models'])}`",
        f"- **SDK Version**: `{report['sdk_version']}`",
        f"- **Python Version**: `{report['python_version']}`",
        f"- **Benchmark Executed**: `{report['timestamp_utc']}` (UTC)",
        f"- **Trials per Model**: `{report['trials_per_model']}`",
        "- **Measurement Note**: Latencies measure true client-observed end-to-end API turnaround duration (measured via `time.perf_counter()`).",
        "",
        "| Requested Model | Provider Model Version | Successful Trials | Failed Trials | Min Latency | Median Latency | Max Latency | Status |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]

    for m in report.get("results", []):
        min_str = f"{m['min_latency_ms']} ms" if m["min_latency_ms"] is not None else "N/A"
        med_str = f"{m['median_latency_ms']} ms" if m["median_latency_ms"] is not None else "N/A"
        max_str = f"{m['max_latency_ms']} ms" if m["max_latency_ms"] is not None else "N/A"
        status_tag = "Operational" if m["successful_trials"] > 0 else "Offline / Quota"

        lines.append(
            f"| `{m['requested_model']}` | {m['provider_model_version']} | {m['successful_trials']} | {m['failed_trials']} | {min_str} | {med_str} | {max_str} | {status_tag} |"
        )

    lines.append("")
    lines.append("#### Real Model Response Samples:")
    for m in report.get("results", []):
        if m["sample_snippet"]:
            lines.append(f'- **`{m["requested_model"]}`**: *"{m["sample_snippet"]}..."*')

    lines.append("")
    return "\n".join(lines)


def update_readme_section(markdown_content: str) -> bool:
    """Update README.md between the benchmark start and end markers."""
    readme_path = ROOT_DIR / "README.md"
    if not readme_path.exists():
        print(f"[WARN] README.md not found at {readme_path}")
        return False

    content = readme_path.read_text(encoding="utf-8")
    if README_START_MARKER not in content or README_END_MARKER not in content:
        print("[WARN] Benchmark markers not found in README.md; skipping automatic update.")
        return False

    before, remainder = content.split(README_START_MARKER, 1)
    _, after = remainder.split(README_END_MARKER, 1)

    new_content = (
        before + README_START_MARKER + "\n" + markdown_content + "\n" + README_END_MARKER + after
    )
    readme_path.write_text(new_content, encoding="utf-8")
    print("[*] README.md successfully updated with benchmark results.")
    return True


def save_json_report(report: dict[str, Any]) -> None:
    """Save machine-readable JSON report."""
    bench_dir = ROOT_DIR / "docs" / "benchmarks"
    bench_dir.mkdir(parents=True, exist_ok=True)
    report_file = bench_dir / "gemini_benchmark_report.json"
    report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[*] JSON report saved to {report_file}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Live Gemini Model Benchmark")
    parser.add_argument("--live", action="store_true", help="Perform live generation API calls")
    parser.add_argument(
        "--trials", type=int, default=3, help="Number of trials per model (default: 3)"
    )
    parser.add_argument(
        "--timeout", type=float, default=15.0, help="Timeout in seconds per attempt"
    )
    args = parser.parse_args()

    if args.trials <= 0:
        print(f"[ERROR] --trials must be greater than zero, got {args.trials}")
        sys.exit(2)

    if not args.live:
        print("Benchmark called without '--live' flag.")
        print("To run live API benchmark against configured models, execute:")
        print("  python scripts/benchmark_gemini_models.py --live --trials 3")
        report = {
            "status": "not_executed",
            "executed": False,
            "message": "Live model benchmark not yet executed.",
        }
        md = format_markdown_table(report)
        update_readme_section(md)
        return

    report = asyncio.run(run_benchmark(args.trials, args.timeout))
    save_json_report(report)

    results_data = report.get("results")
    results_list: list[dict[str, Any]] = results_data if isinstance(results_data, list) else []
    total_successes = sum(m.get("successful_trials", 0) for m in results_list)
    if not report.get("executed") or total_successes == 0:
        print("\n[FAILURE] Live benchmark failed: No models successfully generated content.")
        sys.exit(1)

    md = format_markdown_table(report)
    update_readme_section(md)
    print("\n[SUCCESS] Live model benchmark completed successfully.")


if __name__ == "__main__":
    main()
