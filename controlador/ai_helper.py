import os
from pathlib import Path

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

# Importamos dotenv para cargar la clave si usas un archivo .env
try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(path=None):
        return None

# Carga las variables del archivo .env desde la raíz del proyecto si existe
project_root = Path(__file__).resolve().parent.parent
load_dotenv(project_root / '.env')

# Inicializa el cliente de OpenAI si está disponible.
# os.environ.get buscará la variable "OPENAI_API_KEY" en tu sistema o en tu archivo .env
client = None
api_key = os.environ.get("OPENAI_API_KEY")
if OpenAI is not None and api_key:
    client = OpenAI(api_key=api_key)


def generar_mensaje_proveedor(producto_nombre, cantidad_actual, proveedor_nombre):
    """Genera el cuerpo de un correo para solicitar reabastecimiento al proveedor."""
    prompt = (
        f"Eres el asistente automático de compras de la Agroveterinaria Agrovet.\n"
        f"Redacta un correo electrónico corto, claro y cordial para nuestro proveedor {proveedor_nombre}.\n"
        f"Indícale que nos queda poco stock del producto '{producto_nombre}' (actualmente quedan {cantidad_actual} unidades)\n"
        f"y que requerimos un nuevo pedido pronto. Mantén un tono profesional, respetuoso y de colaboración."
    )

    if client is None:
        return "Error generando mensaje IA: cliente OpenAI no disponible."

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Eres un asistente administrativo de compras eficiente y cordial."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=150
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"Error generando mensaje IA: {str(e)}"


def generar_correo_cobro(cliente_nombre, saldo, fecha_vencimiento):
    """Genera el cuerpo de un correo electrónico persuasivo y amable para recordar un pago."""
    prompt = (
        f"Eres el encargado de cartera de la Agroveterinaria Agrovet.\n"
        f"Escribe un correo electrónico muy respetuoso y amable para el cliente {cliente_nombre}.\n"
        f"Recuérdale que tiene un saldo pendiente de ${float(saldo):,.0f} el cual vence el {fecha_vencimiento}.\n"
        f"Incentívalo a acercarse al local o ponerse en contacto para conocer los métodos de pago disponibles.\n"
        f"El tono debe ser empático, servicial y profesional, sin sonar amenazante."
    )

    if client is None:
        return "Error generando correo IA: cliente OpenAI no disponible."

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Eres un asistente de cobranza empático, respetuoso y profesional."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=250
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        return f"Error generando correo IA: {str(e)}"


def generar_respuesta_abierta(prompt, contexto_db=None):
    """Genera una respuesta abierta de IA y proporciona uso de tokens."""
    if client is None:
        return "Error generando respuesta IA: cliente OpenAI no disponible.", ""

    try:
        system_prompt = (
            "Eres un asistente especializado en ayudar al equipo de AgroVet. "
            "Responde de forma clara, concisa y útil. "
            "Si tienes datos del sistema, úsalos para entregar respuestas precisas basadas en la información real de la base de datos. "
            "No inventes valores cuando se trate de datos de inventario, clientes, proveedores o ventas."
        )

        user_prompt = prompt
        if contexto_db:
            user_prompt = (
                f"A continuación tienes datos actuales extraídos de la base de datos de AgroVet:\n\n{contexto_db}\n\n"
                f"Responde a la siguiente consulta usando estos datos cuando sea pertinente:\n{prompt}"
            )

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7,
            max_tokens=500
        )

        contenido = response.choices[0].message.content.strip()
        usage = None
        if hasattr(response, 'usage'):
            usage = response.usage
        elif isinstance(response, dict):
            usage = response.get('usage', {})
        total_tokens = 0
        if usage is not None:
            if isinstance(usage, dict):
                total_tokens = usage.get('total_tokens', 0) or 0
            else:
                total_tokens = getattr(usage, 'total_tokens', 0) or 0

        max_context = 4096
        tokens_restantes = max_context - total_tokens
        if tokens_restantes < 0:
            tokens_restantes = 0

        if tokens_restantes >= 1200:
            recomendacion = "Sí, puedes hacer otra pregunta de gran magnitud."
        elif tokens_restantes >= 500:
            recomendacion = "Puedes hacer otra pregunta, pero trata de mantenerla más concisa."
        else:
            recomendacion = "El contexto está cerca del límite; si es una pregunta muy extensa, inicia una nueva conversación."

        info = f"Tokens usados: {total_tokens}. Tokens restantes estimados: {tokens_restantes}. {recomendacion}"
        return contenido, info

    except Exception as e:
        return f"Error generando respuesta IA: {str(e)}", ""
