function tests=test_v4_twin
tests=functiontests(localfunctions);
end

function setupOnce(tc)
tc.TestData.report=run_v4_twin();
end

function testScenarioCoverage(tc)
r=tc.TestData.report;
verifyEqual(tc,[r.scenarios.id],1:12)
verifyTrue(tc,all(structfun(@(flag)isequal(flag,true),r.checks)))
verifyEqual(tc,r.status,"VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)")
end

function testChirpAndWeather(tc)
r=tc.TestData.report;
verifyFalse(tc,r.scenarios(11).rf_allowed)
verifyTrue(tc,isnan(r.scenarios(11).fft_range_m))
verifyEqual(tc,r.radar.confirm_ms,50)
verifyEqual(tc,r.scenarios(3).rain_two_way_db,300*1.1320*100^.7177/1000,'AbsTol',1e-9)
verifyGreaterThan(tc,r.radar.openems_200um_max_db,8)
verifyEqual(tc,r.scenarios(3).scenario_loss_db,r.scenarios(3).rain_two_way_db+6)
verifyTrue(tc,all([r.radar.profiles.start_ghz]>=77 & [r.radar.profiles.stop_ghz]<=81))
end

function testHydroplaningUnits(tc)
s=tc.TestData.report.scenarios;
verifyEqual(tc,s(3).hydroplaning_kmh,10.35*sqrt(32)*1.609344,'AbsTol',1e-8)
% PR 48 wet_lead_s uses 0.8 s with a pressure measurement and 1 s when missing.
verifyEqual(tc,s(3).ttc_inflation_s,0.8)
verifyEqual(tc,s(6).ttc_inflation_s,0)
verifyEqual(tc,s(10).ttc_inflation_s,0)
verifyTrue(tc,s(3).exceeds_qualified_range)
end

function testHotVetoAndReserve(tc)
r=tc.TestData.report;
verifyLessThan(tc,r.thermal.crosscheck_max_error_c,1e-6)
verifyEqual(tc,r.thermal.full_power_upper_c,40.081,'AbsTol',0.001)
verifyEqual(tc,r.scenarios(7).temple_power_w,0)
verifyGreaterThan(tc,r.scenarios(7).temple_peak_c,43)
verifyEqual(tc,r.power.reserve_s,53.6,'AbsTol',0.01)
verifyEqual(tc,r.power.reserve_s-r.power.after_crank_s,10.15,'AbsTol',1e-8)
verifyGreaterThan(tc,r.power.shutdown_margin_s,0)
end

function testFogNightAndShock(tc)
r=tc.TestData.report;
verifyEqual(tc,r.optics.spectral_ratio(:,2),[1;1])
verifyFalse(tc,r.scenarios(1).z100_visual_allowed)
verifyGreaterThan(tc,r.scenarios(1).psf_leak,0.5)
verifyGreaterThanOrEqual(tc,min([r.scenarios.vlt]),0.85)
verifyEqual(tc,r.imu.peak_vertical_g,8,'AbsTol',1e-8)
verifyLessThan(tc,r.imu.relative_peak_deg,0.5)
end
