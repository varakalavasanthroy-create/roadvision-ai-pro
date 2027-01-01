# Materials and exterior windows

**Scope** · Coupon specification for C-01, C-02, C-03, C-04 and C-14. Acceptance requires measured evidence on the actual substrate, assembled stack and sealed housing. Compare each coated specimen against its matched uncoated control. Record lot, surface preparation, primer, topcoat, cure, thickness map, added mass, inspection method, exposure and uncertainty.

## Evidence boundary

PAPER-011, *Coatings* 11, 116, PDF p. 8, reviews a sprayed hierarchical silica and fluorosilane system on **AZ31B**. It compares corrosion potentials of −1.577 V bare and −1.526 V coated, a +51 mV shift in that test. It reports a 159.4° water contact angle and a 1.2° sliding angle. The alloy, finish and exposure differ from RoadVision parts. Never apply these values as performance credits for AZ91D, clear optics or the ASA radome.

| Surface | Candidate stack and controlled zones | Evidence needed before release |
| --- | --- | --- |
| AZ91D brow | Magnesium-compatible conversion pretreatment, insulating corrosion barrier and sealed water-repellent finish. Mask electrical bonds, optical seats and thermal interfaces. Isolate dissimilar hinge metals. Keep experimental coatings off direct skin contact. | Compare bare and coated coupons under sweat, humidity, salt, cleaning and abrasion. Inspect adhesion, edge creep, galvanic attack and shedding. Review skin compatibility. Recheck mass ≤44 g and C-03 upper bound ≤41 °C with uncertainty at 38 °C ambient. |
| Exterior camera window | Transparent hardcoat with a qualified water-repellent optical finish on the weather side. Keep the seal land clean. Exclude scattering particles from the clear aperture. | Compare dry, wet, contaminated and wiped contrast, MTF, haze, spectral transmission, flare under oncoming lamps, image-health flags and redaction confidence. Confirm the original optical and privacy gates after ageing. |
| ASA radar cover | Thin nonconductive, non-metallic, RF-screened hydrophobic outer finish. Keep keying and sealing surfaces clear. Control thickness, dielectric properties and cure uniformity. | Measure 77–81 GHz two-way loss, phase, boresight, occupied spectrum and missed/false tracks dry and with 0, 0.2, 0.5 and 1.0 mm films. Include beads and spray. Repeat after abrasion, UV and thermal cycling. Recheck ingress protection, retention and remount verification. |

Keep rainfall path loss separate from water-film loss. Give no RF, thermal or optical credit for contact angle alone. Missing evidence or failures hold release. G1 optics, G2 RF, G4 track, environmental qualification and independent materials review stay open.

## Wetting, wear and blockage · S03/S11

Use [Bai et al., Coatings 11, 116](https://doi.org/10.3390/coatings11020116) and [synthesis §25](RESEARCH_SYNTHESIS_35_PAPERS.md) to screen a superhydrophobic candidate. Target static water contact angle >150° and sliding angle <10°. Compare the air-pocket case, `cos θ* = f_s (cos θ + 1) − 1`, with full wetting, `cos θ* = r cos θ`. Here θ is the smooth material angle, f_s the solid fraction and r the rough-to-projected area ratio. An apparent angle alone cannot identify the wetting state.

1. Pair coated and uncoated parts by substrate and lot. Record droplet volume, water temperature, tilt rate, advancing and receding angles, hysteresis, sliding angle, runoff time, pinned area and residual film thickness. Repeat after dirt, cleaning, abrasion, UV, salt and thermal exposure. Photograph the same measured sites.
2. Use the [wet radome fixtures](WET_RADOME_MITIGATION_SPEC.md) including the 15° candidate. Compare equal films separately from free runoff using a fixed reference reflector, dry baseline, incidence, polarization and noise floor. A 0.5 mm film with 4–8 dB two-way loss is a stress input. Retain the more severe modeled 22.779 dB at 0.2 mm on the 1.10 mm ASA control. Neither result bounds measured loss.
3. Inject blockage at the 2 dB safety veto. Verify immediate suppression independently from the maintenance counter at ≥4 dB for three consecutive 40 Hz frames. Test interference, missing frames and recovery against a clean reference. A good contact angle or predicted low attenuation cannot clear a measured veto. Record optical and RF outcomes against C-02/C-14 after every exposure.

Require the [RV-23 environmental record](VALIDATION_5GATES.md) and signed G1/G2 results. **PHYSICAL_GATE_OPEN**.
