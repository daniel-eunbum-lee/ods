function spectra = computeSpectra(data, reference, fs, nfft, overlap)
%COMPUTESPECTRA Welch ASDs, H1 transmissibility and coherence vs. a reference channel.
%   spectra = ods.computeSpectra(data, reference, fs, nfft, overlap)
%     data      : N x nch acceleration time histories (one synchronized run)
%     reference : 1-based column of the input channel b: the phase-reference control (table)
%                 accelerometer for a shaker test, the reference sensor for field data
%     overlap   : fraction, default 0.5
%
%   Returned fields: f (nf x 1, Hz), T (nf x nch complex, H1 = G_bx / G_bb),
%   coh (nf x nch), Gbb (nf x 1, units^2/Hz), Gxx (nf x nch), nfft, nAvg.
%
%   Written without the Signal Processing Toolbox and matched to scipy.signal.csd /
%   welch (periodic Hann, per-segment mean removal, density scaling, one-sided
%   doubling, mean averaging) so the Python and MATLAB versions agree to round-off.
%   H1 is unbiased by noise on the responses and biased low only by noise on the
%   control; coherence flags noise, nonlinearity and leakage.

    if nargin < 5, overlap = 0.5; end
    if overlap < 0 || overlap >= 1
        error('ods:computeSpectra', 'overlap must be in [0, 1)');
    end
    [nSamples, nch] = size(data);
    if nSamples < nfft
        error('ods:computeSpectra', 'Record (%d samples) shorter than nfft (%d); lower the resolution', nSamples, nfft);
    end
    noverlap = floor(nfft * overlap);
    hopSamples = nfft - noverlap;
    nAvg = floor((nSamples - noverlap) / hopSamples);

    w = 0.5 - 0.5 * cos(2 * pi * (0:nfft - 1)' / nfft);   % periodic Hann (scipy 'hann')
    nf = floor(nfft / 2) + 1;
    Sbx = zeros(nf, nch);
    Sxx = zeros(nf, nch);
    for segment = 1:nAvg
        seg = data((segment - 1) * hopSamples + (1:nfft), :);
        seg = seg - mean(seg, 1);                          % detrend='constant'
        X = fft(seg .* w);
        X = X(1:nf, :);
        Sbx = Sbx + conj(X(:, reference)) .* X;              % E[conj(B) X] = G_bx
        Sxx = Sxx + abs(X) .^ 2;
    end
    scale = 1 / (fs * sum(w .^ 2));
    Gbx = Sbx / nAvg * scale;
    Gxx = Sxx / nAvg * scale;
    % One-sided: double everything except DC and (for even nfft) Nyquist.
    if mod(nfft, 2) == 0
        oneSidedBins = 2:nf - 1;
    else
        oneSidedBins = 2:nf;
    end
    Gbx(oneSidedBins, :) = 2 * Gbx(oneSidedBins, :);
    Gxx(oneSidedBins, :) = 2 * Gxx(oneSidedBins, :);
    Gbb = Gxx(:, reference);

    T = Gbx ./ Gbb;
    coh = abs(Gbx) .^ 2 ./ (Gbb .* Gxx);
    T(~isfinite(T)) = 0;
    coh(~isfinite(coh)) = 0;
    coh = min(max(coh, 0), 1);

    spectra.f = (0:nf - 1)' * fs / nfft;
    spectra.T = T;
    spectra.coh = coh;
    spectra.Gbb = Gbb;
    spectra.Gxx = Gxx;
    spectra.nfft = nfft;
    spectra.nAvg = nAvg;
end
