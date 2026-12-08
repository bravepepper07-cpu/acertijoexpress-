# Manual de uso (desde el celular)

**Revisar un video:** cada video producido abre un Issue en GitHub con el enlace al video privado en
YouTube Studio, los 5 títulos, las 3 miniaturas con su evaluación interna y el informe de calidad.

**Aprobar:** responde en el Issue `/aprobar` (o `/aprobar A_personaje` para elegir la miniatura).
El sistema le asigna el siguiente horario libre y YouTube lo publica a esa hora.

**Rechazar:** responde `/rechazar motivo`. El video no se publica.

**Botón de emergencia:** Actions → *Botón de emergencia* → `on`. Se detiene toda subida y
programación. `off` lo reanuda.

**Cambiar horarios, cantidades o modo:** edita `config/settings.yaml` desde la app de GitHub.
- `mode: 1` solo genera, `mode: 2` revisión humana (recomendado), `mode: 3` automático solo para formatos validados.

**Estados del control de calidad:** `aprobado_internamente`, `requiere_revision` o `rechazado`.
Un video rechazado nunca se sube. Aprobar internamente no garantiza la monetización.
