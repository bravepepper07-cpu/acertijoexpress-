# Registro de limitaciones (honesto)

1. **Publicación pública automática:** depende de que YouTube apruebe la auditoría de la API. Hasta
   entonces, los videos subidos por API quedan privados y bloqueados.
2. **Subida real aún no probada:** el código de subida, programación y miniaturas está probado con
   simulaciones (pruebas automáticas), no contra tu canal. La primera prueba real será un video privado.
3. **Voz:** es una voz gratuita que corre sin internet. Con el procesado cálido mejora, pero no iguala a
   una voz profesional de pago.
4. **Investigación de tendencias:** el módulo usa la API oficial y no se ha ejecutado contra datos reales
   (el entorno de desarrollo no tiene acceso a esa API). No hay volúmenes de búsqueda: Google no los da gratis.
5. **Panel de administración (fase 4) y analítica (fase 5):** pendientes. La analítica necesita el permiso
   `yt-analytics.readonly`, que no está disponible en el flujo de dispositivo; habrá que resolver la
   autorización de otra forma.
6. **Verificadores de respuestas:** cubren acertijos lógicos, de orden, cifrados, calendario, aritmética y
   eliminación. Las curiosidades y la cultura general requieren revisión humana (`kind: manual`).
   Los guiones se consideran entradas de confianza (escritos por Claude): las expresiones de verificación
   se evalúan sin funciones peligrosas, pero no es un entorno aislado contra código malicioso.
7. **Shorts:** la API no permite poner portada personalizada a los Shorts; YouTube usa un fotograma.
8. **Detección visual:** el control detecta textos que no caben, elementos fuera de la zona segura,
   superposiciones, fotogramas negros, silencios, audio ausente, resolución y duración. No juzga si
   algo "se ve bonito": para eso está tu revisión.
