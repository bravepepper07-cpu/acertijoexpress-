"""Cifrado del contenido para que el repositorio pueda ser publico.

- Llave maestra: el secreto YTF_MASTER_KEY (texto largo al azar que solo conoce el dueno).
  Se deriva con scrypt (lento a proposito) a una llave Fernet.
- Par de llaves de contenido (RSA-3072):
    keys/contenido_publica.pem         -> publica, en el repo: cualquiera puede CIFRAR (p. ej. Claude
                                          al escribir guiones nuevos) pero nadie puede descifrar.
    data/secrets/contenido_privada.enc -> privada, cifrada con la llave maestra: solo la nube la abre.
- Cada archivo se sella con una llave Fernet aleatoria envuelta con RSA-OAEP (cifrado hibrido).

En el repo solo viven los .enc. Los workflows ejecutan `unlock` al empezar y `lock` antes de commitear.

  python -m ytf.vault init            # crea el par de llaves (requiere YTF_MASTER_KEY)
  python -m ytf.vault unlock          # descifra *.enc -> archivos normales (requiere YTF_MASTER_KEY)
  python -m ytf.vault lock            # cifra los archivos normales y los borra (solo llave publica)
  python -m ytf.vault seal ARCHIVO    # cifra un archivo suelto (solo llave publica)
"""
from __future__ import annotations
import base64
import glob
import hashlib
import os
import struct
import sys

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(ROOT, "keys", "contenido_publica.pem")
PRIV = os.path.join(ROOT, "data", "secrets", "contenido_privada.enc")
MAGIC = b"YTFS1"
OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)
# Archivos que nunca deben quedar en claro en el repositorio.
PATTERNS = ["content/**/*.json", "review/**/*", "data/ytf.sqlite"]


def master_fernet() -> Fernet:
    secret = os.environ.get("YTF_MASTER_KEY", "")
    if len(secret) < 20:
        raise SystemExit("Falta el secreto YTF_MASTER_KEY (o es demasiado corto)")
    key = hashlib.scrypt(secret.encode(), salt=b"acertijo-express-ytf-v2", n=2 ** 15, r=8, p=1,
                         maxmem=128 * 1024 * 1024, dklen=32)
    return Fernet(base64.urlsafe_b64encode(key))


def _pub():
    with open(PUB, "rb") as f:
        return serialization.load_pem_public_key(f.read())


def _priv():
    with open(PRIV, "rb") as f:
        pem = master_fernet().decrypt(f.read())
    return serialization.load_pem_private_key(pem, password=None)


def seal(data: bytes, pub=None) -> bytes:
    k = Fernet.generate_key()
    wrapped = (pub or _pub()).encrypt(k, OAEP)
    return MAGIC + struct.pack(">H", len(wrapped)) + wrapped + Fernet(k).encrypt(data)


def unseal(blob: bytes, priv=None) -> bytes:
    if not blob.startswith(MAGIC):
        raise ValueError("no es un archivo sellado")
    n = struct.unpack(">H", blob[5:7])[0]
    k = (priv or _priv()).decrypt(blob[7:7 + n], OAEP)
    return Fernet(k).decrypt(blob[7 + n:])


def init():
    if os.path.exists(PUB) and os.path.exists(PRIV):
        print("las llaves ya existen")
        return
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    os.makedirs(os.path.dirname(PUB), exist_ok=True)
    os.makedirs(os.path.dirname(PRIV), exist_ok=True)
    with open(PUB, "wb") as f:
        f.write(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    with open(PRIV, "wb") as f:
        f.write(master_fernet().encrypt(pem))
    print("llaves creadas")


def _plain_files():
    out = []
    for pat in PATTERNS:
        for p in glob.glob(os.path.join(ROOT, pat), recursive=True):
            if os.path.isfile(p) and not p.endswith(".enc"):
                out.append(p)
    return sorted(set(out))


def lock():
    pub = _pub()
    n = 0
    for p in _plain_files():
        with open(p, "rb") as f:
            blob = seal(f.read(), pub)
        with open(p + ".enc", "wb") as f:
            f.write(blob)
        os.remove(p)
        n += 1
    print(f"cifrados: {n}")


def unlock():
    priv = _priv()
    n = 0
    for pat in PATTERNS:
        for p in glob.glob(os.path.join(ROOT, pat + ".enc"), recursive=True):
            with open(p, "rb") as f:
                data = unseal(f.read(), priv)
            with open(p[:-4], "wb") as f:
                f.write(data)
            os.remove(p)
            n += 1
    print(f"descifrados: {n}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "init":
        init()
    elif cmd == "lock":
        lock()
    elif cmd == "unlock":
        unlock()
    elif cmd == "seal":
        for p in sys.argv[2:]:
            with open(p, "rb") as f:
                blob = seal(f.read())
            with open(p + ".enc", "wb") as f:
                f.write(blob)
            os.remove(p)
            print("sellado", p)
    else:
        print(__doc__)
