function [acc, dispMm] = filterAndIntegrate(accel, fs, highpassHz, lowpassHz, units, nBaseline)
%FILTERANDINTEGRATE Filtered acceleration (input units) and displacement (mm) of N x k acceleration accel.
%   [acc, dispMm] = ods.filterAndIntegrate(accel, fs, highpassHz, lowpassHz, units, nBaseline)
%     highpassHz, lowpassHz : filter corners, Hz (lowpassHz [] for none), see ods.transientFilter
%     units                 : 'g' (converted with g0) or anything else for m/s^2
%     nBaseline             : > 0 subtracts each column's mean over its first nBaseline samples
%   Steps (the same as Python's ods.transient.filter_and_integrate): baseline, a raised-cosine
%   taper over 2 % at each end, zero padding to a power of two >= 2N so the circular FFT does
%   not wrap the response onto itself, then H(f) and, for displacement, division by -omega^2 (omega = 2 pi f).
    if nargin < 4, lowpassHz = []; end
    if nargin < 5 || isempty(units), units = 'g'; end
    if nargin < 6 || isempty(nBaseline), nBaseline = 0; end
    accel = double(accel);
    nSamples = size(accel, 1);
    nfft = 2 ^ ceil(log2(2 * nSamples));
    H = ods.transientFilter(nfft, fs, highpassHz, lowpassHz);
    omega = 2 * pi * (0:nfft / 2)' * fs / nfft;
    if strcmpi(units, 'g'), toSi = ods.G0(); else, toSi = 1; end
    accelToMm = zeros(size(omega));
    accelToMm(omega > 0) = -toSi * 1e3 ./ omega(omega > 0) .^ 2;   % a -> x in mm, as ods.accelToDisplacement
    % Two-sided grids: bins 0..nfft/2, then nfft/2-1..1 again (real input, conjugate symmetric).
    gainTwoSided = [H; H(end - 1:-1:2)];
    accelToMmTwoSided = [accelToMm; accelToMm(end - 1:-1:2)];
    taperWeights = taper(nSamples);
    acc = zeros(size(accel));
    dispMm = zeros(size(accel));
    % Channels per FFT batch: bounds the padded complex work arrays (nfft x chunk, two-sided, so twice
    % the size of Python's rfft ones: hence 8 here against Python's 16). See ods.transientMemoryBytes.
    chunk = 8;
    for firstColumn = 1:chunk:size(accel, 2)
        chunkColumns = firstColumn:min(firstColumn + chunk - 1, size(accel, 2));
        block = accel(:, chunkColumns);
        if nBaseline > 0
            block = block - mean(block(1:nBaseline, :), 1);
        end
        X = fft(block .* taperWeights, nfft);
        clear block
        X = X .* gainTwoSided;
        filtered = real(ifft(X));
        acc(:, chunkColumns) = filtered(1:nSamples, :);
        clear filtered
        X = X .* accelToMmTwoSided;
        filtered = real(ifft(X));
        dispMm(:, chunkColumns) = filtered(1:nSamples, :);
        clear filtered X
    end
end

function weights = taper(n)
% Raised-cosine (Tukey) taper: rampSamples = round(0.02 n) samples rise 0 -> 1 at each end.
    weights = ones(n, 1);
    rampSamples = floor(0.02 * n + 0.5);
    if rampSamples > 0
        ramp = 0.5 * (1 - cos(pi * ((0:rampSamples - 1)' + 0.5) / rampSamples));
        weights(1:rampSamples) = ramp;
        weights(n - rampSamples + 1:n) = flipud(ramp);
    end
end
