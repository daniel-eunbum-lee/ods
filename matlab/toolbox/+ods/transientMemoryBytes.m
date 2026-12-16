function bytes = transientMemoryBytes(nSamples, nChannels)
%TRANSIENTMEMORYBYTES Estimated peak memory of ods.runTransient for a window, bytes.
%   bytes = ods.transientMemoryBytes(nSamples, nChannels)
%   Inputs:      nSamples, nChannels  window size: samples and channels (controls included), each >= 1
%   Outputs:     bytes                estimate; ods.runTransient refuses the window above 8 GiB
%   Errors:      ods:transientMemoryBytes if either size is not a positive integer
%   Side effects: none
%   Example:     ods.transientMemoryBytes(100000, 64)   % 614400000 = 12 x 100000 x 64 x 8
%   Assumptions: the larger of two stages. After filtering: twelve N x nch double arrays (the six
%   views, the two raw copies kept for the viewer, and the copies and products made on the way).
%   During filtering: four of them plus the padded FFT work arrays of one channel batch, taken as
%   64 bytes per padded point for each of up to 8 channels. Python's
%   ods.transient.transient_memory_bytes is the same formula, so both languages accept the same
%   windows (issue #41). The coefficients are empirical: they cover, with at least 15 % margin, the
%   peak measured in Python and in this code run on GNU Octave, from 2 to 109 channels, with the
%   padding at its smallest (nfft = 2N) and largest (nfft ~ 4N). Real MATLAB was not measured.
    if ~(isPositiveInteger(nSamples) && isPositiveInteger(nChannels))
        error('ods:transientMemoryBytes', 'nSamples and nChannels must be positive integers');
    end
    nSamples = double(nSamples);           % an integer class (int32, ...) would saturate the products
    nChannels = double(nChannels);
    nfft = 2 ^ ceil(log2(2 * nSamples));   % as in ods.filterAndIntegrate
    windowBytes = nSamples * nChannels * 8;
    bytes = max(12 * windowBytes, 4 * windowBytes + 64 * nfft * min(nChannels, 8));
end

function ok = isPositiveInteger(value)
    ok = isnumeric(value) && isscalar(value) && isreal(value) && isfinite(value) && value >= 1 && value == round(value);
end
