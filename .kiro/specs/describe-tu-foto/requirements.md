# Requirements: Describe tu foto

App web local para la clase 7 del Bootcamp AWS. El usuario sube una foto y recibe etiquetas (Amazon Rekognition), una descripción en español (Amazon Bedrock, Converse API) y el costo de la llamada.

## Glosario
- **App**: la aplicación FastAPI `app.main:app`.
- **Foto**: archivo de imagen enviado en el campo `foto`.
- **Caché**: diccionario en memoria, clave = SHA-256 de los bytes de la Foto.

## R1. Configuración y credenciales
1. WHEN la App arranca, THE App SHALL leer `AWS_REGION` (por defecto `us-east-2`) y `MODEL_ID` (por defecto `amazon.nova-lite-v1:0`) del entorno.
2. THE App SHALL obtener credenciales solo de la cadena por defecto de boto3.
3. THE repositorio SHALL NOT contener access keys, archivos `.env` con secretos ni credenciales en el código.
4. WHEN llega `GET /api/salud`, THE App SHALL responder 200 con `{"region": ..., "modelo": ...}`.
5. WHEN llega `GET /`, THE App SHALL responder con `static/index.html`.

## R0. Compatibilidad
THE código SHALL funcionar en Python 3.10 o superior, sin sintaxis exclusiva de 3.11/3.12 (por ejemplo `except*`, `typing.Self`, f-strings con comillas anidadas del mismo tipo). El README SHALL indicar "Python 3.10+".

## R2. Validación de la foto
1. WHEN `POST /api/describir` no trae el campo `foto`, THE App SHALL responder 400 con un mensaje en español.
2. IF el tipo de la Foto (detectado por sus bytes, no por la extensión) no es jpeg ni png (incluye WebP, que Rekognition no acepta), THEN THE App SHALL responder 400 con el mensaje "Usa una foto JPG o PNG de menos de 3,5 MB".
3. IF la Foto pesa más de 3,5 MB (3 670 016 bytes), THEN THE App SHALL responder 400 con el mismo mensaje.
4. IF la Foto está vacía, THEN THE App SHALL responder 400.
5. WHEN la validación falla, THE App SHALL NOT llamar a AWS.

## R3. Etiquetas con Rekognition
1. WHEN la Foto es válida y no está en Caché, THE App SHALL llamar `detect_labels` con `Image.Bytes`, `MaxLabels=10` y `MinConfidence=80`.
2. THE App SHALL devolver `etiquetas` como lista de `{"nombre", "confianza"}` con la confianza redondeada a 1 decimal.
3. THE App SHALL aceptar solo JPEG y PNG, los únicos formatos que DetectLabels admite (ver design.md D2).

## R4. Descripción con Bedrock
1. WHEN hay Foto válida no cacheada, THE App SHALL llamar `converse` del cliente `bedrock-runtime` con un mensaje de rol `user` que contenga un bloque `image` (`format`, `source.bytes`) y un bloque `text` con las etiquetas detectadas.
2. THE App SHALL enviar siempre `inferenceConfig = {"maxTokens": 400, "temperature": 0.2}`.
3. THE prompt SHALL pedir una respuesta JSON con `descripcion` (2 frases), `texto_alternativo` (máx. 125 caracteres) y `tags` (3 a 5), en español neutro.
4. WHEN la respuesta viene envuelta en ```` ```json ````, o con texto antes o después del JSON, THE App SHALL extraer y parsear el JSON igualmente.
5. IF el JSON no se puede parsear, THEN THE App SHALL responder 502 con un mensaje en español.
6. THE App SHALL recortar `texto_alternativo` a 125 caracteres y `tags` a 5 elementos si el modelo se excede.
7. THE App SHALL leer `usage.inputTokens` y `usage.outputTokens` de la respuesta de Converse.

## R5. Costos
1. THE App SHALL definir los precios en un único diccionario en `costos.py`: Nova 2 Lite USD 0,30 por millón de tokens de entrada y 2,50 por millón de salida; Rekognition USD 0,001 por imagen.
2. THE diccionario de precios SHALL llevar el comentario "verificar en aws.amazon.com/bedrock/pricing".
3. THE App SHALL calcular `costo_usd = {"rekognition", "bedrock", "total"}` a partir de los tokens reales.
4. WHEN responde con éxito, THE App SHALL incluir `uso`, `costo_usd`, `modelo` y `cache`.

## R6. Caché en memoria
1. WHEN se sube una Foto cuyo SHA-256 está en Caché, THE App SHALL NOT llamar a AWS.
2. WHEN responde desde Caché, THE App SHALL devolver `cache: true`, `costo_usd` en 0 y `uso` en 0, con el mismo contenido de etiquetas y descripción.
3. WHEN una llamada a AWS falla, THE App SHALL NOT guardar nada en Caché.
4. THE Caché SHALL vivir solo en memoria del proceso (sin disco ni base de datos).

## R7. Errores de AWS
THE App SHALL traducir los errores de AWS a mensajes en español, sin mostrar trazas al usuario:

| Situación | HTTP | Mensaje debe sugerir |
|---|---|---|
| `NoCredentialsError`, `ExpiredTokenException`, `UnrecognizedClientException`, `InvalidSignatureException` | 401 | ejecutar `aws login` |
| `AccessDeniedException` | 403 | revisar permisos IAM de Bedrock y Rekognition |
| `ThrottlingException` | 429 | esperar y reintentar |
| `ResourceNotFoundException`, `ModelNotReadyException`, `ModelErrorException`, `ValidationException` por modelo | 503 | esperar unos minutos en la primera llamada y revisar `MODEL_ID` y región |
| Otro error | 500 | mensaje genérico |

## R8. Interfaz
1. THE página SHALL ofrecer zona de arrastrar y soltar o elegir archivo, vista previa y botón "Describir".
2. WHILE se espera la respuesta, THE página SHALL mostrar un aviso "Procesando…" y deshabilitar el botón.
3. WHEN llega la respuesta, THE página SHALL mostrar tres tarjetas: Rekognition (etiquetas y confianza), Bedrock (descripción, texto alternativo, tags) y Costo (tokens, USD, indicador de caché).
4. WHEN la API devuelve error, THE página SHALL mostrar el mensaje en español.
5. THE página SHALL usar solo HTML, CSS y JS propios, sin librerías externas ni CDN.

## R9. Tests
1. THE tests SHALL usar `pytest` y `botocore.stub.Stubber`, sin llamar a AWS.
2. THE tests SHALL cubrir: salud, validaciones, respuesta exitosa, caché, JSON envuelto en ```` ```json ````, cada error de R7 y el cálculo de costos.

## R10 (opcional, última task). Agente con Strands
1. WHEN llega `POST /api/agente` con `foto` y `pregunta`, THE App SHALL ejecutar un agente Strands con `BedrockModel(model_id=MODEL_ID, region_name=AWS_REGION, max_tokens=500)`.
2. THE agente SHALL tener dos herramientas `@tool`: `detectar_etiquetas` (Rekognition DetectLabels) y `leer_texto` (Rekognition DetectText), y decidir cuál usar.
3. THE respuesta SHALL incluir `respuesta`, `herramientas_usadas` y `uso` (tokens de entrada y salida).
4. THE validación de la Foto SHALL ser la de R2, y las herramientas SHALL operar sobre la Foto de la petición sin que el modelo reciba los bytes como argumento.
5. THE endpoint SHALL ser opcional: si `strands-agents` no está instalado, la App principal SHALL seguir funcionando.

## Fuera de alcance
Despliegue a AWS, recursos en la cuenta (S3, Lambda, DynamoDB), login de usuarios, base de datos.
