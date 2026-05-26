import os
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from controlador.mailtrap_client import send_via_mailtrap_api

logger = logging.getLogger(__name__)


def enviar_correo_chat(destinatario, asunto, cuerpo_html, cuerpo_texto=None):
    """Envía correo usando Mailtrap API o SMTP directamente desde el chat."""
    if not destinatario:
        return False, 'Destinatario no definido'

    api_token = os.getenv('MAILTRAP_API_TOKEN')
    if api_token:
        success, msg = send_via_mailtrap_api(destinatario, asunto, text=cuerpo_texto, html=cuerpo_html)
        if success:
            return True, 'Correo enviado vía Mailtrap API'
        logger.warning(f'Fallo Mailtrap API: {msg}')

    smtp_host = os.getenv('MAIL_SERVER') or os.getenv('MAILTRAP_HOST')
    smtp_port = int(os.getenv('MAIL_PORT', os.getenv('MAILTRAP_PORT', 2525)))
    smtp_user = os.getenv('MAIL_USERNAME') or os.getenv('MAILTRAP_USERNAME')
    smtp_pass = os.getenv('MAIL_PASSWORD') or os.getenv('MAILTRAP_PASSWORD')
    smtp_from = os.getenv('MAIL_DEFAULT_SENDER') or os.getenv('MAIL_FROM') or 'no-reply@agrovet.com'
    smtp_use_tls = os.getenv('MAIL_USE_TLS', 'True').lower() in ('1', 'true', 'yes')

    if not smtp_host or not smtp_user or not smtp_pass:
        return False, 'No hay configuración SMTP válida en el entorno.'

    try:
        message = MIMEMultipart('alternative')
        message['Subject'] = asunto
        message['From'] = smtp_from
        message['To'] = destinatario

        if cuerpo_texto:
            message.attach(MIMEText(cuerpo_texto, 'plain', 'utf-8'))
        message.attach(MIMEText(cuerpo_html, 'html', 'utf-8'))

        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            if smtp_use_tls:
                server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_from, [destinatario], message.as_string())

        return True, 'Correo enviado vía SMTP'

    except Exception as e:
        logger.exception('Error enviando correo desde chat')
        return False, str(e)
