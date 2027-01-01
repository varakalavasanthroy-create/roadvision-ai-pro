function [h,t,trace] = rv4_temples(root,t)
% Bilateral version of virtual_gates/gate1v_optics_heat.py. Compare Simulink
% state space with a separate energy-balance loop, including startup.
% https://www.mdpi.com/1424-8220/20/5/1446
src=fileread(fullfile(root,"mechanical","ansys","thermal_cfd","thermal_boundary_conditions.yaml"));
param=@(key) str2double(regexp(src,[key ':\s*([\d.]+)'],'tokens','once'));
area=param('contact_area_m2');
rb=param('brow_length_m')/(param('brow_area_m2')*param('AZ91D: {k_w_mk'));
rt=param('sleeve_thickness_m')/(area*param('TR90: {k_w_mk'));
ga=1/(rb+1/param('air_conductance_w_k'));
gt=1/(2*rt); gs=0.06/2;
cap=[0.015*param('AZ91D: [^\r\n]*cp_j_kgk'); ...
    repmat(0.008/2*param('TR90: [^\r\n]*cp_j_kgk'),2,1)];
assert(all(isfinite([ga;gt;cap])) && all(cap>0))
% Add one 38 C full-power reference, and an unpowered hot desktop soak.
cabin=[t.cabin_c;38;85]';
uncertainty=param('uncertainty_c');
watts=min(0.65,(param('limit_c')-cabin-uncertainty)/(1/ga+rt));
watts(cabin>38)=0;
watts(end-1)=0.65;
solar=1000*area*0.25; % worst-case exposed contact allocation from 1V
n=numel(cabin);
u=[ga*cabin+solar+watts; gs*36*ones(2,n)];
% The storage node has no skin sink during the 85 C soak.
g=[-ga-2*gt gt gt;gt -gt-gs 0;gt 0 -gt-gs];
dt=0.25;
A=kron(eye(n),eye(3)+dt*g./cap);
A(end-1:end,end-1:end)=A(end-1:end,end-1:end)+eye(2)*dt*gs/cap(2);
u(2:3,end)=0;
B=kron(eye(n),dt*diag(1./cap));
x0=38*ones(3*n,1);
assert(max(abs(eig(A)))<1)
model='roadvision_v4_twin';
wasLoaded=bdIsLoaded(model);
modelPath=fullfile(root,'build','twin_v4','matlab',[model '.slx']);
if ~wasLoaded
    if ~isfile(modelPath)
        rv4_generate(model,modelPath)
    end
    load_system(modelPath);
    cleanup=onCleanup(@()close_system(model,0));
else
    assert(strcmpi(get_param(model,'FileName'),modelPath) && ...
        strcmp(get_param(model,'Dirty'),'off'),'Close modified or unrelated twin models first.')
end
% https://www.mathworks.com/help/simulink/slref/simulink.simulationinput.html
x=Simulink.SimulationInput(model);
x=x.setModelParameter('Solver','FixedStepDiscrete','FixedStep','0.25','StopTime','900');
x=x.setVariable('rvA',A);
x=x.setVariable('rvB',B);
x=x.setVariable('rvC',eye(3*n));
x=x.setVariable('rvD',zeros(3*n));
x=x.setVariable('rvX',x0);
x=x.setVariable('rvU',u(:));
out=sim(x);
trace=out.rvTemp;
steps=round(900/dt);
assert(isequal(size(trace),[steps+1,3*n]))
state=reshape(x0,3,[]);
err=max(abs(trace(1,:)-state(:)'));
skin=[gs*ones(1,n-1) 0];
for k=1:steps
    flow=gt*(state(1,:)-state(2:3,:));
    delta=[watts+solar-ga*(state(1,:)-cabin)-sum(flow,1);flow-skin.*(state(2:3,:)-36)];
    state=state+dt*delta./cap;
    err=max(err,max(abs(trace(k+1,:)-state(:)')));
end
peak=max(max(trace(:,2:3:end),trace(:,3:3:end)),[],1);
t.temple_peak_c=peak(1:height(t))';
t.temple_power_w=watts(1:height(t))';
h.upper_c=max(t.temple_peak_c(t.cabin_c<=38))+uncertainty;
h.full_power_upper_c=peak(end-1)+uncertainty;
h.hot_interlock=all(t.temple_power_w(t.cabin_c>38)==0);
h.unpowered_soak_peak_c=peak(end);
h.crosscheck_max_error_c=err;
h.simulink_samples=size(trace,1);
h.solar_w=solar;
h.limit_c=param('limit_c');
h.dt_s=dt;
h.scope="Symmetric RC paths. Hot ambient inhibits operation. Storage temperature does not establish survival.";
end
