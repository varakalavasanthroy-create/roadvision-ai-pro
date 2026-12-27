function r = dual_imu_kalman_fusion(out)
% D6. Time-aligned yaw after sensor-to-body mapping. No magnetic heading.
if nargin==0, out=fullfile(fileparts(mfilename('fullpath')),'outputs'); end
if ~isfolder(out), mkdir(out); end
cfg=jsondecode(fileread(fullfile(fileparts(mfilename('fullpath')),'..','..','config','silicon_datasheet_baselines.yaml')));
a=cfg.icm42688p; dt=1/a.odr_hz; t=0:dt:6;
% DS-002 section 12.5. Band-limited captures on a common verified clock.
r.clocked_odr_hz=a.odr_hz*a.ext_rtc_clk_khz/a.clkin_nominal_khz;
assert(abs(r.clocked_odr_hz-204.8)<1e-9);
raw=(0:ceil(t(end)*r.clocked_odr_hz))/r.clocked_odr_hz;
% Per-device gyro bias Q. Sensitivity case of 1 C/s between samples.
Qbias=eye(3)*(a.gyro_offset_temp_stability_mdps_c*dt/1000)^2;
dens=[repmat(a.gyro_noise_mdps_rt_hz/1000,1,3), ...
  [a.accel_noise_xy_ug_rt_hz,a.accel_noise_xy_ug_rt_hz,a.accel_noise_z_ug_rt_hz]*9.80665e-6];
Rimu=diag(dens.^2*a.odr_hz/2);
r.Qbias=diag(Qbias); r.Rimu=diag(Rimu);
prior=rng; restore=onCleanup(@()rng(prior)); rng(42688);
noise=sqrt(Rimu(3,3))*randn(2,numel(t)+200);
trueBias=[.05;-.025]; bias=zeros(2,1); cov=1;
% Update yaw-rate biases only during independently verified stationary samples.
for j=1:200
    cov=cov+Qbias(3,3); gain=cov/(cov+Rimu(3,3));
    bias=bias+gain*(trueBias+noise(:,j)-bias); cov=(1-gain)*cov;
end
head=32*sin(2*pi*t/3);
podRaw=10*sin(raw*2);
browRaw=podRaw+32*(2*pi/3)*cos(2*pi*raw/3)+.03*cos(8*raw);
pod=interp1(raw,podRaw,t,'linear'); brow=interp1(raw,browRaw,t,'linear');
assert(all(isfinite([pod brow])));
rates=[pod;brow]+trueBias-bias+noise(:,201:end);
rates(2,:)=rates(2,:)+a.gyro_offset_temp_stability_mdps_c/1000*(t/12);
relative=cumtrapz(t,rates(2,:)-rates(1,:));
r.relative_accel_variance=2*diag(Rimu(4:6,4:6));
r.yaw_error_deg=max(abs(relative-head));
% 40 Hz range and closing-speed observations. Positive velocity closes range.
F=[1 -.025;0 1]; R=diag([.16 .04]); Q=diag([.002 .005]);
speeds=40:20:100; rows=[];
for mu=[.70 .35]
    for grade=[-.05 0 .05]
        for speed=speeds
            v=speed/3.6; ssd=2.62*v+v^2/(2*9.80665*(mu+grade));
            P=eye(2); x=[149;v-.2]; first=NaN;
            for i=1:600
                z=[150-v*.025*i+.3*sin(i); v+.1*cos(i)];
                x=F*x; P=F*P*F'+Q; K=P/(P+R);
                x=x+K*(z-x); P=(eye(2)-K)*P;
                if ssd<=150 && x(1)>=5 && x(2)>0 && x(1)/x(2)<=ssd/v
                    first=x(1); break
                end
            end
            rows(end+1,:)=[speed mu grade ssd ssd/v first]; %#ok<AGROW>
        end
    end
end
r.actionable=sum(isfinite(rows(:,6))); r.inhibited=sum(rows(:,4)>150);
assert(r.actionable+r.inhibited==24 && r.yaw_error_deg<.05);
% Keep versioned numeric output identical across Windows and POSIX hosts.
fid=fopen(fullfile(out,'speed_mu_grade_ssd_ttc_trigger.csv'),'wb');
assert(fid>=0,'Cannot write scenario table');
closeTable=onCleanup(@()fclose(fid));
fprintf(fid,'%.15g,%.15g,%.15g,%.15g,%.15g,%.15g\n',rows.');
clear closeTable
% Separate 32 psi wet-road sensitivity case. Keep the 24 baseline rows intact.
r.wet_trigger_kmh=10.35*sqrt(32);
% PAPER-012 p.5, eq.5 uses statute mph. Separate it from the earlier trigger.
r.nasa_reference_kmh=10.35*sqrt(32)*1.609344;
r.wet_speed_kmh=speeds;
v=speeds/3.6; mu=.35*ones(size(v)); mu(speeds>=r.wet_trigger_kmh)=.32;
r.wet_ssd_m=2.62*v+v.^2./(2*9.80665*mu);
r.wet_advisory=r.wet_ssd_m>150;
assert(isequal(r.wet_advisory,[false false false true]));
holdtime=0:.1:60; bound=.2+20*holdtime/1000;
r.inhibit_at_s=holdtime(find(bound>=1,1));
f=figure('Visible','off','Position',[50 50 1050 690]); cleanup=onCleanup(@()close(f));
subplot(2,2,[1 2]); plot(t,cumtrapz(t,pod),t,cumtrapz(t,brow),t,relative); grid on
title(sprintf('Dual IMU yaw at 200 Hz   |   Peak relative error %.3f deg',r.yaw_error_deg));
legend('Chassis','Brow','Relative'); ylabel('Yaw (deg)'); xlabel('Seconds');
subplot(2,2,3); hold on; dry=rows(:,2)==.70;
scatter(rows(dry,1),rows(dry,4),34,[.12 .72 .65],'filled');
scatter(rows(~dry,1),rows(~dry,4),34,[.95 .59 .18],'filled');
plot(speeds,r.wet_ssd_m,'-d','Color',[.84 .38 .72],'LineWidth',1.25);
plot(speeds,speeds/3.6*4,':','Color',[.35 .68 .94],'LineWidth',1.5);
yline(150,'r--'); grid on; xlim([37 103]); ylim([0 230]);
xlabel('Speed (km/h)'); ylabel('SSD (m)'); title('Stopping distance by surface and grade');
legend('Dry','Wet','32 psi wet screen','4 s travel','150 m limit','Location','northwest');
subplot(2,2,4); plot(holdtime,bound); yline(1,'r--'); grid on;
title('Clock holdover   |   1 ms inhibition boundary');
xlabel('PPS loss (s)'); ylabel('Error bound (ms)');
print(f,fullfile(out,'fusion.png'),'-dpng','-r120');
end
