# پنل VIDA AI

VIDA AI یک سطح جدا از سرویس MCP و اتصال ChatGPT است. مسیرهای `/mcp`، OAuth فعلی و وب‌هوک‌های موجود تغییر داده نشده‌اند. این سند فقط نحوه اجرای نسخه آزمایشی را توضیح می‌دهد و انتشار روی Render را انجام نمی‌دهد.

## اجرای محلی

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
export VIDA_ENVIRONMENT=development
export VIDA_PANEL_SECRET=change-me
export VIDA_PANEL_DEV_OUTBOX=true
export VIDA_PANEL_ADMIN_EMAILS=owner@example.com
python -m app.run
```

سپس در مرورگر رابط اصلاح‌شده را در `http://127.0.0.1:8080/vida-ui` و پنل قبلی را در `http://127.0.0.1:8080/panel` باز کنید.
مستندات معماری یکپارچه: [VIDA_AI_ARCHITECTURE.md](VIDA_AI_ARCHITECTURE.md) و برنامه: [VIDA_AI_FULLSTACK_INTEGRATION_PLAN.md](VIDA_AI_FULLSTACK_INTEGRATION_PLAN.md).

دامنهٔ سایت `https://vida-ai.solarsanj.ir` است. ریشهٔ این دامنه به `/panel` می‌رود. رکورد DNS باید `CNAME` نام `vida-ai` به `vida-pvsolar.onrender.com` باشد. نشانی بازگشت گوگل:

`https://vida-ai.solarsanj.ir/panel/api/auth/google/callback`

با `VIDA_PANEL_DEV_OUTBOX=true` کد ورود در `data/panel_outbox/` ذخیره می‌شود و در پاسخ API برنمی‌گردد. این صندوق فقط خارج از production و Render فعال است. برای ارسال واقعی، متغیرهای `VIDA_PANEL_SMTP_*` را تنظیم کنید.

## آنچه فعال است

- ورود و ثبت‌نام با ایمیل، نشست HttpOnly، خروج، پروژه، گفت‌وگو، تحلیل و گزارش
- موتورهای متصل: اندازه‌گذاری سامانه، رشته ماژول، باتری، برآورد تولید، مدل مالی، افت ولتاژ کابل
- سه اشتراک: ماهانه €9.99 / ۳۰ روز، سالانه €99 / ۳۶۵ روز، مادام‌العمر €299 با سهمیه مصرف منصفانه
- مدیر از `VIDA_PANEL_ADMIN_EMAILS` در سرور شناخته می‌شود و استفاده رایگان دارد

## آنچه تا تکمیل تنظیمات غیرفعال است

| قابلیت | شرط فعال شدن |
|---|---|
| ورود گوگل | `VIDA_PANEL_GOOGLE_CLIENT_ID` و رمز و نشانی بازگشت |
| پرداخت واقعی زرین‌پال / یک‌پی | `VIDA_PANEL_PAYMENT_MODE=live` به‌علاوه شناسه پذیرنده. قیمت ریالی را مدیر در پنل ثبت می‌کند |
| دریافت اتصال سولارسنج | `VIDA_PANEL_SOLARSANJ_CONNECTOR_SECRET` |
| خواندن پروژه از سولارسنج | نشانی `https` و توکن API. دسترسی به پایگاه داده سولارسنج وجود ندارد |

پرداخت آزمایشی یا سندباکس اشتراک را فعال نمی‌کند و به‌عنوان پرداخت live ذخیره نمی‌شود. هیچ بخشی از این کار بدون دستور جداگانه روی سرویس Render منتشر نمی‌شود.

## آزمون

```bash
python -m pytest -q tests/test_vida_panel.py
```
