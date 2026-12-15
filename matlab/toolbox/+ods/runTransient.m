function res = runTransient(test, opts)
%RUNTRANSIENT Time-domain ODS of a shock or other transient (twin of Python's run_transient).
%   res = ods.runTransient(test)
%   res = ods.runTransient(test, opts) with optional fields
%     t0, t1     window, s on the record's time axis (default: the whole record)
%     hp         high-pass corner, Hz (5): about 1/4 of the lowest mode of interest
%     lp         low-pass corner, Hz ([]: none)
%     baseline   offset-removal span at the window start, s (default 5 % of the window; 0: none)
%     nEvents    instants of largest deflection to report (5)
%     minSpacing minimum time between events, s (0.01)
%     svd        remove spatially incoherent noise with a truncated SVD (true)
%     svdRank    directions the SVD keeps ([]: automatic, see ods.svdProjector)
%
%   Fields of res: test, t (N x 1, s), window [t0 t1], hp, lp, baseline (s used), acc and disp
%   (filtered acceleration in test units and displacement in mm, N x nch, absolute), accRel,
%   dispRel, accEl, dispEl (relative to the table / rigid body removed; [] for field data),
%   tableAcc, tableDisp (N x 1, gain-corrected average of the controls along e), rigidR,
%   events (struct array: index (1-based, in the window), t, normMm, channel), minSpacing and
%   eventView ('elastic' with a control, else 'absolute'). SVD fields: svd, svdRank, svdRankAuto,
%   svdDirs, svdS (singular values of the event-view acceleration), svdNoise (nresp x nresp N:
%   clean(:, resp) = raw(:, resp) - raw(:, resp) * N in every view; computed even with svd false),
%   eventsRaw and eventsSvd (the events without and with the cleaning), accRaw and dispRaw (the
%   absolute arrays before the cleaning; [] with svd false). See docs/method.md section 8.
    if nargin < 2, opts = struct(); end
    fs = test.fs;
    hp = getOpt(opts, 'hp', 5);
    lp = getOpt(opts, 'lp', []);
    nEvents = getOpt(opts, 'nEvents', 5);
    minSpacing = getOpt(opts, 'minSpacing', 0.01);
    doSvd = getOpt(opts, 'svd', true);
    svdRank = getOpt(opts, 'svdRank', []);
    if ~(isscalar(hp) && isfinite(hp) && hp > 0 && hp < fs / 2)
        error('ods:runTransient', 'hp must be a high-pass corner between 0 and fs/2 = %g Hz, got %g', fs / 2, hp);
    end
    if ~isempty(lp) && ~(isscalar(lp) && isfinite(lp) && lp > hp && lp < fs / 2)
        error('ods:runTransient', 'lp must lie between hp = %g Hz and fs/2 = %g Hz, got %g', hp, fs / 2, lp);
    end
    if ~(isscalar(nEvents) && isfinite(nEvents) && nEvents >= 0 && nEvents == round(nEvents))
        error('ods:runTransient', 'nEvents must be a non-negative integer');
    end
    if ~(isscalar(minSpacing) && isfinite(minSpacing) && minSpacing >= 0)
        error('ods:runTransient', 'minSpacing must be >= 0 s');
    end
    if ~(isscalar(doSvd) && (islogical(doSvd) || (isnumeric(doSvd) && any(doSvd == [0 1]))))
        error('ods:runTransient', 'svd must be true or false');
    end
    doSvd = logical(doSvd);
    if ~isempty(svdRank) && ~(isscalar(svdRank) && isnumeric(svdRank) && isfinite(svdRank) && svdRank >= 1 && svdRank == round(svdRank))
        error('ods:runTransient', 'svdRank must be a positive integer or [] (automatic)');
    end

    if ~isfield(test, 'reference') || isempty(test.reference), test.reference = test.control; end   % hand-built struct
    if ~isfield(test, 'controls'), test.controls = test.control; end
    test.controls = reshape(test.controls, 1, []);

    nRecordSamples = size(test.data, 1);
    recordS = nRecordSamples / fs;
    t0 = getOpt(opts, 't0', 0);
    t1 = getOpt(opts, 't1', recordS);
    if ~(isfinite(t0) && isfinite(t1) && t0 >= 0 && t0 < t1 && t1 <= recordS + 0.5 / fs)
        error('ods:runTransient', 'Window must satisfy 0 <= t0 < t1 <= %g s (record length), got t0=%g, t1=%g', recordS, t0, t1);
    end
    startSample = floor(t0 * fs + 0.5);            % 0-based first sample, as in Python
    endSample = min(nRecordSamples, floor(t1 * fs + 0.5)); % exclusive end
    nSamples = endSample - startSample;
    if nSamples < 64
        error('ods:runTransient', 'Window holds %d samples; at least 64 are needed', nSamples);
    end
    nch = size(test.data, 2);
    needBytes = 13 * nSamples * nch * 8;  % peak use: the six results, the raw copies for the viewer, and the unchunked copies made on the way
    maxBytes = 8 * 2^30;      % the same limit as Python (ods.io.MAX_TIME_DATA_BYTES)
    if needBytes > maxBytes
        error('ods:runTransient', ['Window would need %.3g GiB of memory, above the %.3g GiB limit; ' ...
            'choose a shorter window (t0/t1)'], needBytes / 2^30, maxBytes / 2^30);
    end
    if hp * nSamples / fs < 2
        % Fewer than two high-pass periods in the window: the corner falls at or below the first
        % FFT bins, so the high-pass mostly removes the mean (as Python's run_transient warns).
        warning('ods:runTransient:shortWindow', ['The window (%g s) is shorter than 2/hp = %g s, so the %g Hz ' ...
            'high-pass cannot act as designed and the displacement depends on the window length; ' ...
            'use a longer window or a higher hp'], nSamples / fs, 2 / hp, hp);
    end
    baseline = getOpt(opts, 'baseline', 0.05 * nSamples / fs);
    if ~(isfinite(baseline) && baseline >= 0 && baseline <= nSamples / fs)
        error('ods:runTransient', 'baseline must be between 0 and the window length %g s, got %g', nSamples / fs, baseline);
    end
    nBaselineSamples = floor(baseline * fs + 0.5);
    if baseline > 0, nBaselineSamples = max(1, nBaselineSamples); end

    hasControl = ~isempty(test.control);
    if hasControl, referenceColumns = test.controls; else, referenceColumns = test.reference; end
    for c = referenceColumns   % same checks as ods.runPipeline
        if ~(std(test.data(:, c)) > 0)
            if hasControl, role = 'Control'; else, role = 'Reference'; end
            error('ods:runTransient', '%s channel ''%s'' is constant (or not finite): no reference signal', ...
                role, test.channelNames{c});
        end
    end
    if hasControl
        gains = test.channelDirs(test.controls, :) * test.excitation(:);
        for j = 1:numel(gains)
            if abs(gains(j)) < 0.5
                name = 'Control';
                if numel(gains) > 1, name = sprintf('Control ''%s''', test.channelNames{test.controls(j)}); end
                error('ods:runTransient', ['%s direction is %.0f deg from the excitation axis; ' ...
                    'check its direction in channels.csv and excitation_axis in test.json'], ...
                    name, acosd(min(1, abs(gains(j)))));
            end
        end
    end

    [acc, dispMm] = ods.integrateAccel(test.data(startSample + 1:endSample, :), fs, hp, lp, test.units, nBaselineSamples);
    resp = test.responses;
    minSpacingSamples = floor(minSpacing * fs + 0.5);

    res.test = test;
    res.t = (startSample + (0:nSamples - 1)') / fs;
    res.window = [startSample endSample] / fs;
    res.hp = hp;
    res.lp = lp;
    res.baseline = nBaselineSamples / fs;
    res.acc = acc;
    res.disp = dispMm;
    res.minSpacing = minSpacing;
    if ~hasControl
        res.accRel = []; res.dispRel = []; res.accEl = []; res.dispEl = [];
        res.tableAcc = []; res.tableDisp = []; res.rigidR = [];
        res = applySvdCleaning(res, acc, eye(numel(resp)), resp, dispMm, res.t, nEvents, minSpacingSamples, doSvd, svdRank, ...
            {'acc', 'disp'});
        res.eventView = 'absolute';
        return
    end
    % Table acceleration along e: each control reads g_c = d_c . e of it, so divide by g_c and
    % average. (The controller's "max" scheme combines spectra; in time an average is the estimate.)
    res.tableAcc = mean(acc(:, test.controls) ./ gains(:)', 2);
    res.tableDisp = mean(dispMm(:, test.controls) ./ gains(:)', 2);
    tableProjection = (test.channelDirs * test.excitation(:))';   % 1 x nch, d . e
    res.accRel = acc - res.tableAcc * tableProjection;
    res.dispRel = dispMm - res.tableDisp * tableProjection;
    [~, loc] = ismember(test.channelNodes(resp), test.nodeIds);
    R = ods.rigidBodyProjector(test.nodeXyz(loc, :), test.channelDirs(resp, :));
    res.accEl = zeros(size(acc));
    res.dispEl = zeros(size(dispMm));
    res.accEl(:, resp) = res.accRel(:, resp) * R.';
    res.dispEl(:, resp) = res.dispRel(:, resp) * R.';
    res.rigidR = R;
    % The subspace comes from the elastic acceleration (broadband sensor noise spreads over every
    % direction there); R - P removes the same part from the absolute, relative and elastic views.
    res = applySvdCleaning(res, res.accEl, R, resp, res.dispEl, res.t, nEvents, minSpacingSamples, doSvd, svdRank, ...
        {'acc', 'disp', 'accRel', 'dispRel', 'accEl', 'dispEl'});
    res.eventView = 'elastic';
end

function res = applySvdCleaning(res, x, viewProjector, resp, dispEventView, t, nEvents, minSpacingSamples, doSvd, svdRank, fields)
    % More than Python's _apply_svd_cleaning: this also does _svd_noise_matrix and _events_raw_and_clean.
    % Noise matrix viewProjector - P (viewProjector: R with a control, I without), events with and without the
    % cleaning, and (doSvd) the cleaning itself, in every view named in fields.
    % None of this issues warnings except the two below, but on Octave 11 something in it appears
    % to record an unprinted warning in lastwarn (not reproducible on Octave 7.3), which would hide
    % the caller's last warning (e.g. the short-window one). So lastwarn is restored before this
    % function's own warnings are issued, at its end.
    [lwMsg, lwId] = lastwarn();
    [P, singularValues, nDirections, rankUsed, rankAuto] = ods.svdProjector(x, svdRank, resp);
    warnId = '';
    if isempty(svdRank) && nDirections > 0 && rankUsed == 0
        % Nothing stands above the noise: P = 0 would wipe out all the elastic motion and leave
        % events picked from rounding residue. Keep every direction (as Python does).
        if doSvd, warnId = 'noStructure'; end
        P = viewProjector;
        rankUsed = nDirections;   % reports the data's directions; N = 0 either way
    elseif doSvd && isempty(svdRank) && nDirections > 0 && nDirections < 10
        warnId = 'fewDirections';
    end
    N = viewProjector - P;
    res.svd = doSvd;
    res.svdRank = rankUsed;
    res.svdRankAuto = rankAuto;
    res.svdDirs = nDirections;
    res.svdS = singularValues;
    res.svdNoise = N;
    res.eventsRaw = pickEvents(dispEventView, resp, t, nEvents, minSpacingSamples);
    clean = dispEventView;
    clean(:, resp) = dispEventView(:, resp) - dispEventView(:, resp) * N;
    res.eventsSvd = pickEvents(clean, resp, t, nEvents, minSpacingSamples);
    if doSvd
        res.accRaw = res.acc;
        res.dispRaw = res.disp;
        for k = 1:numel(fields)
            viewArray = res.(fields{k});
            viewArray(:, resp) = viewArray(:, resp) - viewArray(:, resp) * N;
            res.(fields{k}) = viewArray;
        end
        res.events = res.eventsSvd;
    else
        res.accRaw = [];
        res.dispRaw = [];
        res.events = res.eventsRaw;
    end
    lastwarn(lwMsg, lwId);
    switch warnId
        case 'noStructure'
            warning('ods:runTransient:noStructure', ['No channel direction stands above the noise level, so the SVD ' ...
                'leaves the data unchanged; check the window holds the event, or set svdRank']);
        case 'fewDirections'
            warning('ods:runTransient:fewDirections', ['Only %d independent channel directions: the automatic SVD ' ...
                'rank needs most of them to hold noise only and may be unreliable; set svdRank or turn the SVD off'], nDirections);
    end
end

function ev = pickEvents(dispEventView, resp, t, nEvents, minSpacingSamples)
    dispResponses = dispEventView(:, resp);
    normMm = sqrt(sum(dispResponses .^ 2, 2));
    eventSamples = ods.findEvents(normMm, nEvents, minSpacingSamples);
    ev = struct('index', {}, 't', {}, 'normMm', {}, 'channel', {});
    for sample = eventSamples
        [~, j] = max(abs(dispResponses(sample, :)));
        ev(end + 1) = struct('index', sample, 't', t(sample), 'normMm', normMm(sample), 'channel', resp(j)); %#ok<AGROW>
    end
end

function v = getOpt(opts, name, default)
    if isfield(opts, name) && ~isempty(opts.(name))
        v = opts.(name);
    else
        v = default;
    end
end
