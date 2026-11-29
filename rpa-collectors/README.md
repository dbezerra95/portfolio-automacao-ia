# RPA Collectors

**English** | [Português](README.pt-BR.md)
> Automates collection from public pages and detects changes without duplicating records.

**What this project demonstrates**
- Collects and normalizes data from two practice sources.
- Recognizes previously collected records on subsequent runs.
- Counts new, updated and unchanged items.

## Demo
![Two collection runs](docs/idempotencia.en.svg)

The second run recognizes existing records without duplicating them.

## How it works
```mermaid
flowchart LR
    A[Books sandbox] -->|Playwright| C[Normalization]
    B[Quotes sandbox] -->|HTTPX and HTML| C
    C --> D[(SQLite with hash)]
    D --> E[Counts]
```
- Each collector traverses pages from a public practice source.
- Data is normalized and compared with saved records.
- Each run reports how many items were created, updated or left unchanged.

## Design decisions
- The natural key and hash allow reruns without duplicates and enable change detection.
- Playwright navigation collects books from a public practice sandbox.
- The HTTP collector avoids a browser when static HTML is sufficient.

<details>
<summary>Technical details: stack, setup and tests</summary>

Stack: Python 3.12, Playwright, HTTPX, BeautifulSoup, Pydantic and SQLite.

The sites `books.toscrape.com` and `quotes.toscrape.com` are public sandboxes for scraping practice.
```bash
uv sync
uv run playwright install chromium
uv run collect books --pages 2
uv run collect quotes --pages 2 --db records.db
```

Tests:
```bash
uv run pytest -q
```
Tests use local HTML and do not launch a browser or access the network.
</details>
