# Ejemplos básicos

Cinco scripts cortos para ver, uno por uno, qué hace cada pieza antes de mirar la app completa. Se corren desde la carpeta del proyecto (`clase7/`), después de `aws login`.

| # | Archivo | Qué muestra | Comando |
|---|---|---|---|
| 01 | `01_bedrock_hola.py` | La llamada mínima a Bedrock: texto entra, texto sale. Imprime la respuesta completa de AWS. | `uv run --with boto3 python basics/01_bedrock_hola.py` |
| 02 | `02_rekognition_etiquetas.py` | Rekognition reconoce cosas en una foto y devuelve etiquetas con su confianza. No genera texto. | `uv run --with boto3 python basics/02_rekognition_etiquetas.py` |
| 03 | `03_bedrock_con_foto.py` | El mismo modelo del 01 mira una foto y la describe con sus palabras. La imagen cuesta tokens. | `uv run --with boto3 python basics/03_bedrock_con_foto.py` |
| 04 | `04_strands_hola.py` | El agente más simple con Strands: sin herramientas, solo conversa y recuerda el historial. | `uv run --with strands-agents python basics/04_strands_hola.py` |
| 05 | `05_strands_agente.py` | Un agente con dos herramientas (Rekognition y Bedrock) que decide solo cuál usar. | `uv run --with strands-agents python basics/05_strands_agente.py` |

Los ejemplos 02 y 03 aceptan otra foto: `uv run --with boto3 python basics/02_rekognition_etiquetas.py mi_foto.jpg`.

## Qué mirar en cada uno

- **01:** la forma de `messages` (rol + contenido) y el bloque `usage`. Los tokens son lo que se cobra.
- **02:** compara la respuesta con la del 01. Rekognition devuelve datos (nombre, confianza, `Instances` con cuadros cuando encuentra objetos), no frases.
- **03:** el mensaje lleva dos bloques, la imagen y el texto. Fíjate en los tokens de entrada: la foto suma cerca de 1.700.
- **04:** compara con el 01. Strands llama a Bedrock por ti y guarda la conversación: en la segunda pregunta entiende "eso" sin repetir nada.
- **05:** el agente piensa en voz alta (`<thinking>`), llama primero a Rekognition, ve que no le alcanza para saber si hay carne y usa la segunda herramienta. En los anteriores éramos nosotros quienes decidíamos qué llamar.

Después de esto, la app (`app/`) junta 02 y 03: Rekognition detecta las etiquetas y se las pasa a Bedrock junto con la foto. Al final de la página está el extra "Pregúntale a tu foto", que es el 05 con una herramienta más (leer texto).

## Costo aproximado

Correr los cinco una vez cuesta menos de USD 0,01 con Nova Lite y Rekognition.
