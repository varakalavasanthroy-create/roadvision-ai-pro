// Run 10 test coupon only, dimensions in mm. PHYSICAL_GATE_OPEN.
// X spans the width, +Y points into the pod, +Z points up before fixture rotation.
// Positive rotation tips the outward normal down. The antenna stays fixed.
// Use -D 'part="asa"' for an unrotated print fixture. No seal or pod geometry.
part = "fixture";
width = 115;
height = 38;
wall = 1.4625;
liner = 0.65;
coat = 0.005;
tilt = 15;
bevel = 1.0;
margin = 2.0;
assert(wall>bevel && margin>bevel && tilt>=15 && tilt<=30);

module window() {
    // Undercut the inner lower edge, retaining a forward drip edge.
    // No lip, perforation or raised feature crosses the RF aperture.
    rotate([90,0,90]) linear_extrude(height=width)
        polygon([[0,0],[wall-bevel,0],[wall,bevel],[wall,height],[0,height]]);
}
if (part=="asa") window();
else rotate([tilt,0,0]) {
    color("LightSlateGray") window();
    color("Azure") translate([margin,wall,margin])
        cube([width-2*margin,liner,height-2*margin]);
    // Exterior runoff path continues to the lower edge. Mask mating lands.
    color("Aquamarine") translate([0,-coat,0]) cube([width,coat,height]);
}
