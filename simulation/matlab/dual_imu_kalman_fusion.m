function r = dual_imu_kalman_fusion(out)
% D6. Time-aligned yaw after sensor-to-body mapping. No magnetic heading.
if nargin==0, out=fullfile(fileparts(mfilename('fullpath')),'outputs'); end
if ~isfolder(out), mkdir(out); end
dt=1/200; t=0:dt:6;
pod=10*sin(t*2); head=32*sin(2*pi*t/3);
brow=pod+gradient(head,dt)+.03*cos(8*t);
relative=cumtrapz(t,brow-pod);
r.yaw_error_deg=max(abs(relative-head));
% 40 Hz range and closing-speed observations. Positive velocity closes range.
F=[1 -.025;0 1]; P=eye(2); R=diag([.16 .04]); Q=diag([.002 .005]);
speeds=40:20:100; rows=[];
for mu=[.70 .35]
    for grade=[-.05 0 .05]
        for speed=speeds
            v=speed/3.6; ssd=2.62*v+v^2/(2*9.80665*(mu+grade));
            x=[149;v-.2]; first=NaN;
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
writematrix(rows,fullfile(out,'speed_mu_grade_ssd_ttc_trigger.csv'));
holdtime=0:.1:60; bound=.2+20*holdtime/1000;
r.inhibit_at_s=holdtime(find(bound>=1,1));
f=figure('Visible','off','Position',[50 50 1050 690]); cleanup=onCleanup(@()close(f));
subplot(2,2,[1 2]); plot(t,cumtrapz(t,pod),t,cumtrapz(t,brow),t,relative); grid on
legend('Chassis','Brow','Relative'); ylabel('Yaw (deg)'); xlabel('Seconds');
subplot(2,2,3); scatter(rows(:,1),rows(:,4),40,rows(:,2),'filled'); yline(150,'r--');
hold on; plot(speeds,speeds/3.6*4,'k:'); xlabel('km/h'); ylabel('SSD (m)'); title('Dry and wet grades vs 4 s');
subplot(2,2,4); plot(holdtime,bound); yline(1,'r--'); xlabel('PPS loss (s)'); ylabel('Error bound (ms)');
print(f,fullfile(out,'fusion.png'),'-dpng','-r120');
end
