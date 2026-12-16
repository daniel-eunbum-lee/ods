function indices = transientDisplayIndices(nSamples, eventList, maxPoints)
%TRANSIENTDISPLAYINDICES Every k-th sample (k = ceil(nSamples / maxPoints)) plus the event samples, 1-based.
%   indices = ods.transientDisplayIndices(nSamples, res.events, maxPoints)   % eventList: struct array with field sampleIndex
%   For the viewer and the time-history CSV only: no anti-alias filter, so it shows the samples,
%   not a resampling. The same rule as Python's ods.transient.transient_display_indices.
    if maxPoints < 2
        error('ods:transientDisplayIndices', 'maxPoints must be >= 2, got %g', maxPoints);
    end
    decimationStep = max(1, ceil(nSamples / maxPoints));
    eventSamples = zeros(1, 0);
    if ~isempty(eventList), eventSamples = [eventList.sampleIndex]; end
    indices = unique([1:decimationStep:nSamples, eventSamples]);
end
