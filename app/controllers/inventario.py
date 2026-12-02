import os
import uuid

from flask import Blueprint, jsonify, request, current_app, g
from werkzeug.utils import secure_filename

from decimal import Decimal, InvalidOperation

from app.models.inventario import Inventario
from app.utils.decorators import jwt_required, tiene_permiso
from app.utils.validators import normalizar_numero_decimal

inventario_blueprint = Blueprint("inventario", __name__)

ESTADOS_EXISTENCIA = ("activo", "inactivo", "oferta")


# ==================== LISTADOS ====================

@inventario_blueprint.route("/api/inventario", methods=["GET"])
@jwt_required
@tiene_permiso('Inventario', 'consultar')
def api_listar_inventario():
    """Listado de inventario (stock + modelo + marca + clase)"""
    modelo_buscar = request.args.get("modelo")
    
    if modelo_buscar is not None:
        modelo_buscar = str(modelo_buscar).strip()
        if modelo_buscar == "":
            modelo_buscar = None

    inv = Inventario()
    
    if modelo_buscar:
        inventario = inv.listar_inventario_por_modelo(nombre_modelo=modelo_buscar) or []
    else:
        inventario = inv.listar_inventario_general() or []
    
    for item in inventario:
        item["tipo"] = item.get("nombre_clase", "")
        item["N_marca"] = item.get("nombre_marca", "")
        item["N_modelo"] = item.get("nombre_producto", "")
        item["Existencia"] = item.get("existencia", 0)
        item["Costo_venta"] = item.get("costo_venta", 0)
        item["Estado_existencia"] = item.get("estado_existencia") or "activo"
        item["Foto_inventario"] = item.get("foto_inventario", "")
    
    return jsonify({"success": True, "inventario": inventario})


@inventario_blueprint.route("/api/inventario", methods=["PUT"])
@jwt_required
@tiene_permiso('Inventario', 'modificar')
def api_actualizar_existencia():
   
    datos = request.get_json(silent=True) or request.form
    id_limpio = str(datos.get("id_inventario") or "").strip()
    estado = datos.get("estado")

    if not id_limpio:
        return jsonify({"success": False, "error": "ID de inventario requerido."}), 400

    precio_venta = datos.get("precio_venta")
    if precio_venta is None or str(precio_venta).strip() == "":
        precio_venta = None

    try:
        usuario_id = g.user.get("id") if isinstance(g.user, dict) else getattr(g.user, "id")
        inv = Inventario(
            id_inventario=id_limpio,
            usuario_id=usuario_id,
        )
        actualizado = inv.cambiar_estado(estado)
        if precio_venta is not None:
            actualizado = actualizado and inv.actualizar_precio(precio_venta)
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except RuntimeError as e:
        return jsonify({"success": False, "error": str(e)}), 503
    except Exception:
        current_app.logger.exception("Error al actualizar la existencia")
        return jsonify({"success": False, "error": "Error al actualizar la existencia."}), 500

    if not actualizado:
        return jsonify({"success": False, "error": "No se encontró la existencia en el inventario."}), 404

    respuesta = {"success": True, "id_inventario": id_limpio, "estado": str(estado).strip().lower()}
    if precio_venta is not None:
        numero = normalizar_numero_decimal(precio_venta)
        respuesta["precio_venta"] = float(numero) if numero is not None else precio_venta
    return jsonify(respuesta), 200


@inventario_blueprint.route("/api/inventario/productos/bajo-stock", methods=["GET"])
@jwt_required
@tiene_permiso('Inventario', 'consultar')
def api_productos_bajo_stock():
    """Obtiene productos con stock bajo"""
    limite = request.args.get("limite", 10, type=int)
    inv = Inventario()
    productos = inv.listar_productos_bajo_stock(limite=limite)
    return jsonify({"success": True, "productos": productos})


@inventario_blueprint.route("/api/inventario/productos/sin-stock", methods=["GET"])
@jwt_required
@tiene_permiso('Inventario', 'consultar')
def api_productos_sin_stock():
    """Obtiene productos sin stock"""
    inv = Inventario()
    productos = inv.listar_productos_sin_stock()
    return jsonify({"success": True, "productos": productos})


# ==================== REPORTES ====================

@inventario_blueprint.route("/api/inventario/reportes", methods=["POST"])
@jwt_required
@tiene_permiso('Inventario', 'consultar')
def api_reportes_inventario():
    from datetime import datetime
    
    datos = request.get_json(silent=True) or {}
    
    filtros = {
        "tipo": datos.get("tipo"),
        "marca": datos.get("marca"),
        "stock_min": datos.get("stock_min"),
        "stock_max": datos.get("stock_max"),
        "q": str(datos.get("q") or "").strip(),
    }
    
    inv = Inventario()
    inventario = inv.listar_inventario_general() or []
    
    inventario_filtrado = []
    for item in inventario:
        if filtros["tipo"] and item.get("nombre_clase", "").lower() != filtros["tipo"].lower():
            continue
        
        if filtros["marca"] and item.get("nombre_marca", "").lower() != filtros["marca"].lower():
            continue
        
        if filtros["q"]:
            q_lower = filtros["q"].lower()
            nombre = item.get("nombre_producto", "").lower()
            marca = item.get("nombre_marca", "").lower()
            clase = item.get("nombre_clase", "").lower()
            if q_lower not in nombre and q_lower not in marca and q_lower not in clase:
                continue
        
        stock = item.get("existencia", 0)
        try:
            stock_min = int(filtros.get("stock_min")) if filtros.get("stock_min") is not None else None
            stock_max = int(filtros.get("stock_max")) if filtros.get("stock_max") is not None else None
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Los filtros de stock deben ser números."}), 400
        if stock_min is not None and stock < stock_min:
            continue
        if stock_max is not None and stock > stock_max:
            continue
        
        inventario_filtrado.append(item)
    
    clases_unicas = sorted(set(item.get("nombre_clase", "") for item in inventario if item.get("nombre_clase")))
    marcas_unicas = sorted(set(item.get("nombre_marca", "") for item in inventario if item.get("nombre_marca")))
    
    return jsonify({
        "success": True,
        "inventario": inventario_filtrado,
        "total": len(inventario_filtrado),
        "clases": clases_unicas,
        "marcas": marcas_unicas,
        "fecha_reporte": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })