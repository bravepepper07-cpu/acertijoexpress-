import os

from cryptography.hazmat.primitives.asymmetric import rsa

from ytf import vault


def test_seal_roundtrip():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    blob = vault.seal(b"guion secreto", key.public_key())
    assert b"guion" not in blob
    assert vault.unseal(blob, key) == b"guion secreto"


def test_master_key_required(monkeypatch):
    monkeypatch.delenv("YTF_MASTER_KEY", raising=False)
    try:
        vault.master_fernet()
        assert False
    except SystemExit:
        pass
    monkeypatch.setenv("YTF_MASTER_KEY", "x" * 40)
    f = vault.master_fernet()
    assert f.decrypt(f.encrypt(b"ok")) == b"ok"
