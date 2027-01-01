function rv4_plot(here,report,t,temp,bank,pose)
% Shared physical response chart. No imagery or recorded personal data.
f=figure('Visible','off','Position',[100 100 1320 830],'Color','white');
cleanup=onCleanup(@()close(f));
layout=tiledlayout(f,2,3,'Padding','compact','TileSpacing','compact');
title(layout,'RoadVision  |  Architecture C     /     virtual plant, 12 Indian road scenarios')
subtitle(layout,'MATLAB + Simulink on CPU    ·    Physical measurements open')
colororder(f,[0.02 0.36 0.45;0.88 0.36 0.09;0.42 0.31 0.76])
nexttile
bar(t.id,[t.rain_two_way_db t.wet_loss_db],'stacked');
grid on
title('Round-trip radar attenuation')
legend('ITU rain','Assigned film','Location','northeast')
xlabel('Scenario'); ylabel('dB')
nexttile
o=report.optics;
plot(o.wavelength_nm,o.spectral_ratio','-o','LineWidth',1.7)
grid on
title('Fog at matched optical range')
legend('1 µm droplets','10 µm droplets','Location','best')
xlabel('Wavelength (nm)'); ylabel('Extinction / 550 nm extinction')
nexttile
plot(pose(:,1),pose(:,2:3),'LineWidth',1.8); hold on
plot(pose(1:40:end,1),pose(1:40:end,4),'o','MarkerSize',3);
grid on
title('Two-IMU separation')
legend('Chassis','Head relative','Reconstruction','Location','east')
xlabel('Time (s)'); ylabel('Yaw (degrees)')
nexttile
time=(0:size(temp,1)-1)'*report.thermal.dt_s;
plot(time,temp(:,[8 20 38]),'LineWidth',1.7)
yline(41,'--','41 °C'); grid on
title('Temple contact, 1,000 W/m²')
legend('38 °C limited','48 °C power off','38 °C full power','Location','east')
xlabel('Time (s)'); ylabel('Contact (°C)')
nexttile
plot(bank(:,1),bank(:,2:3),'LineWidth',1.7)
xline(51,'--','Shutdown'); grid on
title('Cold crank to ignition loss')
legend('Bus (V)','Reserve (s)','Location','northeast')
xlabel('Time (s)'); ylabel('Bus (V) or usable reserve (s)')
nexttile
bar(t.id,t.ssd_m);
yline(150,'--','Radar range'); grid on
title('Braking distance with response')
xlabel('Scenario'); ylabel('SSD (m)')
exportgraphics(f,fullfile(here,'plant_response.png'),'Resolution',130,'BackgroundColor','white')
end
