# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**만날까?** — A mobile-first web app for scheduling meetup dates with friends.  
Friends join a room via invite link, each selects available dates on a calendar, and the app highlights dates that work for everyone.

## Running the App

```bash
# Install dependencies
pip install -r requirements.txt

# Run (creates meetup.db automatically on first run)
python app.py
```

Server runs at `http://localhost:5000`.

## Architecture

**Single-file Flask backend** (`app.py`) with SQLite via SQLAlchemy and Flask-Login session auth.

### Data flow
1. Host registers/logs in → creates a Room (title, year, month, participant_count)
2. Room gets a 6-char random code; host is auto-added as first Availability row
3. Friends visit `/room/<code>` → auto-joined if slots remain; redirected if room is full
4. Each participant selects dates on a JS calendar and POSTs to `/room/<code>/submit`
5. Once `submitted_count >= participant_count`, all visits redirect to `/room/<code>/result`
6. Result page shows a heat-map calendar and lists dates where all participants are available

### Models (`app.py`)
| Model | Key fields |
|---|---|
| `User` | `username`, `password_hash` |
| `Room` | `code`, `host_id`, `year`, `month`, `participant_count` |
| `Availability` | `room_id`, `user_id`, `dates_json` (JSON int array of day numbers), `submitted` |

`Room.is_complete` → `submitted_count >= participant_count`  
`Availability.dates` → property that JSON-encodes/decodes `dates_json`

### Routes
| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/login`, `/register` | Auth |
| GET | `/logout` | Auth |
| GET | `/dashboard` | Home — lists owned + joined rooms |
| GET/POST | `/create` | Create room form |
| GET | `/room/<code>` | Join room + date-picker calendar |
| POST | `/room/<code>/submit` | Submit selected dates (JSON API) |
| POST | `/room/<code>/unsubmit` | Retract submission to edit dates |
| GET | `/room/<code>/status` | Polling endpoint — returns participant JSON |
| GET | `/room/<code>/result` | Availability heatmap result page |

### Frontend
- `static/css/style.css` — all styles; CSS custom properties in `:root`
- Calendar is rendered client-side in pure JS (no library) inside `room.html` and `result.html`
- Room page polls `/room/<code>/status` every 5 s to update participant list live
- `base.html` provides `showToast()` and `copyToClipboard()` globals

### Calendar logic
`FIRST_DAY` is computed in Python as `(weekday() + 1) % 7` to produce a Sunday-first Korean week (일월화수목금토).  
The calendar grid is a CSS `grid-template-columns: repeat(7, 1fr)` with leading empty cells equal to `FIRST_DAY`.

### Result heatmap classes
| CSS class | Condition |
|---|---|
| `heat-all` | count == total (everyone available) |
| `heat-high` | ratio >= 50% |
| `heat-mid` | ratio >= 25% |
| `heat-low` | count > 0 |
