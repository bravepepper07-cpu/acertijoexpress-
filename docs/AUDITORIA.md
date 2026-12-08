# Borrador de respuestas para la auditoría de la YouTube Data API

Formulario oficial: support.google.com/youtube/contact/yt_api_form (se envía desde tu cuenta de Google).
Revisa y ajusta antes de enviar; todo debe ser verdadero.

- **Tipo de cliente:** herramienta interna, un solo usuario (el dueño del canal).
- **Qué hace:** sube a MI PROPIO canal videos originales de acertijos y misterios que produzco con mi
  sistema, con sus títulos, descripciones, miniaturas y fecha de publicación programada.
- **Usuarios:** solo yo. No hay usuarios externos ni acceso a datos de otros canales.
- **Datos de API usados:** videos.insert, videos.update (publishAt), thumbnails.set, videos.list (estado de
  procesamiento), search.list y videos.list de datos públicos para investigar temas (sin almacenar datos
  personales de terceros).
- **Almacenamiento:** el token de acceso se guarda cifrado; los datos públicos de investigación se
  guardan para análisis interno y se pueden borrar a solicitud.
- **Revisión humana:** cada video se revisa antes de programarse; existe un interruptor que detiene toda publicación.
- **Volumen esperado:** hasta 7 subidas por día (dentro del cupo por defecto).
- **Cumplimiento:** no hay comentarios automáticos, ni manipulación de métricas, ni contenido de terceros.
