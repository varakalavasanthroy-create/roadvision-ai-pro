function rv4_generate(model,filename)
% Reconstruct the inspected MCP model for clean checkouts without MCP.
% https://www.mathworks.com/help/simulink/slref/add_block.html
% https://www.mathworks.com/help/simulink/slref/add_line.html
% https://www.mathworks.com/help/simulink/slref/save_system.html
assert(~bdIsLoaded(model) && ~isfile(filename))
new_system(model);
cleanup=onCleanup(@()close_system(model,0));
input='Cabin and absorbed heat';
rc='Brow and bilateral temple RC';
output='Temperature trace';
add_block('simulink/Sources/Constant',[model '/' input], ...
    'Value','rvU','SampleTime','0.25','Position',[60 80 160 140])
add_block('simulink/Discrete/Discrete State-Space',[model '/' rc], ...
    'A','rvA','B','rvB','C','rvC','D','rvD','InitialCondition','rvX', ...
    'SampleTime','0.25','Position',[280 60 490 160])
add_block('simulink/Sinks/To Workspace',[model '/' output], ...
    'VariableName','rvTemp','SaveFormat','Array','Position',[600 80 720 140])
add_line(model,[input '/1'],[rc '/1']);
add_line(model,[rc '/1'],[output '/1']);
save_system(model,filename);
end
