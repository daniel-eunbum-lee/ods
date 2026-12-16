function peakList = findPeaks(f, T, coh, bandHz, prominenceDb, minCoh, minSpacingHz, channelPower)
%FINDPEAKS Pick ODS frequencies from the channel-norm of the absolute transmissibility.
%   peakList = ods.findPeaks(f, T, coh, bandHz, prominenceDb, minCoh, minSpacingHz, channelPower)
%     T, coh       : nf x k (response channels only)
%     bandHz       : [min max] Hz; peaks outside it are dropped
%     channelPower : optional nf x k per-channel power replacing |T|^2 in the indicator and the
%                    coherence weights (field data passes the response ASDs); MPC still uses T
%   Returns a struct array with fields binIndex (1-based bin), f (Hz), indicatorDb, cohWeighted
%   (|T|^2-weighted coherence) and mpc. Through 0.7.x each peak also carries the old field names
%   index and coh with the same values; they go in 0.8.0.
%
%   Absolute T is used deliberately: above an isolation frequency the unit is nearly
%   still, so T - 1 sits at a flat ~-1 floor that buries elastic resonances. The
%   coherence gate is weighted by |T|^2 ("are the channels carrying this shape
%   trustworthy?"); a plain mean is dragged down by quiet noise-floor channels.
%
%   The peak search reproduces scipy.signal.find_peaks(x, distance=..., prominence=...)
%   without the Signal Processing Toolbox: local maxima (plateau midpoints), then the
%   distance filter (highest first), then prominence. The only possible difference is
%   the order of two peaks with bit-identical heights inside the distance window (scipy
%   sorts them unstably), which does not occur with measured spectra.

    if nargin < 5, prominenceDb = 3; end
    if nargin < 6, minCoh = 0.5; end
    if nargin < 7 || isempty(minSpacingHz), minSpacingHz = 3; end

    if nargin < 8 || isempty(channelPower)
        channelPower = abs(T) .^ 2;
    end
    indicatorDb = 20 * log10(max(sqrt(sum(channelPower, 2)), 1e-12));
    inBand = f >= bandHz(1) & f <= bandHz(2);
    % Search the whole curve and keep in-band peaks afterwards (the inBand test below).
    % Masking out-of-band bins to -Inf would turn a band edge on a falling/rising slope
    % into a fake local maximum with infinite prominence.
    x = indicatorDb;
    binSpacingHz = f(2) - f(1);
    minDistanceBins = max(1, round(minSpacingHz / binSpacingHz));

    peakBins = localMaxima(x);
    peakBins = selectByDistance(x, peakBins, minDistanceBins);
    peakBins = peakBins(prominences(x, peakBins) >= prominenceDb);

    weightedCoh = sum(channelPower .* coh, 2) ./ max(sum(channelPower, 2), 1e-30);
    peakList = struct('binIndex', {}, 'f', {}, 'indicatorDb', {}, 'cohWeighted', {}, 'mpc', {});
    for binIndex = peakBins(:)'
        if inBand(binIndex) && weightedCoh(binIndex) >= minCoh
            peakList(end + 1) = struct('binIndex', binIndex, 'f', f(binIndex), 'indicatorDb', indicatorDb(binIndex), ...
                'cohWeighted', weightedCoh(binIndex), 'mpc', ods.mpc(T(binIndex, :))); %#ok<AGROW>
        end
    end
    peakList = ods.withOldFields(peakList, {'index', 'binIndex'; 'coh', 'cohWeighted'});   % old names, through 0.7.x
end

function pk = localMaxima(x)
% Indices of local maxima; flat tops report their (floor) midpoint, as scipy does.
    n = numel(x);
    pk = zeros(0, 1);
    i = 2;
    while i < n
        if x(i - 1) < x(i)
            ahead = i + 1;
            while ahead < n && x(ahead) == x(i)
                ahead = ahead + 1;
            end
            if x(ahead) < x(i)
                left = i - 1;      % 0-based arithmetic below to match scipy's midpoint
                right = ahead - 2;
                pk(end + 1, 1) = floor((left + right) / 2) + 1; %#ok<AGROW>
                i = ahead;
            end
        end
        i = i + 1;
    end
end

function keep = selectByDistance(x, pk, minDistanceBins)
% Remove peaks closer than minDistanceBins samples to a higher peak (higher peaks win).
    n = numel(pk);
    keepMask = true(n, 1);
    [~, order] = sort(x(pk), 'ascend');
    for j = order(end:-1:1)'
        if ~keepMask(j), continue; end
        k = j - 1;
        while k >= 1 && pk(j) - pk(k) < minDistanceBins
            keepMask(k) = false;
            k = k - 1;
        end
        k = j + 1;
        while k <= n && pk(k) - pk(j) < minDistanceBins
            keepMask(k) = false;
            k = k + 1;
        end
    end
    keep = pk(keepMask);
end

function prom = prominences(x, pk)
% Topographic prominence with an unbounded window (scipy wlen=None).
    n = numel(x);
    prom = zeros(size(pk));
    for m = 1:numel(pk)
        p = pk(m);
        leftMin = x(p);
        i = p;
        while i >= 1 && x(i) <= x(p)
            leftMin = min(leftMin, x(i));
            i = i - 1;
        end
        rightMin = x(p);
        i = p;
        while i <= n && x(i) <= x(p)
            rightMin = min(rightMin, x(i));
            i = i + 1;
        end
        prom(m) = x(p) - max(leftMin, rightMin);
    end
end
