function r = awr2944_fmcw_40hz_sim(out)
% Complex envelope of a 77-81 GHz sweep. Only base MATLAB is required.
if nargin==0, out=fullfile(fileparts(mfilename('fullpath')),'outputs'); end
if ~isfolder(out), mkdir(out); end
prior=rng; restore=onCleanup(@()rng(prior)); rng(2944);
c=299792458; fc=79e9; B=4e9; T=80e-6; pri=90e-6; slope=B/T;
fs=5e9; N=round(fs*T); t=(0:N-1)/fs;
% Hann-shaped envelope. Integrate spectral energy into 1 MHz bins.
tx=exp(1i*pi*slope*(t-T/2).^2).*(.5-.5*cos(2*pi*t/T));
spec=abs(fftshift(fft(tx))).^2;
bins=sum(reshape(spec,[],5000),1); ghz=76.5+((1:5000)-.5)/1000;
peak=48; avg=peak+10*log10(mean(abs(tx).^2)*T/pri);
p=avg+10*log10(bins/sum(bins)+eps);
outside=ghz<77 | ghz>81;
r=struct('resolution_cm',100*c/(2*B),'avg_dbm',avg,'peak_dbm',peak,...
    'worst_unwanted_dbm_per_mhz',max(p(outside)),'air_db',3.752,'film_db',2);
r.mask_screen=avg<=50 && peak<=55 && B<=4e9 && max(p(outside))<=-30;
% Derive dechirped samples analytically. PRI sets velocity ambiguity;
% frame cadence sets the spacing between independent confirmations.
n=8192; m=64; fast=(0:n-1)'*T/n; slow=(0:m-1)*pri;
ranges=(0:n/2-1)*c/(2*B); speeds=(-m/2:m/2-1)*c/(2*fc*pri*m);
window=(.5-.5*cos(2*pi*(0:n-1)'/n))*(.5-.5*cos(2*pi*(0:m-1)/m));
kernel=ones(21,13); kernel(8:14,5:9)=0;
training=sum(kernel(:)); scale=training*((1e-6)^(-1/training)-1);
f=figure('Visible','off','Position',[50 50 1150 730]);
cleanup=onCleanup(@()close(f));
for hz=[40 20]
    hits=false(1,3); estimates=zeros(1,3);
    for k=1:3
        distance=70-7.2*(k-1)/hz;
        % Target, bumper, hood and delayed multipath echo.
        echo=[distance 7.2 1; .84 0 4; 1.42 0 2; distance+1.8 7.2 .18];
        x=.25*(randn(n,m)+1i*randn(n,m));
        for j=1:size(echo,1)
            tau=2*echo(j,1)/c; fd=2*fc*echo(j,2)/c;
            loss=r.air_db*echo(j,1)/100+r.film_db;
            x=x+echo(j,3)*10^(-loss/20)*exp(2i*pi*((slope*tau+fd)*fast+fd*slow));
        end
        z=abs(fftshift(fft2(window.*x),2)).^2; z=z(1:n/2,:);
        detection=z>conv2(z,kernel/training,'same')*scale;
        detection([1:10 end-9:end],:)=false; detection(:,[1:6 end-5:end])=false;
        near=abs(ranges'-distance)<.15 & abs(speeds-7.2)<.5;
        hits(k)=any(detection & near,'all');
        [~,bin]=max(max(z.*near,[],2)); estimates(k)=ranges(bin);
    end
    r.(sprintf('hz%d',hz))=struct('matched',sum(hits),'span_ms',2000/hz,'ranges_m',estimates);
    assert(all(hits) && all(diff(estimates)<0),'Missed closing confirmation');
    subplot(2,2,1+(hz==20)); imagesc(speeds,ranges,10*log10(z+eps)); axis xy
    hold on; [a,b]=find(detection); plot(speeds(b),ranges(a),'wo');
    ylim([0 80]); title(sprintf('%d Hz   |   CA-CFAR',hz)); xlabel('Closing speed (m/s)'); ylabel('Range (m)');
end
subplot(2,2,3); plot(ghz,p); hold on; plot(ghz(outside),-30*ones(1,sum(outside)),'r.');
title('G.S.R. 468(E) provisional screen'); ylabel('dBm per MHz'); xlabel('GHz'); grid on
subplot(2,2,4); plot(t*1e6,(fc+slope*(t-T/2))/1e9); grid on
xlabel('Fast time (us)'); ylabel('GHz'); title('Transmit chirp');
print(f,fullfile(out,'radar.png'),'-dpng','-r120');
end
