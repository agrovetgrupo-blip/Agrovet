# config.py - CONFIGURACIÓN AGROVET YACUANQUER

import os
from pathlib import Path
import re


def env_any(*names, default=None):
    for name in names:
        value = os.getenv(name)
        if value is not None:
            return value
    return default


def env_int(*names, default=0):
    value = env_any(*names)
    try:
        return int(value) if value is not None and str(value).strip() != '' else default
    except ValueError:
        return default


def env_bool(*names, default=False):
    value = env_any(*names)
    if value is None:
        return default
    return str(value).strip().lower() in ('1', 'true', 'yes', 'y')


class Config:
    # Ruta base
    BASE_DIR = Path(__file__).parent.absolute()

    # ========== CONFIGURACIÓN MYSQL - PRIORIDAD RAILWAY ==========

    DB_CONFIG = None

    # Intentar obtener DATABASE_URL de Railway
    if 'DATABASE_URL' in os.environ:
        db_url = os.environ.get('DATABASE_URL')
        print("📡 Usando DATABASE_URL de Railway")

        # Parsear URL: mysql://user:pass@host:port/database
        match = re.search(r'mysql://([^:]+):([^@]+)@([^:]+):(\d+)/(.+)', db_url)

        if match:
            DB_CONFIG = {
                'host': match.group(3),
                'user': match.group(1),
                'password': match.group(2),
                'database': match.group(5),
                'port': int(match.group(4)),
                'charset': 'utf8mb4',
                'use_pure': True,
                'connect_timeout': 10
            }

            print(
                f"✅ Conectando a: "
                f"{match.group(3)}:{match.group(4)} "
                f"DB:{match.group(5)}"
            )

    # Si no hay DATABASE_URL, usar variables MYSQL* de Railway
    if DB_CONFIG is None and 'MYSQLHOST' in os.environ:

        DB_CONFIG = {
            'host': os.environ.get('MYSQLHOST'),
            'user': os.environ.get('MYSQLUSER'),
            'password': os.environ.get('MYSQLPASSWORD'),
            'database': os.environ.get('MYSQL_DATABASE', 'railway'),
            'port': int(os.environ.get('MYSQLPORT', 3306)),
            'charset': 'utf8mb4',
            'use_pure': True,
            'connect_timeout': 10
        }

        print("🚂 Usando variables MYSQL* de Railway")
        print(
            f"✅ Conectando a: "
            f"{DB_CONFIG['host']}:{DB_CONFIG['port']} "
            f"DB:{DB_CONFIG['database']}"
        )

    # Configuración local
    if DB_CONFIG is None:

        DB_CONFIG = {
            'host': 'localhost',
            'user': 'root',
            'password': '12345',
            'database': 'agrovet',
            'port': 3306,
            'charset': 'utf8mb4',
            'use_pure': True,
            'connect_timeout': 10
        }

        print("💻 Usando configuración LOCAL: localhost")

    # EMPRESA
    EMPRESA = {
        'nombre': 'AGROVET YACUANQUER',
        'telefono': '3217470975',
        'direccion': 'Yacuanquer, Nariño',
        'mensaje_pie': 'Sistema de Gestión Agrovet'
    }

    # MÉTODOS DE PAGO
    METODOS_PAGO = [
        'APARTADO',
        'CONTADO',
        'CRÉDITO',
        'NEQUI',
        'TRANSACCIÓN',
        'TARJETA'
    ]

    IVA_PORCENTAJE = 0

    PDF_OPTIONS = {
        'page-size': 'Letter',
        'margin-top': '0.25in',
        'margin-right': '0.25in',
        'margin-bottom': '0.25in',
        'margin-left': '0.25in',
        'encoding': "UTF-8",
        'no-outline': None
    }

    CATEGORIAS = [
        'BIOESTIMULANTES',
        'BIOLOGICOS',
        'COADYUVANTES',
        'CONCENTRADOS',
        'ENMIENDA',
        'FERTILIZANTES',
        'FUNGICIDAS',
        'HERBICIDAS',
        'INSECTICIDAS',
        'MASCOTAS',
        'REGULADOR DE CRECIMIENTO',
        'REPUESTOS BOMBAS Y ESTACIONARIAS',
        'SALES GANADERAS',
        'SEMILLAS',
        'VETERINARIA'
    ]

    PRESENTACIONES = [
        'LITRO',
        'GALON',
        'KILO',
        'LIBRA',
        'UNIDAD',
        'PAQUETE',
        'CAJA',
        'SACO',
        'FRASCO',
        'AMPOLETA',
        'SOBRE',
        'BLOQUE'
    ]

    # ========== CONFIGURACIÓN MAILTRAP / SMTP ==========
    MAIL_SERVER = env_any(
        'MAIL_SERVER',
        'MAILTRAP_HOST',
        'SMTP_HOST'
    , default='sandbox.smtp.mailtrap.io')
    MAIL_PORT = env_int(
        'MAIL_PORT',
        'MAILTRAP_PORT',
        'SMTP_PORT'
    , default=2525)
    MAIL_USERNAME = env_any(
        'MAIL_USERNAME',
        'MAILTRAP_USERNAME',
        'SMTP_USER'
    )
    MAIL_PASSWORD = env_any(
        'MAIL_PASSWORD',
        'MAILTRAP_PASSWORD',
        'SMTP_PASSWORD'
    )
    MAIL_USE_TLS = env_bool(
        'MAIL_USE_TLS',
        'SMTP_USE_TLS'
    , default=True)
    MAIL_USE_SSL = env_bool(
        'MAIL_USE_SSL',
        'SMTP_USE_SSL'
    , default=False)
    MAIL_DEFAULT_SENDER = env_any(
        'MAIL_DEFAULT_SENDER',
        'SMTP_FROM',
        'MAIL_FROM'
    , default='agrovet@example.com')

    @classmethod
    def crear_directorios(cls):
        dirs = [
            cls.BASE_DIR / 'data' / 'logs',
            cls.BASE_DIR / 'data' / 'backup_automatico'
        ]

        for dir_path in dirs:
            dir_path.mkdir(parents=True, exist_ok=True)

    @classmethod
    def formatear_moneda(cls, valor):
        try:
            return (
                f"${float(valor):,.2f}"
                .replace(',', 'X')
                .replace('.', ',')
                .replace('X', '.')
            )
        except:
            return "$0,00"


# Crear directorios
Config.crear_directorios()