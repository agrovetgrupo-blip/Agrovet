# ======================
# IMPORTACIONES BASE
# ======================

import datetime
import sys
import os
import logging
import traceback
import webbrowser
import smtplib
from threading import Timer

from flask import (
    Flask,
    jsonify,
    send_from_directory,
    request,
    send_file,
    redirect
)

from flask_mail import Mail, Message

# ======================
# CONFIGURACIÓN DE LOGGING
# ======================

class SafeStreamHandler(logging.StreamHandler):

    def emit(self, record):

        try:
            message = self.format(record)
            stream = self.stream

            if isinstance(message, str):

                message = message.encode(
                    'utf-8',
                    errors='replace'
                ).decode('utf-8')

            stream.write(message + self.terminator)
            self.flush()

        except Exception:
            pass


logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(message)s',
    datefmt='%H:%M:%S',
    handlers=[SafeStreamHandler(sys.stdout)]
)

logger = logging.getLogger(__name__)

# ======================
# FIX UTF-8 WINDOWS
# ======================

if sys.platform == "win32":

    try:
        import io

        sys.stdout = io.TextIOWrapper(
            sys.stdout.buffer,
            encoding='utf-8',
            errors='replace'
        )

    except Exception:
        pass

# ======================
# CREAR APP FLASK
# ======================

app = Flask(
    __name__,
    static_folder='static',
    template_folder='templates'
)

app.secret_key = 'agrovet_secret_key_2024'

app.logger.handlers = logger.handlers
app.logger.setLevel(logging.INFO)

# ======================
# CARGAR CONFIGURACIÓN
# ======================

try:
    from config import Config
    app.config.from_object(Config)
    logger.info("Configuración cargada desde config.py")
except Exception as e:
    logger.error(f"Error cargando config.py: {e}")

# ======================
# CONFIGURAR FLASK-MAIL
# ======================

mail = Mail(app)
mail_configured = bool(
    app.config.get('MAIL_USERNAME')
    and app.config.get('MAIL_PASSWORD')
)
mail_api_configured = bool(os.getenv('MAILTRAP_API_TOKEN'))

if mail_configured:
    logger.info("Flask-Mail inicializado correctamente")
else:
    logger.warning(
        "Flask-Mail inicializado sin credenciales completas. "
        "Verifica MAILTRAP_* o SMTP_* en el entorno."
    )

if mail_api_configured:
    logger.info("Mailtrap API token detectado. Envíos por API habilitados.")

# ======================
# VARIABLES GLOBALES
# ======================

SCHEDULER_DISPONIBLE = False
DATABASE_DISPONIBLE = False

# ======================
# DIAGNÓSTICO TEMPRANO
# ======================

print("\n" + "=" * 70)
print("DIAGNÓSTICO TEMPRANO - AGROVET")
print("=" * 70)

print(f"Python Version: {sys.version}")
print(f"Directorio actual: {os.getcwd()}")
print(f"Archivo main.py: {__file__}")

print("\nVARIABLES RAILWAY:")

variables = [
    "PORT",
    "RAILWAY_ENVIRONMENT",
    "MYSQLHOST",
    "MYSQLPORT",
    "MYSQLUSER",
    "MYSQL_DATABASE",
    "DATABASE_URL"
]

for var in variables:

    valor = os.environ.get(var)

    if valor:
        print(f"  ✅ {var} = {valor}")
    else:
        print(f"  ❌ {var} = NO DEFINIDA")

print("=" * 70)

print("\nDIAGNÓSTICO SMTP:")
print("=" * 70)

mail_server = app.config.get('MAIL_SERVER')
mail_port = app.config.get('MAIL_PORT', 2525)
mail_user = app.config.get('MAIL_USERNAME')
mail_password = app.config.get('MAIL_PASSWORD')
mail_sender = app.config.get('MAIL_DEFAULT_SENDER')
mail_use_tls = app.config.get('MAIL_USE_TLS', True)

print(f"  MAIL_SERVER: {mail_server or '<NO DEFINIDO>'}")
print(f"  MAIL_PORT: {mail_port}")
print(f"  MAIL_USERNAME: {mail_user or '<NO DEFINIDO>'}")
print(f"  MAIL_PASSWORD: {'CONFIGURADO' if mail_password else '<NO DEFINIDO>'}")
print(f"  MAIL_DEFAULT_SENDER: {mail_sender}")
print(f"  MAIL_USE_TLS: {mail_use_tls}")

if not mail_server or not mail_user or not mail_password:
    print("  ❌ Mail no configurado. Verifica MAILTRAP_* o SMTP_* en el entorno.")
else:
    try:
        with smtplib.SMTP(mail_server, int(mail_port), timeout=10) as server:
            server.ehlo()
            if mail_use_tls:
                server.starttls()
                server.ehlo()
            server.login(mail_user, mail_password)
        print("  ✅ Conexión SMTP y autenticación OK")
    except Exception as e:
        print("  ❌ Error de conexión SMTP:")
        print(f"     {e}")

print("=" * 70)

# ======================
# IMPORTAR DATABASE
# ======================

try:

    from database import Database

    DATABASE_DISPONIBLE = True

    logger.info("Database importado correctamente")

except Exception as e:

    logger.error(f"ERROR IMPORTANDO DATABASE: {e}")
    traceback.print_exc()

# ======================
# IMPORTAR CHATBOX
# ======================

try:

    from controlador.chatbox_controller import chatbox_bp

    app.register_blueprint(chatbox_bp)

    logger.info("chatbox_bp registrado")

except Exception as e:

    logger.error(f"Error importando chatbox_controller: {e}")
    traceback.print_exc()

# ======================
# IMPORTAR SCHEDULER
# ======================

try:

    from controlador.sheduler_job import iniciar_scheduler

    SCHEDULER_DISPONIBLE = True

    logger.info("Scheduler importado correctamente")

except Exception as e:

    logger.warning(f"Scheduler NO disponible: {e}")

# ======================
# IMPORTAR BLUEPRINTS
# ======================

blueprints = [

    (
        'historial_venta',
        'controlador.historial_venta_controller',
        'historial_venta_bp',
        ''
    ),

    (
        'ventas',
        'controlador.ventas_controller',
        'ventas_bp',
        ''
    ),

    (
        'productos',
        'controlador.productos_controller',
        'productos_bp',
        ''
    ),

    (
        'reporte_caja',
        'controlador.reporte_caja_controller',
        'reporte_caja_bp',
        ''
    ),

    (
        'ventas_pdf',
        'controlador.ventas_pdf_controller',
        'ventas_pdf_bp',
        ''
    ),

    (
        'inventario',
        'controlador.inventario_controller',
        'inventario_bp',
        ''
    ),

    (
        'login',
        'controlador.login_controller',
        'login_bp',
        ''
    )
]

for nombre, modulo, blueprint_name, prefijo in blueprints:

    try:

        module = __import__(modulo, fromlist=[blueprint_name])

        bp = getattr(module, blueprint_name)

        if prefijo:
            app.register_blueprint(bp, url_prefix=prefijo)
        else:
            app.register_blueprint(bp)

        logger.info(f"Blueprint '{nombre}' registrado")

    except Exception as e:

        logger.error(f"Error registrando blueprint '{nombre}': {e}")
        traceback.print_exc()

# ======================
# CLIENTES / PROVEEDORES
# ======================

try:

    from controlador.cliente_proveedor_controller import cliente_proveedor_bp

    app.register_blueprint(
        cliente_proveedor_bp,
        url_prefix='/clientes-proveedores'
    )

    logger.info("cliente_proveedor_bp registrado")

except Exception as e:

    logger.error(f"Error registrando cliente_proveedor_bp: {e}")
    traceback.print_exc()

# ======================
# FUNCIONES AUXILIARES
# ======================

def obtener_base_path():

    if getattr(sys, 'frozen', False):

        return (
            sys._MEIPASS
            if hasattr(sys, '_MEIPASS')
            else os.path.dirname(sys.executable)
        )

    return os.path.dirname(os.path.abspath(__file__))


def obtener_ruta_html(nombre_archivo):

    base_path = obtener_base_path()

    mapeo_archivos = {

        'clientes_proveedores.html': 'usuarios.html',

        'usuarios.html': 'usuarios.html',

        'detalle_venta.html': 'detalle_venta.html'
    }

    archivo_real = mapeo_archivos.get(
        nombre_archivo,
        nombre_archivo
    )

    rutas = [

        os.path.join(base_path, 'vista', archivo_real),

        os.path.join(base_path, archivo_real),

        os.path.join(base_path, 'templates', archivo_real)
    ]

    for ruta in rutas:

        if os.path.exists(ruta):
            return ruta

    return None


def servir_html(nombre_archivo):

    try:

        ruta = obtener_ruta_html(nombre_archivo)

        if ruta:

            with open(ruta, 'r', encoding='utf-8') as f:
                return f.read()

        return f"""
        <h1>Archivo no encontrado</h1>
        <p>{nombre_archivo}</p>
        """, 404

    except Exception as e:

        logger.error(f"Error sirviendo HTML: {e}")

        return f"""
        <h1>Error interno</h1>
        <p>{str(e)}</p>
        """, 500

# ======================
# FUNCIONES DE CORREO (MAILTRAP)
# ======================

def enviar_correo(destinatario, asunto, cuerpo_html, cuerpo_texto=None):
    """
    Envía un correo electrónico usando Mailtrap
    Retorna (success, mensaje)
    """
    # Prefer Mailtrap API if API token is available
    try:
        from controlador.mailtrap_client import send_via_mailtrap_api
    except Exception:
        send_via_mailtrap_api = None

    api_token = os.getenv('MAILTRAP_API_TOKEN')

    if api_token and send_via_mailtrap_api:
        success, msg = send_via_mailtrap_api(destinatario, asunto, text=cuerpo_texto, html=cuerpo_html)
        if success:
            logger.info(f"Correo enviado via Mailtrap API a {destinatario}: {asunto}")
            return True, msg
        else:
            logger.warning(f"Fallo Mailtrap API, fallback SMTP: {msg}")

    # Fallback to Flask-Mail if configured
    if not mail_configured:
        logger.error("Mail no inicializado (SMTP) y Mailtrap API no disponible.")
        return False, "Servicio de correo no configurado"

    try:
        msg = Message(
            subject=asunto,
            recipients=[destinatario] if isinstance(destinatario, str) else destinatario,
            html=cuerpo_html,
            body=cuerpo_texto
        )
        mail.send(msg)
        logger.info(f"Correo enviado a {destinatario}: {asunto}")
        return True, "Correo enviado correctamente"
    except Exception as e:
        logger.error(f"Error enviando correo: {e}")
        return False, str(e)

# ======================
# RUTAS HTML
# ======================

@app.route('/')
def login():
    return servir_html('login.html')


@app.route('/inicio')
def inicio():
    return servir_html('inicio.html')


@app.route('/venta')
def venta():
    return servir_html('ventas.html')


@app.route('/productos')
def productos():
    return servir_html('productos.html')


@app.route('/inventario')
def inventario():
    return servir_html('detalle_venta.html')


@app.route('/detalle_venta')
def detalle_venta():
    return redirect('/inventario')


@app.route('/historial_venta')
def historial_venta():
    return servir_html('historial_venta.html')


@app.route('/reporte_caja')
def reporte_caja():
    return servir_html('reporte_caja.html')


@app.route('/usuarios')
def usuarios():
    return servir_html('usuarios.html')


@app.route('/clientes')
def clientes():
    return redirect('/usuarios')

@app.route('/Auxiliar_cliente')
@app.route('/auxiliar_cliente')
def auxiliar_cliente():
    return servir_html('Auxiliar_cliente.html')

@app.route('/prueba')
def prueba():
    return servir_html('prueba.html')

# ======================
# DASHBOARD API
# ======================

@app.route('/api/dashboard/estadisticas')
def dashboard_estadisticas():

    if not DATABASE_DISPONIBLE:

        return jsonify({
            'success': False,
            'message': 'Database no disponible'
        }), 500

    try:

        db = Database()

        productos_result = db.fetch_one(
            "SELECT COUNT(*) as total FROM productos"
        )

        total_productos = (
            productos_result['total']
            if productos_result
            else 0
        )

        ventas_hoy_result = db.fetch_one(
            "SELECT COUNT(*) as total FROM ventas WHERE DATE(fecha_dia) = CURDATE()"
        )

        ventas_hoy = (
            ventas_hoy_result['total']
            if ventas_hoy_result
            else 0
        )

        clientes_result = db.fetch_one(
            "SELECT COUNT(*) as total FROM cliente"
        )

        total_clientes = (
            clientes_result['total']
            if clientes_result
            else 0
        )

        stock_bajo_result = db.fetch_one(
            "SELECT COUNT(*) as total FROM productos WHERE cantidad < 10"
        )

        stock_bajo = (
            stock_bajo_result['total']
            if stock_bajo_result
            else 0
        )

        return jsonify({
            'success': True,
            'estadisticas': {
                'total_productos': total_productos,
                'ventas_hoy': ventas_hoy,
                'total_clientes': total_clientes,
                'stock_bajo': stock_bajo
            }
        })

    except Exception as e:

        logger.error(f"Error dashboard: {e}")

        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# ======================
# STATIC FILES
# ======================

@app.route('/static/<path:filename>')
def serve_static(filename):

    base_path = obtener_base_path()

    static_dirs = [

        os.path.join(base_path, 'static'),

        os.path.join(base_path, 'vista'),

        os.path.join(base_path, 'vista', 'static')
    ]

    for static_dir in static_dirs:

        ruta = os.path.join(static_dir, filename)

        if os.path.exists(ruta):

            return send_from_directory(
                static_dir,
                filename
            )

    return "Archivo no encontrado", 404

# ======================
# HEALTHCHECK RAILWAY
# ======================

@app.route('/api/status')
def api_status():

    estado_db = False
    error_db = None

    if DATABASE_DISPONIBLE:

        try:

            db = Database()

            conn = db.get_connection()

            if conn and conn.is_connected():

                estado_db = True

                conn.close()

        except Exception as e:

            error_db = str(e)

    return jsonify({

        'success': True,
        'status': 'online',
        'timestamp': datetime.datetime.now().isoformat(),
        'railway': os.environ.get('RAILWAY_ENVIRONMENT', 'NO'),
        'database_ok': estado_db,
        'database_error': error_db,
        'scheduler_disponible': SCHEDULER_DISPONIBLE,
        'mail_configured': mail_configured,
        'mail_api_configured': mail_api_configured,
        'python_version': sys.version
    })

# ======================
# ENDPOINTS DE CORREO (MAILTRAP)
# ======================

@app.route('/api/test-email', methods=['POST'])
def test_email():
    """Endpoint para probar envío de correos"""
    if not (mail_configured or mail_api_configured):
        return jsonify({
            'success': False,
            'error': 'Servicio de correo no configurado. Verifica MAILTRAP_API_TOKEN o credenciales SMTP.'
        }), 500
    
    data = request.json
    
    destinatario = data.get('email', 'test@example.com')
    asunto = data.get('asunto', 'Test desde AgroVet')
    mensaje = data.get('mensaje', 'Este es un correo de prueba desde AgroVet')
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>{asunto}</title>
    </head>
    <body style="font-family: Arial, sans-serif; padding: 20px;">
        <div style="max-width: 600px; margin: 0 auto; border: 1px solid #ddd; border-radius: 10px; padding: 20px;">
            <h1 style="color: #2c3e50;">🌾 AgroVet</h1>
            <hr>
            <p>{mensaje}</p>
            <hr>
            <small style="color: #7f8c8d;">Este es un correo automático de AgroVet.</small>
        </div>
    </body>
    </html>
    """
    
    success, error = enviar_correo(destinatario, asunto, html)
    
    if success:
        return jsonify({
            'success': True,
            'message': 'Correo enviado correctamente',
            'to': destinatario
        }), 200
    else:
        return jsonify({
            'success': False,
            'error': error
        }), 500


@app.route('/api/contacto', methods=['POST'])
def contacto():
    """Endpoint para formulario de contacto"""
    if not (mail_configured or mail_api_configured):
        return jsonify({
            'success': False,
            'error': 'Servicio de correo no configurado. Verifica MAILTRAP_API_TOKEN o credenciales SMTP.'
        }), 500
    
    data = request.json
    
    nombre = data.get('nombre', 'Anónimo')
    email = data.get('email', '')
    telefono = data.get('telefono', '')
    mensaje = data.get('mensaje', '')
    
    if not email:
        return jsonify({'success': False, 'error': 'Email es requerido'}), 400
    
    # Enviar confirmación al usuario
    html_usuario = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Gracias por contactarnos</title>
    </head>
    <body style="font-family: Arial, sans-serif; padding: 20px;">
        <div style="max-width: 600px; margin: 0 auto; border: 1px solid #ddd; border-radius: 10px; padding: 20px;">
            <h1 style="color: #2c3e50;">🌾 AgroVet</h1>
            <hr>
            <h2>Hola {nombre}!</h2>
            <p>Gracias por contactarnos. Hemos recibido tu mensaje:</p>
            <div style="background: #f4f4f4; padding: 15px; border-radius: 5px;">
                <p><strong>{mensaje}</strong></p>
            </div>
            <p>Te responderemos a la brevedad.</p>
            <br>
            <p>Saludos,<br>Equipo AgroVet</p>
        </div>
    </body>
    </html>
    """
    
    # Enviar notificación al administrador
    admin_email = os.environ.get('ADMIN_EMAIL', 'admin@agrovet.com')
    html_admin = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Nuevo contacto: {nombre}</title>
    </head>
    <body style="font-family: Arial, sans-serif; padding: 20px;">
        <div style="max-width: 600px; margin: 0 auto; border: 1px solid #ddd; border-radius: 10px; padding: 20px;">
            <h1 style="color: #2c3e50;">🌾 AgroVet - Nuevo mensaje</h1>
            <hr>
            <p><strong>Nombre:</strong> {nombre}</p>
            <p><strong>Email:</strong> {email}</p>
            <p><strong>Teléfono:</strong> {telefono or 'No especificado'}</p>
            <p><strong>Mensaje:</strong></p>
            <div style="background: #f4f4f4; padding: 15px; border-radius: 5px;">
                <p>{mensaje}</p>
            </div>
        </div>
    </body>
    </html>
    """
    
    # Enviar ambos correos
    envios = []
    
    # Al usuario
    success1, msg1 = enviar_correo(email, "Gracias por contactar AgroVet", html_usuario)
    envios.append({"destinatario": "usuario", "success": success1, "message": msg1})
    
    # Al admin
    success2, msg2 = enviar_correo(admin_email, f"Nuevo contacto: {nombre}", html_admin)
    envios.append({"destinatario": "admin", "success": success2, "message": msg2})
    
    return jsonify({
        'success': success1 and success2,
        'envios': envios
    }), 200 if (success1 and success2) else 207

# ======================
# DIAGNÓSTICO PROFUNDO
# ======================

@app.route('/api/diagnostico')
def api_diagnostico():

    diagnostico = {

        'python_version': sys.version,
        'working_directory': os.getcwd(),
        'base_path': obtener_base_path(),
        'railway_environment': os.environ.get('RAILWAY_ENVIRONMENT'),
        'port': os.environ.get('PORT'),
        'scheduler_disponible': SCHEDULER_DISPONIBLE,
        'database_disponible': DATABASE_DISPONIBLE,
        'mail_configured': mail_configured,
        'blueprints': list(app.blueprints.keys()),
        'rutas': [str(rule) for rule in app.url_map.iter_rules()]
    }

    try:

        if DATABASE_DISPONIBLE:

            db = Database()

            conn = db.get_connection()

            if conn and conn.is_connected():

                diagnostico['mysql_connection'] = "OK"

                cursor = conn.cursor()

                cursor.execute("SELECT DATABASE()")

                db_name = cursor.fetchone()

                diagnostico['mysql_database'] = db_name[0] if db_name else None

                cursor.close()
                conn.close()

            else:

                diagnostico['mysql_connection'] = "FAILED"

    except Exception as e:

        diagnostico['mysql_connection'] = "ERROR"
        diagnostico['mysql_error'] = str(e)

    return jsonify(diagnostico)

# ======================
# LOGGING PETICIONES
# ======================

@app.before_request
def before_request():

    if request.path.startswith('/static'):
        return

    logger.info(f"-> {request.method} {request.path}")


@app.after_request
def after_request(response):

    if request.path.startswith('/static'):
        return response

    logger.info(f"<- {response.status_code} {request.path}")

    return response

# ======================
# ERROR HANDLERS
# ======================

@app.errorhandler(404)
def error_404(e):

    return jsonify({
        'success': False,
        'error': 'Ruta no encontrada'
    }), 404


@app.errorhandler(500)
def error_500(e):

    logger.error(f"ERROR 500: {e}")

    return jsonify({
        'success': False,
        'error': 'Error interno del servidor'
    }), 500

# ======================
# MAIN
# ======================

if __name__ == '__main__':

    print("\n" + "=" * 70)
    print("AGROVET YACUANQUER")
    print("=" * 70)

    print("Servidor iniciando...")
    print(f"Base path: {obtener_base_path()}")
    print(f"Python: {sys.version}")

    print("\nRUTAS IMPORTANTES:")
    print("  /api/status")
    print("  /api/diagnostico")
    print("  /api/test-email (POST)")
    print("  /api/contacto (POST)")

    print("=" * 70)

    railway_env = os.environ.get("RAILWAY_ENVIRONMENT")

    # SOLO LOCAL
    if not railway_env:

        try:
            Timer(2, lambda: webbrowser.open_new(
                'http://127.0.0.1:5000'
            )).start()

        except Exception:
            pass

        # SOLO LOCAL
        if SCHEDULER_DISPONIBLE:

            try:
                iniciar_scheduler()
                logger.info("Scheduler iniciado localmente")

            except Exception as e:
                logger.error(f"Error iniciando scheduler: {e}")

        app.run(
            host='0.0.0.0',
            port=int(os.environ.get('PORT', 5000)),
            debug=False,
            use_reloader=False
        )

        # ============================================================
        # DIAGNÓSTICO FINAL
        # ============================================================

        print("\n" + "=" * 70)
        print("DIAGNÓSTICO FINAL")
        print("=" * 70)

        try:

            from apscheduler.schedulers.background import BackgroundScheduler

            print("✅ APScheduler INSTALADO")

        except Exception as e:

            print("❌ APScheduler NO DISPONIBLE")
            print(f"   Error: {e}")

        try:

            import mysql.connector

            print("✅ mysql.connector INSTALADO")

        except Exception as e:

            print("❌ mysql.connector NO DISPONIBLE")
            print(f"   Error: {e}")

        try:

            if DATABASE_DISPONIBLE:

                db = Database()

                conn = db.get_connection()

                if conn and conn.is_connected():

                    print("✅ CONEXIÓN MYSQL EXITOSA")

                    cursor = conn.cursor()

                    cursor.execute("SELECT DATABASE()")

                    db_name = cursor.fetchone()

                    print(f"   Base de datos activa: {db_name[0]}")

                    cursor.close()
                    conn.close()

                else:

                    print("❌ MYSQL NO CONECTADO")

        except Exception as e:

            print("❌ ERROR MYSQL")
            print(f"   {e}")

        print("=" * 70)
        print("FIN DIAGNÓSTICO")
        print("=" * 70)