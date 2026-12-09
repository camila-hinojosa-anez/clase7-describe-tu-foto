# Design: Describe tu foto

## Estructura
```
app/
  main.py          # rutas FastAPI, validación, caché, mapeo de errores a HTTP
  servicios.py     # detectar_etiquetas() -> Rekognition; describir_foto() -> Bedrock
  costos.py        # PRECIOS (dict único) y calcular_costo()
  static/index.html
tests/test_api.py
requirements.txt
README.md
```

## Flujo de datos de `POST /api/describir`
```
navegador --multipart(foto)--> main.describir()
  1. leer bytes; validar vacío / tamaño / formato (por magic bytes)   -> 400
  2. hash = sha256(bytes); si hash en CACHE -> devolver copia con cache=true, costos 0
  3. servicios.detectar_etiquetas(bytes)   (Rekognition)
  4. servicios.describir_foto(bytes, formato, etiquetas)  (Bedrock Converse)
  5. costos.calcular_costo(tokens, usó_rekognition)
  6. CACHE[hash] = respuesta; devolver JSON
Cualquier ClientError/BotoCoreError -> traducir_error() -> HTTPException en español
```

## Decisiones

**D1. Orden Rekognition -> Bedrock.** Bedrock necesita las etiquetas como contexto, así que van en serie. Si Rekognition falla, no se paga Bedrock.

**D2. Solo JPEG y PNG.** `DetectLabels` y `DetectText` solo aceptan JPEG y PNG, así que WebP se rechaza con 400 en ambos endpoints (decisión del usuario). Mensaje único: "Usa una foto JPG o PNG de menos de 3,5 MB".

**D3. Detección de formato por bytes.** El `content-type` del navegador es falsificable. Se comprueban las firmas: JPEG `FF D8 FF`, PNG `89 50 4E 47 0D 0A 1A 0A`. El resultado da el `format` para Converse (`jpeg`, `png`).

**D4. Límite 3,5 MB.** Converse acepta hasta 3,75 MB por imagen en bytes crudos, y Rekognition hasta 5 MB. 3,5 MB deja margen para ambos.

**D5. Prompt y parseo.** El texto del prompt lleva las etiquetas y exige "responde solo con JSON". `extraer_json()` busca el primer `{` y el último `}` del texto, lo que cubre ```` ```json ```` y texto extra. Con `temperature` 0.2 y `maxTokens` 400, un JSON truncado devuelve 502 con mensaje claro.

**D6. Costos.**
```python
PRECIOS = {
  "bedrock": {"entrada_por_millon": 0.06, "salida_por_millon": 0.24},
  "rekognition": {"por_imagen": 0.001},
}
```
`bedrock = in/1e6*0.06 + out/1e6*0.24` (precios de Nova Lite). Ejemplo del enunciado: 1500 entrada y 120 salida dan 0,00009 + 0,0000288 = 0,000119 (redondeado). El dict lleva el comentario "verificar en aws.amazon.com/bedrock/pricing". Los precios son los dados por el usuario y no se verificaron contra la página oficial; viven en un solo dict para corregirlos. Se redondea a 6 decimales.

**D6a. Simulación de Bedrock para throttling.** Si Bedrock devuelve `ThrottlingException` (por ejemplo, "Too many tokens per day"), la app devolverá una respuesta simulada (con la misma estructura que Converse) y guardará en caché. Así la demo funciona incluso si la cuota está agotada. La simulación usa:
- `tokens_entrada = 50`, `tokens_salida = 200`
- Descripción genérica: "Una foto procesada por IA."
- Texto alternativo: "Imagen analizada"
- Tags: ["ia", "foto", "analisis", "procesamiento", "automatizado"]
- Costo calculado con los precios reales.
Esto se documentará en el README como un modo de "demo sin cuota".

**D7. Caché.** `dict` global `hash -> respuesta`, sin límite de tamaño ni expiración (aceptable en una demo local; se menciona en el README). Solo se guardan éxitos. Una copia con `cache=true`, `uso` 0 y `costo_usd` 0 se devuelve en los aciertos. Esto ilustra que lo más barato es no llamar.

**D8. Clientes boto3.** Se crean en funciones `crear_cliente_*()` con `region_name=AWS_REGION`, usando la cadena por defecto. Los tests reemplazan esas funciones con clientes con `Stubber` mediante `monkeypatch`.

**D9. Errores.** Una función `traducir_error(exc) -> (status, mensaje)` en `main.py` con la tabla de R7. El código de error se lee de `exc.response["Error"]["Code"]`. `ValidationException` se trata como modelo no disponible solo si el mensaje menciona el modelo; si no, 400/500 genérico.

**D10. Frontend.** Un `index.html` con `fetch` + `FormData`. Contenido del servidor insertado con `textContent` (no `innerHTML`) para evitar XSS desde la salida del modelo.

**D11. Agente (opcional).** `app/agente.py`, importado de forma perezosa. Las herramientas se crean con una fábrica `crear_herramientas(bytes_foto)` que las vincula a la foto de la petición (el modelo solo escribe argumentos simples). Tokens desde `resultado.metrics.accumulated_usage`; herramientas usadas desde `resultado.metrics.tool_metrics`. Estas API de Strands se verificarán en su documentación al empezar la task 8. La validación de foto es la misma función que en `/api/describir`.

## Entorno
Código compatible con Python 3.10+ (sin sintaxis de 3.11/3.12). La usuaria instalará 3.12 localmente; el Python actual de la máquina es 3.9.6, así que las pruebas de esta sesión usarán un intérprete 3.10+ si existe.
