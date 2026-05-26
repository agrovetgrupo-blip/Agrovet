#!/usr/bin/env python
"""Script de diagnóstico para verificar configuración en Railway"""
import os
import sys

print("=" * 60)
print("DIAGNÓSTICO DE CONFIGURACIÓN - AGROVET")
print("=" * 60)

# 1. Verificar variables de entorno
print("\n📌 VARIABLES DE ENTORNO DETECTADAS:")
railway_vars = ['DATABASE_URL', 'MYSQLHOST', 'MYSQLUSER', 'MYSQLPASSWORD', 'MYSQL_DATABASE', 'MYSQLPORT', 'RAILWAY_ENVIRONMENT']
for var in railway_vars:
    value = os.environ.get(var)
    if value:
        # Ocultar contraseña
        if 'PASSWORD' in var or 'PASS' in var:
            value = value[:10] + "..." if len(value) > 10 else "***"
        print(f"  ✅ {var} = {value}")
    else:
        print(f"  ❌ {var} = NO DEFINIDA")

# 2. Verificar archivo config.py
print("\n📌 ARCHIVO config.py:")
try:
    import config
    print(f"  ✅ config.py importado correctamente")
    print(f"  📍 Ruta: {config.__file__}")
    
    # Verificar DB_CONFIG
    if hasattr(config, 'Config'):
        db_config = config.Config.DB_CONFIG
        print(f"\n  📊 DB_CONFIG actual:")
        print(f"     host: {db_config.get('host')}")
        print(f"     database: {db_config.get('database')}")
        print(f"     user: {db_config.get('user')}")
        print(f"     port: {db_config.get('port')}")
    else:
        print(f"  ❌ Config class no encontrada")
        
except ImportError as e:
    print(f"  ❌ Error importando config.py: {e}")
except Exception as e:
    print(f"  ❌ Error: {e}")

# 3. Verificar archivo database.py
print("\n📌 ARCHIVO database.py:")
try:
    import database
    print(f"  ✅ database.py importado correctamente")
    print(f"  📍 Ruta: {database.__file__}")
    
    # Verificar instancia db
    if hasattr(database, 'db'):
        print(f"  ✅ Instancia db creada")
    else:
        print(f"  ❌ Instancia db no encontrada")
        
except ImportError as e:
    print(f"  ❌ Error importando database.py: {e}")
except Exception as e:
    print(f"  ❌ Error: {e}")

# 4. Probar conexión a MySQL
print("\n📌 PROBANDO CONEXIÓN MYSQL:")
try:
    import mysql.connector
    
    # Intentar conectar con variables de entorno primero
    if 'MYSQLHOST' in os.environ:
        print("  🔄 Intentando conectar con variables MYSQL*...")
        conn = mysql.connector.connect(
            host=os.environ.get('MYSQLHOST'),
            user=os.environ.get('MYSQLUSER'),
            password=os.environ.get('MYSQLPASSWORD'),
            database=os.environ.get('MYSQL_DATABASE', 'railway'),
            port=int(os.environ.get('MYSQLPORT', 3306))
        )
        print("  ✅ Conexión exitosa con MYSQL*!")
        conn.close()
    elif 'DATABASE_URL' in os.environ:
        print("  🔄 Intentando conectar con DATABASE_URL...")
        import re
        db_url = os.environ.get('DATABASE_URL')
        match = re.search(r'mysql://([^:]+):([^@]+)@([^:]+):(\d+)/(.+)', db_url)
        if match:
            conn = mysql.connector.connect(
                host=match.group(3),
                user=match.group(1),
                password=match.group(2),
                database=match.group(5),
                port=int(match.group(4))
            )
            print("  ✅ Conexión exitosa con DATABASE_URL!")
            conn.close()
        else:
            print("  ❌ No se pudo parsear DATABASE_URL")
    else:
        print("  ⚠️ No hay variables de entorno de BD definidas")
        
except Exception as e:
    print(f"  ❌ Error de conexión: {e}")

# 5. Verificar versión de archivos
print("\n📌 VERSIÓN DE ARCHIVOS:")
try:
    import hashlib
    files_to_check = ['config.py', 'database.py', 'main.py']
    for file in files_to_check:
        if os.path.exists(file):
            with open(file, 'rb') as f:
                md5 = hashlib.md5(f.read()).hexdigest()
            print(f"  📄 {file}: {md5[:16]}...")
        else:
            print(f"  ❌ {file}: NO EXISTE")
except Exception as e:
    print(f"  Error: {e}")

print("\n" + "=" * 60)
print("FIN DEL DIAGNÓSTICO")
print("=" * 60)