"""Read-only release gate. Run in Render with existing secret environment.

Never prints API keys, database URLs, Whop customer data, or raw responses.
"""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.vida_commerce import Whop, CommerceError, plans


def main():
    try:
        provider = Whop()
        products = provider.validate_catalog()
    except CommerceError as exc:
        print(json.dumps({"verified": False, "reason": str(exc)}))
        return 1
    print(json.dumps({"verified": True, "plans": [{"key": p.key, "id": p.id,
        "usd_price": str(p.price), "billing_days": p.period, "trial_days": p.trial,
        "product_id": products[p.key]} for p in plans().values()]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
