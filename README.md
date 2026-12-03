# GeoGhost — Google Maps Scraper

An asynchronous Python Google Maps business data scraper built with **Playwright**, **Asyncio**, and **Pandas**. It supports single queries or batch queries from `input.txt`, scrapes listing pages concurrently using a bounded semaphore, deduplicates businesses, and exports results to both `.csv` and `.xlsx`.

> **Disclaimer:** This project is for educational purposes only. Please comply with Google's Terms of Service and all applicable laws.

## Features

- **Async Parallel Scraping:** Concurrent listing detail extraction with a configurable worker limit (`-p / --parallel`, default `5`).
- **Headless or Headful Mode:** Run visibly or in the background (`-hl / --headless`, `-m headless|headful`).
- **Single or Batch Queries:** Pass `-s` for one search or place multiple queries line-by-line in `input.txt`.
- **Duplicate Detection:** Hash-based deduplication across business name, domain, website, and phone number.
- **CSV & Excel Export:** Saves structured output via Pandas and OpenPyXL.

## Output Schema

Results are saved to:

```text
GMaps Data/
  YYYY-MM-DD/
    <query>.csv
    <query>.xlsx
```

Each record includes:
- `name`
- `address`
- `domain`
- `website`
- `phone_number`
- `category`
- `location`
- `reviews_count`
- `reviews_average`
- `latitude`
- `longitude`

## Installation

### 1. Create a Virtual Environment

**Windows (PowerShell)**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**Linux / macOS**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

## Usage

### Single Search
```bash
python main.py -s "Coffee Shops in Seattle" -t 50
```

### Multiple Searches (`input.txt`)
Add one query per line to `input.txt`:
```text
Dentists in Boston
Roofers in Dallas
Lawyers in Miami
```
Then run:
```bash
python main.py -t 50 -p 5 --headless
```

### CLI Arguments
| Flag | Description | Default |
|---|---|---|
| `-s`, `--search` | Single search query | Reads `input.txt` |
| `-t`, `--total` | Max listings to collect per query | Unlimited |
| `-p`, `--parallel` | Number of concurrent tabs | `5` |
| `-hl`, `--headless` | Run browser without visible window | `False` |
| `-m`, `--mode` | Override browser mode (`headless` or `headful`) | — |

## Running Tests

```bash
python -m unittest discover -s tests -v
```
