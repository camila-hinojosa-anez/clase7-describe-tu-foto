"""Llamadas a los servicios de AWS: una función por servicio.

boto3 busca las credenciales solo (cadena por defecto): por ejemplo las que
deja `aws login`. Aquí NUNCA se escriben claves.
"""
import json
import os

import boto3


def crear_cliente_rekognition():
    """Cliente de Amazon Rekognition (análisis de imágenes)."""
    region = os.environ.get("AWS_REGION", "us-east-2")
    return boto3.client("rekognition", region_name=region)


def describir_imagen(datos_imagen):
    """Resumen legible de la imagen enviada, para mostrarla sin pegar los bytes."""
    return f"<imagen de {round(len(datos_imagen) / 1024)} KB>"


def sin_metadatos(respuesta):
    """Quita ResponseMetadata (datos HTTP de boto3) y deja solo lo que respondió el servicio."""
    return {k: v for k, v in respuesta.items() if k != "ResponseMetadata"}


def detectar_etiquetas(datos_imagen, cliente=None, con_respuesta_aws=False):
    """Amazon Rekognition DetectLabels: dice QUÉ aparece en la foto.

    Devuelve una lista como [{"nombre": "Dog", "confianza": 98.2}].
    Con con_respuesta_aws=True devuelve (etiquetas, {"enviado": ..., "recibido": ...})
    para mostrar en la página lo que viaja hacia y desde AWS.
    Rekognition solo acepta imágenes JPEG o PNG.
    """
    cliente = cliente or crear_cliente_rekognition()
    respuesta = cliente.detect_labels(
        Image={"Bytes": datos_imagen},  # la imagen va directo en bytes, sin S3
        MaxLabels=10,                   # máximo 10 etiquetas
        MinConfidence=80,               # ignora lo que tenga menos de 80% de confianza
    )
    etiquetas = [
        {"nombre": etiqueta["Name"], "confianza": round(etiqueta["Confidence"], 1)}
        for etiqueta in respuesta["Labels"]
    ]
    if not con_respuesta_aws:
        return etiquetas
    return etiquetas, {
        "enviado": {"Image": {"Bytes": describir_imagen(datos_imagen)}, "MaxLabels": 10, "MinConfidence": 80},
        "recibido": sin_metadatos(respuesta),
    }


# ---------- Amazon Bedrock (Converse API) ----------

class RespuestaModeloInvalida(Exception):
    """El modelo no devolvió el JSON esperado.

    respuesta_aws guarda lo que se envió y lo que respondió Bedrock, para mostrarlo.
    """
    respuesta_aws = None


def crear_cliente_bedrock():
    """Cliente de Bedrock para INFERIR (usar modelos). Se llama bedrock-runtime."""
    region = os.environ.get("AWS_REGION", "us-east-2")
    return boto3.client("bedrock-runtime", region_name=region)


def construir_prompt(etiquetas):
    """Texto que acompaña a la foto. Incluye lo que ya detectó Rekognition."""
    nombres = ", ".join(f"{e['nombre']} ({e['confianza']}%)" for e in etiquetas) or "ninguna"
    return (
        "Observa la foto. Amazon Rekognition detectó estas etiquetas: " + nombres + ".\n"
        "Responde en español neutro SOLO con un JSON con estas claves:\n"
        '- "descripcion": exactamente 2 frases que describen la foto.\n'
        '- "texto_alternativo": texto alternativo para accesibilidad, máximo 125 caracteres.\n'
        '- "tags": lista de 3 a 5 palabras clave en minúsculas.\n'
        "No escribas nada fuera del JSON."
    )


def extraer_json(texto):
    """Convierte la respuesta del modelo en un diccionario, de forma tolerante.

    Los modelos a veces envuelven el JSON en ```json ... ``` o agregan texto.
    Por eso tomamos desde la primera llave "{" hasta la última "}".
    """
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio == -1 or fin <= inicio:
        raise RespuestaModeloInvalida("La respuesta del modelo no contiene un JSON.")
    try:
        datos = json.loads(texto[inicio:fin + 1])
    except json.JSONDecodeError as error:
        raise RespuestaModeloInvalida("El JSON del modelo está incompleto o es inválido.") from error
    if not isinstance(datos, dict):
        raise RespuestaModeloInvalida("El JSON del modelo no tiene el formato esperado.")
    return datos


def enviado_a_bedrock(model_id, formato, datos_imagen, prompt):
    """Resumen de la petición a Converse, con la imagen abreviada."""
    return {
        "modelId": model_id,
        "messages": [{"role": "user", "content": [
            {"image": {"format": formato, "source": {"bytes": describir_imagen(datos_imagen)}}},
            {"text": prompt},
        ]}],
        "inferenceConfig": {"maxTokens": 400, "temperature": 0.2},
    }


def describir_foto(datos_imagen, formato, etiquetas, cliente=None, model_id=None):
    """Bedrock Converse: genera descripción, texto alternativo y tags.

    formato: "jpeg" o "png". etiquetas: lista que devuelve detectar_etiquetas().
    Devuelve un diccionario con el contenido y los tokens usados.
    """
    cliente = cliente or crear_cliente_bedrock()
    model_id = model_id or os.environ.get("MODEL_ID", "amazon.nova-lite-v1:0")

    prompt = construir_prompt(etiquetas)
    respuesta = cliente.converse(
        modelId=model_id,
        messages=[{
            "role": "user",
            "content": [
                # Bloque 1: la imagen, en bytes (el SDK no pide base64).
                {"image": {"format": formato, "source": {"bytes": datos_imagen}}},
                # Bloque 2: las instrucciones en texto.
                {"text": prompt},
            ],
        }],
        # maxTokens limita lo que puede costar la respuesta;
        # temperature baja = respuestas más estables.
        inferenceConfig={"maxTokens": 400, "temperature": 0.2},
    )
    respuesta_aws = {
        "enviado": enviado_a_bedrock(model_id, formato, datos_imagen, prompt),
        "recibido": sin_metadatos(respuesta),
    }

    try:
        # La respuesta del modelo viene en output.message.content (lista de bloques).
        bloques = respuesta["output"]["message"]["content"]
        texto = "".join(b.get("text", "") for b in bloques)
        datos = extraer_json(texto)

        descripcion = datos.get("descripcion")
        texto_alternativo = datos.get("texto_alternativo")
        tags = datos.get("tags")
        if not isinstance(descripcion, str) or not isinstance(texto_alternativo, str) or not isinstance(tags, list):
            raise RespuestaModeloInvalida("Al JSON del modelo le faltan campos.")
    except RespuestaModeloInvalida as error:
        error.respuesta_aws = respuesta_aws  # así la página puede mostrar qué respondió
        raise

    return {
        "descripcion": descripcion.strip(),
        "texto_alternativo": texto_alternativo.strip()[:125],  # máximo 125 caracteres
        "tags": [str(t).strip() for t in tags][:5],             # máximo 5 tags
        # usage dice cuántos tokens se cobraron: base del costo.
        "tokens_entrada": respuesta["usage"]["inputTokens"],
        "tokens_salida": respuesta["usage"]["outputTokens"],
        "respuesta_aws": respuesta_aws,
    }


def leer_texto(datos_imagen, cliente=None):
    """Amazon Rekognition DetectText: lee el texto que aparece EN la foto (carteles, etiquetas...).

    Devuelve una lista de líneas de texto. Solo acepta JPEG o PNG.
    """
    cliente = cliente or crear_cliente_rekognition()
    respuesta = cliente.detect_text(Image={"Bytes": datos_imagen})
    # Rekognition devuelve líneas (LINE) y palabras (WORD); con las líneas basta.
    return [t["DetectedText"] for t in respuesta["TextDetections"] if t["Type"] == "LINE"]
