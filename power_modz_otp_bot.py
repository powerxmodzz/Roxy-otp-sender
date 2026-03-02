#!/usr/bin/env python3
"""
╔══════════════════════════════════════╗
║   ⚡ POWER MODZ - ROXYSMS OTP BOT ⚡  ║
║   Railway / Pydroid / Android        ║
║   No Selenium - Pure requests only   ║
╚══════════════════════════════════════╝

Railway par deploy karo:
    - Yeh file + requirements.txt + Procfile GitHub par upload karo
    - railway.app se deploy karo

Local run:
    pip install requests beautifulsoup4
    python power_modz_otp_bot.py
"""

import re
import time
import logging
import requests
from datetime import datetime
from bs4 import BeautifulSoup

# ════════════════════════════════════════
#         ⚙️  SETTINGS
# ════════════════════════════════════════

import os

LOGIN_URL    = "http://www.roxysms.net/Login"
SIGNIN_URL   = "http://www.roxysms.net/signin"
AJAX_URL     = "http://www.roxysms.net/agent/res/data_smscdr.php"
REFERER_URL  = "http://www.roxysms.net/agent/SMSCDRStats"
SMS_PAGE_URL = "http://www.roxysms.net/agent/SMSCDRReports"

# Railway Environment Variables se load karo (ya hardcode rakho)
USERNAME               = os.environ.get("ROXY_USERNAME", "powerxtream")
PASSWORD               = os.environ.get("ROXY_PASSWORD", "Khang1.com")
TELEGRAM_BOT_TOKEN     = os.environ.get("TELEGRAM_TOKEN", "8706830028:AAE_lM2DaWBgE94vXauu6oqPJWw0WO7tFvQ")
TELEGRAM_GROUP_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "-1003886766454")

REFRESH_INTERVAL = int(os.environ.get("REFRESH_INTERVAL", "10"))  # Har 10 second baad check

# ════════════════════════════════════════

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger(__name__)

# Session — cookies save rehti hain
session = requests.Session()
session.headers.update({
    "User-Agent"      : "Mozilla/5.0 (Linux; Android 11) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
    "Accept-Language" : "en-US,en;q=0.9",
    "Connection"      : "keep-alive",
    "Accept-Encoding" : "gzip, deflate",
})

# Seen OTPs — file mein save hote hain taake restart par bhi duplicates na aayein
SEEN_FILE = os.environ.get("SEEN_FILE", "/tmp/seen_otps.txt")  # Railway mein /tmp use karo

def load_seen():
    try:
        with open(SEEN_FILE, "r") as f:
            return set(line.strip() for line in f if line.strip())
    except FileNotFoundError:
        return set()

def save_seen(uid):
    with open(SEEN_FILE, "a") as f:
        f.write(uid + "\n")

seen_otps = load_seen()
log.info(f"Loaded {len(seen_otps)} previously seen OTPs from file")

# ─────────────────────────────────────────
#  MATH CAPTCHA SOLVER
# ─────────────────────────────────────────

def solve_math(question: str) -> str:
    """
    'What is 5 + 3 = ?' -> '8'
    '2 + 8'             -> '10'
    """
    clean = re.sub(r'[^0-9\+\-\*\/]', ' ', question)
    clean = re.sub(r'\s+', '', clean.strip())
    log.info(f"Captcha expr: '{clean}'")
    try:
        if clean and all(c in '0123456789+-*/' for c in clean):
            ans = str(int(eval(clean)))
            log.info(f"Captcha answer: {ans}")
            return ans
    except Exception as e:
        log.error(f"Math solve error: {e}")
    return "0"

# ─────────────────────────────────────────
#  LOGIN
# ─────────────────────────────────────────

def do_login() -> bool:
    log.info("Login kar raha hoon...")
    try:
        # Login page GET — CSRF token + captcha question lo
        r = session.get(LOGIN_URL, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")

        # ── CSRF / hidden token ──
        hidden_inputs = {}
        for inp in soup.find_all("input", type="hidden"):
            name = inp.get("name")
            val  = inp.get("value", "")
            if name:
                hidden_inputs[name] = val

        # ── Captcha Question ──
        # "What is 5 + 3 = ?" — label ya text mein hoga
        page_text = soup.get_text()
        cap_match = re.search(
            r'What\s+is\s+([\d\s\+\-\*\/]+)\s*=\s*\?',
            page_text, re.IGNORECASE
        )
        captcha_ans = "0"
        if cap_match:
            captcha_ans = solve_math(cap_match.group(1).strip())
            log.info(f"Captcha: {cap_match.group(1).strip()} = {captcha_ans}")

        # ── Form fields find karo ──
        # Username field name
        user_field = "username"
        pass_field = "password"
        cap_field  = "captcha"

        for inp in soup.find_all("input"):
            ph = (inp.get("placeholder") or "").lower()
            nm = (inp.get("name") or "").lower()
            if "user" in ph or "user" in nm:
                user_field = inp.get("name", "username")
            if "pass" in ph or "pass" in nm:
                pass_field = inp.get("name", "password")
            if "answer" in ph or "captcha" in nm or "answer" in nm:
                cap_field  = inp.get("name", "captcha")

        # ── POST data ──
        post_data = {**hidden_inputs}
        post_data[user_field] = USERNAME
        post_data[pass_field] = PASSWORD
        post_data[cap_field]  = captcha_ans

        # Form action URL — correctly build karo
        form = soup.find("form")
        action = LOGIN_URL
        if form and form.get("action"):
            action_raw = form["action"].strip()
            if action_raw.startswith("http://") or action_raw.startswith("https://"):
                action = action_raw
            elif action_raw.startswith("/"):
                action = "http://www.roxysms.net" + action_raw
            else:
                # relative path jaise "signin" -> base URL + / + path
                action = "http://www.roxysms.net/" + action_raw

        log.info(f"Form action URL: {action}")

        # POST request
        resp = session.post(
            action,
            data=post_data,
            timeout=15,
            allow_redirects=True
        )

        # Success check
        resp_lower = resp.text.lower()
        if ("logout" in resp_lower or
            "dashboard" in resp_lower or
            "sms cdr" in resp_lower or
            "smscdr" in resp_lower or
            resp.url != LOGIN_URL and "login" not in resp.url.lower()):
            log.info("✅ Login successful!")
            return True
        else:
            log.warning("❌ Login fail — response check karo")
            log.debug(f"Response URL: {resp.url}")
            log.debug(f"Response snippet: {resp.text[:300]}")
            return False

    except Exception as e:
        log.error(f"Login exception: {e}")
        return False

# ─────────────────────────────────────────
#  COUNTRY + SERVICE HELPERS
# ─────────────────────────────────────────

COUNTRY_MAP = {
    "263": ("🇿🇼", "Zimbabwe"),
    "234": ("🇳🇬", "Nigeria"),
    "254": ("🇰🇪", "Kenya"),
    "212": ("🇲🇦", "Morocco"),
    "855": ("🇰🇭", "Cambodia"),
    "856": ("🇱🇦", "Laos"),
    "880": ("🇧🇩", "Bangladesh"),
    "966": ("🇸🇦", "Saudi Arabia"),
    "971": ("🇦🇪", "UAE"),
    "964": ("🇮🇶", "Iraq"),
    "963": ("🇸🇾", "Syria"),
    "961": ("🇱🇧", "Lebanon"),
    "973": ("🇧🇭", "Bahrain"),
    "974": ("🇶🇦", "Qatar"),
    "968": ("🇴🇲", "Oman"),
    "967": ("🇾🇪", "Yemen"),
    "962": ("🇯🇴", "Jordan"),
    "380": ("🇺🇦", "Ukraine"),
    "92":  ("🇵🇰", "Pakistan"),
    "84":  ("🇻🇳", "Vietnam"),
    "62":  ("🇮🇩", "Indonesia"),
    "63":  ("🇵🇭", "Philippines"),
    "66":  ("🇹🇭", "Thailand"),
    "60":  ("🇲🇾", "Malaysia"),
    "95":  ("🇲🇲", "Myanmar"),
    "65":  ("🇸🇬", "Singapore"),
    "91":  ("🇮🇳", "India"),
    "86":  ("🇨🇳", "China"),
    "82":  ("🇰🇷", "South Korea"),
    "81":  ("🇯🇵", "Japan"),
    "44":  ("🇬🇧", "United Kingdom"),
    "27":  ("🇿🇦", "South Africa"),
    "20":  ("🇪🇬", "Egypt"),
    "55":  ("🇧🇷", "Brazil"),
    "52":  ("🇲🇽", "Mexico"),
    "57":  ("🇨🇴", "Colombia"),
    "54":  ("🇦🇷", "Argentina"),
    "90":  ("🇹🇷", "Turkey"),
    "98":  ("🇮🇷", "Iran"),
    "33":  ("🇫🇷", "France"),
    "49":  ("🇩🇪", "Germany"),
    "39":  ("🇮🇹", "Italy"),
    "34":  ("🇪🇸", "Spain"),
    "48":  ("🇵🇱", "Poland"),
    "7":   ("🇷🇺", "Russia"),
    "1":   ("🇺🇸", "USA"),
}

def get_country(number: str):
    num = re.sub(r'\D', '', number)
    for l in [3, 2, 1]:
        if num[:l] in COUNTRY_MAP:
            return COUNTRY_MAP[num[:l]]
    return ("🌍", "Unknown")

SERVICE_KEYWORDS = {
    "whatsapp":  "WhatsApp",
    "telegram":  "Telegram",
    "facebook":  "Facebook",
    "instagram": "Instagram",
    "twitter":   "Twitter",
    "tiktok":    "TikTok",
    "snapchat":  "Snapchat",
    "google":    "Google",
    "microsoft": "Microsoft",
    "apple":     "Apple",
    "paypal":    "PayPal",
    "binance":   "Binance",
    "bybit":     "Bybit",
    "okx":       "OKX",
    "uber":      "Uber",
    "amazon":    "Amazon",
}

def detect_service(cli: str, sms: str) -> str:
    combined = (cli + " " + sms).lower()
    for key, name in SERVICE_KEYWORDS.items():
        if key in combined:
            return name
    return cli.strip() if cli.strip() else "Unknown"

def extract_otp(text: str) -> str:
    # 557-210 style
    m = re.search(r'\b\d{3}[-\s]\d{3}\b', text)
    if m:
        return m.group()
    # G-123456
    m = re.search(r'G-(\d{4,8})', text)
    if m:
        return "G-" + m.group(1)
    # Plain 4-8 digit
    m = re.search(r'\b(\d{4,8})\b', text)
    if m:
        return m.group(1)
    return "N/A"

def mask_phone(number: str) -> str:
    n = re.sub(r'\D', '', number)
    if len(n) >= 8:
        return n[:3] + "****" + n[-3:]
    return n

# ─────────────────────────────────────────
#  TELEGRAM SENDER
# ─────────────────────────────────────────

# Global last send time tracker
_last_sent_time = 0

def send_telegram(number: str, cli: str, sms_text: str, date_str: str):
    global _last_sent_time
    # Minimum 3 second gap enforce karo
    elapsed = time.time() - _last_sent_time
    if elapsed < 3:
        time.sleep(3 - elapsed)
    flag, country = get_country(number)
    service       = detect_service(cli, sms_text)
    otp           = extract_otp(sms_text)
    masked_num    = mask_phone(number)

    try:
        dt = datetime.strptime(date_str.strip(), "%Y-%m-%d %H:%M:%S")
        dt_fmt = dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        dt_fmt = date_str.strip()

    # ⚡ POWER MODZ FORMAT ⚡
    msg = (
        "<b>✨𝐍𝐄𝐖 𝐎𝐓𝐏 𝐑𝐄𝐂𝐄𝐈𝐕𝐄𝐃✨</b>\n"
        "━━━━━━━━━━━━━━━━\n"
        f"<blockquote>🕐 <b>Time:</b> <code>{dt_fmt}</code></blockquote>\n"
        f"<blockquote>{flag} <b>Country:</b> <i>{country}</i></blockquote>\n"
        f"<blockquote>🟢 <b>Service:</b> <i>{service}</i></blockquote>\n"
        f"<blockquote>📞 <b>Number:</b> <code>+{masked_num}</code></blockquote>\n"
        f"<blockquote>🔑 <b>OTP:</b> <code>{otp}</code></blockquote>\n"
        "<blockquote>📧 <b>Full Message:</b></blockquote>\n"
        f"<pre>{sms_text}</pre>\n"
        "<b>𝐏𝐎𝐖𝐄𝐑 𝐌𝐎𝐃𝐙 𝐊𝐈𝐍𝐆</b>\n"
        "━━━━━━━━━━━━━━━━━"
    )

    reply_markup = {
        "inline_keyboard": [
            [
                {"text": "☎️ NUMBERS",   "url": "https://t.me/dp_numbers"},
                {"text": "😈 DEVELOPER", "url": "https://t.me/powermodzzz"},
            ],
            [
                {"text": "📁 FOLDER",   "url": "https://t.me/addlist/j1oWFpRCPE9mNmFk"},
                {"text": "🟢 WhatsApp", "url": "https://whatsapp.com/channel/0029Vb6oQ4CIN9ip6RfTmT0c"},
            ],
        ]
    }

    url  = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    data = {
        "chat_id"      : TELEGRAM_GROUP_CHAT_ID,
        "text"         : msg,
        "parse_mode"   : "HTML",
        "reply_markup" : reply_markup,
    }

    for attempt in range(3):
        try:
            r = requests.post(url, json=data, timeout=10)
            if r.status_code == 200:
                log.info(f"📤 Sent: +{masked_num} | OTP: {otp} | {service}")
                _last_sent_time = time.time()
                return True
            elif r.status_code == 429:
                retry_after = r.json().get("parameters", {}).get("retry_after", 15)
                log.warning(f"Rate limit — {retry_after}s wait kar raha hoon...")
                time.sleep(retry_after + 1)
            else:
                log.error(f"Telegram error {r.status_code}: {r.text[:200]}")
                return False
        except Exception as e:
            log.error(f"Telegram fail: {e}")
            return False
    return False

# ─────────────────────────────────────────
#  SMS TABLE SCRAPER
# ─────────────────────────────────────────

def fetch_sms_table() -> list:
    """
    AJAX: /agent/res/data_smscdr.php
    Confirmed row format (from test):
      [0]=date, [1]=range, [2]=number, [3]=cli, [4]=sms, [5]=currency, [6]=cost, [7]=None
    Key params: fg=0, fgdate/fgmonth/fgrange/fgnumber/fgcli = "" (empty = no grouping)
    """
    rows_data = []
    try:
        now      = datetime.now()
        # 2 din pehle se ab tak — taake koi SMS miss na ho
        from datetime import timedelta
        two_days_ago = (now - timedelta(days=2)).strftime("%Y-%m-%d")
        fdate1 = two_days_ago + " 00:00:00"
        fdate2 = now.strftime("%Y-%m-%d %H:%M:%S")

        ajax_url = "http://www.roxysms.net/agent/res/data_smscdr.php"

        params = {
            "fdate1"   : fdate1,
            "fdate2"   : fdate2,
            "frange"   : "",
            "fclient"  : "",
            "fnum"     : "",
            "fcli"     : "",
            "fgdate"   : "",
            "fgmonth"  : "",
            "fgrange"  : "",
            "fgclient" : "",
            "fgnumber" : "",
            "fgcli"    : "",
            "fg"       : "0",
            "sEcho"         : "1",
            "iDisplayStart" : "0",
            "iDisplayLength": "1000",
            "sSearch"       : "",
        }

        headers = {
            "Referer"         : "http://www.roxysms.net/agent/SMSCDRStats",
            "X-Requested-With": "XMLHttpRequest",
        }

        r = session.get(ajax_url, params=params, headers=headers, timeout=15)

        if "login" in r.url.lower():
            log.warning("Session expire, re-login zaruri...")
            return None

        try:
            data = r.json()
        except Exception:
            log.error(f"JSON parse fail: {r.text[:200]}")
            return rows_data

        aa_data = data.get("aaData", [])
        total   = data.get("iTotalRecords", 0)
        log.info(f"AJAX: {total} total records | {len(aa_data)} rows fetched")

        for row in aa_data:
            try:
                if not isinstance(row, list) or len(row) < 5:
                    continue

                # Row format: [date, range, number, cli, sms, ...]
                date_val = str(row[0]).strip()
                number   = str(row[2]).strip()
                cli      = str(row[3]).strip()
                sms_text = str(row[4]).strip()

                # HTML tags strip karo
                number   = re.sub(r'<[^>]+>', '', number).strip()
                cli      = re.sub(r'<[^>]+>', '', cli).strip()
                sms_text = re.sub(r'<[^>]+>', '', sms_text).strip()

                if not number or not sms_text:
                    continue
                # Summary/total row skip karo
                if "NAN" in str(row[0]) or number == "0":
                    continue

                uid = f"{number}|{sms_text[:30]}"
                rows_data.append({
                    "date"  : date_val,
                    "number": number,
                    "cli"   : cli,
                    "sms"   : sms_text,
                    "uid"   : uid,
                })
            except Exception as e:
                log.debug(f"Row skip: {e}")
                continue

        log.info(f"Valid SMS rows: {len(rows_data)}")

    except Exception as e:
        log.error(f"Fetch error: {e}")

    return rows_data


# ─────────────────────────────────────────
#  MAIN LOOP
# ─────────────────────────────────────────

def login_with_retry(max_try=3) -> bool:
    for i in range(1, max_try + 1):
        log.info(f"Login attempt {i}/{max_try}")
        if do_login():
            return True
        time.sleep(3)
    return False

import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

class HealthHandler(BaseHTTPRequestHandler):
    """Railway ke liye health check server"""
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"POWER MODZ OTP BOT - Running OK")
    def log_message(self, *args):
        pass  # Logs suppress karo

def start_health_server():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    log.info(f"Health check server: port {port}")
    server.serve_forever()

def main():
    print("╔══════════════════════════════════╗")
    print("║  ⚡ POWER MODZ OTP BOT STARTING  ║")
    print("║  Railway 24/7 Mode               ║")
    print("╚══════════════════════════════════╝")

    if not login_with_retry():
        log.error("Login fail! Username/Password check karo.")
        exit(1)

    # Railway ke liye health server — background mein
    health_thread = threading.Thread(target=start_health_server, daemon=True)
    health_thread.start()

    log.info(f"Monitoring start — har {REFRESH_INTERVAL}s baad check hoga...")

    while True:
        try:
            rows = fetch_sms_table()

            if rows is None:
                log.info("Session expire — re-login...")
                login_with_retry()
                time.sleep(3)
                continue

            new_count = 0
            for row in rows:
                if row["uid"] not in seen_otps:
                    seen_otps.add(row["uid"])
                    save_seen(row["uid"])
                    send_telegram(row["number"], row["cli"], row["sms"], row["date"])
                    new_count += 1
                    time.sleep(3)  # Telegram rate limit

            if new_count:
                log.info(f"✅ {new_count} naye OTP bheje!")
            else:
                log.info("Koi naya OTP nahi...")

        except KeyboardInterrupt:
            log.info("Bot band (Ctrl+C).")
            break
        except Exception as e:
            log.error(f"Loop error: {e}")

        time.sleep(REFRESH_INTERVAL)

if __name__ == "__main__":
    main()
