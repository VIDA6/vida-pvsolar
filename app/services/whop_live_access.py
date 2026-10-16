"""Authoritative Whop product access for a separately verified account link."""
import json
import re
import os
from urllib.request import Request, urlopen


class WhopAccessUnavailable(RuntimeError):
    pass


def configured_product_company() -> str:
    """Resolve the configured product's company from the authoritative API."""
    product_id = os.getenv("VIDA_WHOP_PRODUCT_ID", "")
    api_key = os.getenv("VIDA_WHOP_API_KEY", "") or os.getenv("WHOP_API_KEY", "")
    if not api_key or not re.fullmatch(r"prod_[A-Za-z0-9_]{1,128}", product_id):
        raise ValueError("WHOP_PRODUCT_NOT_CONFIGURED")
    request = Request("https://api.whop.com/api/v1/products/" + product_id,
        headers={"Authorization": "Bearer " + api_key, "Accept": "application/json"})
    with urlopen(request, timeout=8) as response:
        raw = response.read(65537)
        if response.status != 200 or len(raw) > 65536:
            raise ValueError("WHOP_PRODUCT_UNAVAILABLE")
        payload = json.loads(raw)
    if not isinstance(payload, dict) or payload.get("id") != product_id:
        raise ValueError("WHOP_PRODUCT_MISMATCH")
    # Legacy Whop calls this company; the current resource calls it account.
    company = payload.get("company") or payload.get("account")
    company_id = company.get("id") if isinstance(company, dict) else None
    if not isinstance(company_id, str) or not re.fullmatch(r"biz_[A-Za-z0-9_]{1,128}", company_id):
        raise ValueError("WHOP_COMPANY_MISSING")
    configured = os.getenv("VIDA_WHOP_COMPANY_ID", "")
    if configured and configured != company_id:
        raise ValueError("WHOP_COMPANY_MISMATCH")
    return company_id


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
                raise WhopAccessUnavailable("WHOP_ACCESS_UNAVAILABLE")
            raw = response.read(65537)
            if len(raw) > 65536:
                raise WhopAccessUnavailable("WHOP_ACCESS_UNAVAILABLE")
            payload = json.loads(raw)
        if not isinstance(payload, dict) or not isinstance(payload.get('has_access'), bool):
            raise WhopAccessUnavailable("WHOP_ACCESS_UNAVAILABLE")
        return payload['has_access']
    except (OSError, ValueError, TimeoutError):
        raise WhopAccessUnavailable("WHOP_ACCESS_UNAVAILABLE") from None

