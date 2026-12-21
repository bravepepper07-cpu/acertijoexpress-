import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from ytf import scheduler, publish
from ytf.db import DB

SETTINGS = {"mode": 2, "validated_formats": [], "channel": {"timezone": "America/Mexico_City"},
            "schedule": {"shorts_per_day": 2, "shorts_times": ["13:00", "19:30"], "long_per_week": 3,
                         "long_days": ["mon", "wed", "fri"], "long_time": "18:00"},
            "youtube": {"made_for_kids": False}}


class FakeReq:
    def __init__(self, yt, body):
        self.yt, self.body = yt, body

    def next_chunk(self):
        self.yt.inserts.append(self.body)
        return None, {"id": f"YT{len(self.yt.inserts)}", "status": {"uploadStatus": "uploaded"}}

    def execute(self):
        self.yt.updates.append(self.body)
        return {}


class FakeYT:
    def __init__(self):
        self.inserts, self.updates, self.thumbs = [], [], []

    def videos(self):
        return self

    def thumbnails(self):
        return self

    def insert(self, part, body, media_body):
        return FakeReq(self, body)

    def update(self, part, body):
        return FakeReq(self, body)

    def set(self, videoId, media_body):
        self.thumbs.append(videoId)
        return type("R", (), {"execute": lambda s: {}})()


@pytest.fixture
def env(tmp_path, monkeypatch):
    db = DB(str(tmp_path / "t.sqlite"))
    vid = tmp_path / "v.mp4"
    vid.write_bytes(b"fake video bytes")
    out = tmp_path / "out" / "v1"
    out.mkdir(parents=True)
    (out / "metadata.json").write_text(json.dumps({"title": "t", "description": "d", "tags": [], "category_id": "24",
                                                   "default_language": "es-419", "default_audio_language": "es-419"}))
    with db.conn() as c:
        c.execute("INSERT INTO videos(id,concept_id,format,path,qc_status,qc_report,title,created_at) VALUES(?,?,?,?,?,?,?,?)",
                  ("v1", "v1", "short", str(vid), "requiere_revision", "{}", "t", "2026-01-01"))
    monkeypatch.setattr(scheduler, "ROOT", str(tmp_path))
    monkeypatch.setattr("googleapiclient.http.MediaFileUpload", lambda *a, **k: None)
    monkeypatch.delenv("YTF_KILL", raising=False)
    return db, str(tmp_path / "out"), tmp_path


def test_upload_is_private_and_idempotent(env):
    db, out, root = env
    yt = FakeYT()
    r1 = scheduler.upload_pending(db, SETTINGS, out, yt)
    assert r1["subidos"][0]["status"] == "subido"
    assert yt.inserts[0]["status"]["privacyStatus"] == "private"
    assert "publishAt" not in yt.inserts[0]["status"]
    # reintento: no duplica
    r2 = scheduler.upload_pending(db, SETTINGS, out, yt)
    assert r2["subidos"] == [] and len(yt.inserts) == 1
    r3 = publish.upload(db, yt, str(root), "v1", db.conn and [r for r in []] or str(root / "v.mp4"),
                        {"title": "t", "description": "d", "tags": [], "category_id": "24", "default_language": "es",
                         "default_audio_language": "es"}, None, None, False, False)
    assert r3["status"] == "ya_publicado" and len(yt.inserts) == 1


def test_kill_switch_blocks_everything(env, monkeypatch):
    db, out, root = env
    yt = FakeYT()
    monkeypatch.setenv("YTF_KILL", "1")
    assert scheduler.upload_pending(db, SETTINGS, out, yt)["accion"] == "ninguna"
    assert not yt.inserts
    with pytest.raises(publish.PublishingBlocked):
        publish.upload(db, yt, str(root), "v1", str(root / "v.mp4"), {}, None, None, False, False)


def test_mode1_never_publishes(env):
    db, out, root = env
    yt = FakeYT()
    assert scheduler.upload_pending(db, dict(SETTINGS, mode=1), out, yt)["accion"] == "ninguna"


def test_approve_schedules_in_mexico_time(env):
    db, out, root = env
    yt = FakeYT()
    scheduler.upload_pending(db, SETTINGS, out, yt)
    now = datetime(2026, 12, 8, 12, 0, tzinfo=ZoneInfo("America/Mexico_City"))
    r = scheduler.approve(db, SETTINGS, "v1", yt, now=now)
    # 13:00 CDMX (UTC-6) = 19:00 UTC
    assert r["publishAt"] == "2026-12-08T19:00:00Z"
    assert yt.updates[-1]["status"]["publishAt"] == r["publishAt"]
    # el siguiente Short aprobado toma el siguiente horario libre
    assert scheduler.next_free_slot(db, SETTINGS, "short", now) == "2026-12-09T01:30:00Z"


def test_rejected_qc_cannot_be_approved(env):
    db, out, root = env
    yt = FakeYT()
    scheduler.upload_pending(db, SETTINGS, out, yt)
    with db.conn() as c:
        c.execute("UPDATE videos SET qc_status='rechazado' WHERE id='v1'")
    assert "error" in scheduler.approve(db, SETTINGS, "v1", yt)


def test_token_encryption_roundtrip(tmp_path):
    p = str(tmp_path / "s" / "token.enc")
    publish.save_token(p, {"refresh_token": "abc"}, "clave larga")
    assert b"abc" not in open(p, "rb").read()
    assert publish.load_token(p, "clave larga")["refresh_token"] == "abc"
    with pytest.raises(Exception):
        publish.load_token(p, "otra clave")


def test_shorts_en_espera_no_se_suben(env):
    db, out, root = env
    with db.conn() as c:
        c.execute("INSERT INTO fichas(video_id, pillar) VALUES(?,?)", ("v1", "datos_curiosos"))
    yt = FakeYT()
    r = scheduler.upload_pending(db, dict(SETTINGS, shorts_en_espera_pilares=["datos_curiosos"]), out, yt)
    assert r["subidos"] == [] and r["diagnostico"]["en_espera"] == 1 and not yt.inserts
    r = scheduler.upload_pending(db, SETTINGS, out, yt)
    assert r["subidos"][0]["status"] == "subido"


def test_titulo_ya_en_canal_no_gasta_cupo(env, monkeypatch):
    db, out, root = env
    monkeypatch.setattr(publish, "titulos_en_canal", lambda yt: {"t": "VIEJO123"})
    r = scheduler.upload_pending(db, SETTINGS, out, FakeYT())
    assert r["subidos"][0]["status"] == "ya_en_canal"
    assert scheduler.usados_hoy(db, SETTINGS) == {"long": 0, "short": 0}
