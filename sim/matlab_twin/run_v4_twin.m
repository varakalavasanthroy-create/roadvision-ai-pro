function report=run_v4_twin()
% Reproduce the CPU plant. No radio, cloud, camera or driver's data access.
here=fileparts(mfilename('fullpath'));
root=fileparts(fileparts(here));
artifacts=fullfile(root,'build','twin_v4','matlab');
if ~isfolder(artifacts)
    mkdir(artifacts)
end
% https://www.mathworks.com/help/simulink/slref/simulink.filegencontrol.html
config=Simulink.fileGenControl('getConfig');
restore=onCleanup(@()Simulink.fileGenControl('setConfig','config',config));
Simulink.fileGenControl('set','CacheFolder',artifacts,'CodeGenFolder',artifacts)
csv=fullfile(here,'scenarios.csv');
t=readtable(csv);
assert(isequal(t.id,(1:12)') && all(isfinite(t{:,:}),'all'))
assert(all(t.tire_psi>0 & t.mor_m>0 & t.range_m>0 & t.speed_kmh>=0))
[r,t]=rv4_radar(root,t);
[o,t]=rv4_optics(t);
[h,t,temp]=rv4_temples(root,t);
[p,bank]=rv4_power();
[d,pose]=rv4_imu(root,t);
% NASA TN D-2056, https://ntrs.nasa.gov/citations/19640000612
% Empirical statute mph relationship. Additional warning lead is project
% policy in pod/fusion_kalman.py, distinct from the lift screen.
wet=t.rain_mm_h>0 | t.film_mm>0;
t.hydroplaning_kmh=10.35*sqrt(t.tire_psi)*1.609344;
ratio=t.speed_kmh./t.hydroplaning_kmh;
t.ttc_inflation_s=0.8*double(wet & ratio>0.8);
v=t.speed_kmh/3.6;
mu=0.70-0.35*wet;
t.ssd_m=v*(2.5+0.12)+v.^2./(2*9.80665*mu);
t.horizon_s=4*ones(height(t),1);
i=v>0;
t.horizon_s(i)=max(4,(t.ssd_m(i)+15)./v(i)+0.5)+t.ttc_inflation_s(i);
t.ttc_s=nan(height(t),1);
i=t.closing_mps>0;
t.ttc_s(i)=t.range_m(i)./t.closing_mps(i);
t.exceeds_qualified_range=t.ssd_m>150;
% Avoid changing the scope of radar lock or mislabeling S11 as an RF pass.
c.band=all([r.profiles.allowed]) && isequal(t.rf_allowed,t.id~=11) && ...
    all(t.unaliased(t.rf_allowed)) && r.max_range_error_m<=r.profiles(1).resolution_m && ...
    r.max_velocity_error_mps<=r.profiles(1).doppler_bin_mps && r.confirm_ms==50;
c.wet=all(diff(r.s03_loss_sweep_db)>0) && r.openems_200um_max_db>r.openems_dry_max_db ...
    && t.relative_power(3)<t.relative_power(6) && t.relative_power(6)<1;
c.hydroplaning=t.ttc_inflation_s(3)>=0.6 && t.ttc_inflation_s(3)<=1 && ...
    all(t.ttc_inflation_s(~wet)==0) && t.exceeds_qualified_range(3);
c.thermal=h.upper_c<=h.limit_c && h.full_power_upper_c<=h.limit_c && h.hot_interlock && ...
    t.temple_peak_c(7)>43 && t.temple_power_w(7)==0;
c.simulink=h.crosscheck_max_error_c<=1e-6 && h.simulink_samples==3601;
c.power=p.dip_ms==50 && p.minimum_crank_v==2.8 && p.shutdown_margin_s>0;
c.imu=d.sample_hz==200 && d.clock_khz==32.768 && d.relative_peak_deg<0.5 && ...
    d.peak_vertical_g>7.99 && d.peak_common_residual_g<0.01;
c.optics=all(t.vlt>=0.85 & t.vlt<=1) && ~t.z100_visual_allowed(1) && ...
    all(diff(o.s01_retinal_acr)<0) && o.leak(2)==0 && o.leak(end)>0.5;
c.fog=all(o.spectral_ratio(:,2)==1) && all(o.s02_transmission<0.05) && ...
    all(o.s02_transmission>0) && diff(o.s02_transmission)~=0;
report.matlab_release=version('-release');
report.mode="CPU MATLAB + Simulink discrete RC";
report.checks=c;
report.status="VIRTUAL_CHECK_FAILED (PHYSICAL_GATE_OPEN)";
if all(structfun(@(v)isequal(v,true),c))
    report.status="VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)";
end
report.scope="Plant response only. Firmware, interrupts, radio, calibration, security and vision replay require separate SIL checks.";
report.scenario_sha256=lower(reshape(dec2hex(typecast(java.security.MessageDigest.getInstance(...
    'SHA-256').digest(uint8(fileread(csv))),'uint8'),2).',1,[]));
report.scenarios=table2struct(t);
report.radar=r;
report.optics=o;
report.thermal=h;
report.imu=d;
report.power=p;
writeReport(fullfile(here,'results.json'),report)
rv4_plot(artifacts,report,t,temp,bank,pose)
end

function writeReport(filename,report)
fid=fopen(filename,'w');
assert(fid>=0)
cleanup=onCleanup(@()fclose(fid));
fprintf(fid,'%s\n',jsonencode(report,'PrettyPrint',true));
end
