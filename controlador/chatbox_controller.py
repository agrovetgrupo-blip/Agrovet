from flask import Blueprint, request, jsonify
from database import Database
import json
import logging
import traceback
import re
from datetime import date, timedelta, datetime
from controlador.ai_helper import generar_respuesta_abierta
from controlador.mail_helper import enviar_correo_chat

logger = logging.getLogger(__name__)

chatbox_bp = Blueprint('chatbox', __name__, url_prefix='/api/chat')

def obtener_usuario_actual():
    return 1


@chatbox_bp.route('/send', methods=['POST'])
def enviar_mensaje():
    try:
        data = request.get_json() or {}
        payload = data.get('payload')
        texto = (data.get('text') or '').strip()
        if not payload and not texto:
            return jsonify({
                'mensaje': 'Escribe una pregunta abierta o selecciona una opción del menú para que el asistente pueda ayudarte.',
                'botones': [{'label': 'Limpiar chat', 'payload': 'limpiar_chat_sesion'}],
                'solicitar_texto': False
            }), 400

        usuario_id = obtener_usuario_actual()
        db = Database()

        sesion = db.fetch_one(
            "SELECT id, estado_actual FROM chat_sesiones WHERE usuario_id = %s ORDER BY id DESC LIMIT 1",
            (usuario_id,)
        )

        if not sesion:
            estado_actual = 'menu_principal' if payload else 'chat_abierto'
            session_id = db.execute(
                "INSERT INTO chat_sesiones (usuario_id, session_token, estado_actual) VALUES (%s, %s, %s)",
                (usuario_id, f"chat_{usuario_id}_{datetime.now().timestamp()}", estado_actual),
                return_lastrowid=True
            )
        else:
            session_id = sesion['id']
            estado_actual = sesion['estado_actual']

        texto_lower = texto.lower().strip()
        if payload:
            respuesta = procesar_payload(payload, estado_actual, db, usuario_id)
            usuario_entrada = payload
        elif texto_lower.startswith('ai -') or texto_lower.startswith('ia -'):
            respuesta = procesar_mensaje_abierto(texto, db, usuario_id)
            usuario_entrada = texto
        elif estado_actual == 'chat_abierto' or estado_actual.startswith('menu_'):
            respuesta = procesar_mensaje_abierto(texto, db, usuario_id)
            usuario_entrada = texto
        else:
            respuesta = procesar_payload(texto, estado_actual, db, usuario_id)
            usuario_entrada = texto

        respuesta['botones'] = asegurar_boton_menu_principal(respuesta.get('botones', []))

        db.execute(
            """INSERT INTO chat_logs (session_id, usuario_payload, bot_respuesta, botones_json) 
               VALUES (%s, %s, %s, %s)""",
            (session_id, usuario_entrada, respuesta.get('mensaje', ''), json.dumps(respuesta.get('botones', [])))
        )

        db.execute(
            "UPDATE chat_sesiones SET estado_actual = %s, ultima_interaccion = NOW() WHERE id = %s",
            (respuesta.get('nuevo_estado', 'chat_abierto' if not payload else respuesta.get('nuevo_estado', estado_actual)), session_id)
        )

        return jsonify(respuesta)

    except Exception as e:
        logger.error(f"Error en chat: {e}")
        logger.error(traceback.format_exc())
        return jsonify({
            'mensaje': f'Error: {str(e)}',
            'botones': [{'label': 'Limpiar chat', 'payload': 'limpiar_chat_sesion'}],
            'solicitar_texto': False
        }), 500


def interpretar_intencion_bd(texto):
    texto = texto.lower()

    if any(k in texto for k in [
        'crear venta', 'nueva venta', 'registrar venta', 'venta nueva', 'realizar venta'
    ]):
        return 'crear_venta'

    if any(k in texto for k in [
        'abono', 'pago credito', 'pagar credito', 'pagar deuda', 'realizar abono', 'abonar credito'
    ]):
        return 'abonar_credito'

    if any(k in texto for k in [
        'recomendacion', 'recomendaciones', 'productos a reponer', 'reponer productos', 'sugerencia', 'reponer stock'
    ]):
        return 'recomendaciones'

    if any(k in texto for k in [
        'enviar informe', 'mandar informe', 'email reporte', 'enviar reporte', 'enviar resumen'
    ]):
        return 'enviar_informe_email'

    if any(k in texto for k in [
        'exportar csv', 'descargar csv', 'exportar reporte', 'descargar informe', 'csv'
    ]):
        return 'exportar_csv'

    if any(k in texto for k in [
        'modo experto', 'asistente experto', 'ayudame', 'quiero ayuda'
    ]):
        return 'modo_experto'

    if any(k in texto for k in [
        'cuanta gente', 'personas han comprado', 'comprado hoy', 'quien ha comprado', 'clientes han comprado'
    ]):
        return 'ventas_hoy'

    if any(k in texto for k in [
        'ventas hoy', 'total hoy', 'monto hoy', 'cuanto se vendio', 'cuanto se vendió'
    ]):
        return 'ventas_hoy'

    if any(k in texto for k in [
        'ventas ayer', 'vendido ayer', 'ayer vendimos'
    ]):
        return 'ventas_ayer'

    if any(k in texto for k in [
        'ultimas ventas', 'ventas recientes', 'ventas del dia', 'ventas del día'
    ]):
        return 'ultimas_ventas'

    if any(k in texto for k in [
        'stock bajo', 'productos con stock bajo', 'inventario bajo', 'bajo stock', 'poquito stock'
    ]):
        return 'ver_stock_bajo'

    if any(k in texto for k in [
        'clientes con credito', 'clientes con crédito', 'creditos pendientes', 'deuda', 'deuda de clientes'
    ]):
        return 'clientes_creditos'

    if any(k in texto for k in [
        'reporte caja', 'caja hoy', 'saldo caja', 'caja'
    ]):
        return 'reporte_caja'

    if any(k in texto for k in [
        'buscar producto', 'producto por nombre', 'producto por categoria', 'categoria', 'listar productos', 'stock', 'inventario'
    ]):
        return 'menu_productos'

    if any(k in texto for k in [
        'buscar cliente', 'cedula', 'clientes registrados', 'clientes con', 'cliente pendiente', 'cliente nuevo', 'clientes con crédito'
    ]):
        return 'menu_clientes'

    if any(k in texto for k in [
        'usuarios', 'lista de usuarios', 'listar usuarios', 'ver usuarios'
    ]):
        return 'menu_clientes'

    return None


def generar_recomendaciones(db):
    recomendaciones = []
    try:
        stock_bajo = db.fetch_all(
            "SELECT nombre, cantidad FROM productos WHERE cantidad < 8 ORDER BY cantidad ASC LIMIT 10"
        )
        if stock_bajo:
            recomendaciones.append("Productos con stock crítico:")
            for p in stock_bajo:
                recomendaciones.append(f"• {p['nombre']}: {p['cantidad']} unidades")
        else:
            recomendaciones.append("✅ No hay productos con stock crítico en este momento.")

        creditos_vencidos = db.fetch_scalar(
            "SELECT COUNT(*) FROM creditos WHERE estado = 'vencido'"
        ) or 0
        if creditos_vencidos > 0:
            recomendaciones.append(f"⚠️ Hay {creditos_vencidos} créditos vencidos. Verifique cobros.")
        else:
            recomendaciones.append("✅ No hay créditos vencidos registrados.")

        ventas_ayer = db.fetch_scalar(
            "SELECT COALESCE(SUM(total), 0) FROM ventas WHERE fecha_dia = DATE_SUB(CURDATE(), INTERVAL 1 DAY)"
        ) or 0
        if float(ventas_ayer) < 200000:
            recomendaciones.append("💡 Ventas de ayer fueron bajas. Considere promociones o recordatorios a clientes.")

    except Exception as e:
        logger.error(f"Error generando recomendaciones: {e}")
        recomendaciones.append(f"❌ No se pudieron generar recomendaciones: {str(e)}")

    return '<br>'.join(recomendaciones)


def generar_resumen_informe(db):
    try:
        hoy = date.today()
        ventas_hoy = db.fetch_scalar("SELECT COALESCE(SUM(total),0) FROM ventas WHERE fecha_dia = %s", (hoy,)) or 0
        abonos_hoy = db.fetch_scalar("SELECT COALESCE(SUM(monto),0) FROM abonos WHERE DATE(fecha) = CURDATE()") or 0
        stock_menor_5 = db.fetch_scalar("SELECT COUNT(*) FROM productos WHERE cantidad < 5") or 0
        creditos_pendientes = db.fetch_scalar("SELECT COALESCE(SUM(saldo_pendiente),0) FROM creditos WHERE estado IN ('pendiente','vencido')") or 0

        texto = f"Informe rápido AgroVet:\n"
        texto += f"- Ventas hoy: ${float(ventas_hoy):,.0f}\n"
        texto += f"- Abonos hoy: ${float(abonos_hoy):,.0f}\n"
        texto += f"- Productos con stock bajo: {stock_menor_5}\n"
        texto += f"- Cartera por cobrar: ${float(creditos_pendientes):,.0f}\n"
        return texto
    except Exception as e:
        logger.error(f"Error generando resumen informe: {e}")
        return f"No se pudo generar el informe: {str(e)}"


def es_email_valido(email):
    return '@' in email and '.' in email


def asegurar_boton_menu_principal(botones):
    if botones is None:
        botones = []
    if not any(b.get('payload') == 'menu_principal' for b in botones):
        botones.append({'label': 'Menú principal', 'payload': 'menu_principal'})
    return botones


def construir_contexto_bd(texto, db):
    texto_lower = texto.lower()
    contexto = []

    try:
        if any(k in texto_lower for k in ['categoría', 'categoria', 'categorias', 'categorías', 'agronom']):
            if 'agronom' in texto_lower:
                categorias = db.fetch_all(
                    "SELECT DISTINCT categoria FROM productos WHERE categoria LIKE %s AND categoria IS NOT NULL AND categoria <> '' ORDER BY categoria",
                    ("%agron%",)
                )
            else:
                categorias = db.fetch_all(
                    "SELECT DISTINCT categoria FROM productos WHERE categoria IS NOT NULL AND categoria <> '' ORDER BY categoria"
                )
            if categorias:
                lista = ', '.join([c['categoria'] for c in categorias if c.get('categoria')])
                contexto.append(f"Categorías de productos registradas: {lista}.")

        if any(k in texto_lower for k in ['producto', 'productos']):
            if any(k in texto_lower for k in ['cuantos', 'cantidad total', 'total de productos', 'número de productos', 'numero de productos']):
                total = db.fetch_scalar("SELECT COUNT(*) FROM productos") or 0
                contexto.append(f"Total de productos registrados en la base de datos: {total}.")
            elif any(k in texto_lower for k in ['stock', 'inventario', 'cantidad disponible', 'disponible']):
                stock_total = db.fetch_scalar("SELECT COALESCE(SUM(cantidad),0) FROM productos") or 0
                contexto.append(f"Stock total disponible en productos: {stock_total} unidades.")

        if any(k in texto_lower for k in ['stock bajo', 'stock crítico', 'bajo stock', 'inventario bajo']):
            bajo = db.fetch_all(
                "SELECT nombre, cantidad FROM productos WHERE cantidad < 5 ORDER BY cantidad ASC LIMIT 10"
            )
            if bajo:
                lista = '; '.join([f"{p['nombre']} ({p['cantidad']} uds)" for p in bajo])
                contexto.append(f"Productos con stock crítico: {lista}.")

        if any(k in texto_lower for k in ['cliente', 'clientes']):
            total_clientes = db.fetch_scalar("SELECT COUNT(*) FROM cliente") or 0
            contexto.append(f"Total de clientes registrados: {total_clientes}.")

        if any(k in texto_lower for k in ['proveedor', 'proveedores']):
            total_proveedores = db.fetch_scalar("SELECT COUNT(*) FROM proveedor") or 0
            contexto.append(f"Total de proveedores registrados: {total_proveedores}.")

        if any(k in texto_lower for k in ['venta', 'ventas', 'facturación', 'facturas']):
            ventas_hoy = db.fetch_scalar("SELECT COALESCE(SUM(total),0) FROM ventas WHERE fecha_dia = CURDATE()") or 0
            contexto.append(f"Ventas del día actual en el sistema: ${float(ventas_hoy):,.0f}.")
    except Exception as e:
        logger.error(f"Error construyendo contexto BD: {e}")

    return '\n'.join(contexto) if contexto else None


def procesar_mensaje_abierto(texto, db, usuario_id):
    if texto in ('menu_principal', 'limpiar_chat_sesion'):
        return {
            'mensaje': (
                'Este chat es híbrido: puedes usar las opciones predefinidas o hacer preguntas libres. '
                'Para acciones CRUD o consultas directas de base de datos, selecciona un módulo o haz una pregunta clara.'
            ),
            'botones': [{'label': 'Limpiar chat', 'payload': 'limpiar_chat_sesion'}],
            'nuevo_estado': 'chat_abierto',
            'solicitar_texto': False
        }

    texto_strip = texto.strip()
    texto_lower = texto_strip.lower()
    if re.match(r'^(ai|ia)\s*-\s*', texto_lower):
        query_ia = re.sub(r'^(ai|ia)\s*-\s*', '', texto_strip, flags=re.IGNORECASE).strip()
        if not query_ia:
            return {
                'mensaje': 'Escribe tu pregunta después del prefijo "AI -" o "IA -" para que la IA pueda responder.',
                'botones': [{'label': 'Limpiar chat', 'payload': 'limpiar_chat_sesion'}],
                'nuevo_estado': 'chat_abierto',
                'solicitar_texto': False
            }

        contexto_db = construir_contexto_bd(query_ia, db)
        respuesta_ia, info_tokens = generar_respuesta_abierta(query_ia, contexto_db)
        texto_final = respuesta_ia
        if info_tokens:
            texto_final += f"\n\n---\n{info_tokens}"

        return {
            'mensaje': texto_final,
            'botones': [{'label': 'Limpiar chat', 'payload': 'limpiar_chat_sesion'}],
            'nuevo_estado': 'chat_abierto',
            'solicitar_texto': False
        }

    intent_payload = interpretar_intencion_bd(texto)
    if intent_payload:
        return procesar_payload(intent_payload, 'menu_principal', db, usuario_id)

    return {
        'mensaje': (
            'Para usar la IA debes escribir el texto con el prefijo "AI -" o "IA -". '
            'Si quieres realizar una búsqueda o un registro, usa el menú o el formato indicado.'
        ),
        'botones': [{'label': 'Menú principal', 'payload': 'menu_principal'}],
        'nuevo_estado': 'chat_abierto',
        'solicitar_texto': False
    }


@chatbox_bp.route('/limpiar_sesion', methods=['POST'])
def limpiar_sesion():
    try:
        usuario_id = obtener_usuario_actual()
        db = Database()
        # Primero eliminar logs, luego sesiones (ON DELETE CASCADE lo haría automático)
        db.execute(
            "DELETE FROM chat_logs WHERE session_id IN (SELECT id FROM chat_sesiones WHERE usuario_id = %s)",
            (usuario_id,)
        )
        db.execute(
            "DELETE FROM chat_sesiones WHERE usuario_id = %s",
            (usuario_id,)
        )
        return jsonify({'success': True})
    except Exception as e:
        logger.error(f"Error limpiando sesión: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


def formatear_tabla(datos, columnas, titulo):
    if not datos:
        return "No se encontraron resultados."
    
    html = f"<b>{titulo}</b><br><br>"
    html += '<table style="width:100%; border-collapse: collapse;">'
    html += '<tr style="background-color: #1F8A86; color: white;">'
    for col in columnas:
        html += f'<th style="padding: 8px; text-align: left;">{col}</th>'
    html += '</tr>'
    
    for fila in datos:
        html += '<tr>'
        for col in columnas:
            # Buscar la clave en el diccionario
            clave = col.lower().replace(' ', '_')
            valor = fila.get(clave, fila.get(col, 'N/A'))
            if valor is None:
                valor = 'N/A'
            if isinstance(valor, float) or (isinstance(valor, str) and valor.replace('.', '').isdigit() and 'precio' in clave):
                try:
                    valor = f"${float(valor):,.0f}"
                except:
                    pass
            elif isinstance(valor, int) and ('precio' in clave or 'total' in clave or 'monto' in clave or 'saldo' in clave):
                valor = f"${valor:,.0f}"
            elif isinstance(valor, date):
                valor = valor.strftime('%d/%m/%Y')
            elif isinstance(valor, str) and len(valor) > 25:
                valor = valor[:22] + "..."
            html += f'<td style="padding: 6px 8px; border-bottom: 1px solid #ecf0f1;">{valor}</td>'
        html += '</tr>'
    
    html += '</table>'
    return html


def procesar_payload(payload, estado_actual, db, usuario_id):
    
    # ========== MENU PRINCIPAL ==========
    if payload == 'menu_principal':
        return {
            'mensaje': '🤖 <b>SISTEMA DE GESTION AGROVET</b>\n\nSeleccione una opcion:',
            'botones': [
                {'label': '📦 Productos', 'payload': 'menu_productos'},
                {'label': '👥 Clientes', 'payload': 'menu_clientes'},
                {'label': '💰 Ventas', 'payload': 'menu_ventas'},
                {'label': '📝 Creditos', 'payload': 'menu_creditos'},
                {'label': '📊 Reporte Caja', 'payload': 'reporte_caja'},
                {'label': '💡 Recomendaciones', 'payload': 'recomendaciones'},
                {'label': '📩 Enviar informe por email', 'payload': 'enviar_informe_email'},
                {'label': '⚠️ Alertas', 'payload': 'alertas'},
                {'label': '🗑️ Limpiar Chat', 'payload': 'limpiar_chat_sesion'}
            ],
            'nuevo_estado': 'menu_principal'
        }
    
    # ========== LIMPIAR CHAT ==========
    if payload == 'limpiar_chat_sesion':
        try:
            db.execute(
                "DELETE FROM chat_logs WHERE session_id IN (SELECT id FROM chat_sesiones WHERE usuario_id = %s)",
                (usuario_id,)
            )
            db.execute(
                "DELETE FROM chat_sesiones WHERE usuario_id = %s",
                (usuario_id,)
            )
            return {
                'mensaje': '✅ Historial de chat limpiado correctamente.',
                'botones': [{'label': 'Menu principal', 'payload': 'menu_principal'}],
                'nuevo_estado': 'menu_principal'
            }
        except Exception as e:
            return {
                'mensaje': f'❌ Error al limpiar: {str(e)}',
                'botones': [{'label': 'Volver', 'payload': 'menu_principal'}],
                'nuevo_estado': 'menu_principal'
            }
    
    # ========== MENU PRODUCTOS ==========
    if payload == 'menu_productos':
        return {
            'mensaje': '📦 <b>MODULO DE PRODUCTOS</b>\n\nSeleccione una opcion:',
            'botones': [
                {'label': '🔍 Buscar por nombre', 'payload': 'buscar_producto_nombre'},
                {'label': '📂 Buscar por categoria', 'payload': 'buscar_producto_categoria'},
                {'label': '⚠️ Ver stock bajo', 'payload': 'ver_stock_bajo'},
                {'label': '📋 Listar productos', 'payload': 'listar_todos_productos'},
                {'label': '➕ Crear producto', 'payload': 'crear_producto'},
                {'label': '✏️ Editar producto', 'payload': 'editar_producto'},
                {'label': '🗑️ Eliminar producto', 'payload': 'eliminar_producto'},
                {'label': '⬅️ Volver', 'payload': 'menu_principal'}
            ],
            'nuevo_estado': 'menu_productos'
        }
    
    # ========== BUSCAR PRODUCTO POR NOMBRE ==========
    if payload == 'buscar_producto_nombre':
        return {
            'mensaje': '🔍 <b>BUSCAR PRODUCTO POR NOMBRE</b>\n\nEscriba el nombre del producto:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_productos'}],
            'nuevo_estado': 'buscando_producto_por_nombre',
            'solicitar_texto': True,
            'texto_instruccion': 'Nombre del producto:'
        }
    
    if estado_actual == 'buscando_producto_por_nombre' and not payload.startswith('menu_'):
        nombre_busqueda = payload
        try:
            productos = db.fetch_all(
                """SELECT id, nombre, categoria, cantidad, precio_venta, presentacion
                   FROM productos 
                   WHERE nombre LIKE %s 
                   ORDER BY nombre 
                   LIMIT 20""",
                (f"%{nombre_busqueda}%",)
            )
            
            if productos:
                # Convertir datos para la tabla
                datos_tabla = []
                for p in productos:
                    datos_tabla.append({
                        'id': p['id'],
                        'nombre': p['nombre'],
                        'categoria': p['categoria'],
                        'stock': p['cantidad'],
                        'precio': p['precio_venta']
                    })
                texto = formatear_tabla(datos_tabla, ['ID', 'Nombre', 'Categoria', 'Stock', 'Precio'], f"Resultados para '{nombre_busqueda}'")
            else:
                texto = f"No se encontraron productos con '{nombre_busqueda}'"
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Nueva busqueda', 'payload': 'buscar_producto_nombre'},
                {'label': 'Volver', 'payload': 'menu_productos'}
            ],
            'nuevo_estado': 'menu_productos'
        }
    
    # ========== BUSCAR PRODUCTO POR CATEGORIA ==========
    if payload == 'buscar_producto_categoria':
        return {
            'mensaje': '📂 <b>BUSCAR POR CATEGORIA</b>\n\nEscriba la categoria:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_productos'}],
            'nuevo_estado': 'buscando_producto_por_categoria',
            'solicitar_texto': True,
            'texto_instruccion': 'Categoria:'
        }
    
    if estado_actual == 'buscando_producto_por_categoria' and not payload.startswith('menu_'):
        categoria = payload
        try:
            productos = db.fetch_all(
                """SELECT id, nombre, categoria, cantidad, precio_venta
                   FROM productos 
                   WHERE categoria LIKE %s 
                   ORDER BY nombre 
                   LIMIT 20""",
                (f"%{categoria}%",)
            )
            
            if productos:
                datos_tabla = []
                for p in productos:
                    datos_tabla.append({
                        'id': p['id'],
                        'nombre': p['nombre'],
                        'categoria': p['categoria'],
                        'stock': p['cantidad'],
                        'precio': p['precio_venta']
                    })
                texto = formatear_tabla(datos_tabla, ['ID', 'Nombre', 'Categoria', 'Stock', 'Precio'], f"Productos en categoria '{categoria}'")
            else:
                texto = f"No hay productos en categoria '{categoria}'"
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Otra categoria', 'payload': 'buscar_producto_categoria'},
                {'label': 'Volver', 'payload': 'menu_productos'}
            ],
            'nuevo_estado': 'menu_productos'
        }
    
    # ========== VER STOCK BAJO ==========
    if payload == 'ver_stock_bajo':
        try:
            productos = db.fetch_all(
                """SELECT id, nombre, categoria, cantidad, precio_venta
                   FROM productos 
                   WHERE cantidad < 5 
                   ORDER BY cantidad ASC 
                   LIMIT 30"""
            )
            
            if productos:
                datos_tabla = []
                for p in productos:
                    datos_tabla.append({
                        'id': p['id'],
                        'nombre': p['nombre'],
                        'categoria': p['categoria'],
                        'stock': p['cantidad'],
                        'precio': p['precio_venta']
                    })
                texto = formatear_tabla(datos_tabla, ['ID', 'Nombre', 'Categoria', 'Stock', 'Precio'], "⚠️ PRODUCTOS CON STOCK BAJO (menos de 5 unidades)")
            else:
                texto = "✅ No hay productos con stock bajo."
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Volver', 'payload': 'menu_productos'}
            ],
            'nuevo_estado': 'menu_productos'
        }
    
    # ========== LISTAR TODOS LOS PRODUCTOS ==========
    if payload == 'listar_todos_productos':
        try:
            productos = db.fetch_all(
                """SELECT id, nombre, categoria, cantidad, precio_venta
                   FROM productos 
                   ORDER BY nombre 
                   LIMIT 50"""
            )
            
            if productos:
                datos_tabla = []
                for p in productos:
                    datos_tabla.append({
                        'id': p['id'],
                        'nombre': p['nombre'],
                        'categoria': p['categoria'],
                        'stock': p['cantidad'],
                        'precio': p['precio_venta']
                    })
                texto = formatear_tabla(datos_tabla, ['ID', 'Nombre', 'Categoria', 'Stock', 'Precio'], "📋 LISTA DE PRODUCTOS")
                if len(productos) == 50:
                    texto += "<br><br>*Mostrando primeros 50 productos.*"
            else:
                texto = "No hay productos registrados."
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Buscar', 'payload': 'buscar_producto_nombre'},
                {'label': 'Volver', 'payload': 'menu_productos'}
            ],
            'nuevo_estado': 'menu_productos'
        }
    
    # ========== CREAR PRODUCTO ==========
    if payload == 'crear_producto':
        return {
            'mensaje': '➕ <b>CREAR PRODUCTO</b>\n\nFormato: nombre|categoria|precio_venta|precio_costo|cantidad|presentacion\n\nEjemplo: Vacuna X|Medicina|25000|18000|50|Frasco 10ml',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_productos'}],
            'nuevo_estado': 'creando_producto',
            'solicitar_texto': True,
            'texto_instruccion': 'Datos del producto:'
        }
    
    if estado_actual == 'creando_producto' and not payload.startswith('menu_'):
        partes = payload.split('|')
        if len(partes) >= 5:
            try:
                nombre = partes[0].strip()
                categoria = partes[1].strip() if len(partes) > 1 else ''
                precio_venta = float(partes[2].strip())
                precio_costo = float(partes[3].strip())
                cantidad = int(partes[4].strip())
                presentacion = partes[5].strip() if len(partes) > 5 else ''
                
                db.execute(
                    """INSERT INTO productos (nombre, categoria, precio_venta, precio_costo, cantidad, presentacion) 
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (nombre, categoria, precio_venta, precio_costo, cantidad, presentacion)
                )
                texto = f"✅ Producto creado:\n📦 {nombre}\n💰 ${precio_venta:,.0f}\n📊 Stock: {cantidad}"
            except Exception as e:
                texto = f"❌ Error: {str(e)}"
        else:
            texto = "❌ Formato incorrecto. Use: nombre|categoria|precio|precio_costo|cantidad|presentacion"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Crear otro', 'payload': 'crear_producto'},
                {'label': 'Volver', 'payload': 'menu_productos'}
            ],
            'nuevo_estado': 'menu_productos'
        }
    
    # ========== EDITAR PRODUCTO ==========
    if payload == 'editar_producto':
        return {
            'mensaje': '✏️ <b>EDITAR PRODUCTO</b>\n\nEscriba el ID del producto a editar:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_productos'}],
            'nuevo_estado': 'buscando_producto_para_editar',
            'solicitar_texto': True,
            'texto_instruccion': 'ID del producto:'
        }
    
    if estado_actual == 'buscando_producto_para_editar' and not payload.startswith('menu_'):
        try:
            producto_id = int(payload.strip())
            producto = db.fetch_one("SELECT id, nombre, categoria, precio_venta, precio_costo, cantidad, presentacion FROM productos WHERE id = %s", (producto_id,))
            
            if producto:
                return {
                    'mensaje': f"✏️ Editando producto ID: {producto_id}\n\nDatos actuales:\n📦 {producto['nombre']}\n📂 {producto['categoria']}\n💰 ${float(producto['precio_venta']):,.0f}\n💵 Costo: ${float(producto['precio_costo']):,.0f}\n📊 Stock: {producto['cantidad']}\n📦 Presentacion: {producto['presentacion'] or 'N/A'}\n\nIngrese nuevos datos:\nnombre|categoria|precio_venta|precio_costo|cantidad|presentacion",
                    'botones': [{'label': 'Cancelar', 'payload': 'menu_productos'}],
                    'nuevo_estado': f'editando_producto_{producto_id}',
                    'solicitar_texto': True,
                    'texto_instruccion': 'Nuevos datos:'
                }
            else:
                return {
                    'mensaje': f"No se encontro producto con ID {producto_id}",
                    'botones': [{'label': 'Intentar de nuevo', 'payload': 'editar_producto'}, {'label': 'Volver', 'payload': 'menu_productos'}],
                    'nuevo_estado': 'menu_productos'
                }
        except:
            return {
                'mensaje': "Debe ingresar un ID numerico valido",
                'botones': [{'label': 'Intentar de nuevo', 'payload': 'editar_producto'}, {'label': 'Volver', 'payload': 'menu_productos'}],
                'nuevo_estado': 'menu_productos'
            }
    
    if estado_actual.startswith('editando_producto_'):
        producto_id = int(estado_actual.split('_')[-1])
        partes = payload.split('|')
        if len(partes) >= 5:
            try:
                nombre = partes[0].strip()
                categoria = partes[1].strip() if len(partes) > 1 else ''
                precio_venta = float(partes[2].strip())
                precio_costo = float(partes[3].strip())
                cantidad = int(partes[4].strip())
                presentacion = partes[5].strip() if len(partes) > 5 else ''
                
                db.execute(
                    "UPDATE productos SET nombre=%s, categoria=%s, precio_venta=%s, precio_costo=%s, cantidad=%s, presentacion=%s WHERE id=%s",
                    (nombre, categoria, precio_venta, precio_costo, cantidad, presentacion, producto_id)
                )
                texto = f"✅ Producto actualizado:\n📦 {nombre}\n💰 ${precio_venta:,.0f}\n📊 Stock: {cantidad}"
            except Exception as e:
                texto = f"❌ Error: {str(e)}"
        else:
            texto = "❌ Formato incorrecto"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Editar otro', 'payload': 'editar_producto'},
                {'label': 'Volver', 'payload': 'menu_productos'}
            ],
            'nuevo_estado': 'menu_productos'
        }
    
    # ========== ELIMINAR PRODUCTO ==========
    if payload == 'eliminar_producto':
        return {
            'mensaje': '🗑️ <b>ELIMINAR PRODUCTO</b>\n\n⚠️ Escriba el ID del producto a eliminar:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_productos'}],
            'nuevo_estado': 'buscando_producto_para_eliminar',
            'solicitar_texto': True,
            'texto_instruccion': 'ID del producto:'
        }
    
    if estado_actual == 'buscando_producto_para_eliminar' and not payload.startswith('menu_'):
        try:
            producto_id = int(payload.strip())
            producto = db.fetch_one("SELECT id, nombre FROM productos WHERE id = %s", (producto_id,))
            
            if producto:
                return {
                    'mensaje': f"⚠️ ¿Eliminar producto?\n\nID: {producto_id}\nNombre: {producto['nombre']}\n\nEscriba CONFIRMAR para eliminar:",
                    'botones': [{'label': 'Cancelar', 'payload': 'menu_productos'}],
                    'nuevo_estado': f'confirmando_eliminar_producto_{producto_id}',
                    'solicitar_texto': True,
                    'texto_instruccion': 'Escriba CONFIRMAR:'
                }
            else:
                return {
                    'mensaje': f"No se encontro producto con ID {producto_id}",
                    'botones': [{'label': 'Intentar de nuevo', 'payload': 'eliminar_producto'}, {'label': 'Volver', 'payload': 'menu_productos'}],
                    'nuevo_estado': 'menu_productos'
                }
        except:
            return {
                'mensaje': "Debe ingresar un ID numerico valido",
                'botones': [{'label': 'Intentar de nuevo', 'payload': 'eliminar_producto'}, {'label': 'Volver', 'payload': 'menu_productos'}],
                'nuevo_estado': 'menu_productos'
            }
    
    if estado_actual.startswith('confirmando_eliminar_producto_'):
        if payload.strip().upper() == 'CONFIRMAR':
            producto_id = int(estado_actual.split('_')[-1])
            try:
                db.execute("DELETE FROM productos WHERE id = %s", (producto_id,))
                texto = "✅ Producto eliminado correctamente"
            except Exception as e:
                texto = f"❌ Error: {str(e)}"
        else:
            texto = "❌ Eliminacion cancelada"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Eliminar otro', 'payload': 'eliminar_producto'},
                {'label': 'Volver', 'payload': 'menu_productos'}
            ],
            'nuevo_estado': 'menu_productos'
        }
    
    # ========== MENU CLIENTES ==========
    if payload == 'menu_clientes':
        return {
            'mensaje': '👥 <b>MODULO DE CLIENTES</b>\n\nSeleccione una opcion:',
            'botones': [
                {'label': '🔍 Buscar por cedula', 'payload': 'buscar_cliente_cedula'},
                {'label': '🔍 Buscar por nombre', 'payload': 'buscar_cliente_nombre'},
                {'label': '📋 Listar clientes', 'payload': 'listar_todos_clientes'},
                {'label': '💰 Clientes con creditos', 'payload': 'clientes_creditos'},
                {'label': '➕ Crear cliente', 'payload': 'crear_cliente'},
                {'label': '✏️ Editar cliente', 'payload': 'editar_cliente'},
                {'label': '🗑️ Eliminar cliente', 'payload': 'eliminar_cliente'},
                {'label': '⬅️ Volver', 'payload': 'menu_principal'}
            ],
            'nuevo_estado': 'menu_clientes'
        }
    
    # ========== BUSCAR CLIENTE POR CEDULA ==========
    if payload == 'buscar_cliente_cedula':
        return {
            'mensaje': '🔍 <b>BUSCAR CLIENTE POR CEDULA</b>\n\nEscriba la cedula:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_clientes'}],
            'nuevo_estado': 'buscando_cliente_por_cedula',
            'solicitar_texto': True,
            'texto_instruccion': 'Cedula:'
        }
    
    if estado_actual == 'buscando_cliente_por_cedula' and not payload.startswith('menu_'):
        cedula = payload
        try:
            cliente = db.fetch_one(
                "SELECT cedula, nombre, telefono, correo, direccion FROM cliente WHERE cedula = %s",
                (cedula,)
            )
            
            if cliente:
                datos_tabla = [{
                    'cedula': cliente['cedula'],
                    'nombre': cliente['nombre'],
                    'telefono': cliente['telefono'] or 'N/A',
                    'correo': cliente['correo'] or 'N/A',
                    'direccion': cliente['direccion'] or 'N/A'
                }]
                texto = formatear_tabla(datos_tabla, ['Cedula', 'Nombre', 'Telefono', 'Correo', 'Direccion'], "Datos del cliente")
            else:
                texto = f"No se encontro cliente con cedula {cedula}"
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Buscar otro', 'payload': 'buscar_cliente_cedula'},
                {'label': 'Volver', 'payload': 'menu_clientes'}
            ],
            'nuevo_estado': 'menu_clientes'
        }
    
    # ========== BUSCAR CLIENTE POR NOMBRE ==========
    if payload == 'buscar_cliente_nombre':
        return {
            'mensaje': '🔍 <b>BUSCAR CLIENTE POR NOMBRE</b>\n\nEscriba el nombre:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_clientes'}],
            'nuevo_estado': 'buscando_cliente_por_nombre',
            'solicitar_texto': True,
            'texto_instruccion': 'Nombre:'
        }
    
    if estado_actual == 'buscando_cliente_por_nombre' and not payload.startswith('menu_'):
        nombre = payload
        try:
            clientes = db.fetch_all(
                "SELECT cedula, nombre, telefono FROM cliente WHERE nombre LIKE %s LIMIT 20",
                (f"%{nombre}%",)
            )
            
            if clientes:
                datos_tabla = []
                for c in clientes:
                    datos_tabla.append({
                        'cedula': c['cedula'],
                        'nombre': c['nombre'],
                        'telefono': c['telefono'] or 'N/A'
                    })
                texto = formatear_tabla(datos_tabla, ['Cedula', 'Nombre', 'Telefono'], f"Resultados para '{nombre}'")
            else:
                texto = f"No se encontraron clientes con '{nombre}'"
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Buscar otro', 'payload': 'buscar_cliente_nombre'},
                {'label': 'Volver', 'payload': 'menu_clientes'}
            ],
            'nuevo_estado': 'menu_clientes'
        }
    
    # ========== LISTAR TODOS LOS CLIENTES ==========
    if payload == 'listar_todos_clientes':
        try:
            clientes = db.fetch_all(
                "SELECT cedula, nombre, telefono FROM cliente ORDER BY nombre LIMIT 30"
            )
            
            if clientes:
                datos_tabla = []
                for c in clientes:
                    datos_tabla.append({
                        'cedula': c['cedula'],
                        'nombre': c['nombre'],
                        'telefono': c['telefono'] or 'N/A'
                    })
                texto = formatear_tabla(datos_tabla, ['Cedula', 'Nombre', 'Telefono'], "📋 LISTA DE CLIENTES")
                if len(clientes) == 30:
                    texto += "<br><br>*Mostrando primeros 30 clientes.*"
            else:
                texto = "No hay clientes registrados."
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Buscar', 'payload': 'buscar_cliente_cedula'},
                {'label': 'Volver', 'payload': 'menu_clientes'}
            ],
            'nuevo_estado': 'menu_clientes'
        }
    
    # ========== CLIENTES CON CREDITOS (CORREGIDO) ==========
    if payload == 'clientes_creditos':
        try:
            creditos = db.fetch_all(
                """SELECT c.cliente_cedula as cedula, cl.nombre, 
                          SUM(c.saldo_pendiente) as deuda,
                          COUNT(c.id) as num_creditos
                   FROM creditos c
                   JOIN cliente cl ON c.cliente_cedula = cl.cedula
                   WHERE c.estado IN ('pendiente', 'vencido')
                   GROUP BY c.cliente_cedula, cl.nombre
                   ORDER BY deuda DESC
                   LIMIT 20"""
            )
            
            if creditos:
                datos_tabla = []
                for cred in creditos:
                    datos_tabla.append({
                        'cedula': cred['cedula'],
                        'nombre': cred['nombre'],
                        'deuda': float(cred['deuda']),
                        'creditos': cred['num_creditos']
                    })
                texto = formatear_tabla(datos_tabla, ['Cedula', 'Nombre', 'Deuda', 'Creditos'], "💰 CLIENTES CON CREDITOS ACTIVOS")
            else:
                texto = "No hay clientes con creditos activos."
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Ver creditos pendientes', 'payload': 'creditos_pendientes'},
                {'label': 'Volver', 'payload': 'menu_clientes'}
            ],
            'nuevo_estado': 'menu_clientes'
        }
    
    # ========== CREAR CLIENTE ==========
    if payload == 'crear_cliente':
        return {
            'mensaje': '➕ <b>CREAR CLIENTE</b>\n\nFormato: cedula|nombre|telefono|correo|direccion\n\nEjemplo: 12345678|Juan Perez|3101234567|juan@mail.com|Calle 123',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_clientes'}],
            'nuevo_estado': 'creando_cliente',
            'solicitar_texto': True,
            'texto_instruccion': 'Datos del cliente:'
        }
    
    if estado_actual == 'creando_cliente' and not payload.startswith('menu_'):
        partes = payload.split('|')
        if len(partes) >= 2:
            try:
                cedula = partes[0].strip()
                nombre = partes[1].strip()
                telefono = partes[2].strip() if len(partes) > 2 else None
                correo = partes[3].strip() if len(partes) > 3 else None
                direccion = partes[4].strip() if len(partes) > 4 else None
                
                existe = db.fetch_one("SELECT cedula FROM cliente WHERE cedula = %s", (cedula,))
                if existe:
                    texto = f"❌ Ya existe cliente con cedula {cedula}"
                else:
                    db.execute(
                        "INSERT INTO cliente (cedula, nombre, telefono, correo, direccion) VALUES (%s, %s, %s, %s, %s)",
                        (cedula, nombre, telefono, correo, direccion)
                    )
                    texto = f"✅ Cliente creado:\n👤 {nombre}\n🆔 {cedula}"
            except Exception as e:
                texto = f"❌ Error: {str(e)}"
        else:
            texto = "❌ Formato incorrecto. Use: cedula|nombre|telefono|correo|direccion"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Crear otro', 'payload': 'crear_cliente'},
                {'label': 'Volver', 'payload': 'menu_clientes'}
            ],
            'nuevo_estado': 'menu_clientes'
        }
    
    # ========== EDITAR CLIENTE ==========
    if payload == 'editar_cliente':
        return {
            'mensaje': '✏️ <b>EDITAR CLIENTE</b>\n\nEscriba la cedula del cliente a editar:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_clientes'}],
            'nuevo_estado': 'buscando_cliente_para_editar',
            'solicitar_texto': True,
            'texto_instruccion': 'Cedula:'
        }
    
    if estado_actual == 'buscando_cliente_para_editar' and not payload.startswith('menu_'):
        cedula = payload.strip()
        try:
            cliente = db.fetch_one("SELECT cedula, nombre, telefono, correo, direccion FROM cliente WHERE cedula = %s", (cedula,))
            
            if cliente:
                return {
                    'mensaje': f"✏️ Editando cliente\n\nDatos actuales:\n👤 {cliente['nombre']}\n📞 {cliente['telefono'] or 'N/A'}\n📧 {cliente['correo'] or 'N/A'}\n📍 {cliente['direccion'] or 'N/A'}\n\nIngrese nuevos datos:\nnombre|telefono|correo|direccion",
                    'botones': [{'label': 'Cancelar', 'payload': 'menu_clientes'}],
                    'nuevo_estado': f'editando_cliente_{cedula}',
                    'solicitar_texto': True,
                    'texto_instruccion': 'Nuevos datos:'
                }
            else:
                return {
                    'mensaje': f"No se encontro cliente con cedula {cedula}",
                    'botones': [{'label': 'Intentar de nuevo', 'payload': 'editar_cliente'}, {'label': 'Volver', 'payload': 'menu_clientes'}],
                    'nuevo_estado': 'menu_clientes'
                }
        except Exception as e:
            return {
                'mensaje': f"Error: {str(e)}",
                'botones': [{'label': 'Volver', 'payload': 'menu_clientes'}],
                'nuevo_estado': 'menu_clientes'
            }
    
    if estado_actual.startswith('editando_cliente_'):
        cedula = estado_actual.split('_')[-1]
        partes = payload.split('|')
        if len(partes) >= 1:
            try:
                nombre = partes[0].strip()
                telefono = partes[1].strip() if len(partes) > 1 else None
                correo = partes[2].strip() if len(partes) > 2 else None
                direccion = partes[3].strip() if len(partes) > 3 else None
                
                db.execute(
                    "UPDATE cliente SET nombre=%s, telefono=%s, correo=%s, direccion=%s WHERE cedula=%s",
                    (nombre, telefono, correo, direccion, cedula)
                )
                texto = f"✅ Cliente actualizado:\n👤 {nombre}"
            except Exception as e:
                texto = f"❌ Error: {str(e)}"
        else:
            texto = "❌ Formato incorrecto"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Editar otro', 'payload': 'editar_cliente'},
                {'label': 'Volver', 'payload': 'menu_clientes'}
            ],
            'nuevo_estado': 'menu_clientes'
        }
    
    # ========== ELIMINAR CLIENTE ==========
    if payload == 'eliminar_cliente':
        return {
            'mensaje': '🗑️ <b>ELIMINAR CLIENTE</b>\n\n⚠️ Escriba la cedula del cliente a eliminar:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_clientes'}],
            'nuevo_estado': 'buscando_cliente_para_eliminar',
            'solicitar_texto': True,
            'texto_instruccion': 'Cedula:'
        }
    
    if estado_actual == 'buscando_cliente_para_eliminar' and not payload.startswith('menu_'):
        cedula = payload.strip()
        try:
            cliente = db.fetch_one("SELECT cedula, nombre FROM cliente WHERE cedula = %s", (cedula,))
            
            if cliente:
                # Verificar si tiene creditos activos
                creditos = db.fetch_scalar("SELECT COUNT(*) FROM creditos WHERE cliente_cedula = %s AND estado != 'pagado'", (cedula,))
                return {
                    'mensaje': f"⚠️ ¿Eliminar cliente?\n\nCedula: {cedula}\nNombre: {cliente['nombre']}\nCreditos activos: {creditos or 0}\n\nEscriba CONFIRMAR para eliminar:",
                    'botones': [{'label': 'Cancelar', 'payload': 'menu_clientes'}],
                    'nuevo_estado': f'confirmando_eliminar_cliente_{cedula}',
                    'solicitar_texto': True,
                    'texto_instruccion': 'Escriba CONFIRMAR:'
                }
            else:
                return {
                    'mensaje': f"No se encontro cliente con cedula {cedula}",
                    'botones': [{'label': 'Intentar de nuevo', 'payload': 'eliminar_cliente'}, {'label': 'Volver', 'payload': 'menu_clientes'}],
                    'nuevo_estado': 'menu_clientes'
                }
        except Exception as e:
            return {
                'mensaje': f"Error: {str(e)}",
                'botones': [{'label': 'Volver', 'payload': 'menu_clientes'}],
                'nuevo_estado': 'menu_clientes'
            }
    
    if estado_actual.startswith('confirmando_eliminar_cliente_'):
        if payload.strip().upper() == 'CONFIRMAR':
            cedula = estado_actual.split('_')[-1]
            try:
                # Eliminar abonos primero
                db.execute(
                    "DELETE FROM abonos WHERE credito_id IN (SELECT id FROM creditos WHERE cliente_cedula = %s)",
                    (cedula,)
                )
                # Eliminar creditos
                db.execute("DELETE FROM creditos WHERE cliente_cedula = %s", (cedula,))
                # Eliminar cliente
                db.execute("DELETE FROM cliente WHERE cedula = %s", (cedula,))
                texto = "✅ Cliente y sus creditos eliminados"
            except Exception as e:
                texto = f"❌ Error: {str(e)}"
        else:
            texto = "❌ Eliminacion cancelada"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Eliminar otro', 'payload': 'eliminar_cliente'},
                {'label': 'Volver', 'payload': 'menu_clientes'}
            ],
            'nuevo_estado': 'menu_clientes'
        }
    
    # ========== MENU VENTAS ==========
    if payload == 'menu_ventas':
        try:
            hoy = date.today()
            ventas_hoy = db.fetch_scalar("SELECT COUNT(*) FROM ventas WHERE fecha_dia = %s", (hoy,)) or 0
            total_hoy = db.fetch_scalar("SELECT COALESCE(SUM(total), 0) FROM ventas WHERE fecha_dia = %s", (hoy,)) or 0
        except:
            ventas_hoy = 0
            total_hoy = 0
        
        return {
            'mensaje': f"💰 <b>MODULO DE VENTAS</b>\n\nResumen:\n📊 Ventas hoy: {ventas_hoy}\n💵 Total hoy: ${float(total_hoy):,.0f}\n\nSeleccione una opcion:",
            'botones': [
                {'label': 'Ventas de hoy', 'payload': 'ventas_hoy'},
                {'label': 'Ventas de ayer', 'payload': 'ventas_ayer'},
                {'label': 'Top productos', 'payload': 'top_productos'},
                {'label': 'Ultimas ventas', 'payload': 'ultimas_ventas'},
                {'label': '➕ Crear venta', 'payload': 'crear_venta'},
                {'label': '⬅️ Volver', 'payload': 'menu_principal'}
            ],
            'nuevo_estado': 'menu_ventas'
        }
    
    # ========== VENTAS DE HOY ==========
    if payload == 'ventas_hoy':
        try:
            hoy = date.today()
            ventas = db.fetch_all(
                """SELECT numero_venta, nombre_cliente, total, tipo_pago
                   FROM ventas 
                   WHERE fecha_dia = %s 
                   ORDER BY id DESC 
                   LIMIT 20""",
                (hoy,)
            )
            
            if ventas:
                datos_tabla = []
                for v in ventas:
                    datos_tabla.append({
                        'ticket': v['numero_venta'],
                        'cliente': v['nombre_cliente'],
                        'total': float(v['total']),
                        'forma_pago': v['tipo_pago'] or 'N/A'
                    })
                texto = formatear_tabla(datos_tabla, ['Ticket', 'Cliente', 'Total', 'Forma Pago'], f"VENTAS DE HOY ({hoy.strftime('%d/%m/%Y')})")
                total_dia = sum(float(v['total']) for v in ventas)
                texto += f"<br><br><b>💰 TOTAL DEL DIA: ${total_dia:,.0f}</b>"
            else:
                texto = f"No hay ventas hoy ({hoy.strftime('%d/%m/%Y')})"
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Volver', 'payload': 'menu_ventas'}
            ],
            'nuevo_estado': 'menu_ventas'
        }
    
    # ========== VENTAS DE AYER ==========
    if payload == 'ventas_ayer':
        try:
            ayer = date.today() - timedelta(days=1)
            ventas = db.fetch_all(
                """SELECT numero_venta, nombre_cliente, total, tipo_pago
                   FROM ventas 
                   WHERE fecha_dia = %s 
                   ORDER BY id DESC 
                   LIMIT 20""",
                (ayer,)
            )
            
            if ventas:
                datos_tabla = []
                for v in ventas:
                    datos_tabla.append({
                        'ticket': v['numero_venta'],
                        'cliente': v['nombre_cliente'],
                        'total': float(v['total']),
                        'forma_pago': v['tipo_pago'] or 'N/A'
                    })
                texto = formatear_tabla(datos_tabla, ['Ticket', 'Cliente', 'Total', 'Forma Pago'], f"VENTAS DE AYER ({ayer.strftime('%d/%m/%Y')})")
                total_dia = sum(float(v['total']) for v in ventas)
                texto += f"<br><br><b>💰 TOTAL DEL DIA: ${total_dia:,.0f}</b>"
            else:
                texto = f"No hay ventas el {ayer.strftime('%d/%m/%Y')}"
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Volver', 'payload': 'menu_ventas'}
            ],
            'nuevo_estado': 'menu_ventas'
        }
    
    # ========== TOP PRODUCTOS ==========
    if payload == 'top_productos':
        try:
            productos = db.fetch_all(
                """SELECT p.nombre, SUM(dv.cantidad_vendida) as vendidos
                   FROM detalle_venta dv
                   JOIN productos p ON dv.id_producto = p.id
                   GROUP BY p.id, p.nombre
                   ORDER BY vendidos DESC
                   LIMIT 10"""
            )
            
            if productos:
                datos_tabla = []
                for p in productos:
                    datos_tabla.append({
                        'producto': p['nombre'],
                        'vendidos': p['vendidos']
                    })
                texto = formatear_tabla(datos_tabla, ['Producto', 'Unidades Vendidas'], "🏆 TOP 10 PRODUCTOS MAS VENDIDOS")
            else:
                texto = "No hay datos de ventas suficientes."
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Volver', 'payload': 'menu_ventas'}
            ],
            'nuevo_estado': 'menu_ventas'
        }
    
    # ========== ULTIMAS VENTAS ==========
    if payload == 'ultimas_ventas':
        try:
            ventas = db.fetch_all(
                """SELECT numero_venta, nombre_cliente, total, fecha_dia
                   FROM ventas 
                   ORDER BY id DESC 
                   LIMIT 10"""
            )
            
            if ventas:
                datos_tabla = []
                for v in ventas:
                    datos_tabla.append({
                        'ticket': v['numero_venta'],
                        'cliente': v['nombre_cliente'],
                        'total': float(v['total']),
                        'fecha': v['fecha_dia'].strftime('%d/%m/%Y') if v['fecha_dia'] else 'N/A'
                    })
                texto = formatear_tabla(datos_tabla, ['Ticket', 'Cliente', 'Total', 'Fecha'], "📋 ULTIMAS 10 VENTAS")
            else:
                texto = "No hay ventas registradas."
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Volver', 'payload': 'menu_ventas'}
            ],
            'nuevo_estado': 'menu_ventas'
        }
    
    # ========== CREAR VENTA GUIADA ==========
    if payload == 'crear_venta':
        return {
            'mensaje': '🛒 <b>CREAR NUEVA VENTA</b>\n\nIngrese los datos en formato:\ncliente_cedula|cliente_nombre|total|tipo_pago|direccion|telefono\n\nEjemplo:\n12345678|Maria Perez|150000|EFECTIVO|Calle 1|3101234567',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_ventas'}],
            'nuevo_estado': 'creando_venta',
            'solicitar_texto': True,
            'texto_instruccion': 'Formato: cedula|nombre|total|tipo_pago|direccion|telefono'
        }

    if estado_actual == 'creando_venta' and not payload.startswith('menu_'):
        partes = [p.strip() for p in payload.split('|')]
        if len(partes) >= 4:
            try:
                cliente_cedula = partes[0]
                nombre_cliente = partes[1]
                total = float(partes[2])
                tipo_pago = partes[3]
                direccion = partes[4] if len(partes) > 4 else ''
                telefono = partes[5] if len(partes) > 5 else ''
                fecha_dia = date.today()
                fecha_hora = datetime.now().time()

                db.execute(
                    """INSERT INTO ventas (fecha_dia, fecha_hora, nombre_cliente, direccion_cliente, telefono_cliente, tipo_pago, cliente_cedula, subtotal, descuento, total, estado) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (fecha_dia, fecha_hora, nombre_cliente, direccion, telefono, tipo_pago, cliente_cedula, total, 0, total, 'completada')
                )
                texto = f"✅ Venta registrada: {nombre_cliente} - ${total:,.0f} - {tipo_pago}"
            except Exception as e:
                texto = f"❌ Error registrando la venta: {str(e)}"
        else:
            texto = '❌ Formato incorrecto. Use: cedula|nombre|total|tipo_pago|direccion|telefono'

        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Crear otra venta', 'payload': 'crear_venta'},
                {'label': 'Volver a Ventas', 'payload': 'menu_ventas'}
            ],
            'nuevo_estado': 'menu_ventas'
        }

    # ========== ABONAR CREDITO ==========
    if payload == 'abonar_credito':
        return {
            'mensaje': '💳 <b>REGISTRAR ABONO A CRÉDITO</b>\n\nEscriba el ID del crédito al que desea abonar:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_creditos'}],
            'nuevo_estado': 'buscando_credito_para_abono',
            'solicitar_texto': True,
            'texto_instruccion': 'ID crédito:'
        }

    if estado_actual == 'buscando_credito_para_abono' and not payload.startswith('menu_'):
        try:
            credito_id = int(payload.strip())
            credito = db.fetch_one(
                "SELECT id, cliente_cedula, saldo_pendiente, estado FROM creditos WHERE id = %s",
                (credito_id,)
            )
            if credito:
                return {
                    'mensaje': f"💳 Crédito {credito_id} encontrado para cliente {credito['cliente_cedula']}.\nSaldo pendiente: ${float(credito['saldo_pendiente']):,.0f}\n\nIngrese el abono en formato: monto|metodo_pago|referencia",
                    'botones': [{'label': 'Cancelar', 'payload': 'menu_creditos'}],
                    'nuevo_estado': f'confirmando_abono_{credito_id}',
                    'solicitar_texto': True,
                    'texto_instruccion': 'Monto|Metodo|Referencia'
                }
            else:
                return {
                    'mensaje': f'No se encontró crédito con ID {payload.strip()}',
                    'botones': [{'label': 'Intentar de nuevo', 'payload': 'abonar_credito'}, {'label': 'Volver', 'payload': 'menu_creditos'}],
                    'nuevo_estado': 'menu_creditos'
                }
        except Exception as e:
            return {
                'mensaje': f'❌ Error leyendo el crédito: {str(e)}',
                'botones': [{'label': 'Intentar de nuevo', 'payload': 'abonar_credito'}, {'label': 'Volver', 'payload': 'menu_creditos'}],
                'nuevo_estado': 'menu_creditos'
            }

    if estado_actual.startswith('confirmando_abono_'):
        credito_id = int(estado_actual.split('_')[-1])
        partes = [p.strip() for p in payload.split('|')]
        if len(partes) >= 2:
            try:
                monto_abono = float(partes[0])
                metodo_pago = partes[1]
                referencia = partes[2] if len(partes) > 2 else 'Chatbox'

                credito = db.fetch_one("SELECT saldo_pendiente, abonos_realizados, venta_id, cliente_cedula FROM creditos WHERE id = %s", (credito_id,))
                if not credito:
                    raise Exception('Crédito no encontrado')

                nuevo_saldo = float(credito['saldo_pendiente']) - monto_abono
                if nuevo_saldo < 0:
                    raise Exception('El abono no puede ser mayor al saldo pendiente')

                nuevo_estado_credito = 'pagado' if nuevo_saldo <= 0 else 'pendiente'
                nuevos_abonos = float(credito['abonos_realizados'] or 0) + monto_abono

                db.execute(
                    "UPDATE creditos SET saldo_pendiente = %s, abonos_realizados = %s, ultimo_pago = NOW(), estado = %s, observaciones = CONCAT(IFNULL(observaciones, ''), ' | Abono chat: ', %s) WHERE id = %s",
                    (nuevo_saldo, nuevos_abonos, nuevo_estado_credito, str(monto_abono), credito_id)
                )
                db.execute(
                    "INSERT INTO abonos (credito_id, venta_id, cliente_cedula, monto, fecha, metodo_pago, referencia, usuario_registra, observacion) VALUES (%s, %s, %s, %s, NOW(), %s, %s, %s, %s)",
                    (credito_id, credito['venta_id'], credito['cliente_cedula'], monto_abono, metodo_pago, referencia, usuario_id, 'Abono registrado desde chatbox')
                )
                texto = f"✅ Abono registrado: ${monto_abono:,.0f} - Nuevo saldo: ${nuevo_saldo:,.0f}"
            except Exception as e:
                texto = f"❌ Error registrando el abono: {str(e)}"
        else:
            texto = '❌ Formato incorrecto. Use: monto|metodo_pago|referencia'

        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Registrar otro abono', 'payload': 'abonar_credito'},
                {'label': 'Volver a Créditos', 'payload': 'menu_creditos'}
            ],
            'nuevo_estado': 'menu_creditos'
        }

    # ========== RECOMENDACIONES ==========
    if payload == 'recomendaciones':
        texto = generar_recomendaciones(db)
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Ver stock bajo', 'payload': 'ver_stock_bajo'},
                {'label': 'Ver créditos vencidos', 'payload': 'creditos_vencidos'},
                {'label': 'Volver', 'payload': 'menu_principal'}
            ],
            'nuevo_estado': 'menu_principal'
        }

    # ========== ENVIAR INFORME POR EMAIL ==========
    if payload == 'enviar_informe_email':
        return {
            'mensaje': '📩 <b>ENVIAR INFORME POR EMAIL</b>\n\nIngrese la dirección de correo a la que desea enviar el resumen:',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_principal'}],
            'nuevo_estado': 'enviar_informe_email',
            'solicitar_texto': True,
            'texto_instruccion': 'Email:'
        }

    if estado_actual == 'enviar_informe_email' and not payload.startswith('menu_'):
        email_destino = payload.strip()
        if not es_email_valido(email_destino):
            return {
                'mensaje': '❌ Email inválido. Intente de nuevo con un email válido.',
                'botones': [{'label': 'Volver', 'payload': 'menu_principal'}],
                'nuevo_estado': 'menu_principal'
            }

        resumen = generar_resumen_informe(db)
        html = f"<h1>Resumen AgroVet</h1><pre>{resumen}</pre>"
        texto_plano = resumen
        enviado, info = enviar_correo_chat(email_destino, 'Informe AgroVet', html, texto_plano)

        return {
            'mensaje': f"{'✅' if enviado else '❌'} {info}",
            'botones': [
                {'label': 'Volver al Menu', 'payload': 'menu_principal'},
                {'label': 'Ver recomendaciones', 'payload': 'recomendaciones'}
            ],
            'nuevo_estado': 'menu_principal'
        }

    # ========== EXPORTAR CSV ==========
    if payload == 'exportar_csv':
        return {
            'mensaje': '📁 <b>EXPORTAR INFORME</b>\n\nEscriba el tipo de reporte que desea exportar:\nproductos|clientes|ventas',
            'botones': [{'label': 'Cancelar', 'payload': 'menu_principal'}],
            'nuevo_estado': 'exportar_csv',
            'solicitar_texto': True,
            'texto_instruccion': 'productos|clientes|ventas'
        }

    if estado_actual == 'exportar_csv' and not payload.startswith('menu_'):
        tipo = payload.strip().lower()
        if tipo == 'productos':
            filas = db.fetch_all("SELECT id, nombre, categoria, cantidad, precio_venta FROM productos ORDER BY nombre LIMIT 100")
            csv = 'id,nombre,categoria,cantidad,precio_venta\n'
            for fila in filas:
                csv += f"{fila['id']},\"{fila['nombre']}\",\"{fila['categoria']}\",{fila['cantidad']},{fila['precio_venta']}\n"
            mensaje = '✅ CSV generado. Copie el siguiente contenido y guárdelo como archivo .csv:'
        elif tipo == 'clientes':
            filas = db.fetch_all("SELECT cedula, nombre, telefono, correo, direccion FROM cliente ORDER BY nombre LIMIT 100")
            csv = 'cedula,nombre,telefono,correo,direccion\n'
            for fila in filas:
                direccion = (fila['direccion'] or '').replace('"', '""')
                csv += f'{fila["cedula"]},"{fila["nombre"]}","{fila["telefono"] or ""}","{fila["correo"] or ""}","{direccion}"\n'
            mensaje = '✅ CSV generado. Copie el siguiente contenido y guárdelo como archivo .csv:'
        elif tipo == 'ventas':
            filas = db.fetch_all("SELECT id, numero_venta, fecha_dia, nombre_cliente, total, tipo_pago FROM ventas ORDER BY fecha_dia DESC LIMIT 100")
            csv = 'id,numero_venta,fecha_dia,nombre_cliente,total,tipo_pago\n'
            for fila in filas:
                csv += f"{fila['id']},{fila['numero_venta']},{fila['fecha_dia']},{fila['nombre_cliente']},{fila['total']},\"{fila['tipo_pago']}\"\n"
            mensaje = '✅ CSV generado. Copie el siguiente contenido y guárdelo como archivo .csv:'
        else:
            return {
                'mensaje': '❌ Tipo de reporte no reconocido. Use productos, clientes o ventas.',
                'botones': [{'label': 'Volver', 'payload': 'menu_principal'}],
                'nuevo_estado': 'menu_principal'
            }

        return {
            'mensaje': f"{mensaje}\n\n<pre>{csv}</pre>",
            'botones': [
                {'label': 'Volver', 'payload': 'menu_principal'}
            ],
            'nuevo_estado': 'menu_principal'
        }

    # ========== MODO EXPERTO ==========
    if payload == 'modo_experto':
        return {
            'mensaje': '🧠 <b>MODO EXPERTO</b>\n\nPuedo ayudarte con inventario, ventas, clientes, créditos, reportes y envíos por email. Dime qué necesitas y te guiaré paso a paso.',
            'botones': [
                {'label': 'Ver inventario', 'payload': 'menu_productos'},
                {'label': 'Ver ventas', 'payload': 'menu_ventas'},
                {'label': 'Ver clientes', 'payload': 'menu_clientes'},
                {'label': 'Recomendaciones', 'payload': 'recomendaciones'},
                {'label': 'Volver', 'payload': 'menu_principal'}
            ],
            'nuevo_estado': 'menu_principal'
        }

    # ========== MENU CREDITOS ==========
    if payload == 'menu_creditos':
        try:
            pendientes = db.fetch_scalar("SELECT COUNT(*) FROM creditos WHERE estado IN ('pendiente', 'vencido')") or 0
            monto_pendiente = db.fetch_scalar("SELECT COALESCE(SUM(saldo_pendiente),0) FROM creditos WHERE estado IN ('pendiente', 'vencido')") or 0
        except Exception as e:
            logger.error(f"Error cargando datos de creditos: {e}")
            pendientes = 0
            monto_pendiente = 0

        return {
            'mensaje': f"📝 <b>GESTION DE CREDITOS</b>\n\nResumen:\n📊 Creditos activos: {pendientes}\n💵 Monto pendiente: ${float(monto_pendiente):,.0f}\n\nSeleccione una opcion:",
            'botones': [
                {'label': 'Creditos pendientes', 'payload': 'creditos_pendientes'},
                {'label': 'Creditos vencidos', 'payload': 'creditos_vencidos'},
                {'label': 'Abonos recientes', 'payload': 'abonos_recientes'},
                {'label': '➕ Registrar abono', 'payload': 'abonar_credito'},
                {'label': '⬅️ Volver', 'payload': 'menu_principal'}
            ],
            'nuevo_estado': 'menu_creditos'
        }
    
    # ========== CREDITOS PENDIENTES (CORREGIDO) ==========
    if payload == 'creditos_pendientes':
        try:
            creditos = db.fetch_all(
                """SELECT c.id, cl.nombre, cl.cedula, 
                          c.saldo_pendiente, 
                          c.fecha_vencimiento,
                          c.estado
                   FROM creditos c
                   JOIN cliente cl ON c.cliente_cedula = cl.cedula
                   WHERE c.estado IN ('pendiente', 'vencido')
                   ORDER BY c.fecha_vencimiento ASC
                   LIMIT 20"""
            )
            
            if creditos:
                datos_tabla = []
                for cred in creditos:
                    datos_tabla.append({
                        'id': cred['id'],
                        'cliente': cred['nombre'],
                        'cedula': cred['cedula'],
                        'saldo': float(cred['saldo_pendiente']),
                        'vence': cred['fecha_vencimiento'].strftime('%d/%m/%Y') if cred['fecha_vencimiento'] else 'N/A',
                        'estado': cred['estado'].upper() if cred['estado'] else 'N/A'
                    })
                texto = formatear_tabla(datos_tabla, ['ID', 'Cliente', 'Cedula', 'Saldo', 'Vence', 'Estado'], "📋 CREDITOS PENDIENTES")
            else:
                texto = "No hay creditos pendientes."
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Volver', 'payload': 'menu_creditos'}
            ],
            'nuevo_estado': 'menu_creditos'
        }
    
    # ========== CREDITOS VENCIDOS ==========
    if payload == 'creditos_vencidos':
        try:
            creditos = db.fetch_all(
                """SELECT c.id, cl.nombre, cl.cedula, 
                          c.saldo_pendiente, 
                          c.fecha_vencimiento,
                          DATEDIFF(CURDATE(), c.fecha_vencimiento) as dias_vencido
                   FROM creditos c
                   JOIN cliente cl ON c.cliente_cedula = cl.cedula
                   WHERE c.estado = 'vencido' OR (c.estado = 'pendiente' AND c.fecha_vencimiento < CURDATE())
                   ORDER BY c.fecha_vencimiento ASC
                   LIMIT 20"""
            )
            
            if creditos:
                datos_tabla = []
                for cred in creditos:
                    datos_tabla.append({
                        'id': cred['id'],
                        'cliente': cred['nombre'],
                        'cedula': cred['cedula'],
                        'saldo': float(cred['saldo_pendiente']),
                        'vence': cred['fecha_vencimiento'].strftime('%d/%m/%Y') if cred['fecha_vencimiento'] else 'N/A',
                        'dias': f"{cred['dias_vencido']} dias" if cred['dias_vencido'] else '0'
                    })
                texto = formatear_tabla(datos_tabla, ['ID', 'Cliente', 'Cedula', 'Saldo', 'Vence', 'Dias Vencido'], "⚠️ CREDITOS VENCIDOS")
            else:
                texto = "No hay creditos vencidos."
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Volver', 'payload': 'menu_creditos'}
            ],
            'nuevo_estado': 'menu_creditos'
        }
    
    # ========== ABONOS RECIENTES ==========
    if payload == 'abonos_recientes':
        try:
            abonos = db.fetch_all(
                """SELECT a.monto, a.fecha, a.metodo_pago, cl.nombre as cliente
                   FROM abonos a
                   JOIN creditos c ON a.credito_id = c.id
                   JOIN cliente cl ON c.cliente_cedula = cl.cedula
                   ORDER BY a.fecha DESC
                   LIMIT 15"""
            )
            
            if abonos:
                datos_tabla = []
                for a in abonos:
                    datos_tabla.append({
                        'cliente': a['cliente'],
                        'monto': float(a['monto']),
                        'metodo': a['metodo_pago'] or 'N/A',
                        'fecha': a['fecha'].strftime('%d/%m/%Y') if a['fecha'] else 'N/A'
                    })
                texto = formatear_tabla(datos_tabla, ['Cliente', 'Monto', 'Metodo', 'Fecha'], "📋 ABONOS RECIENTES")
            else:
                texto = "No hay abonos registrados."
        except Exception as e:
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Volver', 'payload': 'menu_creditos'}
            ],
            'nuevo_estado': 'menu_creditos'
        }
    
    # ========== REPORTE CAJA ==========
    if payload == 'reporte_caja':
        try:
            hoy = date.today()
            
            ventas_hoy = db.fetch_scalar("SELECT COALESCE(SUM(total), 0) FROM ventas WHERE fecha_dia = %s AND estado = 'completada'", (hoy,)) or 0
            abonos_hoy = db.fetch_scalar("SELECT COALESCE(SUM(monto), 0) FROM abonos WHERE DATE(fecha) = CURDATE()") or 0
            
            ingresos_hoy = db.fetch_scalar("SELECT COALESCE(SUM(ingresos), 0) FROM reporte_caja WHERE DATE(fecha_ingreso) = CURDATE()") or 0
            egresos_hoy = db.fetch_scalar("SELECT COALESCE(SUM(egresos), 0) FROM reporte_caja WHERE DATE(fecha_egreso) = CURDATE()") or 0
            
            total_caja = ventas_hoy + abonos_hoy + ingresos_hoy - egresos_hoy
            creditos_pendientes = db.fetch_scalar("SELECT COALESCE(SUM(saldo_pendiente), 0) FROM creditos WHERE estado IN ('pendiente', 'vencido')") or 0
            
            texto = f"<b>📊 REPORTE DE CAJA</b><br><br>"
            texto += f"<b>📅 {hoy.strftime('%d/%m/%Y')}</b><br>"
            texto += "─" * 30 + "<br>"
            texto += f"💵 Ventas: ${float(ventas_hoy):,.0f}<br>"
            texto += f"💰 Abonos: ${float(abonos_hoy):,.0f}<br>"
            texto += f"📈 Ingresos extra: ${float(ingresos_hoy):,.0f}<br>"
            texto += f"📉 Egresos: -${float(egresos_hoy):,.0f}<br>"
            texto += f"<b>🏦 TOTAL CAJA: ${float(total_caja):,.0f}</b><br><br>"
            texto += f"<b>💳 CARTERA</b><br>"
            texto += f"Por cobrar: ${float(creditos_pendientes):,.0f}<br>"
            
        except Exception as e:
            logger.error(f"Error en reporte_caja: {e}")
            texto = f"Error al generar reporte: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': '➕ Agregar ingreso', 'payload': 'agregar_ingreso'},
                {'label': '➖ Agregar egreso', 'payload': 'agregar_egreso'},
                {'label': '📋 Ver movimientos', 'payload': 'ver_movimientos_caja'},
                {'label': '⬅️ Volver', 'payload': 'menu_principal'}
            ],
            'nuevo_estado': 'menu_principal'
        }
    
    # ========== AGREGAR INGRESO ==========
    if payload == 'agregar_ingreso':
        return {
            'mensaje': '➕ <b>AGREGAR INGRESO</b>\n\nFormato: monto|razon|categoria\n\nEjemplo: 50000|Venta de producto no registrado|ventas_extra',
            'botones': [{'label': 'Cancelar', 'payload': 'reporte_caja'}],
            'nuevo_estado': 'agregando_ingreso',
            'solicitar_texto': True,
            'texto_instruccion': 'Monto|Razon|Categoria:'
        }
    
    if estado_actual == 'agregando_ingreso' and not payload.startswith('menu_'):
        partes = payload.split('|')
        if len(partes) >= 2:
            try:
                monto = float(partes[0].strip())
                razon = partes[1].strip()
                categoria = partes[2].strip() if len(partes) > 2 else 'otros'
                
                db.execute(
                    """INSERT INTO reporte_caja (ingresos, razon_ingreso, fecha_ingreso, categoria) 
                       VALUES (%s, %s, NOW(), %s)""",
                    (monto, razon, categoria)
                )
                texto = f"✅ Ingreso registrado:\n💰 ${monto:,.0f}\n📝 {razon}\n📂 {categoria}"
            except Exception as e:
                texto = f"❌ Error: {str(e)}"
        else:
            texto = "❌ Formato incorrecto. Use: monto|razon|categoria"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Agregar otro', 'payload': 'agregar_ingreso'},
                {'label': 'Ver reporte', 'payload': 'reporte_caja'}
            ],
            'nuevo_estado': 'menu_principal'
        }
    
    # ========== AGREGAR EGRESO ==========
    if payload == 'agregar_egreso':
        return {
            'mensaje': '➖ <b>AGREGAR EGRESO</b>\n\nFormato: monto|razon|categoria\n\nEjemplo: 30000|Pago de servicios|gastos_operativos',
            'botones': [{'label': 'Cancelar', 'payload': 'reporte_caja'}],
            'nuevo_estado': 'agregando_egreso',
            'solicitar_texto': True,
            'texto_instruccion': 'Monto|Razon|Categoria:'
        }
    
    if estado_actual == 'agregando_egreso' and not payload.startswith('menu_'):
        partes = payload.split('|')
        if len(partes) >= 2:
            try:
                monto = float(partes[0].strip())
                razon = partes[1].strip()
                categoria = partes[2].strip() if len(partes) > 2 else 'gastos'
                
                db.execute(
                    """INSERT INTO reporte_caja (egresos, razon_egreso, fecha_egreso, categoria) 
                       VALUES (%s, %s, NOW(), %s)""",
                    (monto, razon, categoria)
                )
                texto = f"✅ Egreso registrado:\n💸 ${monto:,.0f}\n📝 {razon}\n📂 {categoria}"
            except Exception as e:
                texto = f"❌ Error: {str(e)}"
        else:
            texto = "❌ Formato incorrecto. Use: monto|razon|categoria"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Agregar otro', 'payload': 'agregar_egreso'},
                {'label': 'Ver reporte', 'payload': 'reporte_caja'}
            ],
            'nuevo_estado': 'menu_principal'
        }
    
    # ========== VER MOVIMIENTOS DE CAJA ==========
    if payload == 'ver_movimientos_caja':
        try:
            ingresos = db.fetch_all(
                """SELECT ingresos as monto, razon_ingreso as razon, categoria, fecha_ingreso as fecha
                   FROM reporte_caja 
                   WHERE ingresos > 0 AND DATE(fecha_ingreso) = CURDATE()
                   ORDER BY fecha_ingreso DESC"""
            )
            
            egresos = db.fetch_all(
                """SELECT egresos as monto, razon_egreso as razon, categoria, fecha_egreso as fecha
                   FROM reporte_caja 
                   WHERE egresos > 0 AND DATE(fecha_egreso) = CURDATE()
                   ORDER BY fecha_egreso DESC"""
            )
            
            texto = "<b>📋 MOVIMIENTOS DEL DIA</b><br><br>"
            
            if ingresos:
                texto += "<b>📈 INGRESOS EXTRA</b><br>"
                datos_ingresos = []
                for i in ingresos:
                    datos_ingresos.append({
                        'monto': float(i['monto']),
                        'razon': i['razon'],
                        'categoria': i['categoria'],
                        'fecha': i['fecha'].strftime('%H:%M') if i['fecha'] else 'N/A'
                    })
                texto += formatear_tabla(datos_ingresos, ['Monto', 'Razon', 'Categoria', 'Hora'], "")
            else:
                texto += "📈 No hay ingresos extra hoy.<br>"
            
            texto += "<br>"
            
            if egresos:
                texto += "<b>📉 EGRESOS</b><br>"
                datos_egresos = []
                for e in egresos:
                    datos_egresos.append({
                        'monto': float(e['monto']),
                        'razon': e['razon'],
                        'categoria': e['categoria'],
                        'fecha': e['fecha'].strftime('%H:%M') if e['fecha'] else 'N/A'
                    })
                texto += formatear_tabla(datos_egresos, ['Monto', 'Razon', 'Categoria', 'Hora'], "")
            else:
                texto += "📉 No hay egresos hoy.<br>"
                
        except Exception as e:
            logger.error(f"Error en ver_movimientos: {e}")
            texto = f"Error: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Agregar ingreso', 'payload': 'agregar_ingreso'},
                {'label': 'Agregar egreso', 'payload': 'agregar_egreso'},
                {'label': 'Ver reporte', 'payload': 'reporte_caja'}
            ],
            'nuevo_estado': 'menu_principal'
        }
    
# ========== ALERTAS ==========
    if payload == 'alertas':
        try:
            # 1. Obtener los productos con stock bajo directamente
            stock_bajo = db.fetch_all(
                "SELECT nombre, cantidad FROM productos WHERE cantidad < 5 ORDER BY cantidad ASC LIMIT 10"
            )
            
            # 2. Consultar las llamadas y correos gestionados por la IA hoy (leídos desde reporte_caja)
            comunicaciones_ia = db.fetch_all("""
                SELECT razon_ingreso as registro, DATE_FORMAT(fecha_ingreso, '%H:%M') as hora
                FROM reporte_caja
                WHERE categoria = 'sistema_ia' AND DATE(fecha_ingreso) = CURDATE()
                ORDER BY fecha_ingreso DESC LIMIT 15
            """)
            
            texto = "<b>⚠️ ALERTAS Y AUTOMATIZACIONES IA</b><br><br>"
            
            # Mostrar bitácora de ejecuciones de la IA
            texto += "<b>🤖 GESTIONES REALIZADAS POR LA IA HOY:</b><br>"
            if comunicaciones_ia:
                for com in comunicaciones_ia:
                    # Detectar si es cliente o proveedor para asignar un icono visual amigable
                    icono = "📧" if "Cliente" in com['registro'] else "📞"
                    texto += f"{icono} [{com['hora']}] {com['registro']}<br>"
            else:
                texto += "<i>✅ No se registran envíos automáticos procesados hoy.</i><br>"
                
            texto += "<br>" + "─" * 20 + "<br><br>"
            
            # Mostrar el estado del stock crítico
            texto += "<b>📦 REPORTE ACTUAL DE STOCK CRÍTICO:</b><br>"
            if stock_bajo:
                for p in stock_bajo:
                    texto += f"• {p['nombre']}: {p['cantidad']} unidades<br>"
            else:
                texto += "✅ Todo el stock se encuentra en niveles óptimos.<br>"
                
        except Exception as e:
            logger.error(f"Error en módulo de alertas IA: {e}")
            texto = f"❌ Error al consolidar alertas: {str(e)}"
        
        return {
            'mensaje': texto,
            'botones': [
                {'label': 'Ver stock bajo', 'payload': 'ver_stock_bajo'},
                {'label': 'Ver créditos vencidos', 'payload': 'creditos_vencidos'},
                {'label': '⬅️ Volver al Menú', 'payload': 'menu_principal'}
            ],
            'nuevo_estado': 'menu_principal'
        }
    
    # ========== DEFAULT ==========
    return {
        'mensaje': '❌ Opcion no reconocida. Volviendo al menu principal.',
        'botones': [{'label': 'Menu principal', 'payload': 'menu_principal'}],
        'nuevo_estado': 'menu_principal'
    }