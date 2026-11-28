# Cambio CHF/EUR: conviene cambiare oggi?

Pagina web che mostra il tasso EUR/CHF, lo confronta con gli ultimi 30 giorni e dice se il momento è favorevole.

- `collector.py`: scarica il tasso (Yahoo Finance) e genera `data/rates.json`.
- `index.html`: la pagina, pubblicata con GitHub Pages.
- `.github/workflows/update.yml`: aggiorna i dati ogni 5 minuti.

Avvio locale: `python collector.py backfill && python collector.py export && python -m http.server`, poi apri http://localhost:8000.
