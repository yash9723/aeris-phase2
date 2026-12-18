# M1 · Vision pipeline (R1): owner Nyamatulla (lead)

**What it does:** reads at least 3 video feeds, runs DM-Count on the GPU, and outputs per feed a count, a density map and per-zone counts/density in persons/m².

**Files:** `infer.py`, `swarm_infer.py`, `config/zones.json`, grid tile in the dashboard.

**How it works:**
1. Decode each feed and resize it to the model input size.
2. Batch frames from all feeds into one fp16 forward pass on the RTX 4060.
3. Sum the density map inside each zone polygon to get the zone count. Divide by the zone area (m²) to get density.
4. POST the results to `/cameras/update_stats`.

**Done when (checked at MC-2):** 3 feeds; zones with capacity; ≥5 fps per feed (our target is 15); grid tiles show count and alert level.

**Proof:** `python scripts/perf_fps.py` writes `evidence/perf.csv`.

**Be ready to explain:** what a density map is and why its sum equals the count; why batching speeds things up; how capacity comes from area × safe density.

Reviewed by owner: [ ]
