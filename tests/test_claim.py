"""One approval, one file claim. No printer or external service."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from test_enhance01 import _prepare
from studio.mcpapi import dispatch, approve_any
from studio.store import connect


def check(data):
    _prepare(data)
    args = {"title": "Sample", "text": "Первая строка", "idempotency_key": "shared"}
    first = dispatch("a", "document_create", args)
    other = dispatch("b", "document_create", args)
    assert first["ok"] and other["ok"] and not other.get("duplicate")
    assert first["operation_id"] != other["operation_id"]
    for cancel in (True, False):
        item = dispatch("a", "document_prepare", {
            "document_id": first["document_id"], "pages": [1], "copies": 1,
            "printer": "canon-mp495", "idempotency_key": "prepare"+str(cancel)})
        job = item["job_id"]
        with connect(data) as conn:
            code = conn.execute("SELECT confirm_code FROM mcp_docjobs WHERE id=?", (job,)).fetchone()[0]
        assert approve_any(data, job, code) is None
        if cancel:
            assert dispatch("a", "print_cancel", {"job_id": job})["cancelled"]
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda _: dispatch("a", "print_execute", {"print_token": job}), range(2)))
        assert sum(bool(x["ok"]) for x in outcomes) == int(not cancel), outcomes
        assert not dispatch("a", "print_cancel", {"job_id": job})["cancelled"]
        assert dispatch("a", "print_status", {"job_id": job})["status"] == ("CANCELLED" if cancel else "accepted_file")
        for actor in ("a", "b"):
            history = dispatch(actor, "print_history", {})["jobs"]
            assert any(r["id"] == job for r in history) == (actor == "a")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        check(Path(tmp))
    print("document claims ok")
