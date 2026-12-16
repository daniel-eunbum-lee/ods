function res = runTransient(test, opts)
%RUNTRANSIENT Time-domain ODS of a shock or other transient (twin of Python's run_transient).
%   res = ods.runTransient(test)
%   res = ods.runTransient(test, opts) with optional fields
%     startS, endS window, s on the record's time axis (default: the whole record)
%     highpassHz   high-pass corner, Hz (5): about 1/4 of the lowest mode of interest
%     lowpassHz    low-pass corner, Hz ([]: none)
%     baselineS    offset-removal span at the window start, s (default 5 % of the window; 0: none)
%     nEvents      instants of largest deflection to report (5)
%     minSpacingS  minimum time between events, s (0.01)
%     svd          remove spatially incoherent noise with a truncated SVD (true)
%     svdRank      directions the SVD keeps ([]: automatic, see ods.svdProjector)
%   The old option names t0, t1, hp, lp, baseline and minSpacing still work through 0.7.x with a
%   warning (ods:deprecated:<old>); giving an old and its new name together is an error.
%
%   Fields of res: test, t (N x 1, s), windowS [start end], highpassHz, lowpassHz, baselineS
%   (s used), acc and dispMm (filtered acceleration in test units and displacement in mm,
%   N x nch, absolute), accRel, dispRelMm, accElastic, dispElasticMm (relative to the table /
%   rigid body removed; [] for field data), tableAcc, tableDispMm (N x 1, gain-corrected average
%   of the controls along e), rigidProjector (nresp x nresp), events (struct array: sampleIndex
%   (1-based, in the window), t, normMm, channel), minSpacingS and eventView ('elastic' with a
%   control, else 'absolute'). SVD fields: svdApplied, svdRank, svdRankAuto, svdNDirections,
%   svdSingularValues (of the event-view acceleration), svdNoise (nresp x nresp N:
%   clean(:, resp) = raw(:, resp) - raw(:, resp) * N in every view; computed even with svd false),
%   eventsRaw and eventsSvd (the events without and with the cleaning), accRaw and dispRawMm (the
%   absolute arrays before the cleaning; [] with svd false). See docs/method.md section 8.
%   Through 0.7.x res also carries the old field names (window, hp, lp, baseline, disp, dispRel,
%   accEl, dispEl, tableDisp, rigidR, minSpacing, svd, svdDirs, svdS, dispRaw) and each event
%   the old name index, with the same values; they go in 0.8.0.
    if nargin < 2, opts = struct(); end
    opts = ods.renameOptions(opts, {'t0', 'startS'; 't1', 'endS'; 'hp', 'highpassHz'; 'lp', 'lowpassHz'; ...
        'baseline', 'baselineS'; 'minSpacing', 'minSpacingS'}, 'ods.runTransient');
    % Old field names, kept beside the new ones through 0.7.x (issue #35)
    oldFields = {'window', 'windowS'; 'hp', 'highpassHz'; 'lp', 'lowpassHz'; 'baseline', 'baselineS'; 'disp', 'dispMm'; ...
        'dispRel', 'dispRelMm'; 'accEl', 'accElastic'; 'dispEl', 'dispElasticMm'; 'tableDisp', 'tableDispMm'; ...
        'rigidR', 'rigidProjector'; 'minSpacing', 'minSpacingS'; 'svd', 'svdApplied'; 'svdDirs', 'svdNDirections'; ...
        'svdS', 'svdSingularValues'; 'dispRaw', 'dispRawMm'};
    fs = test.fs;
    highpassHz = getOpt(opts, 'highpassHz', 5);
    lowpassHz = getOpt(opts, 'lowpassHz', []);
    nEvents = getOpt(opts, 'nEvents', 5);
    minSpacingS = getOpt(opts, 'minSpacingS', 0.01);
    doSvd = getOpt(opts, 'svd', true);
    svdRank = getOpt(opts, 'svdRank', []);
    if ~(isscalar(highpassHz) && isfinite(highpassHz) && highpassHz > 0 && highpassHz < fs / 2)
        error('ods:runTransient', 'highpassHz must be a high-pass corner between 0 and fs/2 = %g Hz, got %g', fs / 2, highpassHz);
    end
    if ~isempty(lowpassHz) && ~(isscalar(lowpassHz) && isfinite(lowpassHz) && lowpassHz > highpassHz && lowpassHz < fs / 2)
        error('ods:runTransient', 'lowpassHz must lie between highpassHz = %g Hz and fs/2 = %g Hz, got %g', highpassHz, fs / 2, lowpassHz);
    end
    if ~(isscalar(nEvents) && isfinite(nEvents) && nEvents >= 0 && nEvents == round(nEvents))
        error('ods:runTransient', 'nEvents must be a non-negative integer');
    end
    if ~(isscalar(minSpacingS) && isfinite(minSpacingS) && minSpacingS >= 0)
        error('ods:runTransient', 'minSpacingS must be >= 0 s');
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
    if ~isfield(test, 'excitationAxis') && isfield(test, 'excitation')   % a test struct built by hand before 0.7
        warning('ods:deprecated:excitation', 'test.excitation is deprecated and will be removed in 0.8.0; use test.excitationAxis');
        test.excitationAxis = test.excitation;
    end
    test.controls = reshape(test.controls, 1, []);

    nRecordSamples = size(test.data, 1);
    recordS = nRecordSamples / fs;
    startS = getOpt(opts, 'startS', 0);
    endS = getOpt(opts, 'endS', recordS);
    if ~(isfinite(startS) && isfinite(endS) && startS >= 0 && startS < endS && endS <= recordS + 0.5 / fs)
        error('ods:runTransient', 'Window must satisfy 0 <= startS < endS <= %g s (record length), got startS=%g, endS=%g', recordS, startS, endS);
    end
    startSample = floor(startS * fs + 0.5);            % 0-based first sample, as in Python
    endSample = min(nRecordSamples, floor(endS * fs + 0.5)); % exclusive end
    nSamples = endSample - startSample;
    if nSamples < 64
        error('ods:runTransient', 'Window holds %d samples; at least 64 are needed', nSamples);
    end
    nch = size(test.data, 2);
    needBytes = 13 * nSamples * nch * 8;  % peak use: the six results, the raw copies for the viewer, and the unchunked copies made on the way
    maxBytes = 8 * 2^30;      % the same limit as Python (ods.io.MAX_TIME_DATA_BYTES)
    if needBytes > maxBytes
        error('ods:runTransient', ['Window would need %.3g GiB of memory, above the %.3g GiB limit; ' ...
            'choose a shorter window (startS/endS)'], needBytes / 2^30, maxBytes / 2^30);
    end
    if highpassHz * nSamples / fs < 2
        % Fewer than two high-pass periods in the window: the corner falls at or below the first
        % FFT bins, so the high-pass mostly removes the mean (as Python's run_transient warns).
        warning('ods:runTransient:shortWindow', ['The window (%g s) is shorter than 2/hp = %g s, so the %g Hz ' ...
            'high-pass cannot act as designed and the displacement depends on the window length; ' ...
            'use a longer window or a higher high-pass corner'], nSamples / fs, 2 / highpassHz, highpassHz);
    end
    baselineS = getOpt(opts, 'baselineS', 0.05 * nSamples / fs);
    if ~(isfinite(baselineS) && baselineS >= 0 && baselineS <= nSamples / fs)
        error('ods:runTransient', 'baselineS must be between 0 and the window length %g s, got %g', nSamples / fs, baselineS);
    end
    nBaselineSamples = floor(baselineS * fs + 0.5);
    if baselineS > 0, nBaselineSamples = max(1, nBaselineSamples); end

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
        gains = test.channelDirs(test.controls, :) * test.excitationAxis(:);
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

    [acc, dispMm] = ods.filterAndIntegrate(test.data(startSample + 1:endSample, :), fs, highpassHz, lowpassHz, test.units, nBaselineSamples);
    resp = test.responses;
    minSpacingSamples = floor(minSpacingS * fs + 0.5);

    res.test = test;
    res.t = (startSample + (0:nSamples - 1)') / fs;
    res.windowS = [startSample endSample] / fs;
    res.highpassHz = highpassHz;
    res.lowpassHz = lowpassHz;
    res.baselineS = nBaselineSamples / fs;
    res.acc = acc;
    res.dispMm = dispMm;
    res.minSpacingS = minSpacingS;
    if ~hasControl
        res.accRel = []; res.dispRelMm = []; res.accElastic = []; res.dispElasticMm = [];
        res.tableAcc = []; res.tableDispMm = []; res.rigidProjector = [];
        res = applySvdCleaning(res, acc, eye(numel(resp)), resp, dispMm, res.t, nEvents, minSpacingSamples, doSvd, svdRank, ...
            {'acc', 'dispMm'});
        res.eventView = 'absolute';
        res = ods.withOldFields(res, oldFields);
        return
    end
    % Table acceleration along e: each control reads g_c = d_c . e of it, so divide by g_c and
    % average. (The controller's "max" scheme combines spectra; in time an average is the estimate.)
    res.tableAcc = mean(acc(:, test.controls) ./ gains(:)', 2);
    res.tableDispMm = mean(dispMm(:, test.controls) ./ gains(:)', 2);
    tableProjection = (test.channelDirs * test.excitationAxis(:))';   % 1 x nch, d . e
    res.accRel = acc - res.tableAcc * tableProjection;
    res.dispRelMm = dispMm - res.tableDispMm * tableProjection;
    [~, loc] = ismember(test.channelNodes(resp), test.nodeIds);
    R = ods.rigidBodyProjector(test.nodeXyz(loc, :), test.channelDirs(resp, :));
    res.accElastic = zeros(size(acc));
    res.dispElasticMm = zeros(size(dispMm));
    res.accElastic(:, resp) = res.accRel(:, resp) * R.';
    res.dispElasticMm(:, resp) = res.dispRelMm(:, resp) * R.';
    res.rigidProjector = R;
    % The subspace comes from the elastic acceleration (broadband sensor noise spreads over every
    % direction there); R - P removes the same part from the absolute, relative and elastic views.
    res = applySvdCleaning(res, res.accElastic, R, resp, res.dispElasticMm, res.t, nEvents, minSpacingSamples, doSvd, svdRank, ...
        {'acc', 'dispMm', 'accRel', 'dispRelMm', 'accElastic', 'dispElasticMm'});
    res.eventView = 'elastic';
    res = ods.withOldFields(res, oldFields);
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
    res.svdApplied = doSvd;
    res.svdRank = rankUsed;
    res.svdRankAuto = rankAuto;
    res.svdNDirections = nDirections;
    res.svdSingularValues = singularValues;
    res.svdNoise = N;
    res.eventsRaw = pickEvents(dispEventView, resp, t, nEvents, minSpacingSamples);
    clean = dispEventView;
    clean(:, resp) = dispEventView(:, resp) - dispEventView(:, resp) * N;
    res.eventsSvd = pickEvents(clean, resp, t, nEvents, minSpacingSamples);
    if doSvd
        res.accRaw = res.acc;
        res.dispRawMm = res.dispMm;
        for k = 1:numel(fields)
            viewArray = res.(fields{k});
            viewArray(:, resp) = viewArray(:, resp) - viewArray(:, resp) * N;
            res.(fields{k}) = viewArray;
        end
        res.events = res.eventsSvd;
    else
        res.accRaw = [];
        res.dispRawMm = [];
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
    ev = struct('sampleIndex', {}, 't', {}, 'normMm', {}, 'channel', {});
    for sample = eventSamples
        [~, j] = max(abs(dispResponses(sample, :)));
        ev(end + 1) = struct('sampleIndex', sample, 't', t(sample), 'normMm', normMm(sample), 'channel', resp(j)); %#ok<AGROW>
    end
    ev = ods.withOldFields(ev, {'index', 'sampleIndex'});   % old name, through 0.7.x (issue #35)
end

function v = getOpt(opts, name, default)
    if isfield(opts, name) && ~isempty(opts.(name))
        v = opts.(name);
    else
        v = default;
    end
end
