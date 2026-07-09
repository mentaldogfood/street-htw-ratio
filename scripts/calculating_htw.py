import geopandas as gpd
import pandas as pd

# ── Paths ──────────────────────────────────────────────────────────────────────
streets_path  = r"C:\Users\menta\OneDrive - University of Toronto\udsc cui\walkability playbook\street height to width ratio\streets with row.geojson"
buildings_path = r"C:\Users\menta\OneDrive - University of Toronto\udsc cui\walkability playbook\boundaries and centerlines\building heights from 3d massing.gpkg"  # or .gdb layer
output_path   = r"C:\Users\menta\OneDrive - University of Toronto\udsc cui\walkability playbook\street height to width ratio\htw ratio.gpkg"

# ── Column names ──────────────────────────────────────
ROW_COL    = "ROW"   # numeric ROW width in metres in your streets layer
HEIGHT_COL = "AVG_HEIGHT"    # average height from LiDAR in your buildings layer

# ── Load layers ────────────────────────────────────────────────────────────────
print("Loading layers...")
streets   = gpd.read_file(streets_path)
buildings = gpd.read_file(buildings_path)

print(f"Streets:   {len(streets)} features")
print(f"Buildings: {len(buildings)} features")

# ── Reproject both to metric CRS ───────────────────────────────────────────────
TARGET_CRS = "EPSG:32617"  # UTM Zone 17N — metric, suits Toronto
streets   = streets.to_crs(TARGET_CRS)
buildings = buildings.to_crs(TARGET_CRS)

# ── Check ROW column exists and is numeric ─────────────────────────────────────
if ROW_COL not in streets.columns:
    print(f"ERROR: Column '{ROW_COL}' not found in streets layer.")
    print(f"Available columns: {streets.columns.tolist()}")
    exit()

streets[ROW_COL] = pd.to_numeric(streets[ROW_COL], errors="coerce")
missing_row = streets[ROW_COL].isna().sum()
if missing_row > 0:
    print(f"WARNING: {missing_row} streets have no ROW width — they will be excluded.")
streets = streets.dropna(subset=[ROW_COL])

# ── Buffer each street by half its ROW width ──────────────────────────────────
# Half ROW on each side = full ROW corridor centred on the road
print("Buffering streets by ROW width...")
streets["geometry"] = streets.apply(
    lambda row: row.geometry.buffer(100), axis=1
)

# ── Spatial join: assign each building to the street it falls within ───────────
print("Joining buildings to streets...")
joined = gpd.sjoin(
    buildings,
    streets[["geometry", ROW_COL, "LINEAR_NAME_FULL"]],  # keep street name + ROW
    how="inner",
    predicate="intersects"
)

print(f"Buildings matched to a street: {len(joined)}")

# ── Calculate H/W ratio ────────────────────────────────────────────────────────
joined[HEIGHT_COL] = pd.to_numeric(joined[HEIGHT_COL], errors="coerce")
joined["hw_ratio"] = joined[ROW_COL] / joined[HEIGHT_COL]

# ── Summary stats ──────────────────────────────────────────────────────────────
print(f"\nH/W Ratio summary:")
print(joined["hw_ratio"].describe().round(3))
print(f"\nHighest H/W ratio: {joined['hw_ratio'].max():.2f}")
print(f"Lowest  H/W ratio: {joined['hw_ratio'].min():.2f}")
print(f"Mean    H/W ratio: {joined['hw_ratio'].mean():.2f}")

# ── Export ─────────────────────────────────────────────────────────────────────
joined.to_file(output_path, driver="GPKG")
print(f"\nSaved to: {output_path}")