function eventSamples = findEvents(normMm, nEvents, minSpacingSamples)
%FINDEVENTS Indices (1-based) of the nEvents largest local maxima of normMm, at least minSpacingSamples apart.
%   eventSamples = ods.findEvents(normMm, nEvents, minSpacingSamples)   % normMm: N x 1 displacement norm, mm
%   A local maximum is > its left neighbour and >= its right one (a plateau counts once, at its
%   start). Candidates are taken largest first (ties: earlier first) and one closer than minSpacingSamples
%   samples to a kept event is skipped. The same rule as Python's ods.transient.find_events.
    normMm = double(normMm(:));
    eventSamples = zeros(1, 0);
    if numel(normMm) < 3 || nEvents < 1, return; end
    interior = (2:numel(normMm) - 1)';
    candidates = interior(normMm(interior) > normMm(interior - 1) & normMm(interior) >= normMm(interior + 1) & normMm(interior) > 0);
    [~, byHeight] = sort(-normMm(candidates));   % sort is stable: equal values keep their (time) order
    for candidate = candidates(byHeight)'
        if all(abs(candidate - eventSamples) >= minSpacingSamples)
            eventSamples(end + 1) = candidate; %#ok<AGROW>
            if numel(eventSamples) == nEvents, break; end
        end
    end
end
