import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
XLSX = ROOT / "data" / "india_travel_reco_dataset_enhanced.xlsx"
SHEET = "POIs"
print("Excel:", XLSX)

df = pd.read_excel(XLSX, sheet_name=SHEET, engine="openpyxl")
print("Columns (n=%d):" % len(df.columns))
for i, c in enumerate(df.columns):
    print(f"  {i}: {c}")

# Heuristics: find category-like columns
cands = []
for c in df.columns:
    low = str(c).lower()
    if any(k in low for k in ["category","sub_category","subcategory","type","place_type","poi_type","classification"]):
        cands.append(c)
print("\nCategory-like columns:", cands)

for c in cands[:5]:
    vc = df[c].astype(str).str.strip()
    vc = vc[vc != "nan"]
    counts = vc.value_counts().head(30)
    print(f"\nTop values for '{c}':")
    for k, v in counts.items():
        print(f"  {k}  ({v})")