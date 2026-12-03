function [acc, dsp] = integrateAccel(x, fs, hp, lp, units, nBaseline)
%INTEGRATEACCEL Filtered acceleration (input units) and displacement (mm) of N x k acceleration x.
%   [acc, dsp] = ods.integrateAccel(x, fs, hp, lp, units, nBaseline)
%     hp, lp     : filter corners, Hz (lp [] for none), see ods.transientFilter
%     units      : 'g' (converted with g0) or anything else for m/s^2
%     nBaseline  : > 0 subtracts each column's mean over its first nBaseline samples
%   Steps (the same as Python's ods.transient.integrate_and_filter): baseline, a raised-cosine
%   taper over 2 % at each end, zero padding to a power of two >= 2N so the circular FFT does
%   not wrap the response onto itself, then H(f) and, for displacement, division by -w^2.
    if nargin < 4, lp = []; end
    if nargin < 5 || isempty(units), units = 'g'; end
    if nargin < 6 || isempty(nBaseline), nBaseline = 0; end
    x = double(x);
    n = size(x, 1);
    nfft = 2 ^ ceil(log2(2 * n));
    H = ods.transientFilter(nfft, fs, hp, lp);
    w = 2 * pi * (0:nfft / 2)' * fs / nfft;
    if strcmpi(units, 'g'), toSi = ods.G0(); else, toSi = 1; end
    integ = zeros(size(w));
    integ(w > 0) = -toSi * 1e3 ./ w(w > 0) .^ 2;   % a -> x in mm, as ods.accelToDisplacement
    % Two-sided grids: bins 0..nfft/2, then nfft/2-1..1 again (real input, conjugate symmetric).
    Hf = [H; H(end - 1:-1:2)];
    If = [integ; integ(end - 1:-1:2)];
    win = taper(n);
    acc = zeros(size(x));
    dsp = zeros(size(x));
    chunk = 16;   % channels per FFT batch: bounds the padded work arrays
    for j = 1:chunk:size(x, 2)
        cols = j:min(j + chunk - 1, size(x, 2));
        blk = x(:, cols);
        if nBaseline > 0
            blk = blk - mean(blk(1:nBaseline, :), 1);
        end
        X = fft(blk .* win, nfft) .* Hf;
        a = real(ifft(X));
        d = real(ifft(X .* If));
        acc(:, cols) = a(1:n, :);
        dsp(:, cols) = d(1:n, :);
    end
end

function w = taper(n)
% Raised-cosine (Tukey) taper: m = round(0.02 n) samples rise 0 -> 1 at each end.
    w = ones(n, 1);
    m = floor(0.02 * n + 0.5);
    if m > 0
        ramp = 0.5 * (1 - cos(pi * ((0:m - 1)' + 0.5) / m));
        w(1:m) = ramp;
        w(n - m + 1:n) = flipud(ramp);
    end
end
