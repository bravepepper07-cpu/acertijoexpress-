# Conectar tu canal desde el celular (una sola vez)

Usa el navegador del celular en **modo escritorio** para Google Cloud.

## A. Google Cloud (gratis, no pide tarjeta)
1. Entra a console.cloud.google.com y crea un proyecto llamado `acertijoexpress-`.
2. Menú → APIs y servicios → Biblioteca → busca **YouTube Data API v3** → Habilitar.
3. APIs y servicios → Pantalla de consentimiento de OAuth → tipo **Externo**.
   Nombre de la app: `Acertijo Express`. Correo de soporte: el tuyo.
4. En esa misma pantalla pulsa **Publicar app** (pasarla a producción). Si se queda en "Prueba",
   Google invalida el permiso cada 7 días. Para uso personal verás un aviso de "app no verificada":
   es normal, porque la app es tuya.
5. APIs y servicios → Credenciales → Crear credenciales → **ID de cliente de OAuth** →
   tipo **TV y dispositivos de entrada limitada**. Copia el *ID de cliente* y el *secreto*.
6. Credenciales → Crear credenciales → **Clave de API** (para investigar tendencias).

## B. GitHub (gratis)
1. Repositorio → Settings → Secrets and variables → Actions → New repository secret:
   - `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_API_KEY`
   - `YTF_VAULT_KEY`: una frase larga que inventes (no la compartas con nadie).
2. Pestaña **Actions** → **Conectar YouTube** → **Run workflow**.
3. Abre el registro de la ejecución: verás un código. Entra a **google.com/device**, escribe el código,
   elige tu canal y acepta. El permiso queda guardado **cifrado** en el repositorio.

## C. YouTube
1. Verifica tu canal por teléfono: youtube.com/verify (habilita miniaturas personalizadas).
2. Primera prueba: el sistema sube un video **privado**. Revísalo en la app YouTube Studio.
3. **Auditoría de la API:** los proyectos no verificados solo pueden subir videos privados, y YouTube
   los bloquea así sin apelación. Para publicar en automático hay que pedir la auditoría en el
   formulario oficial (support.google.com/youtube/contact/yt_api_form). Yo te preparo las respuestas.
   Mientras tanto, el sistema te deja cada video listo para subirlo tú desde la app de YouTube.
