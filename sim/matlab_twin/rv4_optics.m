function [o,t] = rv4_optics(t)
% Illustrative spherical droplet spectra anchored at 5% MOR contrast.
% https://www.mdpi.com/2073-4433/11/6/596
% https://www.mdpi.com/2076-3417/9/14/2843
% Different DSDs share the same 550 nm contrast by construction.
d=logspace(-1,log10(55),240)';
lambda=[0.525 0.550 0.905 1.550];
q=zeros(numel(d),numel(lambda));
for j=1:numel(lambda)
    for i=1:numel(d)
        q(i,j)=qext(pi*d(i)/lambda(j),1.33);
    end
end
o.diameter_medians_um=[1 10];
pdf=exp(-0.5*(log(d./o.diameter_medians_um)/log(1.5)).^2)./d;
beta=zeros(2,4);
for j=1:2
    beta(j,:)=trapz(d,q.*(pi/4*d.^2.*pdf(:,j)));
end
o.spectral_ratio=beta./beta(:,2);
o.wavelength_nm=lambda*1000;
o.assumption="Illustrative lognormal DSD with geometric SD 1.5 and nonabsorbing n=1.33. Not a fitted field distribution.";
trans=exp(log(0.05)*(t.range_m./t.mor_m)*o.spectral_ratio(:,1)');
t.vision_transmission=trans(:,1);
t.medium_dsd_transmission=trans(:,2);
o.s02_transmission=trans(t.id==2,:);
% Hu eqs. 7-8. A disk mask is an optical counterfactual only.
% https://arxiv.org/pdf/2304.07013
o.mask_radius_mm=1.9;
o.pupil_mm=[2.5 3.8 4 5 6.5];
o.leak=1-min(1,2*o.mask_radius_mm./o.pupil_mm).^2;
pupil=3.8+2.7*(t.id==1);
t.psf_leak=1-min(1,2*o.mask_radius_mm./pupil).^2;
t.vlt=0.97*0.94*0.95*ones(height(t),1);
% Model 515 screen per docs/ARCH_C_FIELD_READINESS.md. S01 is night.
t.z100_visual_allowed=(t.id~=1 & t.vlt>=0.85 & t.cabin_c<=38);
% Eq 17 fixed captured retinal scan flux, 4 mm reference nits.
% https://arxiv.org/pdf/2412.00831. Separate from the waveguide budget.
o.reference_pupil_mm=[2.5 3.8 4];
t.glare_lux=t.glare_cd./t.range_m.^2;
% Lambertian scene assumption (18% reflectance) plus Gate 1V scatter.
t.background_nits=(0.18/pi)*t.lux+t.glare_lux*1e-4;
acr=15*(4./o.reference_pupil_mm).^2./(t.vlt.*t.background_nits);
t.acr=acr(:,end);
o.s01_retinal_acr=acr(t.id==1,:);
o.acr_scope="Pupil comparison at 2.5 to 4 mm. Scenario ACR is the 4 mm comparator only.";
end

function Q=qext(x,m)
% Sphere extinction series with Riccati-Bessel derivatives.
% https://omlc.org/software/mie/maetzlermie/Maetzler2002.pdf
n=1:ceil(x+4*x^(1/3)+2);
nu=[0 n]+0.5;
psi=sqrt(pi*x/2)*besselj(nu,x);
xi=psi+1i*sqrt(pi*x/2)*bessely(nu,x);
w=sqrt(pi*x*m/2)*besselj(nu,x*m);
dp=psi(1:end-1)-n.*psi(2:end)/x;
dx=xi(1:end-1)-n.*xi(2:end)/x;
dw=w(1:end-1)-n.*w(2:end)/(x*m);
p=psi(2:end); h=xi(2:end); b=w(2:end);
an=(m*b.*dp-p.*dw)./(m*b.*dx-h.*dw);
bn=(b.*dp-m*p.*dw)./(b.*dx-m*h.*dw);
Q=(2/x^2)*sum((2*n+1).*real(an+bn));
assert(isfinite(Q) && Q>0)
end
