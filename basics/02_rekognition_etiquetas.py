"""
02 · Rekognition: qué hay en una foto

Rekognition es visión por computador: NO genera texto, reconoce cosas.
Le mandamos una foto y devuelve etiquetas ("Taco", "Plate"...) con un
porcentaje de confianza.

Ejecuta desde la carpeta del proyecto:
    uv run --with boto3 python basics/02_rekognition_etiquetas.py
    uv run --with boto3 python basics/02_rekognition_etiquetas.py otra_foto.jpg
"""
import json
import sys

import boto3

REGION = "us-east-2"
FOTO = sys.argv[1] if len(sys.argv) > 1 else "001_Tacos_de_carnitas,_carne_asada_y_al_pastor.jpg"

# 1) Cliente de Rekognition.
rekognition = boto3.client("rekognition", region_name=REGION)

# 2) Leemos la foto como bytes. Rekognition acepta JPG o PNG.
with open(FOTO, "rb") as archivo:
    imagen = archivo.read()

# 3) DetectLabels: "dime qué ves". Pedimos máximo 10 etiquetas con 80% de confianza o más.
respuesta = rekognition.detect_labels(
    Image={"Bytes": imagen},
    MaxLabels=10,
    MinConfidence=80,
)

# 4) Cada etiqueta trae nombre y confianza.
print("Foto:", FOTO)
print("Etiquetas detectadas:")
for etiqueta in respuesta["Labels"]:
    print(f"  - {etiqueta['Name']}: {etiqueta['Confidence']:.1f}%")

# 5) Así se ve la respuesta completa. Fíjate en "Instances": si encuentra
#    objetos concretos (una persona, un auto) trae el cuadro donde están.
respuesta.pop("ResponseMetadata")
print("\n--- Respuesta completa de Rekognition ---")
print(json.dumps(respuesta, indent=2, ensure_ascii=False))
