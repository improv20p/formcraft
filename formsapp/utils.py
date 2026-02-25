import random
import hmac
import hashlib
import json
import requests

ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'

def nano(size=8):
    return ''.join(random.choice(ALPHABET) for _ in range(size))

# ---- Webhook delivery ----

def deliver_webhooks(form, event, payload: dict):
    from .models import Webhook
    hooks = Webhook.objects.filter(form=form, event=event, is_active=True)
    body = json.dumps(payload, default=str)
    for h in hooks:
        headers = {
            'Content-Type': 'application/json',
            'X-Formcraft-Event': event,
        }
        if h.secret:
            sig = hmac.new(h.secret.encode('utf-8'), body.encode('utf-8'), hashlib.sha256).hexdigest()
            headers['X-Formcraft-Signature'] = f'sha256={sig}'
        try:
            requests.post(h.url, data=body, headers=headers, timeout=5)
        except Exception:
            # In production, add retry/queue & logging
            pass
