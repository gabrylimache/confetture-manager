# Confetture Manager — kit di avvio progetto

Tutto ciò che serve prima di scrivere la prima riga di codice.

## Ordine di lettura

| # | File | A cosa serve | Tempo |
|---|---|---|---|
| 1 | `docs/00-valutazione-prd-v1.md` | Cosa non andava nel PRD v1, cosa è cambiato, **decisioni da confermare** (§4) | 10 min |
| 2 | `docs/PRD_v2.md` | Il nuovo PRD, con ID dei requisiti e criteri di accettazione A1–A19 | 20 min |
| 3 | `docs/01-algoritmo.md` | Specifica **normativa** dell'algoritmo + 14 casi di prova | 15 min |
| 4 | `docs/02-architettura-stack-docker.md` | Stack (shadcn/ui incluso), architettura, **risposta su Docker** | 10 min |
| 5 | `docs/03-guida-passo-passo.md` | Il percorso dalla Fase 0 (Windows) al deploy, con i prompt per l'AI | da consultare |
| — | `AGENTS.md` | Regole per l'assistente AI (da copiare nella radice del repo) | — |

## Altri file

- `apps-script/export-form-structure.gs` — script da incollare nel Google Form per esportare la struttura in JSON.
- `fixtures/` — struttura Form e CSV **inventati**, con le anomalie volute per i test del parser.
- `templates/` — `Dockerfile`, `docker-compose.yml`, `.env.example`, `.gitignore`, `.gitattributes`, `.dockerignore`, `start.bat`, `stop.bat`, `backup.bat`, `dev.bat` (da copiare nella radice del repo). **Non testati in questo ambiente**: previsti aggiustamenti al primo `docker compose up` (Fase 1).

## Stato

Tutte le decisioni sono **confermate** (`00` §4) e il PRD è stato aggiornato con quanto emerso dal tuo CSV reale (`00` §6: intestazioni corrotte, colonna strumenti prima del nome, colonna commenti generali, opzioni con virgole, niente catalogo globale di strumenti, trim degli spazi). Le fixture `*.realistic.*` in `fixtures/` replicano questi casi.

## Da fare adesso

1. Segui la Fase 0 di `03-guida-passo-passo.md`.
2. In Fase 3, verifica anche con il tuo CSV reale (non solo le fixture).

## Struttura consigliata del repository

```
confetture-manager/
├─ AGENTS.md
├─ docs/            ← PRD_v2.md, 00…03
├─ apps-script/
├─ fixtures/        ← poi anche backend/tests/fixtures/
├─ backend/         ← Fase 1
├─ frontend/        ← Fase 1
├─ Dockerfile  docker-compose.yml  .dockerignore  .env.example  .gitignore  .gitattributes
└─ start.bat  stop.bat  backup.bat  dev.bat
```
