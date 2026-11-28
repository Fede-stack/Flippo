"""Raccoglitore del tasso EUR/CHF (passo 1).

Fonte: Yahoo Finance (EURCHF=X), tasso di mercato interbancario.
Nei giorni feriali il tasso Revolut ne è molto vicino; nel weekend il
mercato è chiuso e Revolut aggiunge un ricarico (stimato a parte).

Uso:
  python collector.py backfill      # scarica lo storico (giornaliero 10 anni, 5 min 60 giorni, 1 min 7 giorni)
  python collector.py latest        # aggiunge l'ultima lettura a data/live.csv (da lanciare ogni 1-5 minuti)
  python collector.py export        # genera data/rates.json per la pagina web
  python collector.py update        # latest + aggiorna 1min/5min + export (quello che lancia GitHub Actions)
"""
import csv, json, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path

SYMBOL = "EURCHF=X"
DATA = Path(__file__).parent / "data"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{s}?interval={i}&range={r}"


def fetch(interval, rng):
    req = urllib.request.Request(URL.format(s=SYMBOL, i=interval, r=rng),
                                 headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)["chart"]["result"][0]


def to_rows(res):
    q = res["indicators"]["quote"][0]
    for t, o, h, l, c in zip(res.get("timestamp", []), q["open"], q["high"], q["low"], q["close"]):
        if c is not None:
            yield [datetime.fromtimestamp(t, timezone.utc).isoformat(), o, h, l, c]


def write(name, rows):
    DATA.mkdir(exist_ok=True)
    rows = list(rows)
    with open(DATA / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "open", "high", "low", "close"])
        w.writerows(rows)
    print(f"{name}: {len(rows)} righe")


def backfill():
    for interval, rng, name in [("1d", "10y", "daily.csv"), ("5m", "60d", "5min.csv"), ("1m", "7d", "1min.csv")]:
        merge(name, interval, rng)
        print(name, len(read_csv(name)), "righe")


def latest():
    meta = fetch("1m", "1d")["meta"]
    t = datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc).isoformat()
    path = DATA / "live.csv"
    DATA.mkdir(exist_ok=True)
    new = not path.exists()
    last = path.read_text().strip().splitlines()[-1].split(",")[0] if not new else None
    if last == t:
        print("nessuna nuova lettura (mercato chiuso?)", t); return
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(["time_utc", "eur_chf"])
        w.writerow([t, meta["regularMarketPrice"]])
    print(t, meta["regularMarketPrice"])


def read_csv(name):
    path = DATA / name
    if not path.exists():
        return []
    with open(path) as f:
        return [(r["time_utc"], float(r["close"])) for r in csv.DictReader(f)]


def merge(name, interval, rng):
    """Unisce le nuove barre a quelle già salvate, così lo storico cresce nel tempo."""
    old = dict(read_csv(name))
    for t, _o, _h, _l, c in to_rows(fetch(interval, rng)):
        old[t] = c
    rows = sorted(old.items())
    DATA.mkdir(exist_ok=True)
    with open(DATA / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "close"])
        w.writerows(rows)


def thin(rows, every):
    return rows[::every] + ([rows[-1]] if rows and (len(rows) - 1) % every else [])


def export():
    from statistics import mean
    m1, m5, d1 = read_csv("1min.csv"), read_csv("5min.csv"), read_csv("daily.csv")
    meta = fetch("1m", "1d")["meta"]
    last_t = datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc)
    price = meta["regularMarketPrice"]
    now = datetime.now(timezone.utc)
    # Il mercato FX chiude venerdì ~22:00 UTC e riapre domenica ~22:00 UTC.
    market_closed = (now - last_t).total_seconds() > 30 * 60
    cut = lambda rows, days: [r for r in rows if datetime.fromisoformat(r[0]) >= now.replace(microsecond=0) - __import__("datetime").timedelta(days=days)]
    day = [r for r in m1 if datetime.fromisoformat(r[0]) >= last_t - __import__("datetime").timedelta(hours=24)]
    week = cut(m5, 7)
    month = thin(cut(m5, 30), 6)          # un punto ogni 30 minuti
    year = cut(d1, 365)
    closes30 = [c for _, c in cut(m5, 30)] or [price]
    stats = {
        "min30": min(closes30), "max30": max(closes30), "mean30": mean(closes30),
        # quota delle letture degli ultimi 30 giorni sotto il tasso attuale (0 = minimo, 1 = massimo)
        "pct30": sum(c < price for c in closes30) / len(closes30),
    }
    out = {
        "pair": "EUR/CHF", "source": "Yahoo Finance EURCHF=X (tasso di mercato)",
        "generated_utc": now.isoformat(), "last_tick_utc": last_t.isoformat(),
        "price": price, "market_closed": market_closed, "stats": stats,
        "series": {k: [[t, round(c, 5)] for t, c in v] for k, v in
                   {"day": day, "week": week, "month": month, "year": year}.items()},
    }
    (DATA / "rates.json").write_text(json.dumps(out, separators=(",", ":")))
    print("rates.json:", price, "mercato chiuso" if market_closed else "mercato aperto")


def update():
    latest()
    merge("1min.csv", "1m", "1d")
    merge("5min.csv", "5m", "1d")
    merge("daily.csv", "1d", "5d")
    export()


if __name__ == "__main__":
    {"backfill": backfill, "latest": latest, "export": export, "update": update}[sys.argv[1] if len(sys.argv) > 1 else "latest"]()
