"""Streamlit GUI for Material Cutting Optimizer."""
import json
from pathlib import Path

import streamlit as st
import pandas as pd

from materialcalc.models import Constraints, Part, Stock
from materialcalc.optimizer import optimize

CONFIGS_DIR = Path(__file__).parent / "configs"
CONFIGS_DIR.mkdir(exist_ok=True)


def render_sheet_svg(sheet) -> str:
    sw = sheet.stock.width
    sh = sheet.stock.height
    scale = 700 / max(sw, sh)
    svg_w = sw * scale
    svg_h = sh * scale

    colors = ["#4CAF50", "#2196F3", "#FF9800", "#9C27B0", "#F44336", "#00BCD4", "#CDDC39", "#795548"]
    name_colors: dict[str, str] = {}
    color_idx = 0

    parts_svg = ""
    for p in sheet.parts:
        if p.name not in name_colors:
            name_colors[p.name] = colors[color_idx % len(colors)]
            color_idx += 1
        c = name_colors[p.name]
        x, y = p.x * scale, p.y * scale
        w, h = p.width * scale, p.height * scale
        parts_svg += f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{c}" opacity="0.7" stroke="#333" stroke-width="1"/>'
        tx, ty = x + w / 2, y + h / 2
        fs = max(8, min(min(w, h) * 0.2, 14))
        parts_svg += f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" dominant-baseline="middle" font-size="{fs:.0f}" fill="#fff">{p.name}</text>'

    return f'''<svg width="{svg_w:.0f}" height="{svg_h:.0f}" xmlns="http://www.w3.org/2000/svg">
<rect width="{svg_w:.0f}" height="{svg_h:.0f}" fill="#e0e0e0" stroke="#666" stroke-width="2"/>
{parts_svg}
</svg>'''


# --- Page setup ---
st.set_page_config(page_title="Material Cut Optimizer", layout="wide")
st.title("Material Cutting Optimizer")

# --- Load config into session state ---
saved_configs = sorted(p.stem for p in CONFIGS_DIR.glob("*.json"))

with st.sidebar.expander("Load / Save Config"):
    if saved_configs:
        chosen = st.selectbox("Load", ["(none)"] + saved_configs, key="load_cfg")
        if st.button("Load") and chosen != "(none)":
            cfg = json.loads((CONFIGS_DIR / f"{chosen}.json").read_text())
            st.session_state["cfg_parts"] = cfg["parts"]
            st.session_state["cfg_stock"] = cfg["stock"]
            st.session_state["cfg_constraints"] = cfg.get("constraints", {})
            st.rerun()

    save_name = st.text_input("Save as name")
    if st.button("Save") and save_name.strip():
        st.session_state["_pending_save"] = save_name.strip()

# --- Defaults from loaded config ---
cfg_c = st.session_state.get("cfg_constraints", {})

# --- Sidebar: constraints ---
st.sidebar.header("Cutting Constraints")
kerf = st.sidebar.number_input("Kerf (mm)", min_value=0.0, value=cfg_c.get("kerf", 0.0), step=0.1)
edge_trim = st.sidebar.number_input("Edge trim (cm)", min_value=0.0, value=cfg_c.get("edge_trim", 0.0), step=0.1)
allow_rotation = st.sidebar.checkbox("Allow rotation", value=cfg_c.get("allow_rotation", True))
guillotine = st.sidebar.checkbox("Guillotine cuts only", value=cfg_c.get("guillotine", True))
obj_options = ["min_area", "min_cost"]
objective = st.sidebar.selectbox("Objective", obj_options, index=obj_options.index(cfg_c.get("objective", "min_area")))
units_to_build = st.sidebar.number_input("Units to build", min_value=1, value=cfg_c.get("units_to_build", 1), step=1)

# --- Parts input ---
st.header("Parts")
default_parts = st.session_state.get("cfg_parts", [{"name": "part1", "width": 100.0, "height": 50.0, "per_unit": 1}])
parts_df = st.data_editor(pd.DataFrame(default_parts), num_rows="dynamic", key="parts")

# --- Stock input ---
st.header("Available Stock")
default_stock = st.session_state.get("cfg_stock", [{"width": 200.0, "height": 100.0, "cost": 0, "max_count": 0}])
stock_df = st.data_editor(pd.DataFrame(default_stock), num_rows="dynamic", key="stock")

# --- Handle pending save (now that dataframes exist) ---
if "_pending_save" in st.session_state:
    name = st.session_state.pop("_pending_save")
    data = {
        "parts": parts_df.to_dict(orient="records"),
        "stock": stock_df.to_dict(orient="records"),
        "constraints": {"kerf": kerf, "edge_trim": edge_trim, "allow_rotation": allow_rotation,
                        "guillotine": guillotine, "objective": objective, "units_to_build": units_to_build},
    }
    (CONFIGS_DIR / f"{name}.json").write_text(json.dumps(data, indent=2))
    st.success(f"Saved '{name}'")
    st.rerun()

# --- Optimize ---
if st.button("Optimize", type="primary"):
    parts = []
    for _, row in parts_df.iterrows():
        if pd.isna(row["name"]) or row["name"] == "":
            continue
        qty = int(row["per_unit"]) * units_to_build
        if qty <= 0:
            st.error(f"Part '{row['name']}' has zero quantity")
            st.stop()
        parts.append(Part(name=row["name"], width=row["width"], height=row["height"], quantity=qty))

    if not parts:
        st.error("Add at least one part")
        st.stop()

    stocks = []
    for _, row in stock_df.iterrows():
        if row["width"] <= 0 or row["height"] <= 0:
            continue
        cost = row["cost"] if row["cost"] > 0 else None
        max_count = int(row["max_count"]) if row["max_count"] > 0 else None
        stocks.append(Stock(width=row["width"], height=row["height"], cost=cost, max_count=max_count))

    if not stocks:
        st.error("Add at least one stock size")
        st.stop()

    constraints = Constraints(
        kerf=kerf, allow_rotation=allow_rotation, guillotine=guillotine,
        edge_trim=edge_trim, objective=objective,
    )

    plan = optimize(parts, stocks, constraints)

    # --- Results ---
    st.header("Results")

    if plan.infeasible:
        st.error(f"Infeasible parts (don't fit any stock): {', '.join(plan.infeasible)}")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Sheets used", len(plan.sheets))
    col2.metric("Total area", f"{plan.total_area / 10000:.3f} m²")
    col3.metric("Utilization", f"{plan.utilization * 100:.1f}%")
    if plan.total_cost is not None:
        col4.metric("Total cost", f"{plan.total_cost:.2f}")

    if plan.surplus:
        st.warning(f"Surplus parts: {plan.surplus}")

    for i, sheet in enumerate(plan.sheets):
        st.subheader(f"Sheet {i+1}: {sheet.stock.width}×{sheet.stock.height} cm ({sheet.utilization*100:.1f}% util)")
        svg = render_sheet_svg(sheet)
        st.markdown(svg, unsafe_allow_html=True)
        sheet_data = [{"part": p.name, "x": p.x, "y": p.y, "w": p.width, "h": p.height, "rotated": p.rotated}
                      for p in sheet.parts]
        st.dataframe(pd.DataFrame(sheet_data), hide_index=True)
