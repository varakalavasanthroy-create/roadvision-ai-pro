# Fluent 26.1.0 • PENDING_COLLEGE_DESKTOP_EXECUTION

From the checkout with PyYAML installed, verify the generator with
`python mechanical/ansys/thermal_cfd/generate_fluent_mesh.py --check`.
This compares two clean builds using LF-normalized hashes. Fluent import,
coupling, UDF compilation, thermal convergence and physical tests remain open.

To prepare the desktop inputs, run
`python mechanical/ansys/thermal_cfd/generate_fluent_mesh.py run10-cht`
with a fresh destination. Transfer the whole directory. In a compiler-enabled
Fluent shell there, use a fresh 3D double precision serial process per case,
e.g. `fluent 3ddp -g -i 38C_5625.jou > console-5625.log 2>&1`.
Repeat separately for 38C_5000.jou and 38C_6500.jou. Keep the mesh, UDF, journals, compiler
logs, residuals, flux reports, case/data and both contact maxima together.
Reprocess with `python -c "from pathlib import Path; from mechanical.ansys.thermal_cfd.prepost import prepare; prepare(Path('run10-cht'), assembly=True)"`
from the checkout. Use a separate copy since this regenerates journals and thermal.csv.

The conformal hex surrogate has a 140 × 7 × 9 mm brow, two 120 × 5 × 9 mm
temples and a 100 × 7 × 6 mm equivalent spreading region within the brow.
Only that region receives brow_generation. Its name denotes maximum power.
Confirm 4.2e-6 m³ and integrated 0.50 W, 0.5625 W (preventive cap) or 0.65 W
(stress case). Verify cabin_k at 311.15 K and 0.5 m/s, outlet backflow
temperature, laminar air and solid properties against YAML. The zone suffix
38c denotes the design point. Other journals override temperature for sweeps.
45 °C and parked soaks remain inhibited.

Stop for TUI prompts, missing library hooks, negative volumes, uncoupled
wall/shadow pairs or incorrect units. Check all coupled-* pairs for two-sided
thermal continuity. The floor and skin patches are adiabatic, with no tissue
heat sink. Confirm stable maxima, energy residual below 1e-6 and net imbalance
below 1% of active power. Refine mesh and enlarge air domain before reliance.
Use the hotter patch in K minus 273.15 plus 0.30 °C against 41.0 °C.
The CSV screen is analytical. Missing reports stay open. This coarse model
omits anatomy, radiation, solar loads and transient lag. PHYSICAL_GATE_OPEN.

### Run 10C static review

Use a newly generated copy for this revision. Preserve the archived desktop
bundle. The Fluent 26.1 solver journal pins the TUI version and reads the
ASCII mesh through the solver's file/read-case command. The v261 solver TUI
catalog in ansys-fluent-core 0.45.1 exposes read-case. The separate settings
API also exposes read-mesh. The catalog cannot validate the interactive
answers to material, source and boundary prompts. Capture a 26.1 transcript
and abort on any unexpected prompt or default. Check the two contact zones
appear separately in the report before accepting it.

The assembly macro checks convergence after each SOLVE before CSV export.
The 2026 R1 references for [*GET](https://ansyshelp.ansys.com/public/Views/Secured/corp/v261/en/ans_cmd/Hlp_C_GET.html)
tables 168 and 191, [ETABLE](https://ansyshelp.ansys.com/public/Views/Secured/corp/v261/en/ans_cmd/Hlp_C_ETABLE.html)
and [ESORT](https://ansyshelp.ansys.com/public/Views/Secured/corp/v261/en/ans_cmd/Hlp_C_ESORT.html)
define SOLU/CNVG, element nodal MAX, descending ETAB sort and SORT/MAX.
Treat any aborted or incomplete job as failed, even if stale exports exist.
