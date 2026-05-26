import os
import logging

logger = logging.getLogger(__name__)

try:
    import mailtrap as mt
except Exception:
    mt = None


def send_via_mailtrap_api(to, subject, text=None, html=None, inbox_id=None):
    """Send an email using Mailtrap Python client when API token is available.

    Expects environment variables: MAILTRAP_API_TOKEN and optionally MAILTRAP_INBOX_ID.
    Returns (success: bool, message: str)
    """
    token = os.getenv('MAILTRAP_API_TOKEN')
    if not token:
        return False, 'MAILTRAP_API_TOKEN not set'

    if mt is None:
        return False, 'mailtrap package not installed'

    try:
        sender = mt.Address(email=os.getenv('MAILTRAP_API_SENDER', 'no-reply@agrovet.com'),
                            name=os.getenv('MAILTRAP_API_SENDER_NAME', 'AgroVet'))

        recipients = [mt.Address(email=to)] if isinstance(to, str) else [mt.Address(email=t) for t in to]

        mail = mt.Mail(
            sender=sender,
            to=recipients,
            subject=subject,
            text=text or '',
            html=html,
            category=os.getenv('MAILTRAP_API_CATEGORY', 'agrovet')
        )

        inbox = inbox_id or os.getenv('MAILTRAP_INBOX_ID')
        client = mt.MailtrapClient(token=token, sandbox=True, inbox_id=int(inbox) if inbox else None)

        resp = client.send(mail)

        # resp may be an object; convert to str for message
        return True, str(resp)

    except Exception as e:
        logger.exception('Mailtrap API send failed')
        return False, str(e)
