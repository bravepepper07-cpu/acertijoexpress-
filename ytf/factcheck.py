"""Verificacion automatica de respuestas antes de producir. Cada tipo de acertijo tiene
un verificador por fuerza bruta: si la solucion no es unica o no coincide, se bloquea."""
from __future__ import annotations
import calendar
import itertools
import unicodedata

from .schema import Verification


class VerificationFailed(Exception):
    pass


def _norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


def check_ordering(spec):
    """spec: people[], constraints[] con formas:
    'X before Y' | 'X right_after Y' | 'X not_pos N' (N=1..n o 'last') | 'X pos N'
    expected: lista ordenada."""
    people = spec["people"]
    n = len(people)
    sols = []
    for perm in itertools.permutations(people):
        pos = {p: i + 1 for i, p in enumerate(perm)}
        ok = True
        for c in spec["constraints"]:
            a, op, b = c.split()
            if op == "before":
                ok = pos[a] < pos[b]
            elif op == "right_after":
                ok = pos[a] == pos[b] + 1
            elif op == "not_pos":
                ok = pos[a] != (n if b == "last" else int(b))
            elif op == "pos":
                ok = pos[a] == (n if b == "last" else int(b))
            else:
                raise ValueError(op)
            if not ok:
                break
        if ok:
            sols.append(list(perm))
    if len(sols) != 1:
        raise VerificationFailed(f"ordering: {len(sols)} soluciones {sols[:3]}")
    if sols[0] != spec["expected"]:
        raise VerificationFailed(f"ordering: solucion {sols[0]} != esperada {spec['expected']}")
    return sols[0]


def check_one_truth(spec):
    """spec: suspects[], statements{name: [tipo, X]} con tipo en culprit_is | culprit_not |
    says_lies (X miente) | says_truth (X dice la verdad); truths: numero de verdades; expected."""
    sols = []
    for culprit in spec["suspects"]:
        val = {}
        for who, (kind, x) in spec["statements"].items():
            if kind == "culprit_is":
                val[who] = culprit == x
            elif kind == "culprit_not":
                val[who] = culprit != x
        for who, (kind, x) in spec["statements"].items():
            if kind == "says_lies":
                val[who] = not val[x]
            elif kind == "says_truth":
                val[who] = val[x]
        n_true = sum(val.values())
        if n_true == spec["truths"]:
            sols.append(culprit)
    if sols != [spec["expected"]]:
        raise VerificationFailed(f"one_truth: soluciones {sols}")
    return sols[0]


def check_calendar(spec):
    """spec: month (1-12), day, expected_valid (bool)."""
    valid = 1 <= spec["day"] <= calendar.monthrange(2025, spec["month"])[1]
    if spec["month"] == 2 and spec["day"] == 29:
        raise VerificationFailed("29 de febrero depende del anio: evitar")
    if valid != spec["expected_valid"]:
        raise VerificationFailed(f"calendar: {spec} valido={valid}")
    return valid


ALPHA_ES_SIN_ENE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ALPHA_ES = "ABCDEFGHIJKLMNÑOPQRSTUVWXYZ"


def check_cipher(spec):
    """A=1, B=2... spec: numbers[], expected; exige que el resultado sea igual con y sin Ñ
    (para que no haya ambiguedad para el espectador)."""
    a = "".join(ALPHA_ES_SIN_ENE[n - 1] for n in spec["numbers"])
    b = "".join(ALPHA_ES[n - 1] for n in spec["numbers"])
    if a != b:
        raise VerificationFailed(f"cipher ambiguo con/sin Ñ: {a} vs {b}")
    if _norm(a) != _norm(spec["expected"]):
        raise VerificationFailed(f"cipher: {a} != {spec['expected']}")
    return a


def check_elimination(spec):
    """spec: suspects[], eliminated{name: razon}, expected. Debe quedar exactamente uno."""
    left = [s for s in spec["suspects"] if s not in spec["eliminated"]]
    if left != [spec["expected"]]:
        raise VerificationFailed(f"elimination: quedan {left}")
    for s, why in spec["eliminated"].items():
        if not why.strip():
            raise VerificationFailed(f"elimination: falta razon para {s}")
    return left[0]


_SAFE = {"__builtins__": {}, "range": range, "abs": abs, "min": min, "max": max, "len": len, "set": set, "sum": sum, "all": all, "any": any}


def check_arithmetic(spec):
    """spec: expr (expresion aritmetica), expected (valor)."""
    v = eval(spec["expr"], _SAFE, {})
    if v != spec["expected"]:
        raise VerificationFailed(f"arithmetic: {spec['expr']} = {v} != {spec['expected']}")
    return v


def check_reverse(spec):
    """spec: shown (texto mostrado al reves), expected (lectura correcta)."""
    v = spec["shown"][::-1]
    if _norm(v) != _norm(spec["expected"]):
        raise VerificationFailed(f"reverse: {v} != {spec['expected']}")
    return v


def check_shift(spec):
    """spec: shown, shift (cada letra mostrada = original + shift), expected. Exige mismo resultado
    con y sin Ñ."""
    outs = []
    for alpha in (ALPHA_ES_SIN_ENE, ALPHA_ES):
        r = ""
        for ch in spec["shown"]:
            r += alpha[(alpha.index(ch) - spec["shift"]) % len(alpha)] if ch in alpha else ch
        outs.append(r)
    if outs[0] != outs[1]:
        raise VerificationFailed(f"shift ambiguo con/sin Ñ: {outs}")
    if _norm(outs[0]) != _norm(spec["expected"]):
        raise VerificationFailed(f"shift: {outs[0]} != {spec['expected']}")
    return outs[0]


def check_digits(spec):
    """spec: n (digitos), constraints (expresiones sobre d = lista de digitos), expected ('462')."""
    sols = []
    for num in range(10 ** spec["n"]):
        d = [int(c) for c in str(num).zfill(spec["n"])]
        if all(eval(c, _SAFE, {"d": d}) for c in spec["constraints"]):
            sols.append("".join(map(str, d)))
    if sols != [spec["expected"]]:
        raise VerificationFailed(f"digits: soluciones {sols[:5]}")
    return sols[0]


def check_assignment(spec):
    """spec: people[], values[] (uno por persona), constraints (expresiones sobre a = {persona: valor}),
    expected {persona: valor}."""
    sols = []
    for perm in itertools.permutations(spec["values"]):
        a = dict(zip(spec["people"], perm))
        if all(eval(c, _SAFE, {"a": a}) for c in spec["constraints"]):
            sols.append(a)
    if sols != [spec["expected"]]:
        raise VerificationFailed(f"assignment: soluciones {sols[:3]}")
    return sols[0]


CHECKERS = {
    "arithmetic": check_arithmetic,
    "reverse_text": check_reverse,
    "shift_cipher": check_shift,
    "digits_lock": check_digits,
    "assignment": check_assignment,
    "ordering": check_ordering,
    "one_truth_logic": check_one_truth,
    "calendar_date": check_calendar,
    "alpha_cipher": check_cipher,
    "evidence_elimination": check_elimination,
}


def verify_all(verifs: list[Verification]) -> list[dict]:
    out = []
    for v in verifs:
        if v.kind == "manual":
            out.append({"question": v.question, "status": "requiere_revision_humana", "answer": v.answer})
            continue
        try:
            res = CHECKERS[v.kind](v.spec)
            out.append({"question": v.question, "status": "verificada", "answer": v.answer, "computed": str(res)})
        except VerificationFailed as e:
            out.append({"question": v.question, "status": "fallida", "answer": v.answer, "error": str(e)})
    return out
