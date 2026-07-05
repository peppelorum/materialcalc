# materialcalc

Optimizes cutting rectangular parts from sheet stock. Minimizes total material area or cost across multiple stock sizes.

## Install

```bash
pip install -e .
```

## Run

GUI:
```bash
streamlit run app.py
```

CLI:
```bash
python -m materialcalc plan input.json
```

See `tests/scenario_a.json` for input format.
