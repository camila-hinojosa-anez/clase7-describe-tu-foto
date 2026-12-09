# Tasks: Describe tu foto

Cada task termina con `pytest` en verde, sin llamadas reales a AWS.

- [x] 1. Esqueleto del proyecto y `/api/salud`
  - Verificar Python 3.12; crear venv, `requirements.txt` (fastapi, uvicorn, boto3, python-multipart, pytest, httpx), `app/__init__.py`, `main.py` con `/api/salud` y `GET /` sirviendo un `index.html` mínimo.
  - Test: salud devuelve región y modelo por defecto y los de variables de entorno; `/` devuelve 200 HTML.
  - Requisitos: R1

- [x] 2. Costos (`costos.py`)
  - `PRECIOS` y `calcular_costo(tokens_entrada, tokens_salida, usa_rekognition)`.
  - Test: ejemplo 1500/120 = 0,000119 Bedrock y 0,001119 total; 0 tokens; sin Rekognition.
  - Requisitos: R5

- [x] 3. Validación de la foto
  - Detección por bytes (solo jpeg/png; webp y gif se rechazan), mensaje "Usa una foto JPG o PNG de menos de 3,5 MB", vacío, tamaño > 3,5 MB, campo faltante; `POST /api/describir` responde 400 antes de llamar a AWS.
  - Test: cada caso de rechazo, y que ningún cliente boto3 se crea.
  - Requisitos: R2

- [x] 4. Rekognition: `detectar_etiquetas()`
  - `detect_labels(MaxLabels=10, MinConfidence=80)`, mapeo a `{nombre, confianza}`.
  - Test con `Stubber` que valida `expected_params`.
  - Requisitos: R3.1, R3.2

- [x] 5. Bedrock: `describir_foto()`
  - Converse con bloque imagen + texto, `maxTokens` 400, `temperature` 0.2, `extraer_json()` tolerante, recorte de alt text y tags, lectura de `usage`.
  - Antes de escribir: confirmar en la documentación que la forma de `image` coincide con lo especificado.
  - Test con `Stubber`: `expected_params`, JSON limpio, JSON en ```` ```json ````, texto extra, JSON inválido (502), alt text > 125.
  - Requisitos: R4

- [x] 6. Endpoint completo, caché
  - Unir pasos del flujo; respuesta con la forma del enunciado; caché por SHA-256.
  - Test: respuesta exitosa completa; segunda subida igual da `cache: true`, costo 0 y el Stubber no recibe segunda llamada; un fallo no llena la caché.
  - Requisitos: R5.4, R6

- [x] 7. Errores de AWS en español
  - `traducir_error()` con la tabla de R7, aplicado a Rekognition y Bedrock.
  - Test: `add_client_error` para cada código y `NoCredentialsError`; el mensaje contiene `aws login` / pista correspondiente.
  - Requisitos: R7

- [x] 8. Interfaz `index.html`
  - Arrastrar/elegir, vista previa, botón, aviso "Procesando…", tres tarjetas, errores, indicador de caché; CSS y JS propios y comentados.
  - Test: `GET /` contiene los elementos clave (ids del formulario y de las tarjetas, sin `http://` ni `https://` externos). Revisión manual en navegador.
  - Requisitos: R8

- [x] 9. README
  - `aws login`, indicar "Python 3.10+" (recomendado 3.12), `pip install -r requirements.txt`, `uvicorn app.main:app --reload`, variables de entorno, permisos IAM mínimos (`bedrock:InvokeModel`, `rekognition:DetectLabels`), nota de caché y de formatos (solo JPG/PNG), cómo correr `pytest`.
  - Requisitos: R1, R9

- [x] 10. (Opcional) `POST /api/agente` con Strands Agents
  - Consultar la documentación de Strands; agregar `strands-agents` a un `requirements-agente.txt` separado; `app/agente.py` con herramientas `detectar_etiquetas` y `leer_texto`, `BedrockModel(max_tokens=500)`, respuesta con `herramientas_usadas` y `uso`.
  - Test: herramientas con `Stubber` de Rekognition (DetectLabels y DetectText); endpoint con el agente reemplazado por un doble; validación de foto compartida.
  - Requisitos: R10
