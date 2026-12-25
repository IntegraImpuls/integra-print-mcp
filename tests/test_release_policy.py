"""Release decisions fail closed for unexpected audit data."""
import datetime
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.audit_release import evaluate


def main():
    packages = json.loads(Path("sbom.spdx.json").read_text())["packages"][1:]
    deps = [dict(name=p["name"], version=p["versionInfo"], vulns=[]) for p in packages]
    report = {"dependencies": deps}
    today = datetime.date(2026, 12, 25)
    def denied(status=1, day=today):
        try:
            evaluate(report, status, day)
        except SystemExit:
            return
        raise AssertionError("Unexpected audit result accepted")

    assert "Clean" in evaluate(report, 0, today)
    denied()
    deps.pop()
    denied(0)
    main_pillow = next(p for p in deps if p["name"].lower() == "pillow")
    deps.append(dict(name=packages[-1]["name"], version=packages[-1]["versionInfo"], vulns=[]))
    finding = dict(id="CVE-2026-137940", fix_versions=[])
    main_pillow["vulns"].append(finding)
    assert "FAILED" in evaluate(report, 1, today)
    denied(0)
    denied(1, datetime.date(2027, 2, 1))
    finding["fix_versions"] = ["patched"]
    denied()
    finding["fix_versions"] = []
    deps[0]["vulns"].append(dict(id="other", fix_versions=[]))
    denied()


if __name__ == "__main__":
    main()
