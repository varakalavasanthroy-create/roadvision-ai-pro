function [d,trace] = rv4_imu(root,t)
% Co-registered D6 gyro pair. The mirror maneuver is relative to a turn.
% DS-002, https://invensense.tdk.com/products/motion-tracking/6-axis/icm-42688-p/
cfg=jsondecode(fileread(fullfile(root,'config','silicon_datasheet_baselines.yaml')));
p=cfg.icm42688p;
fs=p.odr_hz;
s=RandStream('mt19937ar','Seed',42688);
time=(0:1/fs:11)';
% Minimum jerk trajectory. Common yaw cancels only with synchronized data.
turn=45*smoothstep(time/4);
head=30*(smoothstep(time-1)-smoothstep(time-3));
rates=diff([turn turn+head])*fs;
drift=p.gyro_offset_temp_stability_mdps_c/1000;
noise=p.gyro_noise_mdps_rt_hz/1000*sqrt(fs/2);
gyro=rates+randn(s,size(rates))*noise+drift*(time(2:end)/11)*[-1 1];
est=[0;cumsum(gyro(:,2)-gyro(:,1))/fs];
% A sampled 20 ms vertical half-sine applying common acceleration to both
% channels. This exercises subtraction, not a head dynamics correlation.
shock=max(t.shock_g)*sin(pi*min(1,max(0,(time-2)/0.020)));
accel=shock+randn(s,numel(time),2)*p.accel_noise_z_ug_rt_hz*1e-6*sqrt(fs/2);
d.sample_hz=fs;
d.clock_khz=p.ext_rtc_clk_khz;
d.relative_rmse_deg=sqrt(mean((est-head).^2));
d.relative_peak_deg=max(abs(est-head));
d.peak_vertical_g=max(shock);
d.peak_common_residual_g=max(abs(diff(accel,1,2)));
d.scope="Ideal time alignment, matched axes, one degree C opposite temperature drift. Parallax and placement require bench validation.";
trace=[time turn head est];
end

function v=smoothstep(x)
u=min(1,max(0,x));
v=u.^3.*(10-15*u+6*u.^2);
end
