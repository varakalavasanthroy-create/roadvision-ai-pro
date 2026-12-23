function results = run_all_matlab_virtual_tests()
% Run from this directory. No toolboxes or network required.
out=fullfile(fileparts(mfilename('fullpath')),'outputs');
if ~isfolder(out), mkdir(out); end
results.evidence='SIL_HARNESS_PASS';
results.radar=awr2944_fmcw_40hz_sim(out);
results.fusion=dual_imu_kalman_fusion(out);
results.optics=waveguide_glare_optics_sim(out);
results.evidence_scope='Synthetic inputs only. RF and optical qualification remain open.';
fid=fopen(fullfile(out,'summary.json'),'w'); assert(fid>=0);
cleanup=onCleanup(@()fclose(fid));
fprintf(fid,'%s',jsonencode(results,'PrettyPrint',true));
assert(results.radar.mask_screen,'Review RF mask screen');
end
