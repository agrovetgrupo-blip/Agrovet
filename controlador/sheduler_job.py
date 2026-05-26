import smtplib
from email.mime.text import MIMEText
from datetime import date
from database import Database
from config import Config
from controlador.ai_helper import generar_mensaje_proveedor, generar_correo_cobro

SMTP_HOST = Config.MAIL_SERVER
SMTP_PORT = Config.MAIL_PORT
SMTP_USER = Config.MAIL_USERNAME
SMTP_PASSWORD = Config.MAIL_PASSWORD
SMTP_FROM = Config.MAIL_DEFAULT_SENDER
SMTP_USE_TLS = Config.MAIL_USE_TLS


def enviar_correo(destinatario, asunto, cuerpo):
    if not SMTP_HOST or not SMTP_USER or not SMTP_PASSWORD:
        print('❌ SMTP no configurado. Configura SMTP_HOST, SMTP_USER y SMTP_PASSWORD.')
        return False

    try:
        msg = MIMEText(cuerpo, 'plain', 'utf-8')
        msg['Subject'] = asunto
        msg['From'] = SMTP_FROM
        msg['To'] = destinatario

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            if SMTP_USE_TLS:
                server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)

        return True
    except Exception as e:
        print(f'Error SMTP al enviar correo a {destinatario}: {e}')
        return False


def ejecutar_revision_automatica():
    db = Database()
    hoy = date.today()
    
    print(f"[{hoy}] Iniciando revisión automática de Stock y Créditos con IA...")

    # =========================================================================
    # 1. EVALUAR STOCK CRÍTICO Y NOTIFICAR AL PROVEEDOR
    # =========================================================================
    # Buscamos productos con stock < 5 que tengan un proveedor asignado
    productos_criticos = db.fetch_all("""
        SELECT p.id, p.nombre, p.cantidad, prov.nombre_proveedor, prov.telefono, prov.correo
        FROM productos p
        JOIN proveedor prov ON p.proveedor = prov.telefono
        WHERE p.cantidad < 5
    """)
    
    for prod in productos_criticos:
        # Generar texto con IA
        cuerpo_proveedor = generar_mensaje_proveedor(prod['nombre'], prod['cantidad'], prod['nombre_proveedor'])

        if prod['correo'] and prod['correo'].strip() != '':
            asunto_proveedor = f"Recarga de stock solicitada: {prod['nombre']}"
            enviado = enviar_correo(prod['correo'], asunto_proveedor, cuerpo_proveedor)
            if enviado:
                print(f"[Email enviado al proveedor {prod['correo']}]")
            else:
                print(f"[Error enviando email al proveedor {prod['correo']}]")
        else:
            print(f"[Proveedor {prod['nombre_proveedor']} no tiene correo registrado. No se envió notificación.]")

        # Registrar acción en reporte_caja como bitácora sin afectar finanzas
        razon_log = f"IA notificó a Proveedor {prod['nombre_proveedor']} por stock crítico de {prod['nombre']} ({prod['cantidad']} uds)."
        db.execute("""
            INSERT INTO reporte_caja (ingresos, egresos, razon_ingreso, fecha_ingreso, categoria)
            VALUES (0.00, 0.00, %s, NOW(), 'sistema_ia')
        """, (razon_log[:200],)) # Limitamos a 200 caracteres por la estructura de tu columna

    # =========================================================================
    # 2. EVALUAR CRÉDITOS PRÓXIMOS A VENCER Y ENVIAR EMAIL COBRO
    # =========================================================================
    # Buscamos créditos pendientes cuyo vencimiento ocurra en los próximos 7 días
    creditos_por_vencer = db.fetch_all("""
        SELECT c.id, c.saldo_pendiente, c.fecha_vencimiento, cl.nombre, cl.correo
        FROM creditos c
        JOIN cliente cl ON c.cliente_cedula = cl.cedula
        WHERE c.estado = 'pendiente' 
          AND c.fecha_vencimiento BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 7 DAY)
    """)
    
    for cred in creditos_por_vencer:
        # Validamos que el cliente tenga un correo registrado y no esté vacío
        if cred['correo'] and cred['correo'].strip() != "":
            fecha_vence_str = cred['fecha_vencimiento'].strftime('%d/%m/%Y')
            cuerpo_email = generar_correo_cobro(cred['nombre'], cred['saldo_pendiente'], fecha_vence_str)

            asunto_cliente = f'Recordatorio de Cuenta Pendiente - Agrovet'
            enviado = enviar_correo(cred['correo'], asunto_cliente, cuerpo_email)

            if enviado:
                print(f"[Email enviado con éxito a {cred['correo']}]")
                # Registrar el log en la base de datos
                razon_log_cliente = f"IA envió correo preventivo a Cliente {cred['nombre']} por deuda de ${float(cred['saldo_pendiente']):,.0f}."
                db.execute("""
                    INSERT INTO reporte_caja (ingresos, egresos, razon_ingreso, fecha_ingreso, categoria)
                    VALUES (0.00, 0.00, %s, NOW(), 'sistema_ia')
                """, (razon_log_cliente[:200],))
            else:
                print(f"[Error enviando email de cobro a {cred['correo']}]")

# =========================================================================
# CONFIGURACIÓN DEL PLANIFICADOR (SCHEDULER)
# =========================================================================
def iniciar_scheduler():
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
    except ImportError as e:
        print("❌ No se puede iniciar el scheduler: APScheduler no está instalado.")
        print(f"   {e}")
        return

    scheduler = BackgroundScheduler()
    # Se ejecuta todos los días a las 08:00 AM automáticamente
    scheduler.add_job(func=ejecutar_revision_automatica, trigger="cron", hour=8, minute=0)
    scheduler.start()
    print("⏰ Scheduler de IA Agrovet iniciado correctamente. Tareas programadas diariamente a las 8:00 AM.")