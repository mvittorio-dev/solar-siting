# Learning with solar-siting

These are the questions and exercises I use when teaching with this repo. They are meant for students, but anyone learning GIS-based site selection, multi-criteria analysis or renewable-energy planning is welcome to use them. Each question points to the code where the idea lives. The answer sketches are short and deliberately incomplete: try first, then open them. If you find a better answer or a mistake, please open an issue or a pull request.

**Before you start:** `pip install -e ".[dev]"`, then run `python examples/wiltshire_siting.py` (a real 16 × 16 km case study with open UK data shipped in the repo) and `python examples/rooftop_melksham.py` (rooftop potential from 1 m LiDAR). The synthetic `examples/demo.py` is useful for quick experiments.

**Levels:** ● foundations · ●● working with the code · ●●● open-ended

---

## 1. Sun, terrain and energy

### 1.1 ● How do slope and aspect change how much sunlight a panel receives, and how is that computed from a DEM?

*Look at:* `slope_aspect()` in [`terrain.py`](src/solarsiting/terrain.py), and `solar_position()` and `annual_poa_irradiation()` in [`sun.py`](src/solarsiting/sun.py).

<details><summary>Answer sketch</summary>

- **Slope and aspect** come from the elevation gradients in x and y, estimated with Horn's 3 × 3 finite-difference method. Slope is the steepness; aspect is the direction the ground faces.
- **Plane-of-array irradiance** is the radiation on a tilted surface. It sums three parts:
  - *Direct beam:* depends on the angle between the sun and the surface normal, which changes with slope and aspect through the day and year.
  - *Diffuse sky:* reduced on tilted surfaces because they see less of the sky (the Liu & Jordan isotropic model).
  - *Ground reflection.*
- **Clear-sky and all-sky.** The repo uses a clear-sky model (Haurwitz) scaled by an assumed all-sky factor. That gets the *shape* right, but bankable studies calibrate against measured or satellite data (PVGIS, for example).
- **Rule of thumb in the northern hemisphere.** South-facing slopes gain, north-facing slopes lose, and the effect grows with latitude.
</details>

### 1.2 ●● Why does ground that falls to the north reduce capacity per hectare?

*Look at:* `row_gcr()` and `capacity_density_mw_ha()` in [`energy.py`](src/solarsiting/energy.py).

At the latitude of the case study (51.3° N), the winter-solstice noon sun is 15.3° high. Compute the ground coverage ratio and MWp/ha for flat ground, a 5° south-facing slope, a 5° north-facing slope and a 10° north-facing slope.

<details><summary>Hint</summary>

The values are roughly 0.54, 0.72, 0.37 and 0.19 MWp/ha. Rows are spaced so they do not shade each other at the design sun angle. Ground falling to the south lifts each row relative to the one behind it, so rows can sit closer. Ground falling to the north does the opposite. This is why a "slope < 10°" rule alone is too crude.
</details>

### 1.3 ● What is LCOE, and why does the discount rate matter so much for solar?

*Look at:* `lcoe()` and `site_lcoe()`.

<details><summary>Answer sketch</summary>

- **Definition.** LCOE = discounted lifetime costs ÷ discounted lifetime energy, so it is the constant price per kWh that recovers all costs.
- **Why the discount rate dominates.** Solar's costs are almost all up front (capex) and the fuel is free. With the repo's defaults (capex $800/kW, 1,000 kWh/kW, 30 years), LCOE goes from about $0.065/kWh at 4% to $0.104/kWh at 10%. So the cost of capital, which depends on policy risk and financing, is a siting and policy variable in its own right.
- **Site LCOE.** `site_lcoe` adds the grid connection (line length × cost plus a fixed substation cost) spread over the site's capacity. With the same connection, a 5 MW site costs noticeably more per kWh than a 50 MW one (about $0.098 against $0.078 in the case-study settings). That is why small sites must sit next to the network.
</details>

---

## 2. Multi-criteria siting

### 2.1 ● How does AHP turn judgements into weights, and what does the consistency ratio tell you?

*Look at:* `ahp_weights()` and `weighted_overlay()` in [`suitability.py`](src/solarsiting/suitability.py).

<details><summary>Answer sketch</summary>

- **The judgements.** Experts compare criteria in pairs on Saaty's 1-9 scale ("grid distance is moderately more important than slope" = 3).
- **The weights** are the principal eigenvector of that reciprocal matrix.
- **Consistency ratio (CR).** It compares the matrix's inconsistency with that of random matrices. A CR below 0.1 is the usual threshold.
  - `[[1,3,5],[1/3,1,3],[1/5,1/3,1]]` has CR ≈ 0.03, which is consistent.
  - Reverse one judgement, `[[1,3,1/5],[1/3,1,3],[5,1/3,1]]`, and CR ≈ 1.6: A > B, B > C, yet C > A.
- **Weighted overlay.** Each criterion is rescaled to 0-1 (here between its 2nd and 98th percentiles, with direction +1 or −1), multiplied by its weight and summed. Exclusions (protected areas, water, steep slopes) are hard constraints, not low scores.
- **The weaknesses:**
  - weights depend on who is in the room;
  - the rescaling choice changes results;
  - compensation: a high score on one criterion can hide a fatal flaw on another.

  That is why the repo tests how stable the shortlist is.
</details>

### 2.2 ●● How robust is the shortlist?

The case study perturbs every judgement by up to one step on the Saaty scale (`perturb_judgements()`, `shortlist_stability()`). Seven of the ten base-case units stay on the shortlist in at least 80% of runs. Repeat with `steps=2`. How many survive now? Write the two sentences you would put in a planning report about which sites are robust and which are "one of several similar options".

### 2.3 ●● Revealed preferences

`fit_siting_model()` learns where developers *have* built (presence against background) with gradient boosting. In Wiltshire there are only 23 real farms.

- Why is that too few to validate the AHP weights?
- What is the risk of training on where farms already are, if past siting was shaped by old subsidies or old grid capacity?

---

## 3. Policy questions

### 3.1 ● Why is "technical potential" not "what can be built"?

<details><summary>Answer sketch</summary>

Technical potential is land that passes the screen × capacity density. What can be built also depends on:

- **Grid capacity:** spare capacity at substations, and the connection queue. This is often binding, and no open layer shows it.
- **Land ownership and willing landowners.**
- **Planning policy:** best and most versatile farmland, landscape, heritage, flood risk.
- **Community acceptance.**

In the case study, 76% of the area is "developable", far more than any target needs, and the README says why that is too generous (missing constraints). The useful outputs are comparisons and trade-offs, not a single number.
</details>

### 3.2 ●●● Agrivoltaics and farmland

Read the agrivoltaics panel and the Natural England guidance referenced in the README. Grade 3 land is the planning question here, because the provisional map does not split it into 3a and 3b. Design a decision rule that combines farmland grade, the agrivoltaic option and grid distance. Explain who might object to it and why.

### 3.3 ●● Rooftops

In Bowerhill, the 18 buildings with more than 1,000 m² of roof hold 62% of the rooftop energy. If you advised a community energy group with a small budget, how would you prioritise, and what does the model *not* know (shading, structure, existing panels)?

---

## 4. Going further

- ●●● **Missing constraints.** Add flood zones, roads with a setback and heritage assets, all open UK data. Recompute the developable share and the shortlist.
- ●●● **Calibrate the energy model.** Download the PVGIS annual yield for a few points and calibrate the all-sky factor. How much does the supply curve shift?
- ●●● **Another region.** Swap in a DEM, power lines and protected areas for a region you know, keeping the method. What breaks first: data availability or the assumptions?

## Further reading

The references in the [README](README.md#references): Horn (1981) on slope from DEMs, Liu & Jordan (1963) on diffuse radiation, Haurwitz (1945) on clear-sky irradiance, Saaty (1980) on AHP, Al Garni & Awasthi (2017) on GIS-AHP solar siting, Chen et al. (2010) on weight sensitivity, Dupraz et al. (2011) on agrivoltaics, and Natural England's guide to agricultural land.
