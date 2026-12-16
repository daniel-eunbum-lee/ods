function [U, nodeIds, measured] = nodeShapes(res, binIndex, viewMode)
%NODESHAPES Complex xyz displacement (mm per unit input) of every node at one bin.
%   [U, nodeIds, measured] = ods.nodeShapes(res, binIndex, viewMode)
%     binIndex : 1-based frequency bin (row of res.spectra.f)
%     viewMode : 'abs' (as measured), 'rel' (relative to table), 'el' (rigid body removed)
%     U        : nn x 3 complex; animate real(U * exp(1i*phi))
%     measured : nn x 1 logical; unmeasured, non-base nodes are returned as zero
%   Base (table) nodes move with the table in 'abs' (by res.controlScale(binIndex) with several controls,
%   since T is then per unit of the combined control level) and are at rest otherwise. Field data (no
%   control, a role=reference channel) has only 'abs'; base nodes are drawn from their own
%   sensors there (no table motion is known), and unmeasured ones are marked unmeasured.
    test = res.test;
    hasControl = ~isempty(test.control);
    if ~hasControl && ~strcmp(viewMode, 'abs')
        error('ods:nodeShapes', ['The %s view needs a role=control (shaker table) channel; ' ...
            'this test has a reference channel only, so use ''abs'''], viewMode);
    end
    switch viewMode
        case 'abs', viewValues = res.spectra.T(binIndex, :);
        case 'rel', viewValues = res.Trel(binIndex, :);
        case 'el',  viewValues = res.Telastic(binIndex, :);
        otherwise, error('ods:nodeShapes', 'viewMode must be abs, rel or el');
    end
    mmPerUnit = ods.accelToDisplacement(1, res.spectra.f(binIndex), test.units);
    tableScale = 1;   % table motion per unit of T's input
    if hasControl && isfield(res, 'controlScale') && ~isempty(res.controlScale), tableScale = res.controlScale(binIndex); end
    proj = ods.nodeProjectors(test.nodeIds, test.channelNodes, test.channelDirs, test.responses);
    projIds = [proj.nodeId];

    nodeIds = test.nodeIds;
    nn = numel(nodeIds);
    U = zeros(nn, 3);
    measured = false(nn, 1);
    for i = 1:nn
        if test.nodeIsBase(i) && hasControl   % field data: a base node is drawn from its own sensors
            measured(i) = true;
            if strcmp(viewMode, 'abs')
                U(i, :) = test.excitationAxis * mmPerUnit * tableScale;
            end
            continue
        end
        j = find(projIds == nodeIds(i), 1);
        if isempty(j), continue; end
        U(i, :) = (proj(j).P * viewValues(proj(j).channelIdx).').' * mmPerUnit;
        measured(i) = true;
    end
end
