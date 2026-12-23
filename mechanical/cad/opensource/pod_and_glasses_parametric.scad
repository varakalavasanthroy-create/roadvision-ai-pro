// Generated from budget.json. Units mm. Use -D to select a model.
model="both";
exploded=0;
module block(b){translate([b[0],b[1],b[2]]) cube([b[3],b[4],b[5]]);}
module glasses(){
  // AZ91D brow
  translate([0,0,exploded*0]) color("SlateGray") difference() {
    block([-70, 0, 0, 140, 5, 6]);
    block([-60, 1, 0, 120, 0.7, 2]);
    block([-69, 1, 2, 5, 3, 4]);
    block([64, 1, 2, 5, 3, 4]);
    block([38, 2, 1, 21, 3, 4]);
  }
  // D6 IMU boss
  translate([0,0,exploded*1]) color("CadetBlue") difference() {
    block([-4, 5, 1, 8, 2, 4]);
  }
  // Magnetic Rx clip
  translate([0,0,exploded*2]) color("LightSlateGray") difference() {
    block([-8, 2, -5, 16, 3, 5]);
    block([-6, 2, -5, 12, 2, 4]);
  }
  // JBD4UM480P bay insert
  translate([0,0,exploded*3]) color("CadetBlue") difference() {
    block([39, 2.1, 1, 19, 2.8, 4]);
  }
  // Waveguide 0.7 mm
  translate([0,0,exploded*4]) color("LightSkyBlue") difference() {
    block([8.5, 1, -32, 51, 0.7, 34]);
  }
  // Titanium spring hinge -1
  translate([0,0,exploded*5]) color("CadetBlue") difference() {
    block([-69.5, 5, 1, 4, 6, 4]);
  }
  // TR90 temple -1
  translate([0,0,exploded*6]) color("LightSlateGray") difference() {
    block([-70, 11, 0, 5, 129, 6]);
    block([-69, 15, 1, 3, 123, 4]);
  }
  // TMP112 pad -1
  translate([0,0,exploded*7]) color("CadetBlue") difference() {
    block([-70, 85, -0.2, 5, 6, 0.2]);
  }
  // Titanium spring hinge 1
  translate([0,0,exploded*8]) color("LightSlateGray") difference() {
    block([65.5, 5, 1, 4, 6, 4]);
  }
  // TR90 temple 1
  translate([0,0,exploded*9]) color("CadetBlue") difference() {
    block([65, 11, 0, 5, 129, 6]);
    block([66, 15, 1, 3, 123, 4]);
  }
  // TMP112 pad 1
  translate([0,0,exploded*10]) color("LightSlateGray") difference() {
    block([65, 85, -0.2, 5, 6, 0.2]);
  }
  // Rear pack sleeve -1
  translate([0,0,exploded*11]) color("CadetBlue") difference() {
    block([-76, 85, -3, 6, 54, 12]);
    block([-75.4, 86, -2.4, 4.8, 52, 10.8]);
  }
  // Rear pack sleeve 1
  translate([0,0,exploded*12]) color("LightSlateGray") difference() {
    block([70, 85, -3, 6, 54, 12]);
    block([70.6, 86, -2.4, 4.8, 52, 10.8]);
  }
}
module pod(){
  // Pod enclosure
  translate([0,0,exploded*0]) color("SlateGray") difference() {
    block([0, 2, 4, 115, 60, 38]);
    block([2, 2, 6, 111, 58, 34]);
    block([0.5, 2, 4.5, 114, 1, 1]);
    block([0.5, 2, 40.5, 114, 1, 1]);
    block([0.5, 2, 5.5, 1, 1, 35]);
    block([113.5, 2, 5.5, 1, 1, 35]);
  }
  // ASA radome
  translate([0,0,exploded*1]) color("CadetBlue") difference() {
    block([0, 0, 4, 115, 2, 38]);
  }
  // Keyed release base
  translate([0,0,exploded*2]) color("LightSlateGray") difference() {
    block([30, 16, 0, 55, 40, 4]);
    block([30, 16, 0, 8, 10, 4]);
    block([47, 16, 0, 20, 34, 2]);
  }
  // Independent tether lug
  translate([0,0,exploded*3]) color("CadetBlue") difference() {
    block([93, 38, 0, 15, 17, 4]);
    block([97, 42, 0, 7, 9, 4]);
  }
  // Rear fin 0
  translate([0,0,exploded*4]) color("LightSlateGray") difference() {
    block([10, 62, 9, 1, 6, 28]);
  }
  // Rear fin 1
  translate([0,0,exploded*5]) color("CadetBlue") difference() {
    block([20, 62, 9, 1, 6, 28]);
  }
  // Rear fin 2
  translate([0,0,exploded*6]) color("LightSlateGray") difference() {
    block([30, 62, 9, 1, 6, 28]);
  }
  // Rear fin 3
  translate([0,0,exploded*7]) color("CadetBlue") difference() {
    block([40, 62, 9, 1, 6, 28]);
  }
  // Rear fin 4
  translate([0,0,exploded*8]) color("LightSlateGray") difference() {
    block([50, 62, 9, 1, 6, 28]);
  }
  // Rear fin 5
  translate([0,0,exploded*9]) color("CadetBlue") difference() {
    block([60, 62, 9, 1, 6, 28]);
  }
  // Rear fin 6
  translate([0,0,exploded*10]) color("LightSlateGray") difference() {
    block([70, 62, 9, 1, 6, 28]);
  }
  // Rear fin 7
  translate([0,0,exploded*11]) color("CadetBlue") difference() {
    block([80, 62, 9, 1, 6, 28]);
  }
  // Rear fin 8
  translate([0,0,exploded*12]) color("LightSlateGray") difference() {
    block([90, 62, 9, 1, 6, 28]);
  }
  // Rear fin 9
  translate([0,0,exploded*13]) color("CadetBlue") difference() {
    block([100, 62, 9, 1, 6, 28]);
  }
}
if(model!="pod") glasses();
if(model!="glasses") translate([model=="both"?95:0,0,0]) pod();
