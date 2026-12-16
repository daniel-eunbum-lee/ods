function animateShape(res, freqHz, viewMode, cycles)
%ANIMATESHAPE Animate the deflection shape at one frequency in a MATLAB figure.
%   ods.animateShape(res, freqHz)                       % nearest bin to freqHz (Hz), 'el' view ('abs' for field data)
%   ods.animateShape(res, freqHz, viewMode, cycles)     % viewMode 'abs' | 'rel' | 'el'; cycles=Inf loops
%   Close the figure to stop. Displacement is auto-scaled to ~12% of the model size; the
%   title gives the true peak amplitude per unit of table input.
    if nargin < 3 || isempty(viewMode)
        if isempty(res.test.control), viewMode = 'abs'; else, viewMode = 'el'; end   % field data: abs only
    end
    if nargin < 4 || isempty(cycles), cycles = Inf; end
    test = res.test;
    [~, binIndex] = min(abs(res.spectra.f - freqHz));
    [U, nodeIds, measured] = ods.nodeShapes(res, binIndex, viewMode);
    nodeXyz0 = test.nodeXyz;

    mag = sqrt(sum(abs(U) .^ 2, 2));
    [umax, iMax] = max(mag);
    extent = norm(max(nodeXyz0, [], 1) - min(nodeXyz0, [], 1));
    drawScale = 0;
    if umax > 0, drawScale = 0.12 * extent / umax; end

    [~, lineStart] = ismember(test.lines(:, 1), nodeIds);
    [~, lineEnd] = ismember(test.lines(:, 2), nodeIds);
    ok = lineStart > 0 & lineEnd > 0;
    lineStart = lineStart(ok); lineEnd = lineEnd(ok);

    fig = figure('Name', sprintf('ODS %.2f Hz (%s)', res.spectra.f(binIndex), viewMode), 'Color', 'w');
    ax = axes('Parent', fig);
    hold(ax, 'on'); axis(ax, 'equal'); grid(ax, 'on'); view(ax, -35, 22);
    xlabel(ax, 'X'); ylabel(ax, 'Y'); zlabel(ax, 'Z');
    % undeformed ghost
    plot3(ax, [nodeXyz0(lineStart, 1) nodeXyz0(lineEnd, 1)]', [nodeXyz0(lineStart, 2) nodeXyz0(lineEnd, 2)]', ...
        [nodeXyz0(lineStart, 3) nodeXyz0(lineEnd, 3)]', ':', 'Color', [0.7 0.7 0.7]);
    hl = plot3(ax, [nodeXyz0(lineStart, 1) nodeXyz0(lineEnd, 1)]', [nodeXyz0(lineStart, 2) nodeXyz0(lineEnd, 2)]', ...
        [nodeXyz0(lineStart, 3) nodeXyz0(lineEnd, 3)]', '-', ...
        'Color', [0.16 0.47 0.84], 'LineWidth', 2);
    hn = scatter3(ax, nodeXyz0(:, 1), nodeXyz0(:, 2), nodeXyz0(:, 3), 36, mag / max(umax, eps), 'filled');
    try
        colormap(ax, parula);   % not in GNU Octave
    catch
        colormap(ax, jet);
    end
    caxis(ax, [0 1]);
    if any(~measured)
        plot3(ax, nodeXyz0(~measured, 1), nodeXyz0(~measured, 2), nodeXyz0(~measured, 3), 'kx');
    end
    axisMargin = 0.15 * extent;
    lim = [min(nodeXyz0, [], 1) - axisMargin; max(nodeXyz0, [], 1) + axisMargin];
    axis(ax, lim(:)');
    title(ax, sprintf('%.2f Hz, %s view: max |u| = %.3g mm/%s at node %d (MPC %.3f)', res.spectra.f(binIndex), ...
        viewMode, umax, test.units, nodeIds(iMax), ods.mpc(U(measured, :))));

    phi = 0;
    dphi = 2 * pi / 40;
    while ishandle(fig) && phi < 2 * pi * cycles
        X = nodeXyz0 + drawScale * real(U * exp(1i * phi));
        try
            for m = 1:numel(hl)
                set(hl(m), 'XData', X([lineStart(m) lineEnd(m)], 1), 'YData', X([lineStart(m) lineEnd(m)], 2), ...
                    'ZData', X([lineStart(m) lineEnd(m)], 3));
            end
            set(hn, 'XData', X(:, 1), 'YData', X(:, 2), 'ZData', X(:, 3));
            drawnow;
        catch
            break   % figure closed between the check and the update
        end
        pause(0.03);
        phi = phi + dphi;
    end
end
