"""Muestras para revisar antes de subir: cifra los videos listados en muestras.txt con la llave publica
keys/muestra_publica.pem (solo quien tiene la llave privada, fuera del repositorio, puede verlos).
Uso: python scripts/muestra.py  -> escribe muestras/<id>.mp4.enc"""
import glob, os, sys
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
lista = os.path.join(ROOT, "muestras.txt")
if not os.path.exists(lista):
    sys.exit(0)
pub = serialization.load_pem_public_key(open(os.path.join(ROOT, "keys", "muestra_publica.pem"), "rb").read())
os.makedirs(os.path.join(ROOT, "muestras"), exist_ok=True)
for vid in open(lista).read().split():
    vids = [p for p in glob.glob(os.path.join(ROOT, "output", vid, "*.mp4")) if "_work" not in p]
    out = os.path.join(ROOT, "muestras", vid + ".mp4.enc")
    if not vids or os.path.exists(out):
        continue
    k = AESGCM.generate_key(256); n = os.urandom(12)
    wk = pub.encrypt(k, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    data = open(vids[0], "rb").read()
    open(out, "wb").write(len(wk).to_bytes(2, "big") + wk + n + AESGCM(k).encrypt(n, data, None))
    print("muestra cifrada:", vid, len(data) // 1024, "KB")
