"""Recorded-roll switch. No CUPS submission and no calibration."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.formats import profile_for
from studio.mcpapi import SCOPES, dispatch, media_status
from studio.rollstate import read_installed
from studio.store import connect
from studio.web import create_app


class _Proc:
    def __init__(self, stdout=""):
        self.returncode = 0
        self.stdout = stdout
        self.stderr = ""


def _install_lpstat(stdout=""):
    import studio.rollstate as rollstate

    def run(cmd, **_kwargs):
        program = Path(cmd[0]).name
        if program == "lp":
            raise AssertionError("media switch must not call lp")
        if program != "lpstat":
            raise AssertionError(cmd)
        return _Proc(stdout)

    rollstate.subprocess.run = run


def _prepare(tmp: Path, state_media: str = "THERMO-ECO-75x120"):
    state = tmp / "media-state.json"
    state.write_text(json.dumps({
        "installed_media_id": state_media,
        "calibration": {"speed": 4, "density": 8, "shift": [-9, 17]},
    }, ensure_ascii=False))
    os.environ["STUDIO_DATA"] = str(tmp)
    os.environ["STUDIO_MEDIA_STATE"] = str(state)
    os.environ["STUDIO_TRANSPORT"] = "file"
    os.environ.pop("STUDIO_LP", None)
    os.environ.pop("STUDIO_ENGINE", None)
    os.environ["STUDIO_MEDIA_QUEUE_CHECK"] = "1"
    _install_lpstat()
    return state


def _set(media: str, key: str, printer: str = "tsc-te200"):
    return dispatch("media-test", "media_set", {
        "printer": printer,
        "media": media,
        "idempotency_key": key,
    })


def test_switch_sync_idempotency_and_reject(tmp: Path):
    state = _prepare(tmp)
    wide = profile_for("THERMO-ECO-100x50").copy()
    tall = profile_for("THERMO-ECO-75x120").copy()
    first = _set("100x50", "switch-100")
    assert first["ok"] is True
    assert first["previous_media_id"] == "THERMO-ECO-75x120"
    assert first["installed_media_id"] == "THERMO-ECO-100x50"
    assert first["sent_to_printer"] is False and first["sensor_measured"] is False
    assert first["source"] == "owner-message" and first["gap_measured"] is False
    assert json.loads(state.read_text())["calibration"]["shift"] == [-9, 17]
    assert json.loads((tmp / "roll.json").read_text())["media_id"] == "THERMO-ECO-100x50"
    assert media_status(tmp)["installed_media_id"] == "THERMO-ECO-100x50"

    app = create_app(tmp)
    client = app.test_client()
    assert client.get("/api/formats").get_json()["recorded_roll"] == "THERMO-ECO-100x50"
    back = _set("75x120", "switch-75")
    assert back["ok"] and back["previous_media_id"] == "THERMO-ECO-100x50"
    assert client.get("/api/formats").get_json()["recorded_roll"] == "THERMO-ECO-75x120"
    web = client.post("/api/roll", json={"media_id": "THERMO-ECO-100x50"})
    assert web.status_code == 200 and web.get_json()["sent_to_printer"] is False
    assert media_status(tmp)["installed_media_id"] == web.get_json()["media_id"] == "THERMO-ECO-100x50"
    again = _set("100x50", "switch-100")
    assert again["duplicate"] is True and again["installed_media_id"] == "THERMO-ECO-100x50"
    assert read_installed(tmp) == "THERMO-ECO-100x50"
    unknown = _set("A4", "bad-media")
    assert unknown["ok"] is False and read_installed(tmp) == "THERMO-ECO-100x50"
    canon = _set("75x120", "bad-printer", printer="canon-mp495")
    assert canon["ok"] is False and read_installed(tmp) == "THERMO-ECO-100x50"
    assert profile_for("THERMO-ECO-100x50") == wide
    assert profile_for("THERMO-ECO-75x120") == tall
    with connect(tmp) as conn:
        row = conn.execute(
            "SELECT user, action, detail FROM audit WHERE action='media.set' ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert row["user"] == "media-test" and row["action"] == "media.set"
    assert "owner-message" in row["detail"]


def test_layout_does_not_change_roll_and_mismatch_is_refused(tmp: Path):
    _prepare(tmp, "THERMO-ECO-100x50")
    made = dispatch("media-test", "label_create", {
        "media": "75x120",
        "name": "Чужой размер",
        "lines": [{"text": "Проверка", "size_pt": 12, "w_mm": 40, "h_mm": 8}],
        "idempotency_key": "layout-75",
    })
    assert made["ok"] and read_installed(tmp) == "THERMO-ECO-100x50"
    blocked = dispatch("media-test", "print_prepare", {
        "draft_id": made["draft_id"],
        "revision": made["revision"],
        "copies": 1,
        "idempotency_key": "prepare-mismatch",
    })
    assert blocked["ok"] is False and blocked["print_block"] == "roll"
    matched = dispatch("media-test", "label_create", {
        "media": "100x50",
        "name": "Свой размер",
        "lines": [{"text": "Свой", "size_pt": 12, "w_mm": 40, "h_mm": 8}],
        "idempotency_key": "layout-100",
    })
    ready = dispatch("media-test", "print_prepare", {
        "draft_id": matched["draft_id"],
        "revision": matched["revision"],
        "copies": 1,
        "idempotency_key": "prepare-match",
    })
    assert ready["ok"] and ready["status"] == "AWAITING_CONFIRMATION" and ready["print_token"]
    other = dispatch("media-test", "label_create", {
        "media": "75x120",
        "name": "Будет погашено",
        "lines": [{"text": "Старый", "size_pt": 12, "w_mm": 40, "h_mm": 8}],
        "idempotency_key": "layout-old",
    })
    # The mismatch prepare above did not issue a token. Seed one unused 75×120
    # permission and one already-used permission, then switch the roll.
    with connect(tmp) as conn:
        conn.execute(
            "INSERT INTO jobs (id, created_at, user, template_id, template_name, media_id, copies, status, error, payload) "
            "VALUES ('job-old', '2026-12-24 12:00:00', 'operator', '', '', 'THERMO-ECO-75x120', 1, 'AWAITING_CONFIRMATION', '', '{}')"
        )
        conn.execute(
            "INSERT INTO jobs (id, created_at, user, template_id, template_name, media_id, copies, status, error, payload) "
            "VALUES ('job-sent', '2026-12-24 12:00:00', 'operator', '', '', 'THERMO-ECO-75x120', 1, 'SENT_TO_PRINTER', '', '{}')"
        )
        conn.execute(
            "INSERT INTO print_tokens (token, job_ids, payload_hash, created_at, expires_at, used_at, channel, approved_at) "
            "VALUES ('token-old', 'job-old', 'abc', '2026-12-24 12:00:00', '2099-01-01 00:00:00', NULL, 'mcp', '2026-12-24 12:00:00')"
        )
        conn.execute(
            "INSERT INTO print_tokens (token, job_ids, payload_hash, created_at, expires_at, used_at, channel) "
            "VALUES ('token-used', 'job-sent', 'def', '2026-12-24 12:00:00', '2099-01-01 00:00:00', '2026-12-24 12:01:00', 'mcp')"
        )
        conn.commit()
    switched = _set("75x120", "void-switch")
    assert switched["ok"] and switched["voided_permissions"] >= 1 and switched["sent_to_printer"] is False
    with connect(tmp) as conn:
        old = conn.execute("SELECT expires_at, used_at FROM print_tokens WHERE token='token-old'").fetchone()
        used = conn.execute("SELECT expires_at, used_at FROM print_tokens WHERE token='token-used'").fetchone()
        current = conn.execute("SELECT expires_at, used_at FROM print_tokens WHERE token=?", (ready["print_token"],)).fetchone()
        sent = conn.execute("SELECT status FROM jobs WHERE id='job-sent'").fetchone()
        waiting = conn.execute("SELECT status FROM jobs WHERE id=?", (ready["jobs"][0]["id"],)).fetchone()
    assert current["expires_at"] == "2000-01-01 00:00:00" and current["used_at"] is None
    assert old["expires_at"] == "2099-01-01 00:00:00" and old["used_at"] is None
    assert used["used_at"] == "2026-12-24 12:01:00" and used["expires_at"] == "2099-01-01 00:00:00"
    assert sent["status"] == "SENT_TO_PRINTER"
    assert waiting["status"] == "AWAITING_CONFIRMATION"
    assert other["ok"]
    blocked_now = dispatch("media-test", "print_prepare", {
        "draft_id": matched["draft_id"],
        "revision": matched["revision"],
        "copies": 1,
        "idempotency_key": "prepare-after-switch",
    })
    assert blocked_now["print_block"] == "roll"


def test_busy_queue_and_unreadable_state_do_not_change_the_roll(tmp: Path):
    state = _prepare(tmp)
    import studio.rollstate as rollstate
    rollstate.subprocess.run = lambda cmd, **_kwargs: _Proc("TSC-TE200-RAW-9 office 512\n")
    busy = _set("100x50", "while-busy")
    assert busy["ok"] is False and read_installed(tmp) == "THERMO-ECO-75x120"
    _install_lpstat()
    state.write_text("{")
    (tmp / "roll.json").write_text(json.dumps({"media_id": "THERMO-ECO-75x120"}))
    broken = _set("100x50", "broken-state")
    assert broken["ok"] is False
    assert json.loads((tmp / "roll.json").read_text())["media_id"] == "THERMO-ECO-75x120"
    assert SCOPES["media_set"] == "labels.prepare"
    assert len(SCOPES) == 26


if __name__ == "__main__":
    import tempfile
    for fn in (
        test_switch_sync_idempotency_and_reject,
        test_layout_does_not_change_roll_and_mismatch_is_refused,
        test_busy_queue_and_unreadable_state_do_not_change_the_roll,
    ):
        folder = Path(tempfile.mkdtemp())
        fn(folder)
        print("ok", fn.__name__)
