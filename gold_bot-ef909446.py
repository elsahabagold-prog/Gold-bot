#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
بوت أسعار الذهب - مصوغات الصحابة مجوهرات
=========================================
بينزل رسالة أسعار الذهب في قنوات تليجرام (@elsahabagold و @elsahabagold2):

  • رسالة كل يوم الصبح الساعة 9 بتوقيت القاهرة.
  • وأي وقت تاني في النهار، لو سعر عيار 21 اتحرك 10 جنيه أو أكتر عن آخر رسالة اتنشرت.

قاعدة أساسية: البوت مبيحسبش ولا بيخمّن أي سعر. بياخد سعر السوق المصري
المحلي بوقته (goldsakr أساسي، وبيتقارن بـ edahabapp و egy.gold). لو مفيش سعر
حديث وموثوق، البوت مبينشرش حاجة خالص وبيفشل (علشان GitHub يبعتلك إيميل).

طريقة الاستخدام:
    python gold_bot.py            # بيبص على السعر وينشر لو محتاج (ده اللي بيشتغل من GitHub)
    python gold_bot.py --dry      # تجربة: بيطبع الرسالة بس، ومبينشرش في القناة أبداً
    python gold_bot.py --dry --simulate-failure   # تجربة وقوع المصادر: لازم ميطلعش رسالة
    python gold_bot.py --force    # بينشر دلوقتي من غير شروط الوقت والحركة (لسه لازم سعر حديث)
    python gold_bot.py --loop     # بيفضل شغال على سيرفر ويبص كل كام دقيقة لوحده

المتطلبات: بايثون 3.9 أو أحدث. مفيش أي مكتبات خارجية.
"""

import datetime
import json
import os
import re
import sys
import time
import urllib.request
from zoneinfo import ZoneInfo

# ============================================================
#  الإعدادات - عدّل من هنا
# ============================================================

# توكن البوت (من BotFather). حطه في GitHub Secrets باسم TELEGRAM_BOT_TOKEN
# ومتكتبهوش هنا في الكود.
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")

# القناة اللي البوت بينشر فيها
CHANNELS = [c.strip() for c in os.environ.get(
    "TELEGRAM_CHANNELS", "@elsahabagold,@elsahabagold2").split(",") if c.strip()]

# ساعة رسالة الصبح (بتوقيت القاهرة، نظام 24 ساعة)
POST_HOUR = 9

# أول وآخر ساعة البوت ينشر فيها خلال اليوم
SHOP_OPEN_HOUR = 9
SHOP_CLOSE_HOUR = 22

# لو عيار 21 اتحرك بالمبلغ ده أو أكتر (بالجنيه) عن آخر رسالة اتنشرت، ينزل رسالة جديدة
MOVE_THRESHOLD = 10

# أقل وقت بين رسالتين (بالدقايق) عشان القناة متغرقش رسايل لو السعر بيلف حوالين نفس الرقم
MIN_GAP_MINUTES = 20

# أقصى عمر للسعر (بالدقايق). لو وقت آخر تحديث على المصدر أقدم من كده، البوت مبينشرش
MAX_QUOTE_AGE_MINUTES = 30

# لو المصادر المحلية اختلفت في عيار 21 بأكتر من الرقم ده (جنيه)، البوت مبينشرش
MAX_SOURCE_DISAGREEMENT = 30

# كل كام دقيقة يبص على السعر (ده بيشتغل في وضع --loop بس)
CHECK_MINUTES = 5

# الفرق بين عمودي "شراء من المحل" و"بيع للمحل" (بالجنيه لكل جرام)
SPREAD_24 = 23
SPREAD_21 = 40
SPREAD_18 = 17

# المصنعية (بتتحسب على جرام عيار 21 لكل عمود لوحده)
# المصنعية بتتحسب في عمود الشراء من المحل بس.
# عمود بيع للمحل = سعر جرام عيار 21 في البيع × الوزن، من غير مصنعية.
MAKING_POUND   = 85    # جنيه الذهب   = (عيار 21 + 85) × 8
MAKING_HALF    = 125   # نص جنيه ذهب  = (عيار 21 + 125) × 4
MAKING_QUARTER = 150   # ربع جنيه ذهب = (عيار 21 + 150) × 2
MAKING_BAR     = 280   # سبيكة جرام 24 = عيار 24 + 280

TIMEZONE = "Africa/Cairo"

# ملف بيتحفظ فيه آخر سعر اتنشر، عشان البوت يعرف السعر اتحرك ولا لأ
STATE_FILE = os.environ.get("STATE_FILE", "state.json")

# ============================================================
#  من هنا لتحت مفيش حاجة محتاجة تتعدل
# ============================================================

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
              "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36")

# لتجربة وقوع المصادر (--simulate-failure): بيخلي كل طلبات النت تفشل
SIMULATE_FAILURE = False


class NoQuote(Exception):
    """مفيش سعر محلي حديث وموثوق."""


def log(msg):
    stamp = datetime.datetime.now(ZoneInfo(TIMEZONE)).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{stamp}] {msg}", flush=True)


def http_get(url, timeout=25, headers=None):
    if SIMULATE_FAILURE:
        raise OSError("تجربة: المصدر واقع (simulate-failure)")
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")


def http_post_json(url, payload, timeout=25):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", errors="ignore"))


def sane_price(value, lo, hi):
    return value is not None and lo <= value <= hi


# ------------------------------------------------------------
#  قراءة الأسعار المحلية (بالجنيه لكل جرام، سعر البيع بدون مصنعية)
# ------------------------------------------------------------

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٬٫", "0123456789,.")


def _to_int(s):
    return int(s.translate(_AR_DIGITS).replace(",", "").replace(".", ""))


def _plain_text(html):
    t = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    t = re.sub(r"<style.*?</style>", " ", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    t = t.translate(_AR_DIGITS)
    return re.sub(r"\s+", " ", t)


def _quote_time(hh, mm, marker, now):
    """بيحوّل 12:30 م لوقت كامل بتوقيت القاهرة. لو طلع في المستقبل نعتبره امبارح."""
    hh, mm = int(hh), int(mm)
    pm = marker in ("م", "pm", "PM")
    if hh == 12:
        hh = 12 if pm else 0
    elif pm:
        hh += 12
    if hh > 23:
        raise NoQuote("وقت التحديث غير مفهوم")
    t = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if t > now + datetime.timedelta(minutes=10):
        t -= datetime.timedelta(days=1)
    return t


def _parse_table(text, source, now):
    """بيطلع عيار 24 و21 و18 ووقت آخر تحديث من نص صفحة المصدر."""
    prices = {}
    for k in (24, 21, 18):
        m = re.search(rf"عيار {k}\s+(?:الذهب عيار {k}\s+)?([\d,]{{4,7}})", text)
        if not m:
            raise NoQuote(f"{source}: مش لاقي سعر عيار {k}")
        prices[k] = _to_int(m.group(1))
    m = re.search(r"آخر تحديث:?\s*(\d{1,2}):(\d{2})\s*(ص|م)", text)
    if not m:
        raise NoQuote(f"{source}: مفيش وقت تحديث على الصفحة")
    when = _quote_time(m.group(1), m.group(2), m.group(3), now)
    return prices, when


def _check_prices(prices, source):
    if not (sane_price(prices[24], 1000, 50000)
            and sane_price(prices[21], 800, 45000)
            and sane_price(prices[18], 600, 40000)):
        raise NoQuote(f"{source}: أرقام غير منطقية {prices}")
    # العيارات لازم تكون متناسقة مع بعض (21 حوالي 87.5% من 24، و18 حوالي 75%)
    if abs(prices[21] - prices[24] * 21 / 24) > prices[24] * 0.02:
        raise NoQuote(f"{source}: عيار 21 مش متناسق مع عيار 24 {prices}")
    if abs(prices[18] - prices[24] * 18 / 24) > prices[24] * 0.02:
        raise NoQuote(f"{source}: عيار 18 مش متناسق مع عيار 24 {prices}")


SOURCES = [
    ("goldsakr", "https://www.goldsakr.com/api/prices"),
    ("edahabapp", "https://edahabapp.com/"),
]


def fetch_source(name, url, now):
    if name == "goldsakr":
        # goldsakr بقى بيحط سعر الجنيه في الـ API مش في صفحة الموقع
        data = json.loads(http_get(url, headers={"Accept": "application/json"}))
        if data.get("stale"):
            raise NoQuote("goldsakr: السعر متأخر (stale)")
        pr = data.get("prices") or {}
        prices = {k: int(pr[str(k)]["sell"]) for k in (24, 21, 18)}
        _check_prices(prices, name)
        age = float(data.get("age_seconds") or 0)
        when = now - datetime.timedelta(seconds=age)
        return prices, when
    html = http_get(url)
    text = _plain_text(html)
    if name == "egy.gold":
        # egy.gold: بنقرا 24 و21 ووقت "محدّث ... 12:31 م". عيار 18 مش لازم للمراجعة.
        prices = {}
        for k in (24, 21):
            m = re.search(rf"عيار {k}\s+([\d,]{{4,7}})", text)
            if not m:
                raise NoQuote(f"egy.gold: مش لاقي سعر عيار {k}")
            prices[k] = _to_int(m.group(1))
        m = re.search(r"محد[ّ]?ث[^،]{0,40}،[^،]*?(\d{1,2}):(\d{2})\s*(ص|م)", text)
        if not m:
            raise NoQuote("egy.gold: مفيش وقت تحديث على الصفحة")
        when = _quote_time(m.group(1), m.group(2), m.group(3), now)
        if not (sane_price(prices[24], 1000, 50000) and sane_price(prices[21], 800, 45000)):
            raise NoQuote(f"egy.gold: أرقام غير منطقية {prices}")
        return prices, when
    prices, when = _parse_table(text, name, now)
    # edahabapp بيحط وقت التحديث كمان في وسم time
    m = re.search(r'<time datetime="([^"]+)"', html)
    if m and name == "edahabapp":
        try:
            when = datetime.datetime.fromisoformat(m.group(1)).astimezone(ZoneInfo(TIMEZONE))
        except ValueError:
            pass
    _check_prices(prices, name)
    return prices, when


def get_local_quote(now):
    """
    السعر المحلي المصري بوقته. goldsakr هو الأساسي ولازم يكون حديث.
    لازم مصدر تاني على الأقل يتقارن بيه، ومينفعش يختلفوا في عيار 21 بأكتر من
    MAX_SOURCE_DISAGREEMENT. أي حاجة غير كده: NoQuote (مفيش نشر).
    """
    primary_name, primary_url = SOURCES[0]
    try:
        prices, when = fetch_source(primary_name, primary_url, now)
    except NoQuote:
        raise
    except Exception as e:
        raise NoQuote(f"{primary_name} مش راضي يفتح: {e}")

    age = (now - when).total_seconds() / 60
    if age > MAX_QUOTE_AGE_MINUTES:
        raise NoQuote(f"سعر {primary_name} قديم: آخر تحديث من {age:.0f} دقيقة")
    log(f"{primary_name}: عيار 24={prices[24]} عيار 21={prices[21]} عيار 18={prices[18]} "
        f"(آخر تحديث {when.strftime('%H:%M')})")

    checks = []
    for name, url in SOURCES[1:]:
        try:
            other, other_when = fetch_source(name, url, now)
        except Exception as e:
            log(f"مراجعة {name} مش متاحة: {e}")
            continue
        other_age = (now - other_when).total_seconds() / 60
        if other_age > MAX_QUOTE_AGE_MINUTES:
            log(f"مراجعة {name} قديمة ({other_age:.0f} دقيقة)، متتحسبش")
            continue
        diff = abs(other[21] - prices[21])
        log(f"{name}: عيار 21={other[21]} (فرق {diff})")
        if diff > MAX_SOURCE_DISAGREEMENT:
            raise NoQuote(f"المصادر مختلفة في عيار 21: {primary_name}={prices[21]} "
                          f"و{name}={other[21]}")
        checks.append(name)
    if not checks:
        raise NoQuote("مفيش مصدر تاني حديث يأكد السعر")
    return {"p24": prices[24], "p21": prices[21], "p18": prices[18],
            "when": when, "checked_by": checks}


# مصادر الأونصة العالمية: بنجربهم بالترتيب. الأول gold-api، وبعده goldprice.org،
# وبعده Swissquote. goldprice.org بيرفض أي طلب من غير هيدرز Origin/Referer،
# و gold-api بيرجع 404 "Symbol not found" من ١٠ ديسمبر ٢٠٢٦.
OUNCE_SOURCES = (
    ("gold-api", "https://api.gold-api.com/price/XAU",
     lambda d: float(d["price"]), None),
    ("goldprice.org", "https://data-asg.goldprice.org/dbXRates/USD",
     lambda d: float(d["items"][0]["xauPrice"]),
     {"Accept": "application/json",
      "Origin": "https://goldprice.org",
      "Referer": "https://goldprice.org/"}),
    ("swissquote", "https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/XAU/USD",
     lambda d: float(d[0]["spreadProfilePrices"][0]["bid"]),
     {"Accept": "application/json",
      "Referer": "https://forex-data-feed.swissquote.com/"}),
)


def fetch_ounce_usd():
    """سعر الأونصة العالمية بالدولار (للسطر الأخير فقط).

    لو كل المصادر واقعة: بيرجع None، والرسالة بتنزل من غير سطر الأونصة.
    الأونصة معلومة إضافية، ومينفعش توقف رسالة الأسعار المحلية.
    """
    last_err = None
    for name, url, getter, headers in OUNCE_SOURCES:
        try:
            price = getter(json.loads(http_get(url, headers=headers)))
            if 500 <= price <= 20000:
                log(f"الأونصة العالمية ({name}): {price:.0f} دولار")
                return price
            last_err = f"{name}: رقم غير منطقي {price}"
        except Exception as e:
            last_err = f"{name}: {e}"
    log(f"سعر الأونصة مش متاح ({last_err})، الرسالة هتنزل من غير سطر الأونصة")
    return None


def build_prices(q):
    A, C, E = q["p24"], q["p21"], q["p18"]
    B, D, F = A - SPREAD_24, C - SPREAD_21, E - SPREAD_18
    return {
        "sell24": A, "buy24": B,
        "sell21": C, "buy21": D,
        "sell18": E, "buy18": F,
        "pound_sell": (C + MAKING_POUND) * 8,
        "pound_buy": D * 8,
        "half_sell": (C + MAKING_HALF) * 4,
        "half_buy": D * 4,
        "quarter_sell": (C + MAKING_QUARTER) * 2,
        "quarter_buy": D * 2,
        "bar": A + MAKING_BAR,
        "watch21": C,
    }


def build_message(p, ounce):
    """بيبني رسالة الأسعار بنفس الشكل اللي اتعتمد."""
    lines = [
        "✨سعر الذهب الان",
        "             شراء من المحل   /  بيع للمحل",
        f"عيار 24        {p['sell24']}            {p['buy24']}",
        f"عيار 21        {p['sell21']}            {p['buy21']}",
        f"عيار 18        {p['sell18']}            {p['buy18']}",
        f"جنيه الذهب     {p['pound_sell']}           {p['pound_buy']}",
        f"نص جنيه ذهب    {p['half_sell']}           {p['half_buy']}",
        f"ربع جنيه ذهب   {p['quarter_sell']}           {p['quarter_buy']}",
        f"سبيكة جرام 24  {p['bar']}",
        "في حاله بيع المشغولات يتم خصم من ٢٪",
    ]
    if ounce is not None:
        lines.append(f"📉الشاشة العالمية📈الاونصة دولار  {ounce:.0f}")
    return "\n".join(lines)


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def send_message(text):
    """بينشر في كل القنوات. لو قناة واحدة فشلت، الباقي بيكمل."""
    if not BOT_TOKEN:
        raise RuntimeError("مفيش توكن للبوت. حط TELEGRAM_BOT_TOKEN في الإعدادات.")
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    sent, errors = 0, []
    for ch in CHANNELS:
        payload = {"chat_id": ch, "text": text, "disable_web_page_preview": True}
        try:
            result = http_post_json(url, payload)
            if result.get("ok"):
                sent += 1
                log(f"الرسالة اتنشرت في {ch}")
            else:
                errors.append(ch)
                log(f"تليجرام رفض الرسالة في {ch}")
        except Exception as e:
            errors.append(ch)
            log(f"مشكلة في النشر في {ch}: {e}")
    if sent == 0:
        raise RuntimeError("الرسالة منتشرتش في أي قناة: " + ", ".join(errors))
    return sent


def check_and_post(dry_run=False, force=False, now=None):
    """
    بيرجع True لو اتنشرت رسالة (أو كانت هتتنشر في --dry)، و False لو مفيش داعي.
    بيرمي NoQuote لو مفيش سعر محلي حديث وموثوق (مفيش نشر خالص، والتشغيل بيفشل).
    """
    if now is None:
        now = datetime.datetime.now(ZoneInfo(TIMEZONE))
    state = load_state()

    in_shop_hours = SHOP_OPEN_HOUR <= now.hour < SHOP_CLOSE_HOUR
    if not force and not in_shop_hours:
        log("برة ساعات الشغل. مفيش فحص.")
        return False

    q = get_local_quote(now)
    ounce = fetch_ounce_usd()
    p = build_prices(q)
    price21 = p["watch21"]
    log(f"عيار 21 دلوقتي: {price21} | آخر رسالة: {state.get('last_price21', 'مفيش')}")

    reason = None
    if force:
        reason = "أمر مباشر"
    else:
        posted_today = state.get("last_posted_date") == now.strftime("%Y-%m-%d")
        if now.hour >= POST_HOUR and not posted_today:
            reason = "رسالة الصبح"
        elif state.get("last_price21") is not None:
            diff = abs(price21 - state["last_price21"])
            gap_ok = True
            last_ts = state.get("last_posted_at")
            if last_ts:
                try:
                    last_dt = datetime.datetime.fromisoformat(last_ts)
                    gap_ok = (now - last_dt).total_seconds() >= MIN_GAP_MINUTES * 60
                except Exception:
                    gap_ok = True
            if diff >= MOVE_THRESHOLD and gap_ok:
                reason = f"السعر اتحرك {diff} جنيه"

    if not reason:
        log("مفيش داعي لرسالة جديدة دلوقتي.")
        return False

    message = build_message(p, ounce)
    print("-" * 40, flush=True)
    print(message, flush=True)
    print("-" * 40, flush=True)
    log(f"سبب النشر: {reason} | المصدر: goldsakr (مراجعة: {', '.join(q['checked_by'])})")

    if dry_run:
        log("تجربة فقط (--dry): مفيش نشر ومفيش حفظ للحالة.")
        return True

    send_message(message)
    state.update({
        "last_price21": price21,
        "last_posted_at": now.isoformat(),
        "last_posted_date": now.strftime("%Y-%m-%d"),
    })
    save_state(state)
    return True


def main():
    global SIMULATE_FAILURE
    args = sys.argv[1:]
    dry_run = "--dry" in args
    SIMULATE_FAILURE = "--simulate-failure" in args
    if SIMULATE_FAILURE and not dry_run:
        print("--simulate-failure بيشتغل مع --dry بس.", file=sys.stderr)
        sys.exit(2)

    if "--loop" in args:
        log(f"البوت شغال. بيبص على السعر كل {CHECK_MINUTES} دقيقة.")
        while True:
            try:
                check_and_post(dry_run=dry_run)
            except NoQuote as e:
                log(f"مفيش سعر موثوق، مفيش نشر: {e}")
            except Exception as e:
                log(f"حصلت مشكلة: {e}")
            time.sleep(CHECK_MINUTES * 60)

    force = "--force" in args or "--now" in args
    try:
        check_and_post(dry_run=dry_run, force=force)
    except NoQuote as e:
        log(f"مفيش سعر محلي حديث وموثوق. مفيش نشر. السبب: {e}")
        sys.exit(1)   # التشغيل بيفشل علشان GitHub يبعتلك إيميل
    except Exception as e:
        log(f"حصلت مشكلة: {e}")
        sys.exit(1)


if __name__ == "__main__":


    main()
