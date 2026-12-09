"""Precios y cálculo del costo de cada llamada.

Idea de la clase: Bedrock cobra por TOKENS (piezas de texto) de entrada y de
salida. Rekognition cobra por IMAGEN analizada.
"""

# Único lugar con precios: si AWS los cambia, solo se edita aquí.
# verificar en aws.amazon.com/bedrock/pricing
PRECIOS = {
    "bedrock": {
        "entrada_por_millon": 0.06,  # USD por millón de tokens de entrada (Nova Lite)
        "salida_por_millon": 0.24,   # USD por millón de tokens de salida (Nova Lite)
    },
    "rekognition": {
        "por_imagen": 0.001,         # USD por imagen
    },
}


def calcular_costo(tokens_entrada, tokens_salida, usa_rekognition=True):
    """Devuelve {"rekognition", "bedrock", "total"} en USD."""
    bedrock = (
        tokens_entrada / 1_000_000 * PRECIOS["bedrock"]["entrada_por_millon"]
        + tokens_salida / 1_000_000 * PRECIOS["bedrock"]["salida_por_millon"]
    )
    rekognition = PRECIOS["rekognition"]["por_imagen"] if usa_rekognition else 0.0
    return {
        "rekognition": round(rekognition, 6),
        "bedrock": round(bedrock, 6),
        "total": round(rekognition + bedrock, 6),
    }
