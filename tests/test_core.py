import copy
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from ytf.schema import VideoScript
from ytf import factcheck, originality, seo
from ytf.db import DB

ROOT = os.path.dirname(os.path.dirname(__file__))


def load(name):
    for d in ("inbox", "approved"):
        p = os.path.join(ROOT, "content", d, name)
        if os.path.exists(p):
            return VideoScript.model_validate_json(open(p, encoding="utf-8").read())
    raise FileNotFoundError(name)


@pytest.fixture
def short():
    return load("short_carrera_001.json")


@pytest.fixture
def long():
    return load("long_casos_001.json")


def test_sample_answers_verify(short, long):
    for s in (short, long):
        res = factcheck.verify_all(s.verifications)
        assert all(r["status"] == "verificada" for r in res), res


def test_ordering_detects_multiple_solutions():
    with pytest.raises(factcheck.VerificationFailed):
        factcheck.check_ordering({"people": ["A", "B", "C"], "constraints": ["A before B"], "expected": ["A", "B", "C"]})


def test_one_truth_detects_wrong_answer():
    spec = {"suspects": ["Ana", "Beto", "Carlos"], "truths": 1, "expected": "Beto",
            "statements": {"Ana": ["culprit_is", "Beto"], "Beto": ["culprit_not", "Beto"], "Carlos": ["culprit_not", "Carlos"]}}
    with pytest.raises(factcheck.VerificationFailed):
        factcheck.check_one_truth(spec)


def test_cipher_rejects_letters_shifted_by_enye():
    with pytest.raises(factcheck.VerificationFailed):   # 16 = P sin Ñ, O con Ñ
        factcheck.check_cipher({"numbers": [16], "expected": "P"})


def test_calendar():
    assert factcheck.check_calendar({"month": 6, "day": 31, "expected_valid": False}) is False
    with pytest.raises(factcheck.VerificationFailed):
        factcheck.check_calendar({"month": 2, "day": 29, "expected_valid": False})


def test_schema_requires_hook_first(short):
    d = json.loads(short.model_dump_json())
    d["scenes"] = d["scenes"][1:]
    with pytest.raises(Exception):
        VideoScript.model_validate(d)


def test_originality_blocks_superficial_copy(short, tmp_path):
    db = DB(str(tmp_path / "t.sqlite"))
    db.save_concept(short, "{}", "producido")
    clone = copy.deepcopy(short)
    clone.id = "short_carrera_002"
    # cambio superficial: otros nombres, mismo acertijo
    for sc in clone.scenes:
        sc.narration = sc.narration.replace("Olga", "Rita").replace("Luis", "Hugo")
    res = originality.check(clone, db.corpus(exclude_id=clone.id))
    assert res["status"] == "demasiado_similar", res


def test_originality_accepts_different_concept(short, long, tmp_path):
    db = DB(str(tmp_path / "t.sqlite"))
    db.save_concept(short, "{}", "producido")
    res = originality.check(long, db.corpus(exclude_id=long.id))
    assert res["status"] == "original", res


def test_seo_chapters_and_limits(long):
    timings, t = [], 0.0
    for s in long.scenes:
        timings.append({"start": t}); t += 20
    meta = seo.build(long, timings)
    assert meta["chapters"][0][0] == "0:00" and len(meta["chapters"]) >= 3
    assert not meta["issues"]
    assert sum(len(x) for x in meta["tags"]) <= 500


def test_seo_flags_clickbait(short):
    s = copy.deepcopy(short)
    s.seo.titles[0] = "No creerás este acertijo"
    assert seo.build(s, [{"start": 0}] * len(s.scenes))["issues"]
