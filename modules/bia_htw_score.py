import geopandas as gpd
import pandas as pd
import numpy as np
import shapely

# ── Paths ────────────────────────────────────────────────────────────────────
base_dir       = r"C:\Users\menta\OneDrive - University of Toronto\udsc cui\walkability playbook\street height to width ratio\street-htw-ratio"
buildings_path = base_dir + r"\inputs\htw ratio.gpkg"
bia_path      = base_dir + r"\inputs\all bia boundaries.geojson"
roads_path     = base_dir + r"\inputs\toronto major roads.gpkg"
roads_layer    = "toronto_major_roads_centerline_dataset_version__centerline_epsg26917__centreline__version_2__4326"

out_buildings_path = base_dir + r"\outputs\buildings clipped to bia buffers.gpkg"
out_roads_path      = base_dir + r"\outputs\centerlines clipped to bia buffers.gpkg"
out_scores_path     = base_dir + r"\outputs\bia htw scores.gpkg"
out_scores_xlsx      = base_dir + r"\outputs\bia htw scores.xlsx"

# ── Params ───────────────────────────────────────────────────────────────────
TARGET_CRS  = "EPSG:32617"   # metric UTM 17N, matches htw ratio.gpkg
BUFFER_M    = 1000            # study area extends 1000m outside each BIA boundary
BIA_ID_COL  = "AREA_NAME"

# H:W enclosure score: hw_ratio here = ROW width / building height (W:H).
# H:W of 1:2 or tighter  (hw_ratio <= 2)  -> score 1 (strong enclosure)
# H:W of 1:10 or looser  (hw_ratio >= 10) -> score 0 (no enclosure)
# 8 equal-width bins of hw_ratio (width 1) between 2 and 10, stepping evenly
SCORE_LOW, SCORE_HIGH = 2, 10
N_BINS = SCORE_HIGH - SCORE_LOW


def score_hw_ratio(hw):
    if pd.isna(hw):
        return np.nan
    if hw <= SCORE_LOW:
        return 1.0
    if hw >= SCORE_HIGH:
        return 0.0
    bin_index = int(hw - SCORE_LOW)  # 0..N_BINS-1
    return 1 - (bin_index + 1) / N_BINS


# ── Load layers ──────────────────────────────────────────────────────────────
print("Loading layers...")
bia       = gpd.read_file(bia_path)[[BIA_ID_COL, "geometry"]].to_crs(TARGET_CRS)
buildings = gpd.read_file(buildings_path).to_crs(TARGET_CRS)
roads     = gpd.read_file(roads_path, layer=roads_layer).to_crs(TARGET_CRS)

buildings = buildings.drop(columns=["index_right"], errors="ignore")
buildings["geometry"] = buildings.geometry.apply(shapely.force_2d)

print(f"BIAs:      {len(bia)}")
print(f"Buildings: {len(buildings)}")
print(f"Roads:     {len(roads)}")

# ── Build 1000m buffer zone per BIA ────────────────────────────────────────────
bia_buffers = bia.copy()
bia_buffers["geometry"] = bia.geometry.buffer(BUFFER_M)

# ── Clip buildings and centerlines to each BIA's buffer ──────────────────────
# overlay 'intersection' clips geometries to the buffer AND tags each output
# feature with the BIA it belongs to; buildings/roads in overlapping buffers
# are (correctly) duplicated once per BIA.
print("Clipping buildings to BIA buffers...")
buildings_clipped = gpd.overlay(buildings, bia_buffers, how="intersection")

print("Clipping centerlines to BIA buffers...")
roads_clipped = gpd.overlay(roads, bia_buffers, how="intersection")

print(f"Building-BIA pairs: {len(buildings_clipped)}")
print(f"Road-BIA pairs:      {len(roads_clipped)}")

# ── Score each building and weight by its (clipped) footprint area ───────────
buildings_clipped["hw_ratio"] = pd.to_numeric(buildings_clipped["hw_ratio"], errors="coerce")
buildings_clipped["htw_score"] = buildings_clipped["hw_ratio"].apply(score_hw_ratio)
buildings_clipped["footprint_area"] = buildings_clipped.geometry.area
buildings_clipped["weighted_score"] = buildings_clipped["htw_score"] * buildings_clipped["footprint_area"]

# ── Aggregate to one area-weighted average score per BIA ─────────────────────
scored = buildings_clipped.dropna(subset=["htw_score"])
bia_agg = scored.groupby(BIA_ID_COL).agg(
    n_buildings=("htw_score", "size"),
    total_footprint_area=("footprint_area", "sum"),
    total_weighted_score=("weighted_score", "sum"),
).reset_index()
bia_agg["htw_score"] = bia_agg["total_weighted_score"] / bia_agg["total_footprint_area"]

bia_scores = bia.merge(bia_agg, on=BIA_ID_COL, how="left")
bia_scores["htw_score_rank"] = bia_scores["htw_score"].rank(ascending=False, method="min").astype("Int64")

print("\nBIA H:W enclosure score summary:")
print(bia_scores["htw_score"].describe().round(3))

# ── Export ─────────────────────────────────────────────────────────────────
print("\nSaving outputs...")
buildings_clipped.to_file(out_buildings_path, driver="GPKG")
roads_clipped.to_file(out_roads_path, driver="GPKG")
bia_scores.to_file(out_scores_path, driver="GPKG")
bia_scores.drop(columns="geometry").sort_values("htw_score_rank").to_excel(out_scores_xlsx, index=False)

print(f"Saved: {out_buildings_path}")
print(f"Saved: {out_roads_path}")
print(f"Saved: {out_scores_path}")
print(f"Saved: {out_scores_xlsx}")
