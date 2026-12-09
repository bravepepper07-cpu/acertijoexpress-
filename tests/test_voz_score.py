from ytf.tts import numero_es, word_error


def test_numeros_es():
    assert numero_es(28) == "veintiocho"
    assert numero_es(135) == "ciento treinta y cinco"
    assert numero_es(21000) == "veintiun mil"


def test_word_error_detecta_palabras_inventadas():
    assert word_error("Todos los meses tienen veintiocho días", "todos los meses tienen 28 dias") == 0
    assert word_error("Es el tigre", "es el tigre y luego blablá cosas") > 0.5


def test_align_detecta_cola_y_palabras_agregadas():
    from ytf import tts
    r = tts._words("Soy de color negro y blanco y soy del hielo")
    err, ins, last, tail = tts._align(r, r + ["macho", "eminco"])
    assert err == 0 and tail == 2 and last == len(r) - 1      # la cola se recorta, no se acepta
    err, ins, last, tail = tts._align(r, r[:4] + ["gato"] + r[4:])
    assert ins - tail >= 1                                     # palabra agregada a media frase: se repite
    err, ins, last, tail = tts._align(r, r[:-1])
    assert r[-1] != (r[:-1])[last]                             # falta la ultima palabra: se repite


def test_cut_after_quita_audio_sobrante():
    import numpy as np
    from ytf import tts
    sr = tts.SR
    voz = (0.3 * np.sin(np.linspace(0, 2000, sr))).astype(np.float32)          # 1 s de "voz"
    a = np.concatenate([voz, np.zeros(int(0.1 * sr), np.float32), voz])         # pausa y balbuceo
    b = tts._cut_after(a, 1.0)
    assert len(b) < int(1.2 * sr)
