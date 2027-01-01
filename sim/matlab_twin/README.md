# RoadVision V4 physical plant

From the repository root, run the suite in MATLAB R2025a with Simulink on CPU.

```matlab
folder = fullfile(pwd,'sim','matlab_twin');
addpath(folder)
assertSuccess(runtests(fullfile(folder,'test_v4_twin.m')))
```

The suite runs `run_v4_twin()` once. It reads the same 12 inputs as the SIL bridge, hashes the CSV and writes `results.json`. The local model and `plant_response.png` live in `build/twin_v4/matlab/` outside source control. The runner supplies the Simulink matrices through SimulationInput. Run it before inspecting the model. No raw recordings, network inputs or deployment interfaces are required.

| Response | Scope and boundary |
|---|---|
| Radar | The three repository profiles are checked against the 77–81 GHz project band. The highway profile drives an ideal point-target IF FFT. Scenario 11 is rejected before synthesis. The [ITU rain model](https://www.itu.int/rec/R-REC-P.838-3-200503-I/en) uses horizontal polarization at 77 GHz. The 0.5 mm film is a 4–8 dB sensitivity input. Existing coated-stack solver data only extend to 0.2 mm and already show greater losses. |
| Fog and optics | [Duthon](https://www.mdpi.com/2073-4433/11/6/596) motivates two droplet populations. Integrating [Mie extinction](https://omlc.org/software/mie/maetzlermie/Maetzler2002.pdf) at matched MOR tests sensitivity. [Hu](https://arxiv.org/pdf/2304.07013) and [Rutz](https://arxiv.org/pdf/2412.00831) give separate disk-leak and retinal-scan comparators. No active dimming is deployed. The Model 515 visual path stays inhibited at night. |
| Thermal | Simulink runs a brow and two contact nodes for all cases plus a full-power reference and a no-skin storage case. The MATLAB balance integrates heat flows separately. Literature reductions from [Matsuhashi](https://www.mdpi.com/1424-8220/20/5/1446) are comparison data only. A hot cabin can exceed contact limits even with shutdown. |
| D6, power and motion | The 200 Hz pair uses DS-002 noise. The 1 ms cold-crank balance uses the repository end-of-life reserve model. [NASA](https://ntrs.nasa.gov/citations/19640000612) gives an empirical tire lift screen in statute mph. Known tire pressure uses the project’s 0.8 s additional lead above 80% of the reference. The Python safety path adds 1.0 s for missing pressure on a moving wet road. An excessive stopping distance still requires inhibition. |

`VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` applies only to the plant checks. Fault response, parser integrity and security are tested separately in SIL. Hardware measurements and certification remain open.
