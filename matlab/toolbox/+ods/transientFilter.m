function H = transientFilter(nfft, fs, highpassHz, lowpassHz, order)
%TRANSIENTFILTER Zero-phase gain H(f) on the one-sided FFT grid f = (0:nfft/2)' * fs / nfft.
%   H = ods.transientFilter(nfft, fs, highpassHz)              % high-pass only
%   H = ods.transientFilter(nfft, fs, highpassHz, lowpassHz)   % band-pass ([] lowpassHz: none)
%   H = 1/sqrt(1 + (fh/f)^(2n)) * 1/sqrt(1 + (f/fl)^(2n)) with fh = highpassHz, fl = lowpassHz, n = order (default 4): the magnitude
%   of an n-th order Butterworth high-pass (and low-pass), applied as a real gain so no channel
%   is delayed. H(0) = 0, so the mean is removed and the 1/w^2 integration never divides by 0.
%   The same as Python's ods.transient.transient_filter.
    if nargin < 4, lowpassHz = []; end
    if nargin < 5 || isempty(order), order = 4; end
    f = (0:nfft / 2)' * fs / nfft;
    H = zeros(size(f));
    positiveBins = f > 0;
    H(positiveBins) = 1 ./ sqrt(1 + (highpassHz ./ f(positiveBins)) .^ (2 * order));
    if ~isempty(lowpassHz)
        H = H ./ sqrt(1 + (f / lowpassHz) .^ (2 * order));
    end
end
