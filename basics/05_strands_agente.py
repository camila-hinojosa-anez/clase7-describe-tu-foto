"""
05 · Strands: un agente que decide qué herramienta usar

En los ejemplos anteriores NOSOTROS decidíamos qué servicio llamar.
Un agente es un modelo (Bedrock) que recibe herramientas y decide solo
cuándo usarlas para responder una pregunta.

Aquí le damos dos herramientas:
  - ver_etiquetas: llama a Rekognition (rápido, devuelve etiquetas).
  - mirar_ingredientes: llama a Bedrock con la foto (más detalle, más tokens).
El agente decide cuál usar, en qué orden, y si le basta con una.

Ejecuta desde la carpeta del proyecto:
    uv run --with strands-agents python basics/05_strands_agente.py
"""
import boto3
from strands import Agent, tool
from strands.models import BedrockModel

REGION = "us-east-2"
MODELO = "amazon.nova-lite-v1:0"
FOTO = "001_Tacos_de_carnitas,_carne_asada_y_al_pastor.jpg"

rekognition = boto3.client("rekognition", region_name=REGION)
bedrock = boto3.client("bedrock-runtime", region_name=REGION)


# 1) Una herramienta es una función normal con el decorador @tool.
#    El docstring es importante: es lo que lee el modelo para saber para qué sirve.
#    El agente nunca ve la foto ni su nombre: solo sabe lo que esta herramienta le cuente.
@tool
def ver_etiquetas() -> list:
    """Detecta qué objetos y escenas hay en la foto del usuario usando Amazon Rekognition.

    Devuelve una lista de etiquetas con su porcentaje de confianza.
    """
    print("\n[herramienta] Llamando a Rekognition...")
    with open(FOTO, "rb") as archivo:
        respuesta = rekognition.detect_labels(Image={"Bytes": archivo.read()}, MaxLabels=10, MinConfidence=80)
    etiquetas = [f"{e['Name']} ({e['Confidence']:.0f}%)" for e in respuesta["Labels"]]
    print(f"[herramienta] Rekognition devolvió: {etiquetas}\n")
    return etiquetas


@tool
def mirar_ingredientes() -> str:
    """Mira la foto del usuario con un modelo de visión y describe en detalle los
    ingredientes de la comida. Úsala cuando las etiquetas no alcancen para responder.
    """
    print("\n[herramienta] Llamando a Bedrock para mirar la foto...")
    with open(FOTO, "rb") as archivo:
        respuesta = bedrock.converse(
            modelId=MODELO,
            messages=[{"role": "user", "content": [
                {"image": {"format": "jpeg", "source": {"bytes": archivo.read()}}},
                {"text": "Lista los ingredientes que se ven en esta comida. Sé breve."},
            ]}],
            inferenceConfig={"maxTokens": 200, "temperature": 0.2},
        )
    texto = respuesta["output"]["message"]["content"][0]["text"]
    print(f"[herramienta] Bedrock vio: {texto}\n")
    return texto


# 2) El "cerebro" del agente: un modelo de Bedrock.
modelo = BedrockModel(model_id=MODELO, region_name=REGION, temperature=0.3)

# 3) El agente: modelo + herramientas + instrucciones generales.
agente = Agent(
    model=modelo,
    tools=[ver_etiquetas, mirar_ingredientes],
    system_prompt=(
        "Eres un asistente que analiza la foto del usuario. No puedes verla: usa tus "
        "herramientas para saber qué contiene. Responde en español, en pocas frases."
    ),
)

# 4) Le hacemos una pregunta. Strands va mostrando en la terminal lo que el
#    agente piensa y qué herramienta usa.
pregunta = "¿Qué comida aparece en mi foto? ¿Sirve para alguien vegetariano?"
print("Pregunta:", pregunta)
resultado = agente(pregunta)

# 5) Al final podemos ver cuántas veces pensó el modelo y qué herramientas usó.
print("\n\n--- Resumen ---")
print("Ciclos del agente:", resultado.metrics.cycle_count)
print("Herramientas usadas:", list(resultado.metrics.tool_metrics))
print("Tokens totales:", resultado.metrics.accumulated_usage["totalTokens"])
