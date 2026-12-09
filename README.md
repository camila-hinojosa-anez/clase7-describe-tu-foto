# Clase 7 · IA generativa en tus aplicaciones con AWS

Material de la clase 7 del Bootcamp AWS. Tiene dos partes:

1. **`basics/`**: cinco scripts cortos para ver qué hace cada servicio por separado, corriéndolos en la terminal.
2. **`app/`**: el ejercicio, **"Describe tu foto"**, una app web que junta Amazon Rekognition y Amazon Bedrock, con un extra de agente hecho con Strands Agents.

La idea es ir en ese orden: primero entender cada pieza y después verlas trabajando juntas.

## Antes de empezar

| Necesitas | Para qué |
|---|---|
| Una cuenta de AWS | Las llamadas a Bedrock y Rekognition se hacen con tu cuenta |
| [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) 2.32 o superior | Iniciar sesión con `aws login` |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Correr los scripts sin crear el entorno virtual a mano |
| Python 3.10 o superior | uv lo instala si no lo tienes |

Todo usa la región **`us-east-2` (Ohio)** y el modelo **Amazon Nova Lite** (`amazon.nova-lite-v1:0`).

### 1. Inicia sesión en AWS

```bash
aws login
```

Esto deja credenciales temporales en tu equipo. **El código no lleva ninguna clave**: boto3 las busca solo. Si más tarde ves "credenciales vencidas", vuelve a correr `aws login`.

### 2. Comprueba que Bedrock te responde

```bash
uv run --with boto3 python basics/01_bedrock_hola.py
```

Si imprime una respuesta, estás lista o listo. Si no, revisa [Problemas comunes](#problemas-comunes).

## Parte 1 · Ejemplos básicos (`basics/`)

Se corren desde la carpeta del repo. Cada uno imprime la respuesta completa de AWS para que veas qué llega de vuelta.

| # | Archivo | Qué muestra | Comando |
|---|---|---|---|
| 01 | `01_bedrock_hola.py` | La llamada mínima a Bedrock: entra texto, sale texto | `uv run --with boto3 python basics/01_bedrock_hola.py` |
| 02 | `02_rekognition_etiquetas.py` | Rekognition reconoce cosas en una foto y devuelve etiquetas con su confianza. No genera texto | `uv run --with boto3 python basics/02_rekognition_etiquetas.py` |
| 03 | `03_bedrock_con_foto.py` | El mismo modelo del 01 mira una foto y la describe | `uv run --with boto3 python basics/03_bedrock_con_foto.py` |
| 04 | `04_strands_hola.py` | El agente más simple con Strands: conversa y recuerda el historial | `uv run --with strands-agents python basics/04_strands_hola.py` |
| 05 | `05_strands_agente.py` | Un agente con dos herramientas (Rekognition y Bedrock) que decide cuál usar | `uv run --with strands-agents python basics/05_strands_agente.py` |

Los ejemplos 02 y 03 aceptan otra foto: `uv run --with boto3 python basics/02_rekognition_etiquetas.py mi_foto.jpg`.

**Qué mirar en cada uno:**

- **01:** la forma de `messages` (rol y contenido) y el bloque `usage`. Los tokens son lo que se cobra.
- **02:** compárala con la del 01. Rekognition devuelve datos (nombre, confianza, cuadros), no frases.
- **03:** el mensaje lleva dos bloques, la imagen y el texto. La foto suma cerca de 1.700 tokens de entrada.
- **04:** Strands llama a Bedrock por ti y guarda la conversación. En la segunda pregunta entiende "eso" sin repetir nada.
- **05:** el agente piensa en voz alta (`<thinking>`) y elige qué herramienta llamar. Hasta el 03, éramos nosotros quienes decidíamos qué llamar.

Más detalle en [`basics/README.md`](basics/README.md).

## Parte 2 · El ejercicio: "Describe tu foto" (`app/`)

Subes una foto y la app:

1. Pide a **Rekognition** las etiquetas (`DetectLabels`), con su confianza.
2. Le pasa la foto y esas etiquetas a **Bedrock**, que devuelve una descripción de dos frases, un texto alternativo (máximo 125 caracteres) y de 3 a 5 tags.
3. Muestra el **costo**: tokens de entrada y salida, y USD estimados.

Abajo, la sección **"Qué hizo cada servicio"** muestra lo que se envió y lo que respondió cada uno. Es lo mismo que viste en los ejemplos 02 y 03, pero dentro de una app.

### Cómo correrla

```bash
uv run --with-requirements requirements-agente.txt uvicorn app.main:app --reload
```

Abre <http://127.0.0.1:8000> y sube una foto JPG o PNG (hay una de tacos en el repo para probar).

<details>
<summary>Sin uv, con un entorno virtual normal</summary>

```bash
python3 -m venv .venv
source .venv/bin/activate          # en Windows: .venv\Scripts\activate
pip install -r requirements-agente.txt
uvicorn app.main:app --reload
```
</details>

### Extra: "Pregúntale a tu foto" (agente con Strands)

Al final de la página puedes hacerle una pregunta a la foto. Aquí no hay un orden fijo: un agente de **Strands Agents** decide qué herramientas usar.

| Herramienta | Servicio |
|---|---|
| `ver_etiquetas` | Rekognition `DetectLabels` |
| `leer_texto` | Rekognition `DetectText` |
| `mirar_foto` | Bedrock con la imagen |

La página muestra la respuesta, las herramientas que usó en orden y lo que devolvió cada una. Prueba con "¿Sirve para alguien vegetariano?": a veces concluye solo con las etiquetas y se equivoca. Los agentes también se apuran.

Si levantas la app con `requirements.txt` en vez de `requirements-agente.txt`, todo funciona menos este extra.

### Cómo está armada

```
app/
  main.py          rutas FastAPI, validación de la foto, caché y errores
  servicios.py     detectar_etiquetas() (Rekognition) y describir_foto() (Bedrock)
  costos.py        precios y cálculo del costo
  agente.py        el agente de Strands y sus tres herramientas
  static/index.html  la página
basics/            los cinco ejemplos de la parte 1
tests/test_api.py  tests sin llamadas reales a AWS
```

| Ruta | Qué hace |
|---|---|
| `GET /` | La página |
| `GET /api/salud` | Región y modelo configurados |
| `POST /api/describir` | Recibe `foto`. Devuelve etiquetas, descripción, texto alternativo, tags, uso, costo y las respuestas de cada servicio. Si Bedrock falla, las etiquetas de Rekognition llegan igual, con `error_bedrock` |
| `POST /api/agente` | Recibe `foto` y `pregunta`. Devuelve la respuesta del agente, los pasos que siguió, tokens y costo |

Detalles que conviene saber:

- **Formatos:** solo JPG y PNG de hasta 3,5 MB. Rekognition no acepta WebP. Se valida antes de llamar a AWS.
- **Caché:** si subes la misma foto dos veces, la segunda no llama a AWS (`cache: true`, costo 0). Vive en memoria y se borra al reiniciar.
- **Precios:** están en `app/costos.py`. Compáralos con la [página de precios de Bedrock](https://aws.amazon.com/bedrock/pricing/).

### Variables de entorno (opcionales)

| Variable | Valor por defecto |
|---|---|
| `AWS_REGION` | `us-east-2` |
| `MODEL_ID` | `amazon.nova-lite-v1:0` |

Ejemplo: `MODEL_ID=amazon.nova-pro-v1:0 uv run --with-requirements requirements-agente.txt uvicorn app.main:app --reload`

### Tests

No llaman a AWS: usan `botocore.stub.Stubber`, así que corren sin credenciales y no cuestan nada.

```bash
uv run --with-requirements requirements-agente.txt pytest
```

## Retos para seguir

1. **Cambia el prompt** en `app/servicios.py` para que la descripción salga en inglés o en tono de crítico gastronómico. ¿Cambian los tokens?
2. **Compara modelos:** corre la app con `MODEL_ID=amazon.nova-pro-v1:0` y sube la misma foto. Mira la calidad y el costo.
3. **Agrega una herramienta al agente** en `app/agente.py`, por ejemplo una que detecte caras con Rekognition `DetectFaces`.
4. **Sube `MinConfidence`** de Rekognition en `servicios.py` de 80 a 95. ¿Qué etiquetas desaparecen?
5. **Escribe un test** para lo que agregaste, siguiendo los de `tests/test_api.py`.

## Cuánto cuesta

Una foto en la app cuesta cerca de USD 0,0011 (Rekognition USD 0,001 más los tokens de Nova Lite). Correr los cinco ejemplos básicos cuesta menos de USD 0,01.

## Problemas comunes

| Error | Qué hacer |
|---|---|
| `ExpiredToken` o "credenciales vencidas" | Vuelve a correr `aws login` |
| `AccessDeniedException` en Bedrock | Revisa que estás en `us-east-2` y que tu usuario tiene permiso `bedrock:InvokeModel` |
| `ThrottlingException` / "Too many requests" sin haber usado nada | Las cuentas nuevas pasan por una verificación y mientras tanto la cuota de Bedrock es 0. Espera o abre un caso de soporte. La parte de Rekognition sigue funcionando |
| `ValidationException: invalid model identifier` | Revisa que `MODEL_ID` no tenga espacios ni tabulaciones |
| Error 503 la primera vez | El modelo se está activando. Espera un par de minutos y reintenta |

## Seguridad

- No escribas claves de AWS en el código ni en un `.env` que subas a GitHub. Usa `aws login`.
- Si una clave llega a un repo, desactívala de inmediato en la consola de IAM: borrar el commit no basta.

## Créditos

Foto de tacos: "Tinos Tacos, Roseburg, Ore." de [Larry Miller](https://www.flickr.com/photos/46126272@N00/8892400492), vía [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:001_Tacos_de_carnitas,_carne_asada_y_al_pastor.jpg), con licencia [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/). La versión del repo está reducida a 1280 px de ancho; no tiene otros cambios.
