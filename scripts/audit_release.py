"""Evaluate the complete pip-audit output against the release SBOM. No ignored IDs."""
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path


def normalize(name):
    return re.sub(r"[-_.]+", "-", name.lower())


def evaluate(report, status, today):
    sbom = json.loads(Path("sbom.spdx.json").read_text())
    expected = {normalize(p["name"]): p["versionInfo"] for p in sbom["packages"][1:]}
    deps = report["dependencies"]
    actual = {normalize(p["name"]): p["version"] for p in deps}
    if not expected or actual != expected or len(actual) != len(deps) or any("skip_reason" in p for p in deps):
        raise SystemExit("Incomplete audit or SBOM mismatch")
    findings = [(normalize(p["name"]), p["version"], v) for p in deps for v in p["vulns"]]
    if not findings and status == 0:
        return "Clean audit"
    if status != 1 or len(findings) != 1:
        raise SystemExit("Audit failed outside the reviewed exception")
    name, version, vuln = findings[0]
    if ((name, version, vuln["id"]) != ("pillow", "13.0.0", "CVE-2026-137940")
            or vuln["fix_versions"] or today >= datetime.date(2027, 2, 1)):
        raise SystemExit("Unreviewed finding, available fix or expired exception")
    return "::warning::Raw audit FAILED. Pillow 13.0.0 CVE-2026-137940 remains open. Conditional release decision expires 2027-02-01. See SECURITY.md."


if __name__ == "__main__":
    path = Path("pip-audit.json")
    path.unlink(missing_ok=True)
    status = subprocess.run([sys.executable, "-m", "pip_audit", "--strict", "-r", "requirements.txt",
                             "--format", "json", "--output", str(path)]).returncode
    print("pip-audit exit code", status, flush=True)
    report = json.loads(path.read_text())
    print(json.dumps(report), flush=True)
    print(evaluate(report, status, datetime.datetime.now(datetime.timezone.utc).date()))
