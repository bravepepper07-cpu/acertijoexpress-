"""Invitaciones a suscribirse (Diego, 2026-12-10): al inicio, a la mitad y al final de cada video,
Shorts y largos. Se agregan al producir, asi que valen para la fila pendiente y para todo lo nuevo.
El texto es fijo por posicion para que la voz ya generada se reutilice entre ejecuciones."""
from __future__ import annotations

VERSION = "cta1"
_LARGO = {
    "inicio": "Si ya te sorprendiste, suscríbete a Acertijo Express. Y quédate, que lo mejor viene al final.",
    "mitad": "Por cierto, si vas bien hasta aquí, suscríbete para no perderte el próximo reto.",
    "final": "Suscríbete a Acertijo Express y nos vemos en el próximo reto.",
}
_SHORT = {
    "inicio": "Suscríbete y juega.",
    "mitad": "Suscríbete para más retos.",
    "final": "Suscríbete para el próximo reto.",
}
_NO_MITAD = {"hook", "challenge", "countdown"}


def _has(txt):
    return "suscr" in (txt or "").lower()


def apply(script):
    """Agrega las tres invitaciones a la narracion (sin tocar el gancho). Idempotente."""
    sc = script.scenes
    if len(sc) < 3 or getattr(script, "_cta", None) == VERSION:
        return script
    T = _SHORT if script.format == "short" else _LARGO
    # inicio. Shorts: la escena que sigue al gancho, antes de lo que diga.
    # Largos (Diego, 2026-12-14: no retienen): pedir la suscripcion en el segundo 0 hace que la gente se vaya,
    # asi que va justo despues del segundo dato revelado (~30 s), cuando ya recibio algo.
    if script.format == "short":
        first = sc[1]
        if not _has(first.narration):
            first.narration = (T["inicio"] + " " + first.narration).strip()
    else:
        facts = [i for i, s in enumerate(sc) if s.role in ("explanation", "reveal")]
        i = facts[1] if len(facts) > 1 else 1
        if not _has(sc[i].narration):
            sc[i].narration = (sc[i].narration + " " + T["inicio"]).strip()
    # final: la ultima escena, al terminar
    last = sc[-1]
    if not _has(last.narration[-120:] if last.narration else ""):
        last.narration = (last.narration + " " + T["final"]).strip()
    # mitad: la primera escena desde la mitad que no sea reto ni cuenta regresiva (despues de lo que diga)
    mid = len(sc) // 2
    cands = [i for i in range(mid, len(sc) - 1) if sc[i].role not in _NO_MITAD and i != 1 and not _has(sc[i].narration)] or \
            [i for i in range(2, len(sc) - 1)]
    if cands:
        s = sc[cands[0]]
        if not _has(s.narration):
            # en un reto va antes de la pregunta, para que la cuenta regresiva siga justo despues
            s.narration = ((T["mitad"] + " " + s.narration) if s.role in _NO_MITAD else (s.narration + " " + T["mitad"])).strip()
    try:
        object.__setattr__(script, "_cta", VERSION)
    except Exception:
        pass
    return script
