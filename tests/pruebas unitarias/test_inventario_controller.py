"""Pruebas unitarias del endpoint de edición de existencias de inventario.

Sigue el patrón de test_ordenes_entregas_controller.py: se llama a la función
sin decoradores (__wrapped__.__wrapped__) dentro de un test_request_context
y se hace mock de las clases del modelo.

Como en cargos/especialidades/empleados, la ruta es la colección
(PUT /api/inventario) y el id viaja en el cuerpo (JSON o form), no en la URL.

Las validaciones de estado/precio viven en el MODELO (validadores compartidos
de app/utils/validators); aquí solo se prueba que el endpoint pase los valores
crudos al modelo y mapee los resultados a códigos HTTP.
"""
from unittest.mock import patch

import pytest
from flask import Flask, g

from app.controllers.inventario import api_actualizar_existencia


ID_INVENTARIO = "INV-0001"


def _llamar_endpoint(json_body, encontrado=True):
    """Ejecuta el endpoint sin decoradores y devuelve (respuesta, status, mocks).

    `encontrado` simula que la existencia existe (True) o no (False).
    """
    app = Flask(__name__)
    endpoint = api_actualizar_existencia.__wrapped__.__wrapped__

    with app.test_request_context(
        "/api/inventario",
        method="PUT",
        json=json_body,
    ):
        g.user = {}
        with patch("app.controllers.inventario.Inventario") as modelo:
            instancia = modelo.return_value
            instancia.cambiar_estado.return_value = encontrado
            instancia.actualizar_precio.return_value = encontrado
            respuesta, status = endpoint()

    return respuesta, status, modelo, instancia


class TestApiActualizarExistencia:

    def test_estado_y_precio_exitosos(self):
        respuesta, status, modelo, instancia = _llamar_endpoint(
            {"id_inventario": ID_INVENTARIO, "estado": "oferta", "precio_venta": "12.5"}
        )

        assert status == 200
        cuerpo = respuesta.get_json()
        assert cuerpo["success"] is True
        assert cuerpo["id_inventario"] == ID_INVENTARIO
        assert cuerpo["estado"] == "oferta"
        assert cuerpo["precio_venta"] == 12.5
        modelo.assert_called_once_with(id_inventario=ID_INVENTARIO, usuario_id=None)
        # El valor crudo llega al modelo: la validación vive allí.
        instancia.cambiar_estado.assert_called_once_with("oferta")
        instancia.actualizar_precio.assert_called_once_with("12.5")

    def test_precio_con_coma_se_normaliza_solo_en_la_respuesta(self):
        """El modelo recibe el crudo; la respuesta muestra el número."""
        respuesta, status, _, instancia = _llamar_endpoint(
            {"id_inventario": ID_INVENTARIO, "estado": "activo", "precio_venta": "12,5"}
        )

        assert status == 200
        assert respuesta.get_json()["precio_venta"] == 12.5
        instancia.actualizar_precio.assert_called_once_with("12,5")

    def test_solo_estado_no_toca_precio(self):
        _, status, _, instancia = _llamar_endpoint(
            {"id_inventario": ID_INVENTARIO, "estado": "inactivo"}
        )

        assert status == 200
        instancia.cambiar_estado.assert_called_once_with("inactivo")
        instancia.actualizar_precio.assert_not_called()

    def test_precio_vacio_no_toca_precio(self):
        _, status, _, instancia = _llamar_endpoint(
            {"id_inventario": ID_INVENTARIO, "estado": "activo", "precio_venta": "   "}
        )

        assert status == 200
        instancia.actualizar_precio.assert_not_called()

    def test_pasa_valores_crudos_al_modelo(self):
        """Sin pre-validación: lo que llega del cliente va al modelo."""
        _, status, _, instancia = _llamar_endpoint(
            {"id_inventario": ID_INVENTARIO, "estado": "ACTIVO "}
        )

        assert status == 200
        instancia.cambiar_estado.assert_called_once_with("ACTIVO ")

    def test_id_vacio_rechazado(self):
        _, status, _, instancia = _llamar_endpoint(
            {"id_inventario": "  ", "estado": "activo", "precio_venta": "5"}
        )

        assert status == 400
        instancia.cambiar_estado.assert_not_called()

    def test_id_ausente_rechazado(self):
        respuesta, status, _, instancia = _llamar_endpoint(
            {"estado": "activo", "precio_venta": "5"}
        )

        assert status == 400
        assert respuesta.get_json()["success"] is False
        instancia.cambiar_estado.assert_not_called()

    def test_existencia_no_encontrada_devuelve_404(self):
        respuesta, status, _, _ = _llamar_endpoint(
            {"id_inventario": ID_INVENTARIO, "estado": "activo", "precio_venta": "5"},
            encontrado=False,
        )

        assert status == 404
        assert respuesta.get_json()["success"] is False

    def test_value_error_del_modelo_devuelve_400(self):
        """El mensaje del validador del modelo se propaga tal cual."""
        app = Flask(__name__)
        endpoint = api_actualizar_existencia.__wrapped__.__wrapped__

        with app.test_request_context(
            "/api/inventario",
            method="PUT",
            json={"id_inventario": ID_INVENTARIO, "estado": "vendido"},
        ):
            g.user = {}
            with patch("app.controllers.inventario.Inventario") as modelo:
                instancia = modelo.return_value
                instancia.cambiar_estado.side_effect = ValueError(
                    "Estado inválido. Debe ser: activo, inactivo, oferta"
                )
                respuesta, status = endpoint()

        assert status == 400
        cuerpo = respuesta.get_json()
        assert cuerpo["success"] is False
        assert "Estado inválido" in cuerpo["error"]

    def test_runtime_error_del_modelo_devuelve_503(self):
        app = Flask(__name__)
        endpoint = api_actualizar_existencia.__wrapped__.__wrapped__

        with app.test_request_context(
            "/api/inventario",
            method="PUT",
            json={"id_inventario": ID_INVENTARIO, "estado": "activo"},
        ):
            g.user = {}
            with patch("app.controllers.inventario.Inventario") as modelo:
                instancia = modelo.return_value
                instancia.cambiar_estado.side_effect = RuntimeError(
                    "No se pudo conectar a la base de datos."
                )
                respuesta, status = endpoint()

        assert status == 503
        assert respuesta.get_json()["success"] is False

    def test_usuario_id_del_token_llega_al_modelo(self):
        """g.user como dict: el id del token se pasa al modelo (patrón cargos)."""
        app = Flask(__name__)
        endpoint = api_actualizar_existencia.__wrapped__.__wrapped__

        with app.test_request_context(
            "/api/inventario",
            method="PUT",
            json={
                "id_inventario": ID_INVENTARIO,
                "estado": "activo",
                "precio_venta": "5",
            },
        ):
            g.user = {"id": "USR-123"}
            with patch("app.controllers.inventario.Inventario") as modelo:
                instancia = modelo.return_value
                respuesta, status = endpoint()

        assert status == 200
        modelo.assert_called_once_with(
            id_inventario=ID_INVENTARIO, usuario_id="USR-123"
        )
