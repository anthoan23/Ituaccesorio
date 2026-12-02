"""Pruebas unitarias de la clase Inventario (app.models.inventario).

Los fixtures `conexion_falsa` y `conexion_caída` viven en
tests/pruebas unitarias/conftest.py y los helpers en
tests/pruebas unitarias/helpers.py.
"""
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.inventario import Inventario
from helpers import cierra_recursos, sin_sentencia, ultima_sentencia

# ==================== Datos de frontera ====================
ID_INVENTARIO = "INV-0001"
ID_PRODUCTO = "PROD-01"

STOCK_MINIMO = 0
STOCK_MAXIMO = 9999

LIMITE_POR_DEFECTO = 10


class TestListarInventario:

    def test_con_datos_existentes(self, conexion_falsa):
        db, cursor = conexion_falsa
        filas = [
            {
                "id_inventario": ID_INVENTARIO,
                "id_producto": ID_PRODUCTO,
                "existencia": 10,
                "costo_venta": 5.5,
                "nombre_producto": "Funda",
            }
        ]
        cursor.fetchall.return_value = filas

        resultado = Inventario().listar_inventario()

        assert resultado == filas
        assert "FROM Existencias_productos" in ultima_sentencia(cursor)
        db.cursor.assert_called_once_with(dictionary=True)

    def test_convierte_decimal_a_float(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = [
            {"id_inventario": ID_INVENTARIO, "costo_venta": Decimal("15.75")}
        ]

        resultado = Inventario().listar_inventario()

        assert resultado[0]["costo_venta"] == 15.75
        assert isinstance(resultado[0]["costo_venta"], float)

    @pytest.mark.parametrize(
        "filas",
        [
            pytest.param([], id="lista-vacia"),
            pytest.param(None, id="fetchall-none"),
        ],
    )
    def test_sin_datos(self, conexion_falsa, filas):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = filas

        assert Inventario().listar_inventario() == []

    def test_conexion_caida(self, conexion_caída):
        assert Inventario().listar_inventario() == []

    def test_error_de_bd_se_propaga_y_cierra_recursos(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.execute.side_effect = Exception("fallo simulado")

        with pytest.raises(Exception, match="fallo simulado"):
            Inventario().listar_inventario()

        cierra_recursos(db, cursor)

    def test_cierra_cursor_y_conexion(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        Inventario().listar_inventario()

        cierra_recursos(db, cursor)

    def test_no_modifica_la_bd(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        Inventario().listar_inventario()

        sin_sentencia(cursor, "INSERT")
        sin_sentencia(cursor, "UPDATE")
        sin_sentencia(cursor, "DELETE")
        db.commit.assert_not_called()


class TestListarInventarioPorModelo:

    @pytest.mark.parametrize(
        "nombre_modelo",
        [
            pytest.param(None, id="none"),
            pytest.param("", id="vacio"),
        ],
    )
    def test_sin_modelo_delega_en_listar_inventario(
        self, conexion_falsa, nombre_modelo
    ):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        resultado = Inventario().listar_inventario_por_modelo(nombre_modelo)

        assert resultado == []
        assert "LIKE %s" not in ultima_sentencia(cursor)

    def test_con_modelo_filtra_por_nombre(self, conexion_falsa):
        db, cursor = conexion_falsa
        filas = [{"id_inventario": ID_INVENTARIO, "nombre_producto": "Funda"}]
        cursor.fetchall.return_value = filas

        resultado = Inventario().listar_inventario_por_modelo("Funda")

        assert resultado == filas
        assert "p.Nombre_producto LIKE %s" in ultima_sentencia(cursor)
        assert cursor.execute.call_args.args[1] == ("%Funda%",)
        db.cursor.assert_called_once_with(dictionary=True)

    def test_convierte_decimal_a_float(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = [{"costo_venta": Decimal("3.10")}]

        resultado = Inventario().listar_inventario_por_modelo("Funda")

        assert resultado[0]["costo_venta"] == 3.1
        assert isinstance(resultado[0]["costo_venta"], float)

    @pytest.mark.parametrize(
        "filas",
        [
            pytest.param([], id="lista-vacia"),
            pytest.param(None, id="fetchall-none"),
        ],
    )
    def test_sin_datos(self, conexion_falsa, filas):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = filas

        assert Inventario().listar_inventario_por_modelo("Funda") == []

    def test_conexion_caida(self, conexion_caída):
        assert Inventario().listar_inventario_por_modelo("Funda") == []

    def test_cierra_cursor_y_conexion(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        Inventario().listar_inventario_por_modelo("Funda")

        cierra_recursos(db, cursor)


class TestListarInventarioGeneral:

    def test_delega_en_listar_inventario(self):
        filas = [{"id_inventario": ID_INVENTARIO}]

        with patch.object(
            Inventario, "listar_inventario", return_value=filas
        ) as listar:
            resultado = Inventario().listar_inventario_general()

        assert resultado == filas
        listar.assert_called_once_with()

    def test_devuelve_lista_vacia_si_no_hay_datos(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        assert Inventario().listar_inventario_general() == []


class TestListarProductosBajoStock:

    def test_con_datos_existentes(self, conexion_falsa):
        db, cursor = conexion_falsa
        filas = [
            {
                "id_inventario": ID_INVENTARIO,
                "existencia": STOCK_MINIMO,
                "costo_venta": 2.5,
            }
        ]
        cursor.fetchall.return_value = filas

        resultado = Inventario().listar_productos_bajo_stock()

        assert resultado == filas
        sentencia = ultima_sentencia(cursor)
        assert "e.Existencia <= %s" in sentencia
        assert "LIMIT %s" in sentencia
        assert cursor.execute.call_args.args[1] == (LIMITE_POR_DEFECTO,) * 2
        db.cursor.assert_called_once_with(dictionary=True)

    @pytest.mark.parametrize(
        "limite",
        [
            pytest.param(0, id="cero"),
            pytest.param(25, id="valor-personalizado"),
        ],
    )
    def test_limite_se_usa_en_ambos_placeholders(self, conexion_falsa, limite):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        Inventario().listar_productos_bajo_stock(limite)

        assert cursor.execute.call_args.args[1] == (limite, limite)

    def test_convierte_decimal_a_float(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = [{"costo_venta": Decimal("8.20")}]

        resultado = Inventario().listar_productos_bajo_stock()

        assert resultado[0]["costo_venta"] == 8.2
        assert isinstance(resultado[0]["costo_venta"], float)

    @pytest.mark.parametrize(
        "filas",
        [
            pytest.param([], id="lista-vacia"),
            pytest.param(None, id="fetchall-none"),
        ],
    )
    def test_sin_datos(self, conexion_falsa, filas):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = filas

        assert Inventario().listar_productos_bajo_stock() == []

    def test_conexion_caida(self, conexion_caída):
        assert Inventario().listar_productos_bajo_stock() == []

    def test_cierra_cursor_y_conexion(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        Inventario().listar_productos_bajo_stock()

        cierra_recursos(db, cursor)


class TestListarProductosSinStock:

    def test_con_datos_existentes(self, conexion_falsa):
        db, cursor = conexion_falsa
        filas = [
            {
                "id_inventario": ID_INVENTARIO,
                "existencia": STOCK_MINIMO,
                "costo_venta": 1.25,
            }
        ]
        cursor.fetchall.return_value = filas

        resultado = Inventario().listar_productos_sin_stock()

        assert resultado == filas
        assert "e.Existencia = 0" in ultima_sentencia(cursor)
        db.cursor.assert_called_once_with(dictionary=True)

    def test_convierte_decimal_a_float(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = [{"costo_venta": Decimal("4.40")}]

        resultado = Inventario().listar_productos_sin_stock()

        assert resultado[0]["costo_venta"] == 4.4
        assert isinstance(resultado[0]["costo_venta"], float)

    @pytest.mark.parametrize(
        "filas",
        [
            pytest.param([], id="lista-vacia"),
            pytest.param(None, id="fetchall-none"),
        ],
    )
    def test_sin_datos(self, conexion_falsa, filas):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = filas

        assert Inventario().listar_productos_sin_stock() == []

    def test_conexion_caida(self, conexion_caída):
        assert Inventario().listar_productos_sin_stock() == []

    def test_cierra_cursor_y_conexion(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        Inventario().listar_productos_sin_stock()

        cierra_recursos(db, cursor)

    def test_no_modifica_la_bd(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        Inventario().listar_productos_sin_stock()

        sin_sentencia(cursor, "INSERT")
        sin_sentencia(cursor, "UPDATE")
        sin_sentencia(cursor, "DELETE")
        db.commit.assert_not_called()


class TestAumentarStock:

    def test_aumenta_correctamente(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.rowcount = 1

        resultado = Inventario(
            id_inventario=ID_INVENTARIO
        ).aumentar_stock(5)

        assert resultado is True
        sentencia = ultima_sentencia(cursor)
        assert "UPDATE Existencias_productos" in sentencia
        assert "Existencia = Existencia + %s" in sentencia
        assert cursor.execute.call_args.args[1] == (5, ID_INVENTARIO)
        db.commit.assert_called_once()
        db.rollback.assert_not_called()
        cierra_recursos(db, cursor)

    def test_sin_filas_afectadas_devuelve_false(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.rowcount = 0

        resultado = Inventario(
            id_inventario=ID_INVENTARIO
        ).aumentar_stock(5)

        assert resultado is False
        db.commit.assert_called_once()

    @pytest.mark.parametrize(
        "id_inventario",
        [
            pytest.param("", id="vacio"),
            pytest.param(None, id="none"),
        ],
    )
    def test_id_requerido(self, conexion_falsa, id_inventario):
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="ID del inventario es requerido"):
            Inventario(id_inventario=id_inventario).aumentar_stock(5)

        cursor.execute.assert_not_called()

    @pytest.mark.parametrize(
        "cantidad",
        [
            pytest.param(0, id="cero"),
            pytest.param(-5, id="negativa"),
        ],
    )
    def test_cantidad_debe_ser_positiva(self, conexion_falsa, cantidad):
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="La cantidad debe ser mayor a 0"):
            Inventario(id_inventario=ID_INVENTARIO).aumentar_stock(cantidad)

        cursor.execute.assert_not_called()

    def test_conexion_caida(self, conexion_caída):
        with pytest.raises(
            RuntimeError, match="No se pudo conectar a la base de datos."
        ):
            Inventario(id_inventario=ID_INVENTARIO).aumentar_stock(5)

    def test_error_de_bd_hace_rollback_y_propaga(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.execute.side_effect = Exception("fallo simulado")

        with pytest.raises(Exception, match="fallo simulado"):
            Inventario(id_inventario=ID_INVENTARIO).aumentar_stock(5)

        db.rollback.assert_called_once()
        db.commit.assert_not_called()
        cierra_recursos(db, cursor)


class TestCambiarEstado:
    ESTADOS_VALIDOS = ("activo", "inactivo", "oferta")

    @pytest.mark.parametrize("estado", ESTADOS_VALIDOS)
    def test_cambia_correctamente(self, conexion_falsa, estado):
        db, cursor = conexion_falsa
        cursor.rowcount = 1

        resultado = Inventario(
            id_inventario=ID_INVENTARIO, usuario_id=None
        ).cambiar_estado(estado)

        assert resultado is True
        llamada_select, llamada_update = cursor.execute.call_args_list[:2]
        assert "SELECT 1 FROM Existencias_productos" in str(llamada_select.args[0])
        assert "UPDATE Existencias_productos" in str(llamada_update.args[0])
        assert "estado_existencia = %s" in str(llamada_update.args[0])
        assert llamada_update.args[1] == (estado, ID_INVENTARIO)
        db.commit.assert_called_once()
        db.rollback.assert_not_called()
        cierra_recursos(db, cursor)

    @pytest.mark.parametrize("estado", ESTADOS_VALIDOS)
    def test_con_usuario_registra_bitacora(self, conexion_falsa, estado):
        db, cursor = conexion_falsa
        cursor.rowcount = 1

        resultado = Inventario(
            id_inventario=ID_INVENTARIO, usuario_id="U1"
        ).cambiar_estado(estado)

        assert resultado is True
        sentencias = [str(llamada.args[0]) for llamada in cursor.execute.call_args_list]
        assert any("INSERT INTO bitacora" in s for s in sentencias)
        db.commit.assert_called()

    def test_sin_cambio_de_valor_es_exitoso(self, conexion_falsa):
        """rowcount 0 por actualizar al mismo valor no debe fallar."""
        db, cursor = conexion_falsa
        cursor.rowcount = 0

        resultado = Inventario(
            id_inventario=ID_INVENTARIO, usuario_id=None
        ).cambiar_estado("inactivo")

        assert resultado is True
        db.commit.assert_called_once()

    def test_no_existe_devuelve_false(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchone.return_value = None

        resultado = Inventario(
            id_inventario="INEXISTENTE", usuario_id=None
        ).cambiar_estado("inactivo")

        assert resultado is False
        sentencias = [str(llamada.args[0]) for llamada in cursor.execute.call_args_list]
        assert not any("UPDATE" in s for s in sentencias)
        db.commit.assert_not_called()

    def test_estado_invalido_lanza_value_error(self, conexion_falsa):
        """Cumple el formato (letras) pero no está en la lista blanca."""
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="Estado inválido"):
            Inventario(id_inventario=ID_INVENTARIO).cambiar_estado("vendido")

        cursor.execute.assert_not_called()
        db.commit.assert_not_called()

    @pytest.mark.parametrize(
        "estado",
        [
            pytest.param("", id="vacio"),
            pytest.param(None, id="none"),
        ],
    )
    def test_estado_vacio_lanza_value_error(self, conexion_falsa, estado):
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="no puede estar vacío"):
            Inventario(id_inventario=ID_INVENTARIO).cambiar_estado(estado)

        cursor.execute.assert_not_called()

    @pytest.mark.parametrize(
        "estado",
        [
            pytest.param(3, id="numero"),
            pytest.param(["activo"], id="lista"),
        ],
    )
    def test_estado_debe_ser_texto(self, conexion_falsa, estado):
        """validar_texto convierte a str y rechaza lo que no sean letras."""
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="El campo Estado"):
            Inventario(id_inventario=ID_INVENTARIO).cambiar_estado(estado)

        cursor.execute.assert_not_called()
        db.commit.assert_not_called()

    def test_estado_booleano_se_rechaza_por_lista_blanca(self, conexion_falsa):
        """str(True)='True' son letras válidas; lo rechaza la lista blanca."""
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="Estado inválido"):
            Inventario(id_inventario=ID_INVENTARIO).cambiar_estado(True)

        cursor.execute.assert_not_called()
        db.commit.assert_not_called()

    @pytest.mark.parametrize(
        "id_inventario",
        [
            pytest.param("", id="vacio"),
            pytest.param(None, id="none"),
        ],
    )
    def test_id_requerido(self, conexion_falsa, id_inventario):
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="ID del inventario es requerido"):
            Inventario(id_inventario=id_inventario).cambiar_estado("activo")

        cursor.execute.assert_not_called()

    def test_normaliza_mayusculas_y_espacios(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.rowcount = 1

        resultado = Inventario(
            id_inventario=ID_INVENTARIO, usuario_id=None
        ).cambiar_estado("  OFERTA  ")

        assert resultado is True
        _, llamada_update = cursor.execute.call_args_list[:2]
        assert llamada_update.args[1] == ("oferta", ID_INVENTARIO)

    def test_conexion_caida(self, conexion_caída):
        with pytest.raises(
            RuntimeError, match="No se pudo conectar a la base de datos."
        ):
            Inventario(id_inventario=ID_INVENTARIO).cambiar_estado("activo")

    def test_error_de_bd_hace_rollback_y_propaga(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.execute.side_effect = Exception("fallo simulado")

        with pytest.raises(Exception, match="fallo simulado"):
            Inventario(id_inventario=ID_INVENTARIO).cambiar_estado("activo")

        db.rollback.assert_called_once()
        db.commit.assert_not_called()
        cierra_recursos(db, cursor)


class TestActualizarPrecio:

    def test_actualiza_correctamente(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.rowcount = 1

        resultado = Inventario(
            id_inventario=ID_INVENTARIO, usuario_id=None
        ).actualizar_precio("12.5")

        assert resultado is True
        llamada_select, llamada_update = cursor.execute.call_args_list[:2]
        assert "SELECT 1 FROM Existencias_productos" in str(llamada_select.args[0])
        assert "UPDATE Existencias_productos" in str(llamada_update.args[0])
        assert "Costo_venta = %s" in str(llamada_update.args[0])
        assert llamada_update.args[1] == (12.5, ID_INVENTARIO)
        db.commit.assert_called_once()
        db.rollback.assert_not_called()
        cierra_recursos(db, cursor)

    def test_rechaza_mas_de_dos_decimales(self, conexion_falsa):
        """Ya no se redondea en silencio: validar_decimal lo rechaza."""
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="no puede tener más de 2 decimales"):
            Inventario(id_inventario=ID_INVENTARIO).actualizar_precio(10.999)

        cursor.execute.assert_not_called()
        db.commit.assert_not_called()

    def test_acepta_texto_con_coma_decimal(self, conexion_falsa):
        """normalizar_numero_decimal admite coma como separador ("12,5")."""
        db, cursor = conexion_falsa
        cursor.rowcount = 1

        resultado = Inventario(
            id_inventario=ID_INVENTARIO, usuario_id=None
        ).actualizar_precio("12,5")

        assert resultado is True
        _, llamada_update = cursor.execute.call_args_list[:2]
        assert llamada_update.args[1] == (12.5, ID_INVENTARIO)

    def test_con_usuario_registra_bitacora(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.rowcount = 1

        resultado = Inventario(
            id_inventario=ID_INVENTARIO, usuario_id="U1"
        ).actualizar_precio(8.25)

        assert resultado is True
        sentencias = [str(llamada.args[0]) for llamada in cursor.execute.call_args_list]
        assert any("INSERT INTO bitacora" in s for s in sentencias)
        db.commit.assert_called()

    def test_mismo_precio_es_exitoso(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.rowcount = 0

        resultado = Inventario(
            id_inventario=ID_INVENTARIO, usuario_id=None
        ).actualizar_precio(5.0)

        assert resultado is True
        db.commit.assert_called_once()

    def test_no_existe_devuelve_false(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchone.return_value = None

        resultado = Inventario(
            id_inventario="INEXISTENTE", usuario_id=None
        ).actualizar_precio(5.0)

        assert resultado is False
        sentencias = [str(llamada.args[0]) for llamada in cursor.execute.call_args_list]
        assert not any("UPDATE" in s for s in sentencias)
        db.commit.assert_not_called()

    @pytest.mark.parametrize(
        "precio",
        [
            pytest.param("", id="vacio"),
            pytest.param(None, id="none"),
            pytest.param("   ", id="solo-espacios"),
        ],
    )
    def test_precio_vacio_lanza_value_error(self, conexion_falsa, precio):
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="no puede estar vacío"):
            Inventario(id_inventario=ID_INVENTARIO).actualizar_precio(precio)

        cursor.execute.assert_not_called()
        db.commit.assert_not_called()

    @pytest.mark.parametrize(
        "precio",
        [
            pytest.param("abc", id="texto"),
            pytest.param([5], id="lista"),
            pytest.param({"precio": 5}, id="dict"),
            pytest.param(True, id="booleano-true"),
            pytest.param(False, id="booleano-false"),
            pytest.param(float("nan"), id="nan"),
            pytest.param(float("inf"), id="infinito"),
            pytest.param(float("-inf"), id="infinito-negativo"),
        ],
    )
    def test_precio_invalido_lanza_value_error(self, conexion_falsa, precio):
        """validar_decimal rechaza no-numéricos, booleanos, NaN e inf."""
        db, cursor = conexion_falsa

        with pytest.raises(
            ValueError,
            match="debe ser un número decimal válido",
        ):
            Inventario(id_inventario=ID_INVENTARIO).actualizar_precio(precio)

        cursor.execute.assert_not_called()
        db.commit.assert_not_called()

    @pytest.mark.parametrize(
        "precio",
        [
            pytest.param(0, id="cero"),
            pytest.param(-0.01, id="negativo"),
            pytest.param("-5", id="negativo-texto"),
            pytest.param("0.00", id="cero-texto"),
        ],
    )
    def test_precio_debe_ser_positivo(self, conexion_falsa, precio):
        """min 0.01: cero y negativos se rechazan con el mensaje del validador."""
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="debe ser mayor o igual a 0.01"):
            Inventario(id_inventario=ID_INVENTARIO).actualizar_precio(precio)

        cursor.execute.assert_not_called()
        db.commit.assert_not_called()

    def test_precio_fuera_de_rango_lanza_value_error(self, conexion_falsa):
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="debe ser menor o igual a 99999.99"):
            Inventario(id_inventario=ID_INVENTARIO).actualizar_precio(100000)

        cursor.execute.assert_not_called()
        db.commit.assert_not_called()

    @pytest.mark.parametrize(
        "id_inventario",
        [
            pytest.param("", id="vacio"),
            pytest.param(None, id="none"),
        ],
    )
    def test_id_requerido(self, conexion_falsa, id_inventario):
        db, cursor = conexion_falsa

        with pytest.raises(ValueError, match="ID del inventario es requerido"):
            Inventario(id_inventario=id_inventario).actualizar_precio(5.0)

        cursor.execute.assert_not_called()

    def test_conexion_caida(self, conexion_caída):
        with pytest.raises(
            RuntimeError, match="No se pudo conectar a la base de datos."
        ):
            Inventario(id_inventario=ID_INVENTARIO).actualizar_precio(5.0)

    def test_error_de_bd_hace_rollback_y_propaga(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.execute.side_effect = Exception("fallo simulado")

        with pytest.raises(Exception, match="fallo simulado"):
            Inventario(id_inventario=ID_INVENTARIO).actualizar_precio(5.0)

        db.rollback.assert_called_once()
        db.commit.assert_not_called()
        cierra_recursos(db, cursor)


class TestListarInventarioTaller:

    def test_con_datos_existentes(self, conexion_falsa):
        db, cursor = conexion_falsa
        filas = [
            {
                "ID_inventario": ID_INVENTARIO,
                "Nombre_producto": "Pantalla",
                "Existencia": 3,
            }
        ]
        cursor.fetchall.return_value = filas

        resultado = Inventario().listar_inventario_taller()

        assert resultado == filas
        assert "e.ID_categoria = 2" in ultima_sentencia(cursor)
        db.cursor.assert_called_once_with(dictionary=True)

    def test_sin_datos(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        assert Inventario().listar_inventario_taller() == []

    def test_conexion_caida(self, conexion_caída):
        assert Inventario().listar_inventario_taller() == []

    def test_cierra_cursor_y_conexion(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        Inventario().listar_inventario_taller()

        cierra_recursos(db, cursor)

    def test_no_modifica_la_bd(self, conexion_falsa):
        db, cursor = conexion_falsa
        cursor.fetchall.return_value = []

        Inventario().listar_inventario_taller()

        sin_sentencia(cursor, "INSERT")
        sin_sentencia(cursor, "UPDATE")
        sin_sentencia(cursor, "DELETE")
        db.commit.assert_not_called()
