# 3D Print Taximeter

A Python/Tkinter pricing and order-accounting tool for 3D-printing services. Each material profile, including PLA, PETG, and custom materials, keeps its own machine, cost, pricing, and order-rule settings. Orders are stored locally in SQLite.

## Features

- Calculate quotes from print time, material weight, plate count, material, rush status, and extra fees.
- Record infill density (0–100%, default 15%) and print quality (layer height + High Quality/Standard, default 0.20mm High Quality, following the 0.4mm nozzle presets of newer Bambu Studio models) with each order; both are shown in the quote preview, order details, and statistics list and do not affect pricing.
- Validate that material parameters are finite and non-negative.
- Display a customer-ready price preview and an internal cost/profit breakdown.
- Generate date-based order numbers that keep increasing and are never reused after an order is deleted or statistics are cleared.
- Filter, sort, and summarize saved orders with pagination (100 rows per page) and explicit editing and cancellation states.
- Keep material profiles and order history across restarts.

## Run

Requires Python 3.10+ with Tkinter. From the project root:

```bash
python src/main.py
```

No third-party packages are needed; PyInstaller is only required to build the Windows executable.

## Test

```bash
python -m unittest discover -s tests -v
```

Tests use hidden Tk windows and temporary data files, so the local data directory is not modified.

## Project layout

- `src/main.py` — entry point
- `src/taximeter/domain/pricing.py` — pricing model, validation, and calculator
- `src/taximeter/application/` — quote and statistics services
- `src/taximeter/infrastructure/` — material-profile repository, configuration, and SQLite storage
- `src/taximeter/presentation/` — Tkinter window and views
- `data/material_profiles.template.jsonc` — single source of default material profiles
- `tests/` — regression tests
- `packaging/` — Windows executable build scripts

See [README.md](README.md) for the full Chinese documentation and calculation formulas.
