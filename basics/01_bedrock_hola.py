"""
01 · Bedrock: la llamada más simple

Le mandamos un texto a un modelo de IA generativa (Amazon Nova Lite) y
nos responde otro texto. Es lo mínimo para usar Bedrock desde Python.

Ejecuta desde la carpeta del proyecto:
    uv run --with boto3 python basics/01_bedrock_hola.py
"""
import json

import boto3

REGION = "us-east-2"
MODELO = "amazon.nova-lite-v1:0"

# 1) Cliente de Bedrock para USAR modelos. Se llama "bedrock-runtime".
#    Las credenciales las busca solo (las deja `aws login`): nunca van en el código.
bedrock = boto3.client("bedrock-runtime", region_name=REGION)

# 2) La conversación: una lista de mensajes. Cada mensaje tiene un rol y contenido.
mensajes = [
    {"role": "user", "content": [{"text": "Explica qué es la nube en una sola frase."}]},
]

# 3) Converse API: la misma forma de llamar sirve para cualquier modelo de Bedrock.
respuesta = bedrock.converse(
    modelId=MODELO,
    messages=mensajes,
    inferenceConfig={"maxTokens": 200, "temperature": 0.5},  # límite de largo y "creatividad"
)

# 4) El texto viene en output -> message -> content (una lista de bloques).
texto = respuesta["output"]["message"]["content"][0]["text"]
uso = respuesta["usage"]

print("Pregunta:", mensajes[0]["content"][0]["text"])
print("Respuesta:", texto)
print(f"Tokens: {uso['inputTokens']} de entrada + {uso['outputTokens']} de salida")

# 5) Así se ve la respuesta completa que devuelve AWS (sin los datos HTTP).
respuesta.pop("ResponseMetadata")
print("\n--- Respuesta completa de Bedrock ---")
print(json.dumps(respuesta, indent=2, ensure_ascii=False))
