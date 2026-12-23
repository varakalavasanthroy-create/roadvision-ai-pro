# RoadVision AI Pro · Run 7 virtual lab

Architecture C · Master Plan v2.0 · D1–D6 · local engineering use

## Exit evidence

| Local gate | Run 6 preflight | Run 7 result |
|---|---:|---:|
| Python | 410 passed | 453 passed |
| CTest, clean build with -Wall -Wextra -Werror | 1 passed | 2 passed |
| Ruff | 73 files clean | 101 files clean |
| Strict mypy | 72 source files clean | 100 source files clean |
| Strict commercial firewall | 0 findings | 0 findings |
| Software discrepancy closures | 10 of 10 | 10 of 10 |

**SIL_HARNESS_PASS.** The run included the original safety C suite, the host build of the Zephyr application cycle, 18 scenario replays, UDP loopback and a hidden Tk playback check. The C gate model shut down in 8 ms including assumed optical decay. The separate transient screen reached its 1% optical threshold in 6.548 ms with a 27 µs gate fall after timeout. Different decay models explain the difference. Full voltage and optical qualification requires bench instrumentation.

[MATLAB metrics](../simulation/matlab/outputs/summary.json) include three matched returns at each cadence, 3.7474 cm theoretical resolution, 21 of 24 actionable braking cases and zero foveal pixels. See [range and Doppler](../simulation/matlab/outputs/radar.png), [fusion and braking](../simulation/matlab/outputs/fusion.png) and [optics](../simulation/matlab/outputs/optics.png). The MATLAB chirp and link are synthetic. Neither the emission mask nor the D1 hardware profile has been certified.

**Design screens.** The derated thermal upper bound is 41.00 °C at 38 °C ambient against 41.42 °C at peak power. Glasses mass is 38.50 g with 51.19% rear allocation. The pod is 302.83 g within 115 × 68 × 42 mm. Twenty transfer-matrix cases ran. Film losses depend on assumed dielectric data. Local text and PDF card extraction passed. Download handling was checked using injected responses and a six-item offline dry run.

**OPEN_PHYSICAL_GATE.** Native KiCad ERC/DRC, SPICE, OpenSCAD, Fusion, Fluent, MAPDL, CalculiX, HFSS, openEMS, Zephyr and CARLA were not exercised on this host. Validate native import, mesh and solver settings before accepting their results. Host and analytical checks do not close hardware, human factors, road validation, regulatory or independent review gates.

## Start on Windows

Use PowerShell from the repository root. The setup command uses existing local tools. It builds the C DLL, the streaming HIL bridge and the native-cycle host probe, runs the offline engineering screens, packages both Fusion scripts, checks research candidates in dry-run mode and invokes the strict firewall. Repeating the command refreshes generated inputs. It never installs software, contacts CARLA, fetches documents or changes Git.

```powershell
Set-Location -LiteralPath 'D:\roadvision ai\roadvision-ai-pro'
.\scripts\setup_virtual_lab.ps1
python -m simulation.virtual_loop.run_virtual_glasses_e2e --live --udp --scene tractor --stall 14 --hot 23
```

Space pauses the simulation clock. Escape closes the display. Gray guides belong to the desktop instrument overlay. Only green strokes represent HUD light. A desktop monitor cannot establish waveguide luminance, wavelength, angular fit or optical extinction.

## Launch matrix

All relative commands start at the root after setup. Native commands assume the appropriate local application or executable is available. Use an ANSYS command prompt for Fluent and point `$env:MAPDL_EXE` to the installed versioned MAPDL executable. Run each solver in a fresh job directory when retaining prior solver data.

| Module | PowerShell command or local application action | Evidence or prerequisite |
|---|---|---|
| KiCad 8/9 pod | `Invoke-Item .\hardware\kicad\pod_awr2944_ro4350b\pod_awr2944_ro4350b.kicad_pro` | File association or open with KiCad Project Manager |
| KiCad glasses | `Invoke-Item .\hardware\kicad\glasses_rigid_flex\glasses_rigid_flex.kicad_pro` | Same requirement |
| SPICE | `python -m hardware.spice.validate` | Automatically runs all three decks via ngspice -b if present. For LTspice, open a .cir in hardware/spice and select Run |
| Power, thermal trip and blanking reference | `python -m hardware.spice.transient_reference` | Independent reduced-order model |
| MATLAB | `matlab -batch "cd('simulation/matlab'); run_all_matlab_virtual_tests"` | Base MATLAB. Individual functions run from the same directory |
| Structural coupons | `python -m mechanical.ansys.structural_fea.prepost` | Writes load and fit tables plus six CalculiX files |
| CalculiX | `Push-Location mechanical/ansys/structural_fea/outputs; ccx -i key_drop; Pop-Location` | Repeat with tether_drop, key_aero, tether_aero, key_vibration, tether_vibration |
| MAPDL mount | `Push-Location mechanical/ansys/structural_fea/outputs; & $env:MAPDL_EXE -b -j mount -i ../pod_mount_120kmh_apdl.mac -o mount.out; Pop-Location` | Native MAPDL |
| MAPDL fit | `Push-Location mechanical/ansys/structural_fea/outputs; & $env:MAPDL_EXE -b -j fitstudy -i ../glasses_frame_fit_apdl.mac -o fitstudy.out; Pop-Location` | Rerun structural prepost to check fit.csv |
| Thermal sweep | `python -m mechanical.ansys.thermal_cfd.prepost` | Generates ten journals and thermal.csv. Rerun after Fluent to ingest reports |
| CHT geometry | `gmsh mechanical/ansys/thermal_cfd/coupon.geo -0 -o mechanical/ansys/thermal_cfd/outputs/coupon.step` | Optional CAD exchange through Gmsh |
| Fluent | `Push-Location mechanical/ansys/thermal_cfd/outputs; fluent 3ddp -g -t1 -i 38C_5625.jou; Pop-Location` | First prepare the local coupled case below |
| RF analytical baseline | `python -m mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems` | 20 normal-incidence combinations, writes transmission.csv |
| openEMS | `python -m mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems --openems` | Native solver and Python bindings for openEMS and CSXCAD |
| HFSS | `Invoke-Item mechanical/ansys/rf_hfss_openems/hfss_radome_params.yaml` | Use the parameters in a new Driven Modal model in Electronics Desktop. YAML is a setup sheet |
| Fusion 360 | `Invoke-Item build/fusion360` | In Fusion use Utilities → Scripts and Add-Ins → Scripts → Add. Select either generated script folder, then Run. Keep budget.json in the parent directory |
| CAD verification | `python -m mechanical.cad.opensource.mass_cog_budget_verifier` | Checks budget.json and regenerates the SCAD mirror |
| OpenSCAD | `openscad mechanical/cad/opensource/pod_and_glasses_parametric.scad` | Set model to glasses, pod or both and use exploded for inspection |
| Offline replay | `python -m simulation.virtual_loop.run_virtual_glasses_e2e --scene wet80 --frames 6 --udp` | JSON lines. Compare wet100, wet_glare, night_cattle and adjacent |
| Interactive HUD | `python -m simulation.virtual_loop.run_virtual_glasses_e2e --live --scene tractor --stall 14 --hot 23 --udp` | Use --radar-off 10 to inject radar loss. Indices start at zero |
| Optional CARLA | `python -m simulation.virtual_loop.run_virtual_glasses_e2e --carla --live --udp --scene tractor` | Existing local, already ticking world on port 2000 with a hero or ego_vehicle actor and matching Python client. No server or assets bundled |
| Zephyr native_sim | `wsl -- bash -lc 'west build -p auto -b native_sim -s glasses/firmware_zephyr -d build/zephyr && west build -d build/zephyr -t run'` | WSL with an existing initialized Zephyr workspace, exported Zephyr CMake package, native toolchain and west. Use the Linux shell in the project root if WSL does not inherit the work directory |
| Research dry run | `python -m research.scripts.fetch_research_corpus` | Lists only configured public candidates |
| Optional explicit fetch | `python -m research.scripts.fetch_research_corpus --id PAPER-001 --execute` | User-triggered only. Omit --id for all candidates. No fetch performed during Run 7 |
| Local text card | `python -m research.analysis.paper_card_generator research/analysis/sil_screen.txt --map D1 C-11 RV-02` | Local example, output in research/summary_cards |
| Local locked PDFs | `& "$env:LOCALAPPDATA\Microsoft\WindowsApps\python.exe" -m research.analysis.paper_card_generator` | This PC has pypdf in the separate Windows Python interpreter. For a local file append its path followed by --map and applicable IDs |

## Model scope and required handoffs

**Hardware.** Schematic pins represent interface groups. BOM rows remain unassigned to production footprints. The pod uses a provisional four-layer outline with RO4350B on the RF side, ground on layer 2, power on layer 3 and bottom signal routing. The glasses board marks two flexible bends between rigid islands. Track and gap limits are placeholders for fabricator impedance coupons. Confirm dielectric thickness, copper finish, antenna geometry, package escapes, flex stack, bend radii and differential skew before any layout release. D2 needs independent power and progress supervision. The SPICE active-low enable model, RC optical decay, avalanche resistance and bounded regulators need actual component curves. The reverse event allows powered-off outputs. Verify TVS energy, fuse coordination, lamp tail, fault coverage and TMP112 configuration on hardware.

**Thermal.** The resistance model uses two effective conduction paths and a lumped ambient path. Positive power at 45 °C is a stress case with assistance inhibited. Parked soak has zero active load. The supplied Gmsh geometry defines a 140 × 5 × 6 mm brow heat source, a 0.6 mm sleeve coupon and a 10 mm air channel. To make the native Fluent case, mesh the three volumes with conforming thermal interfaces, verify units in metres and preserve the skin-contact surface at the sleeve underside. Enable energy and choose steady laminar air flow with a velocity inlet at x = 0 and a pressure outlet at x = 140 mm. Record inlet speed, outlet pressure, contact condition, wall losses and mesh convergence with the run. Assign the two solids from thermal_boundary_conditions.yaml. Compile thermal_profiles.c, hook cabin_k to inlet temperature and brow_generation to the solid energy source. Save glasses_cht.cas.h5 alongside the template. Confirm RP variables and journal prompts with the local Fluent release. The base case depends on the selected mesh, boundary inputs and UDF build. The reporter accepts a single skin-contact maximum in kelvin and includes measurement margin. Native results stay OPEN until a report is imported.

**Mechanics and RF.** The two mount paths each take the full equivalent load. The road PSD is an illustrative trapezoid integration with a provisional dynamic factor. The drop uses an energy-equivalent stop distance. Fit uses three illustrative head widths and a pad force allocation. Obtain measured PSD, drop pulse, constitutive limits, independent retention proof, fit population data and ingress tests. No IP67 rating is established. The ASA model uses provisional dielectric data and a continuous uniform film. Use the empty fixture as a reference. Resolve the smallest film and check grid convergence. Compare the transfer-matrix baseline to the optional FDTD results before replacing the separate 2 dB sensitivity term in MATLAB. The radar mask is an idealized, windowed chirp screen. Bench emissions, antenna gain and detector accuracy remain open.

**CAD.** Coordinates and dimensions are in mm. Each part is a box minus nonoverlapping rectangular voids. The brow includes the optical recess, hinge pockets and waveguide slot. The pod includes a rectangular seal groove and secondary lug. Payload allocations cover unmodeled components. The magnetic Rx insert is excluded. The balance fraction is the longitudinal first moment divided by mass and the support span. Check production mass, interferences, wiring, seal compression and true support reactions separately. Change budget.json and rerun setup to refresh both CAD routes.

**Closed loop.** Replay uses the Stage 10A scenes, generated frame textures, D3 export decoding with synthetic scores, the optical monitor, D6 relative pose, the D1 tracker and ICD-07 authenticated-session simulation. The optional CARLA path reads vehicle motion and an idealized lead range. The camera, radar measurement quality, pose streams and display remain synthetic. Loopback UDP sends only the 64-byte application packet. Authentication metadata stays in the local bearer model. The C DLL generates the strokes and gate decisions. The 1 kHz supervisor model runs between radar updates. Measured photodiode latency, radio security, actual model inference and live Zephyr qualification remain open.

**Rights.** Six direct public-document candidates have been configured. Other register leads, datasets and portal entries are excluded from automatic retrieval. Endpoints remain unverified offline. Mismatched MIME, HTML, redirects, changed locks and missing PDF envelopes are rejected. Extractive cards preserve source hashes and page references. Check quotations and rights manually. Never import the research corpus as training data. Keep restricted data within datasets/rnd_sandbox/. D3 remains YOLOX. D4 requires verified N-RDD2024 or consented edge-redacted fleet data. Synthetic CARLA content needs separate per-release asset clearance, source hashes and a reviewed registry entry. Unreviewed dynamic dependencies, policy changes and missing SBOM evidence block release. GOV-01 remains open.
