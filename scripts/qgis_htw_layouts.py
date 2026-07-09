"""
qgis_htw_layouts.py -- build map layout PNGs for each BIA's H:W enclosure score.

For every BIA: filters the shared clipped-buildings and clipped-centerlines
layers (outputs/buildings clipped to bia buffers.gpkg /
outputs/centerlines clipped to bia buffers.gpkg, produced by
bia_htw_score.py) down to that BIA's rows, then creates/replaces a named
print layout with:
  - a map item filling the full page (297x210mm), zoomed to the combined
    extent of that BIA's clipped buildings + centerlines
  - a legend (the project's own "Height to Width Ratio" 7-class hw_ratio
    ramp, unchanged -- pixel-identical across every BIA's page)
  - a bolded title label showing the BIA name and its H:W score rank
    (from outputs/bia htw scores.gpkg)
Then exports each layout to outputs/<slug>/<slug>_htw_print_map.png.

Usage (must be run with QGIS's own Python, not the pipeline's venv):
    "C:\\Program Files\\QGIS <version>\\bin\\python-qgis-ltr.bat" scripts\\qgis_htw_layouts.py

Set LIMIT_TO below to a list of BIA names to process only those (for testing);
leave empty to process all BIAs.

Requires "htw ratio.qgz" (in this folder) and the outputs of bia_htw_score.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

from qgis.core import (
    QgsApplication,
    QgsLayerTree,
    QgsLayoutExporter,
    QgsLayoutItem,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsPrintLayout,
    QgsProject,
    QgsRectangle,
    QgsTextFormat,
    QgsUnitTypes,
    QgsVectorLayer,
)

BASE_DIR       = Path(__file__).resolve().parent.parent          # street height to width ratio
PROJECT_PATH   = BASE_DIR / "htw ratio.qgz"
OUTPUT_ROOT    = BASE_DIR / "outputs"

BUILDINGS_GPKG = OUTPUT_ROOT / "buildings clipped to bia buffers.gpkg"
ROADS_GPKG     = OUTPUT_ROOT / "centerlines clipped to bia buffers.gpkg"
SCORES_GPKG    = OUTPUT_ROOT / "bia htw scores.gpkg"

BIA_ID_COL           = "AREA_NAME"
CONTEXT_LAYER_NAMES  = ["VersaTiles Graybeard copy"]
BUILDING_STYLE_LAYER = "Height to Width Ratio"   # 7-class hw_ratio ramp; also the legend source
ROAD_STYLE_LAYER     = "Right of Way (m)"        # categorized-by-ROW renderer already in the qgz

MARGIN_FRACTION = 0.03   # extra space around each BIA's buildings+centerlines extent
PAGE_WIDTH_MM   = 297.0
PAGE_HEIGHT_MM  = 210.0
EXPORT_DPI      = 300

# Set to e.g. ["Downtown Yonge", "Korea Town", "Wilson Village"] to test a
# handful of BIAs only. Leave as [] to process all.
LIMIT_TO: list[str] = []
_KEEP_ALIVE: list = []


def slugify(name: str) -> str:
    return name.strip().replace(" ", "_").replace("/", "-")


def escape_sql_literal(value: str) -> str:
    return value.replace("'", "''")


def rank_lookup(project: QgsProject) -> tuple[dict[str, tuple[int, float]], int]:
    """Return ({bia_name: (rank, score)}, total) read straight from
    outputs/bia htw scores.gpkg."""
    lyr = QgsVectorLayer(str(SCORES_GPKG), "bia_htw_scores", "ogr")
    if not lyr.isValid():
        sys.exit(f"ERROR: could not open {SCORES_GPKG}")
    ranks: dict[str, tuple[int, float]] = {}
    for f in lyr.getFeatures():
        name = f[BIA_ID_COL]
        rank = f["htw_score_rank"]
        score = f["htw_score"]
        if name and rank is not None:
            ranks[name] = (int(rank), float(score))
    return ranks, len(ranks)


def get_bia_names(ranks: dict[str, tuple[int, float]]) -> list[str]:
    return sorted(ranks.keys())


def load_layer(project: QgsProject, gpkg: Path, layer_name: str) -> QgsVectorLayer:
    old = project.mapLayersByName(layer_name)
    for lyr in old:
        project.removeMapLayer(lyr.id())
    lyr = QgsVectorLayer(str(gpkg), layer_name, "ogr")
    if not lyr.isValid():
        sys.exit(f"ERROR: could not open {gpkg}")
    project.addMapLayer(lyr)
    return lyr


def combined_extent(*layers: QgsVectorLayer) -> QgsRectangle | None:
    extent = None
    for lyr in layers:
        if lyr.featureCount() == 0:
            continue
        ext = lyr.extent()
        if extent is None:
            extent = QgsRectangle(ext)
        else:
            extent.combineExtentWith(ext)
    return extent


def build_layout(project: QgsProject, layout_name: str, title_text: str,
                  buildings: QgsVectorLayer, roads: QgsVectorLayer, context_layers: list,
                  legend_layers: list[QgsVectorLayer], extent: QgsRectangle) -> QgsPrintLayout:
    manager = project.layoutManager()
    old = manager.layoutByName(layout_name)
    if old is not None:
        manager.removeLayout(old)

    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(layout_name)
    page = layout.pageCollection().page(0)
    page.setPageSize(QgsLayoutSize(PAGE_WIDTH_MM, PAGE_HEIGHT_MM, QgsUnitTypes.LayoutMillimeters))

    # -- Map item, exactly one page in size, no more/less --------------------
    map_item = QgsLayoutItemMap(layout)
    map_item.attemptMove(QgsLayoutPoint(0, 0, QgsUnitTypes.LayoutMillimeters))
    map_item.attemptResize(QgsLayoutSize(PAGE_WIDTH_MM, PAGE_HEIGHT_MM, QgsUnitTypes.LayoutMillimeters))
    map_item.setLayers([buildings, roads] + context_layers)
    map_item.setKeepLayerSet(True)
    map_item.setCrs(buildings.crs())
    layout.addLayoutItem(map_item)

    grown = QgsRectangle(extent)
    dx = grown.width() * MARGIN_FRACTION
    dy = grown.height() * MARGIN_FRACTION
    grown.grow(max(dx, dy) if max(dx, dy) > 0 else 1.0)
    map_item.zoomToExtent(grown)  # aspect-preserving fit within the map frame

    # -- Title label -----------------------------------------------------
    title = QgsLayoutItemLabel(layout)
    title.setText(title_text)
    tf = QgsTextFormat()
    font = tf.font()
    font.setBold(True)
    tf.setFont(font)
    tf.setSize(20)
    title.setTextFormat(tf)
    title.attemptMove(QgsLayoutPoint(8, 5, QgsUnitTypes.LayoutMillimeters))
    title.attemptResize(QgsLayoutSize(PAGE_WIDTH_MM - 16, 12, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(title)

    # -- Legend: always the standalone "Height to Width Ratio" + "Right of Way
    # (m)" reference layers' own renderers, never the per-BIA data layers --
    # so every page is pixel-identical here. Each layer's name renders as its
    # own bolded subheading above its classes (QGIS's default legend style),
    # matching the manually-built "Albion Islington Square" reference layout.
    legend = QgsLayoutItemLegend(layout)
    legend.setLinkedMap(map_item)
    legend.setTitle("")
    legend.setAutoUpdateModel(False)
    root = QgsLayerTree()
    for lyr in legend_layers:
        root.addLayer(lyr)
    legend.model().setRootGroup(root)
    _KEEP_ALIVE.append(root)

    legend.setColumnCount(2)
    legend.setSymbolHeight(4)
    legend.setSymbolWidth(7)
    # QgsLayoutItemLegend auto-resizes to fit all rows regardless of the size
    # requested below -- anchor by the LOWER-left corner so it grows upward
    # into free space instead of downward past the page edge.
    legend.setReferencePoint(QgsLayoutItem.ReferencePoint.LowerLeft)
    legend.attemptMove(QgsLayoutPoint(8, PAGE_HEIGHT_MM - 8, QgsUnitTypes.LayoutMillimeters))
    legend.attemptResize(QgsLayoutSize(61.65, 62.3, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(legend)

    manager.addLayout(layout)
    return layout


def export_png(layout: QgsPrintLayout, out_path: Path) -> bool:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    exporter = QgsLayoutExporter(layout)
    settings = QgsLayoutExporter.ImageExportSettings()
    settings.dpi = EXPORT_DPI
    result = exporter.exportToImage(str(out_path), settings)
    return result == QgsLayoutExporter.Success


def main() -> None:
    qgs = QgsApplication([], False)
    qgs.initQgis()

    project = QgsProject.instance()
    if not project.read(str(PROJECT_PATH)):
        sys.exit(f"ERROR: could not open project {PROJECT_PATH}")
    print(f"Opened project: {PROJECT_PATH}")

    context_layers = []
    for cname in CONTEXT_LAYER_NAMES:
        found = project.mapLayersByName(cname)
        if found:
            context_layers.append(found[0])
        else:
            print(f"  WARNING: context layer not found, skipping: {cname}")

    style_layers = project.mapLayersByName(BUILDING_STYLE_LAYER)
    if not style_layers:
        sys.exit(f"ERROR: style-source layer '{BUILDING_STYLE_LAYER}' not found in project")
    building_renderer = style_layers[0].renderer().clone()
    building_legend_layer = style_layers[0]

    road_style_layers = project.mapLayersByName(ROAD_STYLE_LAYER)
    if not road_style_layers:
        sys.exit(f"ERROR: style-source layer '{ROAD_STYLE_LAYER}' not found in project")
    road_renderer = road_style_layers[0].renderer().clone()
    road_legend_layer = road_style_layers[0]

    legend_layers = [building_legend_layer, road_legend_layer]

    ranks, total = rank_lookup(project)
    names = LIMIT_TO if LIMIT_TO else get_bia_names(ranks)
    print(f"{len(names)} BIAs to export\n", flush=True)

    buildings = load_layer(project, BUILDINGS_GPKG, "htw_buildings_by_bia")
    roads = load_layer(project, ROADS_GPKG, "htw_centerlines_by_bia")
    buildings.setRenderer(building_renderer)
    roads.setRenderer(road_renderer)

    built, skipped, failed = 0, [], []
    for i, name in enumerate(names, 1):
        slug = slugify(name)
        expr = f"\"{BIA_ID_COL}\" = '{escape_sql_literal(name)}'"
        buildings.setSubsetString(expr)
        roads.setSubsetString(expr)

        extent = combined_extent(buildings, roads)
        if extent is None:
            skipped.append(name)
            print(f"  [{i}/{len(names)}] SKIP (no clipped features): {name}", flush=True)
            continue

        try:
            rank, score = ranks.get(name, (None, None))
            rank_suffix = f"({rank}/{total})" if rank is not None else ""
            title_text = f"{name} — H:W Enclosure Score {rank_suffix}".strip()
            layout = build_layout(project, f"{name} — H:W Ratio", title_text,
                                   buildings, roads, context_layers, legend_layers, extent)
            png_path = OUTPUT_ROOT / slug / f"{slug}_htw_print_map.png"
            ok = export_png(layout, png_path)
            built += 1
            print(f"  [{i}/{len(names)}] {'ok' if ok else 'EXPORT FAILED'} -> {png_path.name}", flush=True)
        except Exception as exc:
            failed.append(name)
            print(f"  [{i}/{len(names)}] FAILED -- {exc}", flush=True)

        if i % 10 == 0:
            project.write(str(PROJECT_PATH))
            print("  (checkpoint saved)", flush=True)

    buildings.setSubsetString("")
    roads.setSubsetString("")

    if not project.write(str(PROJECT_PATH)):
        sys.exit("ERROR: failed to save project")

    print(f"\nDone. {built} built, {len(skipped)} skipped, {len(failed)} failed.", flush=True)
    if skipped:
        print("Skipped (no clipped features found):")
        for n in skipped:
            print(f"  - {n}")
    if failed:
        print("Failed (exception during build):")
        for n in failed:
            print(f"  - {n}")

    qgs.exitQgis()


if __name__ == "__main__":
    main()
