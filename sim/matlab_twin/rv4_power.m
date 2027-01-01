function [p,trace]=rv4_power()
% Bound on useful energy with ESR, aligned with
% pod/power/automotive_transient_guard.py. ISO 16750-2 test points are
% project stimuli. No switch-mode dynamics or certification implied.
loadW=27.5; eta=0.85; vmin=9; vstart=15; esr=0.1; C=35*0.75;
vstop=vmin+loadW/eta/vmin*esr;
usable=0.5*C*(vstart^2-vstop^2)*eta*vmin/vstop;
p.reserve_s=usable/loadW;
p.shutdown_budget_s=15+25;
p.usable_j=usable;
ms=(0:52400)';
% Use the right-side voltage of each 1 ms cell on the linear recovery.
% The first 50 cells [0,50) are the 2.8 V plateau.
bus=2.8+(6-2.8)*min(max((ms+1-50)/100,0),1);
bus(ms>=10150)=12;
bus(ms>=11000)=0;
remaining=usable-loadW*cumsum(bus<vmin)/1000;
p.after_crank_s=remaining(ms==10150)/loadW;
p.shutdown_margin_s=p.after_crank_s-p.shutdown_budget_s;
p.dip_ms=nnz(bus==2.8);
p.minimum_crank_v=min(bus(ms<10150));
p.scope="1 ms sampled reserve bound with no recharge, not measured rail regulation.";
trace=[ms/1000 bus remaining/loadW];
end
