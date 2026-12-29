# Bersach News-Bot – Einrichtung (ca. 10 Minuten)

Der Bot läuft kostenlos über GitHub Actions und postet über Discord-Webhooks in die NEWS-Kanäle.

| Kanal | Was | Wann (deutsche Zeit, Winter) |
|---|---|---|
| #crypto-news | CoinDesk, Cointelegraph, Decrypt | alle 30 Minuten neue Artikel |
| #allgemeine-news | tagesschau Wirtschaft, n-tv Wirtschaft | alle 30 Minuten neue Artikel |
| #wirtschaftszahlen | wichtige Termine (USD, EUR, GBP, CNY, JPY) | Mo–Fr 06:30 Tagesvorschau, So 18:00 Wochenvorschau |
| #earnings-us100 | Earnings der Nasdaq-100-Werte | Mo–Fr 07:00 (nur wenn es Termine gibt), So 18:05 Wochenvorschau |

GitHub-Zeitpläne laufen manchmal ein paar Minuten verspätet. Im Sommer verschiebt sich alles um 1 Stunde nach hinten (GitHub rechnet in UTC).

## 1. GitHub-Repository anlegen
1. Auf github.com einloggen → oben rechts **+** → **New repository**.
2. Name: `bersach-news` · Sichtbarkeit: **Private** · **Create repository**.
3. Auf der leeren Seite: **uploading an existing file** anklicken.
4. Den **Inhalt** des entpackten Ordners hineinziehen (`bot.py`, `requirements.txt`, Ordner `.github` und `state`).
   Hinweis: Der Ordner `.github` ist auf Mac/Windows evtl. versteckt. Mac: im Finder `Cmd + Shift + .` drücken.
5. **Commit changes**.

## 2. Secrets eintragen (geheime Werte)
Im Repository: **Settings → Secrets and variables → Actions → New repository secret**. Fünf Stück anlegen:

| Name | Wert |
|---|---|
| `WEBHOOK_CRYPTO` | Webhook-URL aus #crypto-news |
| `WEBHOOK_NEWS` | Webhook-URL aus #allgemeine-news |
| `WEBHOOK_ECON` | Webhook-URL aus #wirtschaftszahlen |
| `WEBHOOK_EARNINGS` | Webhook-URL aus #earnings-us100 |
| `FINNHUB_KEY` | dein Finnhub-API-Schlüssel |

**Webhook-URL kopieren:** In Discord Rechtsklick auf den Kanal → **Kanal bearbeiten → Integrationen → WebHooks** → Webhook aufklappen → **WebHook-URL kopieren**.
Die Webhooks heißen „Crypto News“, „Allgemeine News“, „Wirtschaftszahlen“ und „Earnings US100“.

Wichtig: Webhook-URLs nirgendwo öffentlich posten – wer sie hat, kann in den Kanal schreiben.

## 3. Testen
1. Im Repository: Reiter **Actions** → falls gefragt, Actions aktivieren.
2. Links **Bersach News** → **Run workflow** → Modus wählen → **Run workflow**.
3. Reihenfolge zum Testen:
   - `rss` – der erste Lauf merkt sich nur die aktuellen Artikel und postet **nichts**. Ab dem zweiten Lauf kommen neue Artikel.
   - `econ_weekly` – postet sofort die Wochenvorschau in #wirtschaftszahlen.
   - `earnings_weekly` – postet sofort die Earnings-Vorschau in #earnings-us100.
4. Grüner Haken = alles gut. Rotes X = auf den Lauf klicken, die Fehlermeldung steht im Schritt „Bot ausführen“.

Ab dann läuft alles automatisch.

## Anpassen
- **Weitere Feeds:** in `bot.py` oben bei `RSS_FEEDS` eine Zeile ergänzen.
- **Auch mittelwichtige Wirtschaftstermine:** `ECON_IMPACT = {"High", "Medium"}`.
- **RSS häufiger (alle 15 Min.):** in `.github/workflows/news.yml` `*/30` → `*/15`. Dann das Repository auf **Public** stellen,
  sonst reichen die kostenlosen 2.000 Actions-Minuten pro Monat nicht. Die Secrets bleiben auch bei Public geheim.
- **Nasdaq-100-Liste:** ändert sich jedes Jahr im Dezember leicht – Liste `NDX100` in `bot.py` gelegentlich prüfen.
