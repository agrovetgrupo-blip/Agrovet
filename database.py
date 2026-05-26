# database.py - CONEXIÓN MYSQL OPTIMIZADA PARA RAILWAY

import os
import time
import logging
import mysql.connector

from mysql.connector import Error, pooling

logger = logging.getLogger(__name__)


# ========== CONFIGURACIÓN ==========

def get_db_config():

    # Railway MYSQL*
    if 'MYSQLHOST' in os.environ:

        config = {
            'host': os.environ.get('MYSQLHOST'),
            'user': os.environ.get('MYSQLUSER'),
            'password': os.environ.get('MYSQLPASSWORD'),
            'database': os.environ.get('MYSQL_DATABASE', 'railway'),
            'port': int(os.environ.get('MYSQLPORT', 3306)),
            'charset': 'utf8mb4',
            'use_pure': True,
            'connect_timeout': 10
        }

        print(
            f"🚂 Configuración Railway: "
            f"{config['host']}:{config['port']} "
            f"DB:{config['database']}"
        )

        return config

    # DATABASE_URL
    if 'DATABASE_URL' in os.environ:

        import re

        db_url = os.environ.get('DATABASE_URL')

        match = re.search(
            r'mysql://([^:]+):([^@]+)@([^:]+):(\d+)/(.+)',
            db_url
        )

        if match:

            config = {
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
                f"📡 Configuración DATABASE_URL: "
                f"{config['host']}:{config['port']}"
            )

            return config

    # Fallback local
    print("💻 Usando configuración local")

    return {
        'host': 'localhost',
        'user': 'root',
        'password': '12345',
        'database': 'agrovet',
        'port': 3306,
        'charset': 'utf8mb4',
        'use_pure': True,
        'connect_timeout': 10
    }


DB_CONFIG = get_db_config()


# ========== DATABASE CLASS ==========

class Database:

    _instance = None
    _connection_pool = None

    def __new__(cls):

        if cls._instance is None:
            cls._instance = super(Database, cls).__new__(cls)

        return cls._instance

    def _init_pool(self):

        if self._connection_pool:
            return

        try:

            print("🔌 Inicializando pool MySQL...")
            print(f"   Host: {DB_CONFIG.get('host')}")
            print(f"   DB: {DB_CONFIG.get('database')}")

            self._connection_pool = pooling.MySQLConnectionPool(
                pool_name="agrovet_pool",
                pool_size=5,
                pool_reset_session=True,
                **DB_CONFIG
            )

            print("✅ Pool MySQL inicializado")

        except Error as e:

            print(f"❌ Error creando pool: {e}")

            self._connection_pool = None

            raise

    def get_connection(self):

        # Lazy initialization
        if not self._connection_pool:

            retries = 3

            for attempt in range(retries):

                try:

                    self._init_pool()
                    break

                except Exception as e:

                    print(
                        f"⚠️ Error iniciando pool "
                        f"(intento {attempt + 1}/{retries}): {e}"
                    )

                    time.sleep(2)

            if not self._connection_pool:
                raise Exception("❌ No se pudo inicializar el pool MySQL")

        try:

            conn = self._connection_pool.get_connection()

            if not conn.is_connected():
                conn.reconnect(attempts=2, delay=1)

            return conn

        except Error as e:

            print(f"❌ Error obteniendo conexión: {e}")

            raise

    def connect(self):
        return self.get_connection()

    def fetch_one(self, query, params=None):

        conn = None
        cursor = None

        try:

            conn = self.get_connection()

            cursor = conn.cursor(dictionary=True)

            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)

            result = cursor.fetchone()

            conn.commit()

            return result

        except Error as e:

            logger.error(f"Error fetch_one: {e}")

            if conn:
                conn.rollback()

            raise

        finally:

            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    def fetch_all(self, query, params=None):

        conn = None
        cursor = None

        try:

            conn = self.get_connection()

            cursor = conn.cursor(dictionary=True)

            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)

            result = cursor.fetchall()

            conn.commit()

            return result

        except Error as e:

            logger.error(f"Error fetch_all: {e}")

            if conn:
                conn.rollback()

            raise

        finally:

            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    def execute(self, query, params=None, return_lastrowid=False):

        conn = None
        cursor = None

        try:

            conn = self.get_connection()

            cursor = conn.cursor()

            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)

            conn.commit()

            if return_lastrowid:
                return cursor.lastrowid

            return cursor.rowcount

        except Error as e:

            logger.error(f"Error execute: {e}")

            if conn:
                conn.rollback()

            raise

        finally:

            if cursor:
                cursor.close()

            if conn and conn.is_connected():
                conn.close()

    def fetch_scalar(self, query, params=None):

        result = self.fetch_one(query, params)

        if result:
            return list(result.values())[0]

        return None

    def disconnect(self):

        try:

            self._connection_pool = None

            print("🔌 Pool MySQL cerrado")

        except:
            pass


# Instancia global LAZY
db = Database()