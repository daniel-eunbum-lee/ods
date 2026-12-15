function idx = transientDisplayIndices(n, events, maxPoints)
%TRANSIENTDISPLAYINDICES Every k-th sample (k = ceil(n / maxPoints)) plus the event samples, 1-based.
%   idx = ods.transientDisplayIndices(n, res.events, maxPoints)
%   For the viewer and the time-history CSV only: no anti-alias filter, so it shows the samples,
%   not a resampling. The same rule as Python's ods.transient.transient_display_indices.
    if maxPoints < 2
        error('ods:transientDisplayIndices', 'maxPoints must be >= 2, got %g', maxPoints);
    end
    step = max(1, ceil(n / maxPoints));
    ev = zeros(1, 0);
    if ~isempty(events), ev = [events.index]; end
    idx = unique([1:step:n, ev]);
end
