"""Describe tu foto: rutas de la API (FastAPI).

Credenciales: NO se escriben aquí. boto3 las busca solo en la cadena por
defecto (por ejemplo, después de ejecutar `aws login` en la terminal).
"""
import hashlib
import logging
import os
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app import servicios
from app.costos import calcular_costo

# Configuración desde variables de entorno, con valores por defecto de la clase.
AWS_REGION = os.environ.get("AWS_REGION", "us-east-2")
MODEL_ID = os.environ.get("MODEL_ID", "amazon.nova-lite-v1:0")

CARPETA_ESTATICA = Path(__file__).parent / "static"

app = FastAPI(title="Describe tu foto")


@app.get("/")
def inicio():
    """Sirve la página única de la aplicación."""
    return FileResponse(CARPETA_ESTATICA / "index.html")


@app.get("/api/salud")
def salud():
    """Muestra con qué región y modelo está configurada la app."""
    return {"region": AWS_REGION, "modelo": MODEL_ID}


# ---------- Validación de la foto (se hace ANTES de llamar a AWS) ----------
TAMANO_MAXIMO = 3_670_016  # 3,5 MB. Bedrock acepta hasta 3,75 MB por imagen.
MENSAJE_FOTO = "Usa una foto JPG o PNG de menos de 3,5 MB"

# Firmas (los primeros bytes) de cada formato. Rekognition solo acepta JPEG y PNG.
FIRMAS = {
    "jpeg": b"\xff\xd8\xff",
    "png": b"\x89PNG\r\n\x1a\n",
}


def detectar_formato(datos):
    """Devuelve "jpeg" o "png" mirando los bytes (no la extensión), o None."""
    for formato, firma in FIRMAS.items():
        if datos.startswith(firma):
            return formato
    return None


def validar_foto(datos):
    """Devuelve el formato de la foto o lanza un error 400 en español."""
    if not datos:
        raise HTTPException(status_code=400, detail="La foto está vacía. " + MENSAJE_FOTO)
    if len(datos) > TAMANO_MAXIMO:
        raise HTTPException(status_code=400, detail=MENSAJE_FOTO)
    formato = detectar_formato(datos)
    if formato is None:
        raise HTTPException(status_code=400, detail=MENSAJE_FOTO)
    return formato


# ---------- Errores de AWS, traducidos a español ----------
CREDENCIALES_VENCIDAS = {
    "ExpiredTokenException", "ExpiredToken", "UnrecognizedClientException",
    "InvalidSignatureException", "InvalidClientTokenId", "UnauthorizedException",
}
MODELO_NO_DISPONIBLE = {"ResourceNotFoundException", "ModelNotReadyException", "ModelErrorException"}
LIMITE_DE_USO = {"ThrottlingException", "ProvisionedThroughputExceededException", "TooManyRequestsException"}


def traducir_error(error):
    """Convierte un error de boto3 en un HTTPException con mensaje claro."""
    codigo = ""
    if isinstance(error, ClientError):
        codigo = error.response.get("Error", {}).get("Code", "")
        mensaje_aws = error.response.get("Error", {}).get("Message", "")
    else:
        mensaje_aws = ""

    # Sin credenciales (NoCredentialsError y similares) o credenciales vencidas.
    # boto3 usa nombres como "NoCredentialsError" o "TokenRetrievalError" para esto.
    sin_credenciales = isinstance(error, BotoCoreError) and (
        "Credential" in type(error).__name__ or "Token" in type(error).__name__
    )
    if sin_credenciales or codigo in CREDENCIALES_VENCIDAS:
        return HTTPException(401, "Tus credenciales de AWS no están disponibles o vencieron. "
                                  "Ejecuta `aws login` en la terminal y vuelve a intentar.")
    if codigo == "AccessDeniedException":
        return HTTPException(403, "AWS negó el acceso. Revisa que tu usuario o rol tenga permisos "
                                  "para Amazon Bedrock (bedrock:InvokeModel) y Amazon Rekognition "
                                  "(rekognition:DetectLabels).")
    if codigo in LIMITE_DE_USO:
        return HTTPException(429, "AWS recibió demasiadas solicitudes seguidas. "
                                  "Espera unos segundos y vuelve a intentar.")
    if codigo in MODELO_NO_DISPONIBLE or (codigo == "ValidationException" and "model" in mensaje_aws.lower()):
        return HTTPException(503, "El modelo no está disponible todavía. En la primera llamada puede tardar: "
                                  "espera unos minutos y reintenta. Si sigue igual, revisa MODEL_ID y AWS_REGION.")
    if codigo == "InvalidImageFormatException":
        return HTTPException(400, MENSAJE_FOTO)
    logging.getLogger(__name__).exception("Error inesperado de AWS")
    return HTTPException(500, "Ocurrió un error inesperado al llamar a AWS. Revisa la terminal del servidor.")


# Caché en memoria: SHA-256 de la foto -> respuesta ya calculada.
# Si la misma foto llega otra vez, no llamamos a AWS y no pagamos nada.
# (Se borra al reiniciar el servidor; no hay base de datos.)
CACHE = {}


def respuesta_solo_rekognition(etiquetas, error_bedrock, respuestas_aws):
    """Rekognition respondió pero Bedrock no: devolvemos las etiquetas igual.

    No se guarda en la caché, así el próximo intento vuelve a llamar a Bedrock.
    """
    return {
        "respuestas_aws": respuestas_aws,
        "etiquetas": etiquetas,
        "descripcion": None,
        "texto_alternativo": None,
        "tags": [],
        "uso": {"tokens_entrada": 0, "tokens_salida": 0},
        "costo_usd": calcular_costo(0, 0),  # solo se cobra Rekognition
        "modelo": MODEL_ID,
        "cache": False,
        "error_bedrock": error_bedrock,
    }


def error_de_aws(error):
    """Código y mensaje originales de AWS, tal como los devolvió el servicio."""
    if isinstance(error, ClientError):
        detalle = error.response.get("Error", {})
        return {"Code": detalle.get("Code", ""), "Message": detalle.get("Message", "")}
    return {"Code": type(error).__name__, "Message": str(error)}


@app.post("/api/describir")
def describir(foto: UploadFile = File(None)):
    """Recibe la foto (campo "foto") y devuelve etiquetas, descripción y costo.

    Es una función normal (def): FastAPI la ejecuta en un hilo aparte, así las
    llamadas a AWS, que esperan red, no bloquean al resto del servidor.
    """
    if foto is None:
        raise HTTPException(status_code=400, detail="Falta la foto. " + MENSAJE_FOTO)
    # Leemos un byte de más para detectar fotos demasiado grandes sin cargarlas enteras.
    datos = foto.file.read(TAMANO_MAXIMO + 1)
    formato = validar_foto(datos)

    # 1) ¿Ya vimos esta foto? Entonces respondemos gratis desde la caché.
    huella = hashlib.sha256(datos).hexdigest()
    if huella in CACHE:
        return {
            **CACHE[huella],
            "uso": {"tokens_entrada": 0, "tokens_salida": 0},
            "costo_usd": {"rekognition": 0.0, "bedrock": 0.0, "total": 0.0},
            "cache": True,
        }

    try:
        # 2) Rekognition: ¿qué hay en la foto? Si falla, no hay nada que mostrar.
        etiquetas, aws_rekognition = servicios.detectar_etiquetas(datos, con_respuesta_aws=True)
    except (ClientError, BotoCoreError) as error:
        raise traducir_error(error) from error

    try:
        # 3) Bedrock: descripción, texto alternativo y tags, usando foto + etiquetas.
        resultado = servicios.describir_foto(datos, formato, etiquetas, model_id=MODEL_ID)
    except (ClientError, BotoCoreError) as error:
        enviado = servicios.enviado_a_bedrock(MODEL_ID, formato, datos, servicios.construir_prompt(etiquetas))
        aws = {"rekognition": aws_rekognition, "bedrock": {"enviado": enviado, "error": error_de_aws(error)}}
        return respuesta_solo_rekognition(etiquetas, traducir_error(error).detail, aws)
    except servicios.RespuestaModeloInvalida as error:
        aws = {"rekognition": aws_rekognition, "bedrock": error.respuesta_aws}
        return respuesta_solo_rekognition(
            etiquetas, f"El modelo respondió algo inesperado: {error} Intenta de nuevo.", aws)

    # 4) Costo de esta llamada.
    tokens_entrada = resultado["tokens_entrada"]
    tokens_salida = resultado["tokens_salida"]
    respuesta = {
        "etiquetas": etiquetas,
        "descripcion": resultado["descripcion"],
        "texto_alternativo": resultado["texto_alternativo"],
        "tags": resultado["tags"],
        "uso": {"tokens_entrada": tokens_entrada, "tokens_salida": tokens_salida},
        "costo_usd": calcular_costo(tokens_entrada, tokens_salida),
        "modelo": MODEL_ID,
        "cache": False,
        "error_bedrock": None,
        # Lo que viajó hacia y desde cada servicio, para verlo en la página.
        "respuestas_aws": {"rekognition": aws_rekognition, "bedrock": resultado["respuesta_aws"]},
    }

    # 5) Guardamos en la caché SOLO si todo salió bien.
    CACHE[huella] = respuesta
    return respuesta


# ---------- Extra: agente con Strands ----------
@app.post("/api/agente")
def preguntar_al_agente(foto: UploadFile = File(None), pregunta: str = Form("")):
    """Pregunta algo sobre la foto; el agente decide qué herramienta usar.

    Ejemplo mínimo del mismo patrón en la terminal: basics/05_strands_agente.py
    """
    try:
        from app import agente as modulo_agente  # import perezoso: Strands es opcional
    except ImportError:
        raise HTTPException(501, "Falta Strands Agents. Corre la app con: "
                                 "uv run --with-requirements requirements-agente.txt uvicorn app.main:app --reload")
    if foto is None:
        raise HTTPException(status_code=400, detail="Falta la foto. " + MENSAJE_FOTO)
    if not pregunta.strip():
        raise HTTPException(status_code=400, detail="Escribe una pregunta sobre la foto.")
    datos = foto.file.read(TAMANO_MAXIMO + 1)
    formato = validar_foto(datos)  # mismas reglas: solo JPG o PNG, máximo 3,5 MB
    try:
        return modulo_agente.ejecutar_agente(datos, pregunta.strip(), formato=formato)
    except (ClientError, BotoCoreError) as error:
        raise traducir_error(error) from error
    except Exception as error:
        if type(error).__name__ == "ModelThrottledException":
            raise HTTPException(429, "AWS recibió demasiadas solicitudes seguidas. Espera unos segundos.") from error
        logging.getLogger(__name__).exception("Error en el agente")
        raise HTTPException(500, "El agente falló. Revisa la terminal del servidor.") from error
