# AGROVET YACUANQUER

**AGROVET** es un sistema de gestión comercial para agroinsumos, ventas y clientes, desarrollado en Python con Flask, diseñado para funcionar en Windows y con soporte adicional para despliegue en Railway.

---

## 🌾 Visión general

Este proyecto ofrece una interfaz administrativa para:
- Gestión de ventas y cajas
- Control de inventario de productos agrícolas y veterinarios
- Registro y consulta de clientes y proveedores
- Historial de ventas y reportes de caja
- Gestión de usuarios y autenticación
- Generación de documentos PDF y manejo de créditos
- Envío de correos usando Flask-Mail o Mailtrap

---

## 🧩 Tecnologías usadas

- Python 3.11.9
- Flask
- Flask-Mail
- MySQL / MariaDB
- pdfkit / xhtml2pdf / ReportLab para generación de PDFs
- Waitress / Gunicorn como servidor WSGI
- JavaScript + HTML + CSS en la interfaz frontend

---

## 📂 Estructura principal del proyecto

- `main.py` - aplicación Flask principal y registro de blueprints
- `config.py` - configuración de base de datos, correo, PDF y constantes
- `database.py` - helper de conexión a MySQL
- `setup_database.py` - script para crear o inicializar la base de datos
- `controlador/` - controladores de la aplicación
- `modelo/` - modelos de datos para clientes, productos, ventas, inventario
- `templates/` - plantillas HTML de Flask
- `static/` - recursos estáticos (CSS, JS, imágenes)
- `vista/` - vistas HTML adicionales usadas por la interfaz
- `requirements.txt` - dependencias Python
- `railway.json` - configuración de despliegue en Railway
- `README_INSTALACION.txt` - guía corta de instalación

---

## 🚀 Características principales

- Login y control de acceso por roles
- Panel administrativo con módulos:
  - Ventas
  - Productos
  - Inventario
  - Clientes
  - Usuarios
  - Historial de ventas
  - Reporte de caja
- Vista especial `Auxiliar_cliente` para el soporte de auxiliares
- API interna para estado, diagnóstico, email de prueba y contacto
- Generación de PDF y facturación
- Conexión configurable local y vía Railway / variables de entorno
- Logging y diagnóstico de ejecución

---

## ⚙️ Dependencias

Dependencias principales incluidas en `requirements.txt`:

- Flask
- Flask-Mail
- mysql-connector-python
- pdfkit
- waitress
- gunicorn
- APScheduler
- python-dotenv
- openai
- xhtml2pdf
- reportlab
- Pillow

---

## 🛠️ Configuración

### 1. Base de datos

Se recomienda usar MySQL o MariaDB.

- Base de datos local por defecto:
  - host: `localhost`
  - user: `root`
  - password: `12345`
  - database: `agrovet`
  - port: `3306`

- Si se despliega en Railway, `config.py` detecta automáticamente:
  - `DATABASE_URL`
  - `MYSQLHOST`, `MYSQLUSER`, `MYSQLPASSWORD`, `MYSQL_DATABASE`, `MYSQLPORT`

### 2. Variables de entorno

Se pueden usar variables de entorno para ajustar la aplicación sin editar el código.

- `PORT`
- `MYSQLHOST`
- `MYSQLPORT`
- `MYSQLUSER`
- `MYSQLPASSWORD`
- `MYSQL_DATABASE`
- `DATABASE_URL`
- `MAIL_SERVER`
- `MAIL_PORT`
- `MAIL_USERNAME`
- `MAIL_PASSWORD`
- `MAIL_DEFAULT_SENDER`
- `MAIL_USE_TLS`
- `MAILTRAP_API_TOKEN`

---

## 🧪 Instalación local

1. Clonar o copiar el repositorio en Windows.
2. Crear un entorno virtual y activarlo:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

3. Instalar dependencias:

```powershell
pip install -r requirements.txt
```

4. Preparar la base de datos:

- Ejecutar `setup_database.py` o usar `setup_database.exe` si está disponible.
- Alternativamente importar `AgroVet.sql` en MySQL.

5. Configurar `config.py` o las variables de entorno según tus credenciales MySQL y SMTP.

6. Ejecutar la aplicación:

```powershell
python main.py
```

7. Abrir en el navegador:

```text
http://localhost:5000
```

---

## 🧾 Ejecución desde el binario

El proyecto contiene archivos de compilación para ejecutables:

- `AGROVET.exe` - versión compilada de la aplicación
- `setup_database.exe` - instalador/builder de la base de datos

También hay scripts de soporte:

- `crear_exe.bat`
- `run.bat`

---

## 🌐 Despliegue en Railway

Para desplegar en Railway, asegúrate de definir las variables de entorno necesarias y utiliza `railway.json`.

- `DATABASE_URL` o variables `MYSQL*`
- `PORT`
- `MAILTRAP_API_TOKEN` o `MAIL_*`

---

## 📌 Endpoints útiles

- `/` - login
- `/inicio` - panel principal
- `/venta` - módulo de ventas
- `/productos` - catálogo de productos
- `/inventario` - control de inventario
- `/historial_venta` - historial de ventas
- `/reporte_caja` - reporte de caja
- `/usuarios` - administración de usuarios
- `/clientes` - gestión de clientes
- `/Auxiliar_cliente` o `/auxiliar_cliente` - módulo de atención auxiliar

API internas:
- `/api/status`
- `/api/diagnostico`
- `/api/test-email`
- `/api/contacto`
- `/api/dashboard/estadisticas`

---

## 📁 Controladores relevantes

La aplicación usa blueprints en `controlador/`:

- `chatbox_controller.py`
- `cliente_proveedor_controller.py`
- `historial_venta_controller.py`
- `inventario_controller.py`
- `login_controller.py`
- `mail_helper.py`
- `mailtrap_client.py`
- `productos_controller.py`
- `reporte_caja_controller.py`
- `sheduler_job.py`
- `ventas_controller.py`
- `ventas_pdf_controller.py`

---

## 💡 Consejos

- Si la app no carga, revisa que MySQL esté activo y que la base de datos `agrovet` exista.
- Si el correo no funciona, verifica `MAIL_SERVER`, `MAIL_USERNAME` y `MAIL_PASSWORD`.
- Para depurar, usa la salida de `main.py` y `config.py` donde se imprimen diagnósticos iniciales.

---

## 📜 Licencia

Incluye tu licencia aquí si corresponde.

---

## ✨ Nota final

Este proyecto está pensado para gestión de comercio agropecuario en entorno local Windows, con soporte para despliegue web y generación de documentos comerciales. Ajusta `config.py` y las variables de entorno según tu servidor de bases de datos y correo.
