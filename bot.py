"""Bersach Tradingfloor – News-Feeds für Discord.

Modi (erstes Argument):
  rss               Neue Artikel aus den RSS-Feeds posten (Crypto + allgemeine News)
  econ_daily        Wichtige Wirtschaftstermine von heute posten
  econ_weekly       Wochenvorschau der wichtigen Wirtschaftstermine posten
  earnings_daily    Earnings der Nasdaq-100-Werte von heute posten
  earnings_weekly   Earnings-Vorschau der Nasdaq-100-Werte für die Woche posten

Benötigte Umgebungsvariablen (als GitHub-Secrets anlegen):
  WEBHOOK_CRYPTO, WEBHOOK_NEWS, WEBHOOK_ECON, WEBHOOK_EARNINGS, FINNHUB_KEY
"""

import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser
import requests

TZ = ZoneInfo("Europe/Berlin")
STATE_FILE = Path(__file__).parent / "state" / "seen.json"
USER_AGENT = "BersachNewsBot/1.0 (+Discord news feed)"

# ---------------------------------------------------------------- Feeds
RSS_FEEDS = {
    "WEBHOOK_CRYPTO": [
        ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
        ("Cointelegraph", "https://cointelegraph.com/rss"),
        ("Decrypt", "https://decrypt.co/feed"),
    ],
    "WEBHOOK_NEWS": [
        ("tagesschau Wirtschaft", "https://www.tagesschau.de/wirtschaft/index~rss2.xml"),
        ("n-tv Wirtschaft", "https://www.n-tv.de/wirtschaft/rss"),
    ],
}
MAX_POSTS_PER_FEED = 5  # pro Lauf, damit der Kanal nicht geflutet wird

# ---------------------------------------------------------------- Wirtschaftskalender
FF_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
ECON_COUNTRIES = {"USD": "🇺🇸", "EUR": "🇪🇺", "GBP": "🇬🇧", "CNY": "🇨🇳", "JPY": "🇯🇵"}
ECON_IMPACT = {"High"}  # nur rote Termine; "Medium" ergänzen für mehr

# ---------------------------------------------------------------- Nasdaq-100
# Stand: bitte gelegentlich prüfen (Nasdaq passt die Liste jährlich im Dezember an).
NDX100 = """
AAPL ABNB ADBE ADI ADP ADSK AEP AMAT AMD AMGN AMZN ANSS APP ARM ASML AVGO AXON AZN
BIIB BKNG BKR CCEP CDNS CDW CEG CHTR CMCSA COST CPRT CRWD CSCO CSGP CSX CTAS CTSH
DASH DDOG DXCM EA EXC FANG FAST FTNT GEHC GFS GILD GOOG GOOGL HON IDXX INTC INTU ISRG
KDP KHC KLAC LIN LRCX LULU MAR MCHP MDB MDLZ MELI META MNST MRVL MSFT MSTR MU NFLX
NVDA NXPI ODFL ON ORLY PANW PAYX PCAR PDD PEP PLTR PYPL QCOM REGN ROP ROST SBUX SHOP
SNPS TEAM TMUS TSLA TTD TTWO TXN VRSK VRTX WBD WDAY XEL ZS
""".split()


# ================================================================= Hilfsfunktionen
def webhook(name: str) -> str:
    url = os.environ.get(name, "").strip()
    if not url:
        sys.exit(f"Fehlendes Secret: {name}")
    if not re.match(r"^https://(ptb\.|canary\.)?discord(app)?\.com/api/(v\d+/)?webhooks/\d+/[\w-]+$", url):
        # Inhalt wird bewusst nicht ausgegeben
        sys.exit(f"Secret {name} ist keine gültige Discord-Webhook-URL "
                 f"(muss mit https://discord.com/api/webhooks/ beginnen, ohne Leerzeichen/Zusätze)")
    return url


def post(webhook_url: str, content: str = "", embeds: list | None = None) -> None:
    payload = {"content": content, "allowed_mentions": {"parse": []}}
    if embeds:
        payload["embeds"] = embeds
    for _ in range(3):
        try:
            r = requests.post(webhook_url, params={"wait": "true"}, json=payload, timeout=20)
        except requests.RequestException as e:  # Fehlermeldung ohne URL
            sys.exit(f"Discord nicht erreichbar: {type(e).__name__}")
        if r.status_code == 429:  # Rate-Limit von Discord
            time.sleep(float(r.json().get("retry_after", 2)))
            continue
        if not r.ok:  # nur Statuscode ausgeben, niemals die Webhook-URL
            sys.exit(f"Discord-Fehler: HTTP {r.status_code}")
        try:
            print(f"Gepostet in Kanal-ID {r.json().get('channel_id')}")  # Kanal-ID ist nicht geheim
        except ValueError:
            print(f"Antwort ohne Discord-Daten (HTTP {r.status_code})")
        time.sleep(1)  # Discord-Webhooks: max. ~30 Nachrichten/Minute
        return


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=1, ensure_ascii=False))


def now() -> dt.datetime:
    return dt.datetime.now(TZ)


def chunk_post(webhook_url: str, title: str, lines: list[str], color: int) -> None:
    """Postet lange Listen als Embeds (max. ~4000 Zeichen pro Embed)."""
    parts, cur = [], ""
    for line in lines:
        if len(cur) + len(line) + 1 > 3900:
            parts.append(cur)
            cur = ""
        cur += line + "\n"
    if cur:
        parts.append(cur)
    for i, desc in enumerate(parts):
        embed = {"title": title if i == 0 else f"{title} (Forts.)", "description": desc, "color": color}
        post(webhook_url, embeds=[embed])


# ================================================================= RSS
def run_rss() -> None:
    state = load_state()
    seen = state.setdefault("rss", {})
    for hook_name, feeds in RSS_FEEDS.items():
        url_hook = webhook(hook_name)
        for source, feed_url in feeds:
            try:
                d = feedparser.parse(feed_url, agent=USER_AGENT)
            except Exception as e:  # noqa: BLE001
                print(f"[{source}] Fehler: {e}")
                continue
            ids_known = seen.get(feed_url)
            entries = d.entries[:30]
            ids_now = [e.get("id") or e.get("link") for e in entries]
            if ids_known is None:
                # Erster Lauf: nur merken, nichts posten (sonst Flut alter Artikel)
                seen[feed_url] = ids_now
                print(f"[{source}] initialisiert ({len(ids_now)} Artikel)")
                continue
            new = [e for e in entries if (e.get("id") or e.get("link")) not in ids_known]
            for e in reversed(new[:MAX_POSTS_PER_FEED]):  # älteste zuerst
                title = e.get("title", "").strip()
                link = e.get("link", "")
                post(url_hook, content=f"📰 **{source}** · [{title}](<{link}>)")
            seen[feed_url] = (ids_now + ids_known)[:200]
            print(f"[{source}] {len(new)} neu")
    save_state(state)


# ================================================================= Wirtschaftszahlen
def ff_events() -> list[dict]:
    r = requests.get(FF_URL, headers={"User-Agent": USER_AGENT}, timeout=20)
    r.raise_for_status()
    out = []
    for ev in r.json():
        if ev.get("country") not in ECON_COUNTRIES or ev.get("impact") not in ECON_IMPACT:
            continue
        ev["_dt"] = dt.datetime.fromisoformat(ev["date"]).astimezone(TZ)
        out.append(ev)
    return sorted(out, key=lambda e: e["_dt"])


def econ_line(ev: dict, with_day: bool) -> str:
    flag = ECON_COUNTRIES[ev["country"]]
    when = ev["_dt"].strftime("%a %d.%m. %H:%M" if with_day else "%H:%M")
    extra = []
    if ev.get("forecast"):
        extra.append(f"Prognose {ev['forecast']}")
    if ev.get("previous"):
        extra.append(f"Vorher {ev['previous']}")
    tail = f" — {', '.join(extra)}" if extra else ""
    return f"`{when}` {flag} **{ev['title']}**{tail}"


WOCHENTAG = {"Mon": "Mo", "Tue": "Di", "Wed": "Mi", "Thu": "Do", "Fri": "Fr", "Sat": "Sa", "Sun": "So"}


def de_days(s: str) -> str:
    for en, de in WOCHENTAG.items():
        s = s.replace(en, de)
    return s


def run_econ(weekly: bool) -> None:
    hook = webhook("WEBHOOK_ECON")
    events = ff_events()
    today = now().date()
    if weekly:
        lines = [de_days(econ_line(e, True)) for e in events if e["_dt"].date() >= today]
        title = "🗓️ Wichtige Wirtschaftstermine diese Woche"
    else:
        lines = [econ_line(e, False) for e in events if e["_dt"].date() == today]
        title = f"🗓️ Wirtschaftstermine heute ({today.strftime('%d.%m.')})"
    if not lines:
        lines = ["Keine wichtigen Termine."]
    lines.append("\n*Zeiten in deutscher Zeit · nur Termine mit hoher Relevanz · Quelle: ForexFactory*")
    chunk_post(hook, title, lines, 0xE67E22)


# ================================================================= Earnings
HOUR = {"bmo": "vor US-Open", "amc": "nach US-Close", "dmh": "während Handel"}


def finnhub_earnings(start: dt.date, end: dt.date) -> list[dict]:
    key = os.environ.get("FINNHUB_KEY", "").strip()
    if not key:
        sys.exit("Fehlendes Secret: FINNHUB_KEY")
    r = requests.get(
        "https://finnhub.io/api/v1/calendar/earnings",
        params={"from": start.isoformat(), "to": end.isoformat()},
        headers={"X-Finnhub-Token": key},  # Schlüssel im Header, nicht in der URL
        timeout=20,
    )
    if not r.ok:  # nur Statuscode ausgeben, niemals den Schlüssel
        sys.exit(f"Finnhub-Fehler: HTTP {r.status_code}")
    items = [e for e in r.json().get("earningsCalendar", []) if e.get("symbol") in NDX100]
    return sorted(items, key=lambda e: (e["date"], e.get("hour") or "", e["symbol"]))


def fmt_money(v) -> str:
    if v is None:
        return "–"
    v = float(v)
    for unit, div in (("Mrd", 1e9), ("Mio", 1e6)):
        if abs(v) >= div:
            return f"{v / div:.1f} {unit} $"
    return f"{v:.0f} $"


def earn_line(e: dict, with_day: bool) -> str:
    day = dt.date.fromisoformat(e["date"])
    prefix = f"`{WOCHENTAG[day.strftime('%a')]} {day.strftime('%d.%m.')}` " if with_day else ""
    hour = HOUR.get(e.get("hour") or "", "Zeit offen")
    eps = e.get("epsEstimate")
    eps_s = f"{eps:.2f} $" if eps is not None else "–"
    return f"{prefix}**{e['symbol']}** ({hour}) — EPS-Erwartung {eps_s}, Umsatz-Erwartung {fmt_money(e.get('revenueEstimate'))}"


def run_earnings(weekly: bool) -> None:
    hook = webhook("WEBHOOK_EARNINGS")
    today = now().date()
    if weekly:
        # Sonntag: kommende Woche; sonst: laufende Woche ab Montag
        if today.weekday() == 6:
            start = today + dt.timedelta(days=1)
        else:
            start = today - dt.timedelta(days=today.weekday())
        end = start + dt.timedelta(days=4)
        items = finnhub_earnings(start, end)
        title = f"📊 Nasdaq-100 Earnings {start.strftime('%d.%m.')}–{end.strftime('%d.%m.')}"
        lines = [earn_line(e, True) for e in items]
    else:
        items = finnhub_earnings(today, today)
        title = f"📊 Nasdaq-100 Earnings heute ({today.strftime('%d.%m.')})"
        lines = [earn_line(e, False) for e in items]
    if not lines:
        if not weekly:
            print("Heute keine Nasdaq-100-Earnings – nichts gepostet.")
            return
        lines = ["Keine Nasdaq-100-Earnings in dieser Woche."]
    lines.append("\n*Erwartungswerte laut Finnhub · keine Anlageberatung*")
    chunk_post(hook, title, lines, 0x3498DB)


# ================================================================= Prüfen
def run_check() -> None:
    """Prüft alle Secrets, ohne etwas zu posten. Gibt nur Kanal-IDs aus, nie URLs."""
    ok = True
    for name in ("WEBHOOK_CRYPTO", "WEBHOOK_NEWS", "WEBHOOK_ECON", "WEBHOOK_EARNINGS"):
        url = os.environ.get(name, "").strip()
        if not re.match(r"^https://(ptb\.|canary\.)?discord(app)?\.com/api/(v\d+/)?webhooks/\d+/[\w-]+$", url):
            print(f"FEHLER {name}: keine gültige Discord-Webhook-URL")
            ok = False
            continue
        r = requests.get(url, timeout=20)
        if r.ok:
            d = r.json()
            print(f"OK {name}: Webhook '{d.get('name')}' -> Kanal-ID {d.get('channel_id')}")
        else:
            print(f"FEHLER {name}: Discord antwortet HTTP {r.status_code} (Webhook gelöscht?)")
            ok = False
    key = os.environ.get("FINNHUB_KEY", "").strip()
    r = requests.get("https://finnhub.io/api/v1/quote", params={"symbol": "AAPL"},
                     headers={"X-Finnhub-Token": key}, timeout=20)
    print(f"{'OK' if r.ok else 'FEHLER'} FINNHUB_KEY: HTTP {r.status_code}")
    ok = ok and r.ok
    if not ok:
        sys.exit(1)


# ================================================================= Start
if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    {
        "rss": run_rss,
        "check": run_check,
        "econ_daily": lambda: run_econ(False),
        "econ_weekly": lambda: run_econ(True),
        "earnings_daily": lambda: run_earnings(False),
        "earnings_weekly": lambda: run_earnings(True),
    }.get(mode, lambda: sys.exit(__doc__))()
