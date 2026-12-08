# Acertijo Express · Sistema automatizado de videos para YouTube

Produce videos **originales** de acertijos, misterios y retos mentales en español latino:
guion verificado → narración → animación → miniaturas → SEO → control de calidad → revisión →
publicación programada. Todo con herramientas gratuitas y manejable desde el celular.

| Documento | Para qué |
|---|---|
| [docs/PLAN.md](docs/PLAN.md) | Arquitectura, costos, credenciales, fases y estado real |
| [docs/CONECTAR_YOUTUBE.md](docs/CONECTAR_YOUTUBE.md) | Pasos desde el celular para conectar tu canal |
| [docs/MANUAL.md](docs/MANUAL.md) | Uso diario: revisar, aprobar, botón de emergencia |
| [docs/POLITICAS.md](docs/POLITICAS.md) | Reglas de YouTube que el sistema respeta (con fuentes) |
| [docs/LIMITACIONES.md](docs/LIMITACIONES.md) | Lo que aún no funciona o no está probado |

## Uso rápido (computadora o GitHub Actions)
```bash
pip install -r requirements.txt
bash scripts/download_models.sh
python -m pytest -q tests
python -m ytf.cli produce content/inbox/short_carrera_001.json
python -m ytf.cli status
```

## Estructura
```
ytf/schema.py        esquema JSON de guiones (escenas con duración, narración, texto, animación, sonido…)
ytf/factcheck.py     verificadores automáticos de respuestas (fuerza bruta; bloquea si no hay solución única)
ytf/originality.py   similitud con todo lo producido antes (texto + estructura + respuestas)
ytf/tts.py           narración local gratuita (Kokoro / Piper) + procesado cálido
ytf/audio.py         música y efectos sintetizados (sin derechos de terceros), ducking, limitador
ytf/render/          motor de render (Pillow + FFmpeg), 3 familias visuales, personajes, temporizadores
ytf/thumbnails.py    3 miniaturas 1280×720 por video + evaluación interna
ytf/seo.py           títulos, descripción con capítulos, etiquetas, filtros anti-clickbait
ytf/qc.py            control técnico (resolución, audio, negros, silencios, LUFS) + informe
ytf/publish.py       YouTube Data API v3 (OAuth de dispositivo, subida reanudable, idempotencia, emergencia)
ytf/scheduler.py     calendario en hora de CDMX, revisión humana, aprobación
ytf/research.py      tendencias con la API oficial (datos públicos, con fuente y fecha)
ytf/db.py            SQLite: conceptos, preguntas, guiones, videos, recursos y licencias, publicaciones, costos
ytf/costs.py         registro de costos y límites de presupuesto (0 USD por defecto)
.github/workflows/   producción, revisión por comentarios, conexión del canal, botón de emergencia
content/inbox/       guiones nuevos (los escribe Claude); se mueven a approved/ o rejected/
```

`content/queue/` guarda guiones listos que aún no deben producirse (p. ej. el examen de 10 minutos).
Para producir uno, muévelo a `content/inbox/`.
