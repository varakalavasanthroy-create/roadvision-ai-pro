function [r,t] = rv4_radar(root,t)
% Bench candidate profiles, never a transmitter control interface.
% https://www.ti.com/lit/ds/symlink/awr2944.pdf
% https://www.mathworks.com/help/phased/ug/fmcw-waveform.html
% https://www.itu.int/dms_pubrec/itu-r/rec/p/r-rec-p.838-3-200503-i%21%21pdf-e.pdf
% CLI profile field ordering follows scripts/hardware/validate_radar_profiles.py.
c=299792458;
list=["highway_long_range_150m","monsoon_wet_clutter","urban_dense_2w"];
for j=1:numel(list)
    lines=strip(readlines(fullfile(root,"config","radar_profiles",list(j)+".cfg")));
    a=sscanf(extractAfter(lines(startsWith(lines,"profileCfg ")),"profileCfg "),"%f");
    b=sscanf(extractAfter(lines(startsWith(lines,"frameCfg ")),"frameCfg "),"%f");
    assert(numel(a)>=11 && numel(b)>=5 && a(8)>0)
    rate=a(8)*1e12;
    adcBW=rate*a(10)/(a(11)*1e3);
    txBW=rate*a(5)*1e-6;
    count=b(2)-b(1)+1;
    pri=(a(3)+a(5))*1e-6*count;
    wave=c/(a(2)*1e9+txBW/2);
    profiles(j)=struct("name",list(j),"start_ghz",a(2),"stop_ghz",a(2)+txBW*1e-9,...
        "frame_hz",1000/b(5),"sampled_mhz",adcBW*1e-6,"resolution_m",c/(2*adcBW),...
        "unambiguous_mps",wave/(4*pri),"doppler_bin_mps",wave/(2*pri*b(3)),...
        "max_beat_range_m",c*a(11)*1e3/(4*rate),"allowed",...
        a(2)>=77 && a(2)+txBW*1e-9<=81 && txBW<=4e9); %#ok<AGROW>
    if j==1
        n=a(10); samples=a(11)*1e3; nSlow=b(3); slope=rate; spanGHz=txBW*1e-9; ts=pri; lambda=wave;
    end
end
r.profiles=profiles;
r.ideal_resolution_m=c/(2*4e9);
r.band_ghz=[77,81];
r.confirm_ms=2000/profiles(1).frame_hz;
r.description="Complex deramped highway profile. Exact IF and Doppler, ideal point targets, no sensitivity claim.";
t.rf_allowed=t.start_ghz>=77 & t.start_ghz+spanGHz<=81;
t.rain_db_m=1.1320*t.rain_mm_h.^0.7177/1000;
t.rain_two_way_db=2*t.rain_db_m.*t.range_m;
t.scenario_loss_db=t.rain_two_way_db+t.wet_loss_db;
t.relative_power=10.^(-t.scenario_loss_db/10);
t.fft_range_m=zeros(height(t),1); t.fft_closing_mps=t.fft_range_m;
t.unaliased=false(height(t),1);
for k=find(t.rf_allowed).'
    fd=2*t.closing_mps(k)/lambda;
    fb=2*slope*t.range_m(k)/c + fd;
    t.unaliased(k)=fb<samples/2 && abs(fd)<1/(2*ts);
    % Positive closing, calibrated positive beat. Drop unsupported waveforms before synthesis.
    phase=2*pi*((0:n-1)'/samples*fb+(0:nSlow-1)*ts*fd);
    iq=sqrt(t.relative_power(k))*exp(1i*phase);
    rd=fftshift(abs(fft2(iq)),2);
    [~,idx]=max(rd(:));
    [row,col]=ind2sub(size(rd),idx);
    fdHat=(col-1-nSlow/2)/(nSlow*ts);
    t.fft_range_m(k)=c*((row-1)*samples/n-fdHat)/(2*slope);
    t.fft_closing_mps(k)=lambda*fdHat/2;
end
t.fft_range_m(~t.rf_allowed)=NaN;
t.fft_closing_mps(~t.rf_allowed)=NaN;
r.max_range_error_m=max(abs(t.fft_range_m(t.unaliased)-t.range_m(t.unaliased)));
r.max_velocity_error_mps=max(abs(t.fft_closing_mps(t.unaliased)-t.closing_mps(t.unaliased)));
r.rain_db_m_at_1_50_100=1.1320*[1 50 100].^0.7177/1000;
r.scenario_wet_two_way_db=[4 6 8];
r.s03_loss_sweep_db=t.rain_two_way_db(t.id==3)+r.scenario_wet_two_way_db;
r.wet_scope="Assigned wet sensitivity at 0.5 mm, independent of the RF solver. Avoid extrapolation.";
rf=fullfile(root,'mechanical','ansys','rf_hfss_openems','outputs');
d=readtable(fullfile(rf,'openems_drainage.csv'));
coated=d(d.coat_mm==0.005,:);
r.openems_200um_max_db=max(coated.two_way_db(coated.film_mm==0.2));
r.openems_dry_max_db=max(coated.two_way_db(coated.film_mm==0));
r.openems_film_max_mm=max(coated.film_mm);
r.openems_scope="Run 10 coated stack, 5 micrometre coating. Physical measurements open.";
end
