# Políticas de YouTube que el sistema respeta (consultadas el 8-dic-2026)

- **Contenido no auténtico (antes "repetitivo"), YPP:** no se monetizan los videos "producidos en masa,
  genéricos o repetitivos", ni los slideshows, historias de plantilla o texto desplazándose con poco
  valor narrativo. Sí se permite repetir intro y outro si el grueso del contenido cambia, o series donde
  cada episodio tiene su propia historia. → `ytf/originality.py` bloquea guiones parecidos y cada video
  tiene reto, desarrollo, explicación y cierre. Fuente: support.google.com/youtube/answer/1311392
- **Contenido reutilizado:** no se usa material de otros creadores. Música, efectos, gráficos y personajes
  son generados por el propio sistema.
- **Requisitos del YPP:** 1,000 suscriptores y además 4,000 horas de reproducción válidas en 12 meses,
  o 10 millones de vistas válidas de Shorts en 90 días; también verificación en dos pasos, sin
  strikes activos y AdSense. Fuente: support.google.com/youtube/answer/72851
- **Contenido alterado o sintético:** solo hay que divulgar contenido realista. La animación no realista
  y el uso de IA para escribir guiones no lo requieren. → campo `synthetic_realistic` (falso por defecto).
  Fuente: support.google.com/youtube/answer/14328491
- **API de YouTube:** los videos subidos desde proyectos no verificados quedan bloqueados como
  privados, sin apelación, hasta aprobar la auditoría. El sistema no intenta evadirlo.
  Fuente: support.google.com/youtube/answer/7300965 . Cada subida usa el cupo propio de subidas
  (100 por día por defecto). Fuente: developers.google.com/youtube/v3/docs/videos/insert
- **Contenido para niños (COPPA):** marcar un video "creado para niños" es una **decisión legal tuya**.
  Los acertijos son para público general, pero si tu audiencia principal son niños debes marcarlo
  (`youtube.made_for_kids` en `config/settings.yaml`). Hacerlo limita anuncios personalizados y comentarios.
- **Prohibido en el sistema:** comprar suscriptores o vistas, comentarios automáticos, manipular métricas,
  títulos engañosos (filtro en `ytf/seo.py`).
