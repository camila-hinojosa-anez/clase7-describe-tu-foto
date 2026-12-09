"""Extra: agente con Strands Agents que responde preguntas sobre la foto.

La ruta /api/describir sigue siempre los mismos pasos (Rekognition y luego Bedrock).
Aquí es distinto: el modelo recibe herramientas y DECIDE cuáles usar según la pregunta.

Versión mínima del mismo patrón para la terminal: basics/05_strands_agente.py
"""
import os
import re

from strands import Agent, tool
from strands.models import BedrockModel

from app import servicios
from app.costos import PRECIOS, calcular_costo

INSTRUCCIONES = (
    "Eres un asistente que responde preguntas sobre la foto del usuario. No puedes verla: "
    "usa tus herramientas para saber qué contiene. Usa la herramienta más simple que sirva "
    "y no repitas llamadas. Si la pregunta no tiene que ver con la foto, dilo sin usar "
    "herramientas. Responde en español, en dos o tres frases."
)


def limpiar_respuesta(texto):
    """Algunos modelos piensan en voz alta con <thinking>...</thinking>: lo quitamos."""
    texto = re.sub(r"<thinking>.*?</thinking>", "", texto, flags=re.DOTALL)
    texto = re.sub(r"</?response>", "", texto)
    return texto.strip()


def ejecutar_agente(datos_imagen, pregunta, formato="jpeg"):
    """Crea un agente para ESTA foto, le hace la pregunta y cuenta qué herramientas usó."""
    region = os.environ.get("AWS_REGION", "us-east-2")
    model_id = os.environ.get("MODEL_ID", "amazon.nova-lite-v1:0")

    # Registro de lo que hace cada herramienta, para mostrarlo en la página.
    pasos = []
    tokens_herramientas = {"entrada": 0, "salida": 0}

    # Las herramientas se definen aquí adentro para que "vean" la foto de esta petición.
    # El docstring de cada una es lo que lee el modelo para decidir cuándo usarla.
    @tool
    def ver_etiquetas() -> list:
        """Detecta objetos y escenas en la foto con Amazon Rekognition (DetectLabels).
        Es rápida y barata. Devuelve etiquetas con su porcentaje de confianza."""
        etiquetas = servicios.detectar_etiquetas(datos_imagen)
        resultado = [f"{e['nombre']} ({e['confianza']}%)" for e in etiquetas]
        pasos.append({"herramienta": "ver_etiquetas", "servicio": "Rekognition DetectLabels",
                      "resultado": ", ".join(resultado) or "sin etiquetas"})
        return resultado

    @tool
    def leer_texto() -> list:
        """Lee el texto escrito en la foto (carteles, letreros, etiquetas, pantallas)
        con Amazon Rekognition (DetectText). Úsala si preguntan qué dice algo."""
        lineas = servicios.leer_texto(datos_imagen)
        pasos.append({"herramienta": "leer_texto", "servicio": "Rekognition DetectText",
                      "resultado": " | ".join(lineas) or "no encontró texto"})
        return lineas

    @tool
    def mirar_foto(que_buscar: str) -> str:
        """Mira la foto con un modelo de visión de Amazon Bedrock y describe en detalle lo
        que se pide (ingredientes, colores, acciones, estado de algo). Es más cara: úsala
        solo cuando las etiquetas no alcancen.

        Args:
            que_buscar: qué debe observar el modelo en la foto.
        """
        respuesta = servicios.crear_cliente_bedrock().converse(
            modelId=model_id,
            messages=[{"role": "user", "content": [
                {"image": {"format": formato, "source": {"bytes": datos_imagen}}},
                {"text": f"Observa la foto y describe brevemente: {que_buscar}"},
            ]}],
            inferenceConfig={"maxTokens": 250, "temperature": 0.2},
        )
        texto = respuesta["output"]["message"]["content"][0]["text"]
        tokens_herramientas["entrada"] += respuesta["usage"]["inputTokens"]
        tokens_herramientas["salida"] += respuesta["usage"]["outputTokens"]
        pasos.append({"herramienta": "mirar_foto", "servicio": "Bedrock Converse con imagen",
                      "entrada": que_buscar, "resultado": texto})
        return texto

    agente = Agent(
        model=BedrockModel(model_id=model_id, region_name=region, temperature=0.2),
        tools=[ver_etiquetas, leer_texto, mirar_foto],
        system_prompt=INSTRUCCIONES,
        callback_handler=None,  # sin imprimir en la terminal del servidor
    )
    resultado = agente(pregunta)

    # Tokens: los del agente (sus "pensamientos") + los de la herramienta mirar_foto.
    uso = resultado.metrics.accumulated_usage
    entrada = uso["inputTokens"] + tokens_herramientas["entrada"]
    salida = uso["outputTokens"] + tokens_herramientas["salida"]
    llamadas_rekognition = sum(1 for p in pasos if p["servicio"].startswith("Rekognition"))
    costo = calcular_costo(entrada, salida, usa_rekognition=False)
    costo["rekognition"] = round(llamadas_rekognition * PRECIOS["rekognition"]["por_imagen"], 6)
    costo["total"] = round(costo["bedrock"] + costo["rekognition"], 6)

    return {
        "respuesta": limpiar_respuesta(str(resultado)),
        "pasos": pasos,
        "ciclos": resultado.metrics.cycle_count,
        "uso": {"tokens_entrada": entrada, "tokens_salida": salida},
        "costo_usd": costo,
        "modelo": model_id,
    }
