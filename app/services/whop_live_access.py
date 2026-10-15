"""Authoritative Whop product access for a separately verified account link."""
import json
import re
from urllib.request import Request, urlopen


def check_product_access(user_id: str, product_id: str, api_key: str) -> bool:
    if not api_key or not re.fullmatch(r'user_[A-Za-z0-9_]{1,128}', user_id):
        return False
    if not re.fullmatch(r'prod_[A-Za-z0-9_]{1,128}', product_id):
        return False
    request = Request(
        f'https://api.whop.com/api/v1/users/{user_id}/access/{product_id}',
        headers={'Authorization': 'Bearer ' + api_key, 'Accept': 'application/json'},
    )
    try:
        with urlopen(request, timeout=8) as response:
            if response.status != 200:
                return False
            raw = response.read(65537)
            if len(raw) > 65536:
                return False
            payload = json.loads(raw)
        return isinstance(payload, dict) and payload.get('has_access') is True
    except (OSError, ValueError, TimeoutError):
        return False
