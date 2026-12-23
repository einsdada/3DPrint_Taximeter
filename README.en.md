# 3D Print Taximeter

A Python/Tkinter pricing tool for 3D-printing services. Each material profile, including PLA and PETG, keeps its own machine, cost, pricing, and order-rule settings.

## Features

- Create quotes from print time, material weight, plate count, material, rush status, and extra fees.
- Maintain independent full configurations for each material.
- Display a customer-ready price preview.
- Review the full calculation process, costs, fees, quote subtotal, and estimated profit internally.

## Run

Install Python 3, then run:

```bash
python 3d_print_taximeter.py
```

Configure a material in **Parameters**, select it in **Order Quote**, and calculate the order. The **Internal Calculation Details** tab shows the formula inputs and results.

## Main file

- `3d_print_taximeter.py`
