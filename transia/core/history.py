"""Who built what, version by version (shown in the About page).

To record a new release, add ONE entry at the top of ``RELEASES`` (newest first) and, for a new person, one entry in
``DEVELOPERS``. A test checks that the newest entry matches ``__version__``, so a release cannot go out without it.
"""
from __future__ import annotations

from ..i18n import tr

DEVELOPERS = {
    "farjad": {"name": "FarjadShp (Ali)", "profile": "https://github.com/FarjadShp", "github": "https://github.com/FarjadShp/Transia",
               "role": tr("سازنده‌ی پروژه‌ی اصلی (نسخه‌ی ویندوز)")},
    "hamid": {"name": "Hamidware-x (Hamid Reza)", "profile": "https://github.com/Hamidware-x", "github": "https://github.com/Hamidware-x/Transia",
              "role": tr("نسخه‌ی لینوکس و قابلیت‌های بعدی")},
}

# "added": new features   "changed": improvements to existing things   "fixed": bugs removed
RELEASES = [
    {"version": "0.6.0", "date": "2026-12-16", "dev": "hamid",
     "added": [tr("نسخه‌ی اختصاصی ویندوز با فایل نصب Setup.exe در بخش Releases (نصب با چند کلیک، بدون نیاز به Python)"),
               tr("ضبط صدای سیستم و میکروفون در ویندوز برای زیرنویس زنده‌ی فیلم و صدا (WASAPI)"),
               tr("پنهان شدن پنجره‌ی Chrome/Edge در ویندوز پس از شروع شنیدن")],
     "changed": [tr("نام فایل‌های دانلودی روشن‌تر شد: نسخه‌ی ویندوز و نسخه‌ی لینوکس (فدورا، ردهت، دبیان، اوبونتو) جدا نام‌گذاری شده‌اند"),
                 tr("راهنمای داخل برنامه میانبرهای هر سیستم‌عامل را جدا نشان می‌دهد"),
                 tr("پیدا کردن خودکار Chrome، Edge و Tesseract در ویندوز"),
                 tr("اصلاح‌های نوشتاری و جزئی در متن‌ها و پیام‌ها")],
     "fixed": []},
    {"version": "0.5.0", "date": "2026-12-16", "dev": "hamid",
     "added": [tr("بزرگ‌نمایی برنامه مثل مرورگر: اندازه‌ی نوشته‌ها و بخش‌های برنامه از ۷۰٪ تا ۲۰۰٪ (با لغزنده در تنظیمات عمومی یا با Ctrl و + / - / 0)")],
     "changed": [], "fixed": []},
    {"version": "0.4.0", "date": "2026-12-15", "dev": "hamid",
     "added": [tr("تم‌های رنگی: تیره، روشن، نیمه‌شب و چند رنگ دیگر، و ساخت تم دلخواه با چهار رنگ"),
               tr("بخش «توسعه‌دهندگان و تاریخچه‌ی توسعه» در درباره‌ی برنامه: هر توسعه‌دهنده جدا، یا همه با هم، با نسخه‌ها و کارهایش"),
               tr("گزینه‌ی محدود کردن تعداد هسته‌های پردازنده برای OCR (پیش‌فرض خودکار، بدون تغییر در رفتار)")],
     "changed": [tr("اشاره به ترجمه‌ی اسناد و PDF که روی صفحه باز هستند، در راهنما و توضیحات"),
                 tr("اصلاح‌های نوشتاری و جزئی در متن‌ها، پیام‌ها و چیدمان صفحه‌ها")],
     "fixed": [tr("«پنجره‌ی مرورگر پس از شروع شنیدن پنهان شود» روی GNOME کار نمی‌کرد و دکمه‌ی کوچک‌کردن آن پنجره هم از کار می‌افتاد؛ حالا پنجره کوچک می‌شود و کوچک‌کردن و بازگرداندن دستی هم درست کار می‌کند"),
               tr("رفع ایرادهای جزئی ظاهری و نوشتاری")]},
    {"version": "0.3.0", "date": "2026-12-15", "dev": "hamid",
     "added": [tr("نسخه‌ی لینوکس: فدورا و خانواده‌ی ردهت، دبیان و اوبونتو (Wayland)، با نصب‌کننده‌ی یک‌دستوری"),
               tr("زیرنویس زنده‌ی فیلم و صدا، بدون نگه داشتن فیلم: با Google Chrome یا Microsoft Edge بدون کلید، Whisper آفلاین، یا API"),
               tr("کپی متن از صفحه (OCR) با میانبر، با Tesseract برای فارسی یا Gemini / OpenAI"),
               tr("مترجم Microsoft بدون کلید و گزینه‌ی محافظت در برابر خطای ۴۲۹"),
               tr("رابط انگلیسی کنار فارسی و راهنمای تصویری داخل برنامه"),
               tr("پنجره‌ی جدای زیرنویس برای OBS و مانیتور دوم، و تنظیم محل زیرنویس روی هر مانیتور"),
               tr("خواندن متن اصلی، ترجمه یا هر دو با صدا؛ صدای جدا برای زبان مبدأ"),
               tr("گزینه‌ی ذخیره نکردن ترجمه‌ی تازه در بانک، و ماندن ترجمه‌ی یک‌باره تا کلیک"),
               tr("آیکن تازه‌ی برنامه")],
     "changed": [tr("منو مرتب شد و میانبرها به تنظیمات عمومی رفتند"),
                 tr("متن‌ها دیگر فقط مخصوص بازی نیستند")],
     "fixed": [tr("جای نادرست زیرنویس روی مانیتور دومِ بزرگ‌نمایی‌شده"),
               tr("خط‌های سفید بالا و پایین فهرست‌های کشویی"),
               tr("بریده شدن لبه‌ی متن‌های راست‌چین، و به‌هم‌ریختگی جمله‌های فارسی که با کلمه‌ی انگلیسی شروع می‌شوند"),
               tr("تکرار یک پیام خطا با دکمه‌ی شروع")]},
    {"version": "0.2.0", "date": "2026-12-10", "dev": "farjad",
     "added": [tr("استودیوی گفتار (خواندن ترجمه با صدا): Edge TTS، Azure، Gemini، OpenAI، Piper آفلاین، Windows SAPI، eSpeak NG"),
               tr("بررسی به‌روزرسانی از راه نسخه‌های گیت‌هاب"),
               tr("در «درباره‌ی برنامه»: نسخه، مجوز و پیوند کتابخانه‌های نصب‌شده، و جدا کردن اجزای داخلی از سرویس‌های خارجی")],
     "changed": [], "fixed": []},
    {"version": "0.1.0", "date": "2026-12-09", "dev": "farjad",
     "added": [tr("ترجمه‌ی زنده‌ی متن یک ناحیه‌ی صفحه با OCR و نمایش آن به شکل زیرنویس (ویندوز ۱۱)"),
               tr("ترجمه‌ی یک‌باره و میانبرهای سراسری قابل تنظیم"),
               tr("پروفایل جدا برای هر بازی: بانک ترجمه، محدوده‌ها، پرامپت و کلمات نادیده‌گرفته"),
               tr("تنظیم ظاهر زیرنویس: فونت، اندازه، رنگ، حاشیه و پس‌زمینه"),
               tr("موتورهای Google Cloud، Gemini، OpenAI، هوش مصنوعی محلی، و Google و Yandex بدون کلید"),
               tr("OCR روی کارت گرافیک در ویندوز با DirectML")],
     "changed": [], "fixed": []},
]


def by_developer() -> list[tuple[str, dict, list[dict]]]:
    """(id, developer, their releases newest first). The developer of the newest version comes first."""
    out = []
    for dev_id, dev in DEVELOPERS.items():
        mine = [r for r in RELEASES if r["dev"] == dev_id]            # RELEASES is already newest first
        if mine:
            out.append((dev_id, dev, mine))
    return sorted(out, key=lambda item: RELEASES.index(item[2][0]))
