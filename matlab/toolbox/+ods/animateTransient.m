function animateTransient(res, viewMode, quantity, playbackRate)
%ANIMATETRANSIENT Play the time-domain deflection through the window in a MATLAB figure.
%   ods.animateTransient(res)                                      % 'el' view ('abs' for field data), displacement
%   ods.animateTransient(res, viewMode, quantity, playbackRate)    % viewMode 'abs' | 'rel' | 'el'; quantity 'disp' | 'acc';
%                                                                  % playbackRate = record seconds per wall second (0.01)
%   Close the figure to stop. One drawing scale over the whole window (the largest node motion
%   fills ~12 % of the model), so a quiet instant looks still; the title gives time and max |u|.
    test = res.test;
    hasControl = ~isempty(test.control);
    if nargin < 2 || isempty(viewMode)
        if hasControl, viewMode = 'el'; else, viewMode = 'abs'; end
    end
    if nargin < 3 || isempty(quantity), quantity = 'disp'; end
    if nargin < 4 || isempty(playbackRate), playbackRate = 0.01; end
    if ~hasControl && ~strcmp(viewMode, 'abs')
        error('ods:animateTransient', 'The %s view needs a role=control (shaker table) channel; use ''abs''', viewMode);
    end
    switch [viewMode '/' quantity]
        case 'abs/disp', viewValues = res.dispMm;    tableMotion = res.tableDispMm;
        case 'abs/acc',  viewValues = res.acc;     tableMotion = res.tableAcc;
        case 'rel/disp', viewValues = res.dispRelMm; tableMotion = [];
        case 'rel/acc',  viewValues = res.accRel;  tableMotion = [];
        case 'el/disp',  viewValues = res.dispElasticMm;  tableMotion = [];
        case 'el/acc',   viewValues = res.accElastic;   tableMotion = [];
        otherwise, error('ods:animateTransient', 'viewMode must be abs, rel or el and quantity disp or acc');
    end
    if strcmp(quantity, 'disp'), unit = 'mm'; else, unit = test.units; end

    % Per node: xyz motion from its sensors (least squares), table motion for base nodes ('abs').
    nn = numel(test.nodeIds);
    proj = ods.nodeProjectors(test.nodeIds, test.channelNodes, test.channelDirs, test.responses);
    U = zeros(numel(res.t), nn, 3);
    for j = 1:numel(proj)
        i = find(test.nodeIds == proj(j).nodeId);
        U(:, i, :) = reshape(viewValues(:, proj(j).channelIdx) * proj(j).P.', [], 1, 3);
    end
    if hasControl
        for i = find(test.nodeIsBase(:)')
            if isempty(tableMotion), U(:, i, :) = 0; else, U(:, i, :) = reshape(tableMotion * test.excitationAxis(:)', [], 1, 3); end
        end
    end
    mag = sqrt(sum(U .^ 2, 3));
    umax = max(mag(:));
    nodeXyz0 = test.nodeXyz;
    extent = norm(max(nodeXyz0, [], 1) - min(nodeXyz0, [], 1));
    drawScale = 0;
    if umax > 0, drawScale = 0.12 * extent / umax; end

    [~, lineStart] = ismember(test.lines(:, 1), test.nodeIds);
    [~, lineEnd] = ismember(test.lines(:, 2), test.nodeIds);
    ok = lineStart > 0 & lineEnd > 0;
    lineStart = lineStart(ok); lineEnd = lineEnd(ok);
    fig = figure('Name', sprintf('Transient ODS (%s, %s)', viewMode, quantity), 'Color', 'w');
    ax = axes('Parent', fig);
    hold(ax, 'on'); axis(ax, 'equal'); grid(ax, 'on'); view(ax, -35, 22);
    xlabel(ax, 'X'); ylabel(ax, 'Y'); zlabel(ax, 'Z');
    plot3(ax, [nodeXyz0(lineStart, 1) nodeXyz0(lineEnd, 1)]', [nodeXyz0(lineStart, 2) nodeXyz0(lineEnd, 2)]', ...
        [nodeXyz0(lineStart, 3) nodeXyz0(lineEnd, 3)]', ':', 'Color', [0.7 0.7 0.7]);
    hl = plot3(ax, [nodeXyz0(lineStart, 1) nodeXyz0(lineEnd, 1)]', [nodeXyz0(lineStart, 2) nodeXyz0(lineEnd, 2)]', ...
        [nodeXyz0(lineStart, 3) nodeXyz0(lineEnd, 3)]', '-', ...
        'Color', [0.16 0.47 0.84], 'LineWidth', 2);
    hn = scatter3(ax, nodeXyz0(:, 1), nodeXyz0(:, 2), nodeXyz0(:, 3), 36, zeros(nn, 1), 'filled');
    caxis(ax, [0 1]);
    axisMargin = 0.15 * extent;
    lim = [min(nodeXyz0, [], 1) - axisMargin; max(nodeXyz0, [], 1) + axisMargin];
    axis(ax, lim(:)');

    fs = test.fs;
    sample = 1;
    tic;
    while ishandle(fig) && sample <= numel(res.t)
        X = nodeXyz0 + drawScale * squeeze(U(sample, :, :));
        try
            for m = 1:numel(hl)
                set(hl(m), 'XData', X([lineStart(m) lineEnd(m)], 1), 'YData', X([lineStart(m) lineEnd(m)], 2), ...
                    'ZData', X([lineStart(m) lineEnd(m)], 3));
            end
            set(hn, 'XData', X(:, 1), 'YData', X(:, 2), 'ZData', X(:, 3), 'CData', mag(sample, :)' / max(umax, eps));
            [mk, ik] = max(mag(sample, :));
            title(ax, sprintf('t = %.4f s, %s %s: max |u| = %.3g %s at node %d', res.t(sample), viewMode, quantity, mk, unit, test.nodeIds(ik)));
            drawnow;
        catch
            break   % figure closed between the check and the update
        end
        pause(0.03);
        sample = max(sample + 1, 1 + floor(toc * playbackRate * fs));   % keep to the requested rate, at least one sample per frame
    end
end
