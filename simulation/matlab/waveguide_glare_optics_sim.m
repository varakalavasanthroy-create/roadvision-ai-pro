function r = waveguide_glare_optics_sim(out)
% Photometric sensitivity screen. CCT alone does not determine illuminance.
if nargin==0, out=fullfile(fileparts(mfilename('fullpath')),'outputs'); end
if ~isfolder(out), mkdir(out); end
r.wavelength_nm=525; r.headlamp_K=6000;
angle=1:.1:12; lux=40000/50^2; veil=10*lux./angle.^2;
efficiency=.12; glyph=100*efficiency;
contrast=glyph./(.85*2+veil); r.contrast_at_3_5deg=contrast(26);
axis_deg=-11:.05:11; [x,y]=meshgrid(axis_deg); rho=hypot(x,y);
mask=false(size(x));
for a=0:45:315
    d=hypot(x-8*cosd(a),y-8*sind(a));
    mask=mask | (d>.55 & d<.85);
end
r.foveal_pixels=nnz(mask & rho<=5);
assert(all(rho(mask)>=6 & rho(mask)<=10) && r.foveal_pixels==0);
requested=0:.1:20; after=[1;.5]*min(requested,15); after(after<5)=0;
assert(all(after(:)==0 | (after(:)>=5 & after(:)<=15)) && after(2,51)==0);
r.derated_5_nits=after(2,51);
f=figure('Visible','off','Position',[50 50 1100 420]); cleanup=onCleanup(@()close(f));
subplot(1,3,1); plot(angle,contrast); grid on; xlabel('Off-axis (deg)'); ylabel('Weber contrast'); title('6000 K glare proxy');
subplot(1,3,2); imagesc(axis_deg,axis_deg,mask); axis image xy; colormap([0 0 0;0 1 .12]); hold on
a=linspace(0,2*pi); plot(5*cos(a),5*sin(a),'w:'); title('525 nm   |   exclusion overlay');
subplot(1,3,3); plot(requested,after); grid on; xlabel('Request (nit)'); ylabel('Output (nit)'); legend('Normal','Hot');
print(f,fullfile(out,'optics.png'),'-dpng','-r120');
end
