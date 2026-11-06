"""One private local engine process. No provider, database, or network tools."""
import json
import sys

from .engineering import run_tool
from .errors import PanelError


def main():
    try:
        request = json.loads(sys.stdin.buffer.read(100_001))
        result = run_tool(request["tool"], request["inputs"])
        response = {"ok": True, "result": result}
    except PanelError as exc:
        response = {"ok": False, "status": exc.status, "code": exc.code, "message": exc.message}
    except Exception:
        response = {"ok": False, "status": 500, "code": "WORKFLOW_ENGINE_FAILED",
                    "message": "اجرای این مرحله انجام نشد؛ نتیجه‌ای ثبت نشد."}
    sys.stdout.write(json.dumps(response, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
