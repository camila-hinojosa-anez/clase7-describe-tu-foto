"""
04 · Strands: el agente más simple

Strands Agents es una librería para crear agentes. Por dentro llama a
Bedrock igual que el ejemplo 01, pero se encarga de la conversación por ti:
no armas `messages` a mano ni lees `output -> message -> content`.

Este agente todavía no tiene herramientas: solo conversa. Fíjate en que
recuerda lo que le dijiste en la pregunta anterior.

Ejecuta desde la carpeta del proyecto:
    uv run --with strands-agents python basics/04_strands_hola.py
"""
from strands import Agent
from strands.models import BedrockModel

# 1) El modelo: el mismo Nova Lite de los ejemplos con boto3.
modelo = BedrockModel(model_id="amazon.nova-lite-v1:0", region_name="us-east-2")

# 2) El agente: modelo + instrucciones generales (system prompt).
agente = Agent(
    model=modelo,
    system_prompt="Eres un profesor de AWS. Responde en español, en una o dos frases.",
)

# 3) Se usa como una función. Strands imprime la respuesta mientras llega.
print("Pregunta 1: ¿Qué es Amazon Bedrock?\n")
agente("¿Qué es Amazon Bedrock?")

# 4) El agente guarda el historial: entiende "eso" sin que repitamos la pregunta.
print("\n\nPregunta 2: ¿Y en qué se diferencia eso de Amazon Rekognition?\n")
agente("¿Y en qué se diferencia eso de Amazon Rekognition?")

# 5) El historial que Strands armó por nosotros (lo que en el 01 hacíamos a mano).
print(f"\n\nMensajes en el historial: {len(agente.messages)}")
