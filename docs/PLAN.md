# Plan técnico y estado real (8 de diciembre de 2026)

## 1. Entorno y recursos revisados
- Entorno de desarrollo: Linux de 4 núcleos, Python 3.13, FFmpeg con libx264, sin GPU.
- Sin computadora del dueño: todo debe operarse desde el celular.
- Restricción de presupuesto: **0 USD**. Nada de pago sin autorización expresa.

## 2. Arquitectura elegida (la más barata y simple para un solo operador)
```
 Claude (sesiones programadas del proyecto)        Tú (celular)
   escribe guiones JSON originales  ─┐               │ apruebas/rechazas en Issues de GitHub
                                     ▼               ▼
 Repositorio privado en GitHub ── GitHub Actions (gratis) ── YouTube Data API v3
   content/inbox/*.json            verificar → originalidad → voz → render
   data/ytf.sqlite                 → miniaturas → SEO → control de calidad
   review/<video>/                 → subida privada → Issue de revisión
                                   → al aprobar: publishAt (hora de CDMX)
```
- **Lenguaje:** Python (un solo lenguaje para todo: menos mantenimiento).
- **Render:** Pillow (dibujo por fotograma) + FFmpeg (H.264/AAC). Se descartó Remotion: requiere
  Node + Chrome headless y licencia comercial a partir de cierto tamaño de empresa; no aporta lo suficiente aquí.
- **Voz:** Kokoro (Apache-2.0), voz `em_alex` (elegida por Diego) con procesado cálido. Alternativas
  incluidas: Piper con acento mexicano.
- **Música y efectos:** sintetizados por código → cero riesgo de reclamos de derechos de autor.
- **Base de datos:** SQLite en el repositorio (migrable a PostgreSQL sin cambiar el esquema).
- **Cola de tareas:** la carpeta `content/inbox` + GitHub Actions con `concurrency` (una producción a la vez),
  reintentos con espera exponencial en subidas, y claves de idempotencia para no duplicar publicaciones.
- **Proveedor de IA intercambiable:** el sistema solo exige que el guion cumpla `ytf/schema.py`.
  Hoy los escribe Claude dentro de este proyecto (sin costo extra). Si algún día autorizas una API de pago,
  se agrega otro proveedor sin tocar el resto.

## 3. Costos
| Concepto | Herramienta | Costo |
|---|---|---|
| Guiones | Claude dentro de tu suscripción actual | 0 USD adicional |
| Narración | Kokoro local | 0 |
| Render | GitHub Actions (cuenta gratuita: 12 USD de crédito ≈ 2,000 min/mes en Linux) | 0 |
| Estimado de uso | ~30 videos largos × ~25 min + ~60 Shorts × ~4 min ≈ 1,000 min/mes | 0 (dentro del límite) |
| Almacenamiento | Repositorio + artefactos de 3 días | 0 |
| YouTube API | Cuota gratuita diaria (subidas en su propio cupo) | 0 |
Costo por Short: 0 USD. Costo por video largo: 0 USD. Punto de equilibrio: inmediato (no hay gasto).
El registro de costos y los límites (`budget` en `config/settings.yaml`) quedan listos por si un día se autoriza algo de pago.

## 4. Credenciales mínimas (todas gratuitas)
1. Cuenta de GitHub y conectarla a Claude (para que yo pueda crear el repositorio privado y escribir guiones).
2. Proyecto en Google Cloud con YouTube Data API v3 y un cliente OAuth tipo *TV y dispositivos de entrada limitada*.
3. Una frase secreta inventada por ti (`YTF_VAULT_KEY`) para cifrar el permiso de tu canal.
4. Verificar tu canal por teléfono en YouTube (necesario para miniaturas personalizadas).
5. Enviar el formulario de auditoría de la API (sin esto, YouTube deja privados los videos subidos por API).

## 5. Fases
| Fase | Estado |
|---|---|
| 1. MVP: ideas, guiones, video largo, Short, narración, render, miniaturas, MP4 | **Hecha y probada** con videos reales |
| 2. Automatización: BD, formatos, originalidad, calidad, colas, costos | **Hecha**; pruebas automáticas pasando |
| 3. YouTube: OAuth, subida privada de prueba, metadatos, miniaturas, programación, aprobación | **Código escrito y probado con simulaciones**; falta tu conexión real |
| 4. Panel de administración | Pendiente. Mientras tanto: Issues de GitHub + YouTube Studio en el celular |
| 5. Analítica | Pendiente (requiere un permiso adicional de YouTube Analytics) |
| 6. Publicación autónoma supervisada | Interruptor, modos y límites ya existen; se activa tras validar formatos |

## 6. Calendario inicial
Rampa inicial elegida: 2 Shorts diarios (13:00 y 19:30) y 1 video largo diario (18:00), hora de Ciudad de México. Se sube a 3 largos + 4 Shorts cuando la calidad y las métricas lo sostengan.
Videos largos de ~10 minutos (más casos, nunca relleno). Si no hay suficientes guiones aprobados y
originales, se publica menos.
