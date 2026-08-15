## Height To Width / Street Aspect Ratio Analysis for Toronto BIAs

This pipeline calculates the height-to-width ratio for all buildings along major arterials in Toronto, clipped to the BIA boundary scale (with an 800m buffer to reduce edge effects)

Using the City of Toronto's official Right-of-Way map, this pipeline uses a manually digitized version of the spatial data to calculate the height-to-width ratio for all buildings within a 1 km radius of the major arterials. 

The results are then aggregated at the BIA level by multiplying a score to the building's footprint area, then divided by the total building area of a BIA. 

## Methodology

Data is taken from the City of Toronto's websites

https://open.toronto.ca/dataset/topographic-mapping-building-outlines/
https://www.toronto.ca/wp-content/uploads/2026/06/98b4-CityPlanning-Map-3-ROW-Widths-Associated-with-Existing-Major-Streets.pdf 

For the purpose of this project, we assume everything from 0 to 1:3 is a comfortable ratio. 

Here are HTW definitions taken from "The Walkability Evaluation and Optimization Strategies of Metro Station Areas Taking Shanghai as an Example"

https://www.mdpi.com/2075-5309/15/10/1746

**1:1 to 1:1.5 (Strong Enclosure):** 

Characteristic of intimate alleys, mews, and tight historic European streets. Provides a highly defined, cozy space.

**1:2 to 1:3 (Comfortable Enclosure):**

Considered the gold standard for "good urban streets". It balances pedestrian refuge without feeling claustrophobic. [1, 2]

**1:4 or Greater (Weak Enclosure):** 

Associated with car-oriented, suburban, or sprawling environments. These spaces often feel unmemorable or unsafe to pedestrians. 


Every building's height-to-width ratio is converted to a 0-1 score:

- H:W of 1:2 or tighter is ranked 1 (strong/comfortable enclosure)
- H:W of 1:10 or looser is ranked 0 (no enclosure)
- in between, 8 equal-width bins stepping the score down evenly in increments of 0.125

Each building's score is multiplied by its footprint area, and a BIA's final score is the area-weighted average across every building in its 800m buffer: `sum(score × area) / sum(area)`. BIAs are then ranked 1 (tightest average enclosure) to 86 (loosest).

## Requirements

```
pip install -r requirements.txt
```
- QGIS 3.40+ Desktop installed locally, to run `qgis_htw_layouts.py` with QGIS's own bundled Python (`qgis.core`)


## Usage

1. calculating_htw.py: takes the manually digitized centerlines with right-of-way width data attached, and the massing data with building heights, then buffers the road network, joins the ROW value to each building, and calculates `hw_ratio` (ROW width ÷ building height) for every building. 
   ```
   python modules/calculating_htw.py
   ```

2. bia_htw_score.py: buffers each BIA boundary by 1000m, clips the buildings (`inputs/htw ratio.gpkg`) and centerlines (`inputs/toronto major roads.gpkg`) to that buffer, scores every building per the system outlined above, and aggregates to one area-weighted h:w score and rank per BIA.
   ```
   python modules/bia_htw_score.py
   ```
   Outputs
   - `buildings clipped to bia buffers.gpkg` — every building tagged with its BIA, `hw_ratio`, and `htw_score`
   - `centerlines clipped to bia buffers.gpkg` — every road segment tagged with its BIA
   - `bia htw scores.gpkg` / `bia htw scores.xlsx` — one row per BIA, with `htw_score` and `htw_score_rank` (1 = best)

3. qgis_htw_layouts.py: for every BIA, builds a print-quality (297x210mm, 300dpi) map layout zoomed to that BIA's clipped buildings + centerlines, with the H:W Ratio / Right-of-Way legend and a bolded title showing the BIA's score rank, then exports it to PNG. Must be run with QGIS's own Python, not a regular venv:
   ```
   & "C:\Program Files\QGIS 3.44.7\bin\python-qgis.bat" modules\visualization.py
   ```
   Exports to `outputs/<BIA_Name>_htw_print_map.png`. 

   Use the `LIMIT_TO` list near the top of the script to test a handful of BIAs before running the full set of 86.
