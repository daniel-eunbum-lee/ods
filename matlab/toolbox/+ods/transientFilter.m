function H = transientFilter(nfft, fs, hp, lp, order)
%TRANSIENTFILTER Zero-phase gain H(f) on the one-sided FFT grid f = (0:nfft/2)' * fs / nfft.
%   H = ods.transientFilter(nfft, fs, hp)          % high-pass only
%   H = ods.transientFilter(nfft, fs, hp, lp)      % band-pass ([] lp: none)
%   H = 1/sqrt(1 + (hp/f)^(2n)) * 1/sqrt(1 + (f/lp)^(2n)), n = order (default 4): the magnitude
%   of an n-th order Butterworth high-pass (and low-pass), applied as a real gain so no channel
%   is delayed. H(0) = 0, so the mean is removed and the 1/w^2 integration never divides by 0.
%   The same as Python's ods.transient.transient_filter.
    if nargin < 4, lp = []; end
    if nargin < 5 || isempty(order), order = 4; end
    f = (0:nfft / 2)' * fs / nfft;
    H = zeros(size(f));
    pos = f > 0;
    H(pos) = 1 ./ sqrt(1 + (hp ./ f(pos)) .^ (2 * order));
    if ~isempty(lp)
        H = H ./ sqrt(1 + (f / lp) .^ (2 * order));
    end
end
