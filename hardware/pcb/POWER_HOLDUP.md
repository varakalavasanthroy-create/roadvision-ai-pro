# Accessory supply addendum · PHYSICAL_GATE_OPEN

The existing LM70880 buck alone cannot ride through 2.8 V. Retain the input fuse,
opposed LDP01-35AY pair, LM74700QDBVRQ1 and CSD19536KTT reverse block and filter.
Add a current-limited isolated buck-boost charger, ideal-diode OR, cell balancing,
overvoltage cutoff, thermal protection and a fused reserve converter feeding SYS5.
No backfeed to the accessory plug. Require 35 F effective series-bank capacitance,
15 V charged, at least 75% aged capacitance, at most 100 mΩ bank ESR and 85%
minimum conversion efficiency down to 9 V at 27.5 W. Inhibit boot until qualified
reserve is available. Reject repeat-crank use before recharge. Require autonomous
low-reserve shutdown and a latched power controller that waits for halt before
cutting SYS5. These additions still need part selection, layout and testing.

Sense a switched accessory outlet through a protected, isolated Schmitt input
with 3.3 V output and external pulldown on BCM17 (pin 11). Never connect the
battery directly to GPIO. No harness splice. A permanently powered outlet
cannot indicate ignition. Scope the input, bank, SYS5, resets and halt under
12/24 V cranks, reversed input, suppressed and unsuppressed surges. Check
TVS pulse energy, FET SOA and thermal limits at temperature. Re-test using
the agreed OEM waveforms. Peak voltage alone cannot establish survival.

Install the optional unit only after proving at least 40.1 s of usable hold-up,
including 25 s maximum for log drain, sync, systemd teardown and halt.
Use a root-owned non-editable package install. Both worker units must stop
within the shared 3 s drain allowance. Verify persistent journal and storage
flush behavior on the actual system. The ignition-qualified marker is a site
interlock. Do not create it in CI.
