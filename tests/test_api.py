"""Tests de la API. Nunca llaman a AWS de verdad."""
import importlib

from fastapi.testclient import TestClient

import app.main as main


def test_salud_valores_por_defecto(monkeypatch):
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.delenv("MODEL_ID", raising=False)
    importlib.reload(main)
    r = TestClient(main.app).get("/api/salud")
    assert r.status_code == 200
    assert r.json() == {"region": "us-east-2", "modelo": "amazon.nova-lite-v1:0"}


def test_salud_usa_variables_de_entorno(monkeypatch):
    monkeypatch.setenv("AWS_REGION", "us-west-2")
    monkeypatch.setenv("MODEL_ID", "otro.modelo")
    importlib.reload(main)
    r = TestClient(main.app).get("/api/salud")
    assert r.json() == {"region": "us-west-2", "modelo": "otro.modelo"}


def test_inicio_sirve_html():
    r = TestClient(main.app).get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


# ---------- Costos ----------
from app.costos import PRECIOS, calcular_costo


def test_costo_ejemplo_del_enunciado():
    assert calcular_costo(1500, 120) == {
        "rekognition": 0.001, "bedrock": 0.000119, "total": 0.001119,
    }


def test_costo_cero_tokens():
    assert calcular_costo(0, 0) == {"rekognition": 0.001, "bedrock": 0.0, "total": 0.001}


def test_costo_sin_rekognition():
    assert calcular_costo(1_000_000, 1_000_000, usa_rekognition=False) == {
        "rekognition": 0.0, "bedrock": 0.3, "total": 0.3,
    }


def test_precios_en_un_solo_diccionario():
    assert PRECIOS["bedrock"]["entrada_por_millon"] == 0.06
    assert PRECIOS["bedrock"]["salida_por_millon"] == 0.24
    assert PRECIOS["rekognition"]["por_imagen"] == 0.001


# ---------- Validación de la foto ----------
import boto3
import pytest

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
MENSAJE = "Usa una foto JPG o PNG de menos de 3,5 MB"


@pytest.fixture
def cliente(monkeypatch):
    """TestClient que falla si algo intenta crear un cliente de AWS."""
    def prohibido(*args, **kwargs):
        raise AssertionError("No se debe llamar a AWS al validar")
    monkeypatch.setattr(boto3, "client", prohibido)
    importlib.reload(main)
    return TestClient(main.app)


def subir(cliente, datos, nombre="f.jpg", tipo="image/jpeg"):
    return cliente.post("/api/describir", files={"foto": (nombre, datos, tipo)})


@pytest.mark.parametrize("datos", [
    b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"0" * 50,  # WebP
    b"GIF89a" + b"0" * 50,                         # GIF
    b"esto no es una imagen",
])
def test_formato_no_permitido(cliente, datos):
    r = subir(cliente, datos, "f.png", "image/png")  # aunque diga png, se mira el contenido
    assert r.status_code == 400
    assert r.json()["detail"] == MENSAJE


def test_foto_muy_grande(cliente):
    r = subir(cliente, JPEG + b"0" * main.TAMANO_MAXIMO)
    assert r.status_code == 400
    assert r.json()["detail"] == MENSAJE


def test_foto_vacia(cliente):
    r = subir(cliente, b"")
    assert r.status_code == 400
    assert MENSAJE in r.json()["detail"]


def test_falta_el_campo_foto(cliente):
    r = cliente.post("/api/describir")
    assert r.status_code == 400
    assert MENSAJE in r.json()["detail"]


# ---------- Rekognition: detectar_etiquetas ----------
from botocore.stub import Stubber

from app import servicios


def cliente_rekognition_falso():
    """Cliente real de boto3 pero con Stubber: responde lo que le digamos, sin red."""
    return boto3.client("rekognition", region_name="us-east-2")


def test_detectar_etiquetas_parametros_y_mapeo():
    cliente = cliente_rekognition_falso()
    with Stubber(cliente) as stub:
        stub.add_response(
            "detect_labels",
            {"Labels": [
                {"Name": "Dog", "Confidence": 98.234},
                {"Name": "Beach", "Confidence": 91.05},
            ]},
            # Si el código envía otros parámetros, el Stubber falla el test.
            expected_params={"Image": {"Bytes": JPEG}, "MaxLabels": 10, "MinConfidence": 80},
        )
        etiquetas = servicios.detectar_etiquetas(JPEG, cliente=cliente)
        stub.assert_no_pending_responses()
    assert etiquetas == [
        {"nombre": "Dog", "confianza": 98.2},
        {"nombre": "Beach", "confianza": 91.0},
    ]


def test_detectar_etiquetas_sin_resultados():
    cliente = cliente_rekognition_falso()
    with Stubber(cliente) as stub:
        stub.add_response("detect_labels", {"Labels": []})
        assert servicios.detectar_etiquetas(PNG, cliente=cliente) == []


# ---------- Bedrock: describir_foto ----------
import json as _json

ETIQUETAS = [{"nombre": "Dog", "confianza": 98.2}]
JSON_OK = {"descripcion": "Un perro en la playa. Hay sol.",
           "texto_alternativo": "Perro corriendo en la playa",
           "tags": ["perro", "playa", "sol"]}


def respuesta_converse(texto, entrada=1500, salida=120):
    return {
        "output": {"message": {"role": "assistant", "content": [{"text": texto}]}},
        "stopReason": "end_turn",
        "usage": {"inputTokens": entrada, "outputTokens": salida, "totalTokens": entrada + salida},
        "metrics": {"latencyMs": 800},
    }


def llamar_describir(texto, formato="jpeg"):
    """Ejecuta describir_foto contra un Bedrock falso y valida la petición enviada."""
    cliente = boto3.client("bedrock-runtime", region_name="us-east-2")
    with Stubber(cliente) as stub:
        stub.add_response(
            "converse",
            respuesta_converse(texto),
            expected_params={
                "modelId": "amazon.nova-lite-v1:0",
                "messages": [{"role": "user", "content": [
                    {"image": {"format": formato, "source": {"bytes": JPEG}}},
                    {"text": servicios.construir_prompt(ETIQUETAS)},
                ]}],
                "inferenceConfig": {"maxTokens": 400, "temperature": 0.2},
            },
        )
        return servicios.describir_foto(
            JPEG, formato, ETIQUETAS, cliente=cliente,
            model_id="amazon.nova-lite-v1:0",
        )


def test_describir_json_limpio():
    r = llamar_describir(_json.dumps(JSON_OK))
    assert r["descripcion"] == JSON_OK["descripcion"]
    assert r["texto_alternativo"] == JSON_OK["texto_alternativo"]
    assert r["tags"] == ["perro", "playa", "sol"]
    assert (r["tokens_entrada"], r["tokens_salida"]) == (1500, 120)


def test_describir_json_envuelto_en_bloque_de_codigo():
    r = llamar_describir("```json\n" + _json.dumps(JSON_OK) + "\n```")
    assert r["tags"] == ["perro", "playa", "sol"]


def test_describir_json_con_texto_alrededor():
    r = llamar_describir("Claro, aquí está:\n" + _json.dumps(JSON_OK) + "\nEspero que sirva.")
    assert r["descripcion"] == JSON_OK["descripcion"]


def test_describir_formato_png_se_envia_en_el_bloque_imagen():
    # expected_params dentro de llamar_describir verifica format="png"
    assert llamar_describir(_json.dumps(JSON_OK), formato="png")["tags"]


def test_describir_recorta_alt_text_y_tags():
    largo = dict(JSON_OK, texto_alternativo="a" * 300, tags=list("abcdefgh"))
    r = llamar_describir(_json.dumps(largo))
    assert len(r["texto_alternativo"]) == 125
    assert len(r["tags"]) == 5


@pytest.mark.parametrize("texto", [
    "no hay json aquí",
    '{"descripcion": "cortado',            # JSON truncado
    '{"descripcion": "falta lo demás"}',   # faltan campos
])
def test_describir_json_invalido(texto):
    with pytest.raises(servicios.RespuestaModeloInvalida):
        llamar_describir(texto)


# ---------- Endpoint completo + caché ----------
@pytest.fixture
def app_aws(monkeypatch):
    """TestClient con Rekognition y Bedrock falsos (Stubber). Devuelve (cliente, rek, bed)."""
    rek_cliente = boto3.client("rekognition", region_name="us-east-2")
    bed_cliente = boto3.client("bedrock-runtime", region_name="us-east-2")
    rek, bed = Stubber(rek_cliente), Stubber(bed_cliente)
    rek.activate()
    bed.activate()
    monkeypatch.setattr(servicios, "crear_cliente_rekognition", lambda: rek_cliente)
    monkeypatch.setattr(servicios, "crear_cliente_bedrock", lambda: bed_cliente)
    monkeypatch.delenv("MODEL_ID", raising=False)
    monkeypatch.delenv("AWS_REGION", raising=False)
    importlib.reload(main)  # CACHE vacía en cada test
    yield TestClient(main.app), rek, bed
    rek.assert_no_pending_responses()
    bed.assert_no_pending_responses()


def preparar_respuestas(rek, bed, texto=None):
    rek.add_response("detect_labels", {"Labels": [{"Name": "Dog", "Confidence": 98.2}]})
    bed.add_response("converse", respuesta_converse(texto or _json.dumps(JSON_OK)))


ESPERADO = {
    "etiquetas": [{"nombre": "Dog", "confianza": 98.2}],
    "descripcion": JSON_OK["descripcion"],
    "texto_alternativo": JSON_OK["texto_alternativo"],
    "tags": JSON_OK["tags"],
    "uso": {"tokens_entrada": 1500, "tokens_salida": 120},
    "costo_usd": {"rekognition": 0.001, "bedrock": 0.000119, "total": 0.001119},
    "modelo": "amazon.nova-lite-v1:0",
    "cache": False,
    "error_bedrock": None,
}


@pytest.mark.parametrize("datos", [JPEG, PNG])
def test_describir_respuesta_completa(app_aws, datos):
    cliente, rek, bed = app_aws
    preparar_respuestas(rek, bed)
    r = subir(cliente, datos)
    assert r.status_code == 200
    cuerpo = r.json()
    aws = cuerpo.pop("respuestas_aws")
    assert cuerpo == ESPERADO
    # Lo que se muestra en los paneles "Respuesta Rekognition" y "Respuesta Bedrock".
    assert aws["rekognition"]["enviado"]["MaxLabels"] == 10
    assert aws["rekognition"]["recibido"]["Labels"][0]["Name"] == "Dog"
    assert aws["bedrock"]["enviado"]["modelId"] == "amazon.nova-lite-v1:0"
    assert aws["bedrock"]["recibido"]["usage"]["inputTokens"] == 1500
    assert "ResponseMetadata" not in aws["bedrock"]["recibido"]


def test_misma_foto_dos_veces_usa_cache(app_aws):
    cliente, rek, bed = app_aws
    preparar_respuestas(rek, bed)  # solo UNA respuesta: una segunda llamada a AWS fallaría
    primera = subir(cliente, JPEG).json()
    segunda = subir(cliente, JPEG)
    assert segunda.status_code == 200
    esperado = dict(primera, cache=True,
                    uso={"tokens_entrada": 0, "tokens_salida": 0},
                    costo_usd={"rekognition": 0.0, "bedrock": 0.0, "total": 0.0})
    assert segunda.json() == esperado
    assert primera["cache"] is False  # la primera respuesta no se alteró


def test_foto_distinta_no_usa_cache(app_aws):
    cliente, rek, bed = app_aws
    preparar_respuestas(rek, bed)
    preparar_respuestas(rek, bed)
    subir(cliente, JPEG)
    assert subir(cliente, PNG).json()["cache"] is False


def test_modelo_invalido_muestra_rekognition_y_no_llena_la_cache(app_aws):
    cliente, rek, bed = app_aws
    preparar_respuestas(rek, bed, texto="esto no es json")
    r = subir(cliente, JPEG)
    assert r.status_code == 200
    assert r.json()["etiquetas"] == [{"nombre": "Dog", "confianza": 98.2}]
    assert "inesperado" in r.json()["error_bedrock"]
    assert main.CACHE == {}
    # Al reintentar con la misma foto sí se llama otra vez a AWS (no quedó en caché).
    preparar_respuestas(rek, bed)
    assert subir(cliente, JPEG).status_code == 200


def test_validar_foto_en_el_limite_exacto():
    assert main.validar_foto(JPEG + b"0" * (main.TAMANO_MAXIMO - len(JPEG))) == "jpeg"
    with pytest.raises(Exception):
        main.validar_foto(JPEG + b"0" * (main.TAMANO_MAXIMO - len(JPEG) + 1))


# ---------- Errores de AWS ----------
from botocore.exceptions import NoCredentialsError

CASOS_ERROR = [
    ("ExpiredTokenException", 401, "aws login"),
    ("UnrecognizedClientException", 401, "aws login"),
    ("AccessDeniedException", 403, "permisos"),
    ("ThrottlingException", 429, "Espera"),
    ("ResourceNotFoundException", 503, "unos minutos"),
    ("ModelNotReadyException", 503, "unos minutos"),
    ("InvalidImageFormatException", 400, "JPG o PNG"),
    ("InternalServerException", 500, "inesperado"),
]


@pytest.mark.parametrize("codigo,estado,pista", CASOS_ERROR)
def test_error_de_rekognition(app_aws, codigo, estado, pista):
    cliente, rek, bed = app_aws
    rek.add_client_error("detect_labels", service_error_code=codigo, service_message="x")
    r = subir(cliente, JPEG)
    assert r.status_code == estado
    assert pista in r.json()["detail"]
    assert main.CACHE == {}


@pytest.mark.parametrize("codigo,estado,pista", CASOS_ERROR)
def test_error_de_bedrock_igual_muestra_rekognition(app_aws, codigo, estado, pista):
    cliente, rek, bed = app_aws
    rek.add_response("detect_labels", {"Labels": [{"Name": "Dog", "Confidence": 98.24}]})
    bed.add_client_error("converse", service_error_code=codigo, service_message="x")
    r = subir(cliente, JPEG)
    assert r.status_code == 200
    d = r.json()
    assert d["etiquetas"] == [{"nombre": "Dog", "confianza": 98.2}]
    assert pista in d["error_bedrock"]
    assert d["descripcion"] is None and d["tags"] == []
    assert d["costo_usd"] == {"rekognition": 0.001, "bedrock": 0.0, "total": 0.001}
    assert d["respuestas_aws"]["bedrock"]["error"]["Code"] == codigo
    assert d["respuestas_aws"]["rekognition"]["recibido"]["Labels"][0]["Name"] == "Dog"
    assert main.CACHE == {}


def test_validation_exception_sobre_el_modelo_explica_que_espere(app_aws):
    cliente, rek, bed = app_aws
    rek.add_response("detect_labels", {"Labels": []})
    bed.add_client_error("converse", service_error_code="ValidationException",
                         service_message="The provided model identifier is invalid.")
    r = subir(cliente, JPEG)
    assert r.status_code == 200
    assert "unos minutos" in r.json()["error_bedrock"]


def test_sin_credenciales_sugiere_aws_login(app_aws, monkeypatch):
    cliente, rek, bed = app_aws
    def sin_credenciales(*args, **kwargs):
        raise NoCredentialsError()
    monkeypatch.setattr(servicios, "detectar_etiquetas", sin_credenciales)
    r = subir(cliente, JPEG)
    assert r.status_code == 401
    assert "aws login" in r.json()["detail"]


# ---------- Interfaz (task 8) ----------
def test_index_tiene_los_elementos_clave(cliente):
    html = cliente.get("/").text
    for id_ in ["zona", "archivo", "vista", "describir", "aviso",
                "tarjeta-rekognition", "tarjeta-bedrock", "tarjeta-costo", "error-bedrock",
                "panel-rekognition", "panel-bedrock", "agente", "pregunta", "preguntar"]:
        assert f'id="{id_}"' in html
    assert "Describir" in html and "Procesando" in html
    assert "/api/describir" in html and "/api/agente" in html
    assert "Strands" in html


def test_index_no_usa_recursos_externos(cliente):
    html = cliente.get("/").text
    assert "http://" not in html and "https://" not in html




# ---------- Extra: agente con Strands (/api/agente) ----------
from botocore.exceptions import ClientError
from app import agente as modulo_agente


def preguntar(cliente, pregunta="¿Qué hay?", datos=JPEG):
    return cliente.post("/api/agente", files={"foto": ("f.jpg", datos, "image/jpeg")},
                        data={"pregunta": pregunta})


def test_agente_devuelve_respuesta_y_pasos(cliente, monkeypatch):
    llamadas = []
    def agente_falso(datos, pregunta, formato="jpeg"):
        llamadas.append((pregunta, formato))
        return {"respuesta": "Hay tacos.", "pasos": [{"herramienta": "ver_etiquetas"}], "ciclos": 2}
    monkeypatch.setattr(modulo_agente, "ejecutar_agente", agente_falso)
    r = preguntar(cliente, "  ¿Qué hay?  ")
    assert r.status_code == 200
    assert r.json()["respuesta"] == "Hay tacos."
    assert llamadas == [("¿Qué hay?", "jpeg")]  # la pregunta llega sin espacios sobrantes


def test_agente_sin_pregunta_da_400(cliente):
    r = preguntar(cliente, "   ")
    assert r.status_code == 400
    assert "pregunta" in r.json()["detail"]


def test_agente_valida_la_foto(cliente):
    assert preguntar(cliente, datos=b"no es una imagen").status_code == 400


def test_agente_traduce_errores_de_aws(cliente, monkeypatch):
    def agente_falla(*args, **kwargs):
        raise ClientError({"Error": {"Code": "ThrottlingException", "Message": "x"}}, "Converse")
    monkeypatch.setattr(modulo_agente, "ejecutar_agente", agente_falla)
    assert preguntar(cliente).status_code == 429


def test_limpiar_respuesta_quita_el_razonamiento():
    texto = "<thinking>uso la herramienta</thinking>\n<response>Son tacos.</response>"
    assert modulo_agente.limpiar_respuesta(texto) == "Son tacos."
