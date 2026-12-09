from ytf.tts import numero_es, word_error


def test_numeros_es():
    assert numero_es(28) == "veintiocho"
    assert numero_es(135) == "ciento treinta y cinco"
    assert numero_es(21000) == "veintiun mil"


def test_word_error_detecta_palabras_inventadas():
    assert word_error("Todos los meses tienen veintiocho días", "todos los meses tienen 28 dias") == 0
    assert word_error("Es el tigre", "es el tigre y luego blablá cosas") > 0.5
