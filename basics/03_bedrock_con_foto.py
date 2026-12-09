"""
03 · Bedrock con una foto

El mismo modelo del ejemplo 01 también puede MIRAR imágenes. En el mismo
mensaje mandamos dos bloques: la foto y una pregunta en texto.

Compara con el 02: Rekognition devolvía etiquetas; aquí el modelo
escribe una respuesta con sus propias palabras.

Ejecuta desde la carpeta del proyecto:
    uv run --with boto3 python basics/03_bedrock_con_foto.py
    uv run --with boto3 python basics/03_bedrock_con_foto.py otra_foto.jpg
"""
import sys

import boto3

REGION = "us-east-2"
MODELO = "amazon.nova-lite-v1:0"
FOTO = sys.argv[1] if len(sys.argv) > 1 else "001_Tacos_de_carnitas,_carne_asada_y_al_pastor.jpg"

bedrock = boto3.client("bedrock-runtime", region_name=REGION)

with open(FOTO, "rb") as archivo:
    imagen = archivo.read()

# El formato es "jpeg" o "png", según la extensión del archivo.
formato = "png" if FOTO.lower().endswith(".png") else "jpeg"

respuesta = bedrock.converse(
    modelId=MODELO,
    messages=[{
        "role": "user",
        "content": [
            # Bloque 1: la imagen en bytes (boto3 se encarga de codificarla).
            {"image": {"format": formato, "source": {"bytes": imagen}}},
            # Bloque 2: lo que queremos que haga con la imagen.
            {"text": "Describe esta foto en dos frases, en español."},
        ],
    }],
    inferenceConfig={"maxTokens": 300, "temperature": 0.3},
)

texto = respuesta["output"]["message"]["content"][0]["text"]
uso = respuesta["usage"]

print("Foto:", FOTO)
print("Descripción:", texto)
# La imagen también cuenta como tokens de entrada: por eso son muchos más que en el 01.
print(f"Tokens: {uso['inputTokens']} de entrada + {uso['outputTokens']} de salida")
