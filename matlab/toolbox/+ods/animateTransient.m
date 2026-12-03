function animateTransient(res, mode, qty, rate)
%ANIMATETRANSIENT Play the time-domain deflection through the window in a MATLAB figure.
%   ods.animateTransient(res)                    % 'el' view ('abs' for field data), displacement
%   ods.animateTransient(res, mode, qty, rate)   % mode 'abs' | 'rel' | 'el'; qty 'disp' | 'acc';
%                                                % rate = record seconds per wall second (0.01)
%   Close the figure to stop. One drawing scale over the whole window (the largest node motion
%   fills ~12 % of the model), so a quiet instant looks still; the title gives time and max |u|.
    t = res.test;
    hasControl = ~isempty(t.control);
    if nargin < 2 || isempty(mode)
        if hasControl, mode = 'el'; else, mode = 'abs'; end
    end
    if nargin < 3 || isempty(qty), qty = 'disp'; end
    if nargin < 4 || isempty(rate), rate = 0.01; end
    if ~hasControl && ~strcmp(mode, 'abs')
        error('ods:animateTransient', 'The %s view needs a role=control (shaker table) channel; use ''abs''', mode);
    end
    switch [mode '/' qty]
        case 'abs/disp', V = res.disp;    tab = res.tableDisp;
        case 'abs/acc',  V = res.acc;     tab = res.tableAcc;
        case 'rel/disp', V = res.dispRel; tab = [];
        case 'rel/acc',  V = res.accRel;  tab = [];
        case 'el/disp',  V = res.dispEl;  tab = [];
        case 'el/acc',   V = res.accEl;   tab = [];
        otherwise, error('ods:animateTransient', 'mode must be abs, rel or el and qty disp or acc');
    end
    if strcmp(qty, 'disp'), unit = 'mm'; else, unit = t.units; end

    % Per node: xyz motion from its sensors (least squares), table motion for base nodes ('abs').
    nn = numel(t.nodeIds);
    proj = ods.nodeProjectors(t.nodeIds, t.channelNodes, t.channelDirs, t.responses);
    U = zeros(numel(res.t), nn, 3);
    for j = 1:numel(proj)
        i = find(t.nodeIds == proj(j).nodeId);
        U(:, i, :) = reshape(V(:, proj(j).idx) * proj(j).P.', [], 1, 3);
    end
    if hasControl
        for i = find(t.nodeIsBase(:)')
            if isempty(tab), U(:, i, :) = 0; else, U(:, i, :) = reshape(tab * t.excitation(:)', [], 1, 3); end
        end
    end
    mag = sqrt(sum(U .^ 2, 3));
    umax = max(mag(:));
    X0 = t.nodeXyz;
    extent = norm(max(X0, [], 1) - min(X0, [], 1));
    amp = 0;
    if umax > 0, amp = 0.12 * extent / umax; end

    [~, la] = ismember(t.lines(:, 1), t.nodeIds);
    [~, lb] = ismember(t.lines(:, 2), t.nodeIds);
    ok = la > 0 & lb > 0;
    la = la(ok); lb = lb(ok);
    fig = figure('Name', sprintf('Transient ODS (%s, %s)', mode, qty), 'Color', 'w');
    ax = axes('Parent', fig);
    hold(ax, 'on'); axis(ax, 'equal'); grid(ax, 'on'); view(ax, -35, 22);
    xlabel(ax, 'X'); ylabel(ax, 'Y'); zlabel(ax, 'Z');
    plot3(ax, [X0(la, 1) X0(lb, 1)]', [X0(la, 2) X0(lb, 2)]', [X0(la, 3) X0(lb, 3)]', ':', 'Color', [0.7 0.7 0.7]);
    hl = plot3(ax, [X0(la, 1) X0(lb, 1)]', [X0(la, 2) X0(lb, 2)]', [X0(la, 3) X0(lb, 3)]', '-', ...
        'Color', [0.16 0.47 0.84], 'LineWidth', 2);
    hn = scatter3(ax, X0(:, 1), X0(:, 2), X0(:, 3), 36, zeros(nn, 1), 'filled');
    caxis(ax, [0 1]);
    pad = 0.15 * extent;
    lim = [min(X0, [], 1) - pad; max(X0, [], 1) + pad];
    axis(ax, lim(:)');

    fs = t.fs;
    k = 1;
    tic;
    while ishandle(fig) && k <= numel(res.t)
        X = X0 + amp * squeeze(U(k, :, :));
        try
            for m = 1:numel(hl)
                set(hl(m), 'XData', X([la(m) lb(m)], 1), 'YData', X([la(m) lb(m)], 2), 'ZData', X([la(m) lb(m)], 3));
            end
            set(hn, 'XData', X(:, 1), 'YData', X(:, 2), 'ZData', X(:, 3), 'CData', mag(k, :)' / max(umax, eps));
            [mk, ik] = max(mag(k, :));
            title(ax, sprintf('t = %.4f s, %s %s: max |u| = %.3g %s at node %d', res.t(k), mode, qty, mk, unit, t.nodeIds(ik)));
            drawnow;
        catch
            break   % figure closed between the check and the update
        end
        pause(0.03);
        k = max(k + 1, 1 + floor(toc * rate * fs));   % keep to the requested rate, at least one sample per frame
    end
end
