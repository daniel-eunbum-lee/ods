function idx = findEvents(v, nEvents, minSep)
%FINDEVENTS Indices (1-based) of the nEvents largest local maxima of v, at least minSep apart.
%   idx = ods.findEvents(v, nEvents, minSep)
%   A local maximum is > its left neighbour and >= its right one (a plateau counts once, at its
%   start). Candidates are taken largest first (ties: earlier first) and one closer than minSep
%   samples to a kept event is skipped. The same rule as Python's ods.transient.find_events.
    v = double(v(:));
    idx = zeros(1, 0);
    if numel(v) < 3 || nEvents < 1, return; end
    k = (2:numel(v) - 1)';
    cand = k(v(k) > v(k - 1) & v(k) >= v(k + 1) & v(k) > 0);
    [~, o] = sort(-v(cand));   % sort is stable: equal values keep their (time) order
    for i = cand(o)'
        if all(abs(i - idx) >= minSep)
            idx(end + 1) = i; %#ok<AGROW>
            if numel(idx) == nEvents, break; end
        end
    end
end
