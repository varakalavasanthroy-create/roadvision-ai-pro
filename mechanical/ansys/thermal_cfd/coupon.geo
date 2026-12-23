// Gmsh parametric conjugate-heat coupon in metres, for import via STEP.
// Use OpenCASCADE to retain shared faces and imprint material interfaces.
SetFactory("OpenCASCADE");
L=0.14; W=0.005; brow=0.006; sleeve=0.0006; air=0.01;
Box(1)={0,0,0,L,W,brow};
Box(2)={0,0,-sleeve,L,W,sleeve};
Box(3)={0,0,brow,L,W,air};
BooleanFragments{ Volume{1,2,3}; Delete; }{}
Physical Volume("az91d")={1};
Physical Volume("tr90")={2};
Physical Volume("air")={3};
eps=1e-7;
skin()=Surface In BoundingBox{-eps,-eps,-sleeve-eps,L+eps,W+eps,-sleeve+eps};
inlet()=Surface In BoundingBox{-eps,-eps,brow-eps,eps,W+eps,brow+air+eps};
outlet()=Surface In BoundingBox{L-eps,-eps,brow-eps,L+eps,W+eps,brow+air+eps};
Physical Surface("skin-contact")={skin()};
Physical Surface("cabin-inlet")={inlet()};
Physical Surface("outlet")={outlet()};
Mesh.MeshSizeMax=0.0005;
