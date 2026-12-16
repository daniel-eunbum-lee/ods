function written = exportTransient(res, outDir, maxPoints)
%EXPORTTRANSIENT Write transient_results.mat + CSVs (same CSV layout as Python's export_transient).
%   written = ods.exportTransient(res, outDir)
%   written = ods.exportTransient(res, outDir, maxPoints)   % rows kept in the time-history CSV (4000)
%   transient_results.mat holds everything under the Python NPZ names (event_index is 1-based);
%   transient_events.csv lists every response channel at each event in each view;
%   transient_time_histories.csv is the event-view displacement, decimated as the viewer.
%   Through 0.7.x the MAT file also carries the old key names (hp, lp, baseline, t0, t1,
%   min_spacing, svd, svd_dirs, svd_s, rigid_R) with the same values; they go in 0.8.0.
    if nargin < 3 || isempty(maxPoints), maxPoints = 4000; end
    if ~exist(outDir, 'dir'), mkdir(outDir); end
    test = res.test;
    names = test.channelNames;
    resp = test.responses;
    hasControl = ~isempty(test.control);
    written = {};

    matVars = struct();
    matVars.t = res.t; matVars.acc = res.acc; matVars.disp_mm = res.dispMm;
    if hasControl
        matVars.acc_rel = res.accRel; matVars.disp_rel_mm = res.dispRelMm;
        matVars.acc_elastic = res.accElastic; matVars.disp_elastic_mm = res.dispElasticMm;
        matVars.table_acc = res.tableAcc; matVars.table_disp_mm = res.tableDispMm;
        matVars.rigid_projector = res.rigidProjector; matVars.control_channels = test.controls;
        matVars.rigid_R = res.rigidProjector;   % old key name, through 0.7.x (issue #35, D-19)
        matVars.reference_role = 'control';
    else
        matVars.reference_role = 'reference';
    end
    matVars.event_view = res.eventView;
    matVars.event_index = [res.events.sampleIndex];
    matVars.event_t = [res.events.t];
    matVars.event_norm_mm = [res.events.normMm];
    matVars.event_channel = [res.events.channel];
    matVars.highpass_hz = res.highpassHz;
    if isempty(res.lowpassHz), matVars.lowpass_hz = NaN; else, matVars.lowpass_hz = res.lowpassHz; end
    matVars.baseline_s = res.baselineS; matVars.start_s = res.windowS(1); matVars.end_s = res.windowS(2);
    matVars.min_spacing_s = res.minSpacingS; matVars.fs = test.fs; matVars.units = test.units;
    % Old key names, with the same values, through 0.7.x (issue #35, D-19)
    matVars.hp = matVars.highpass_hz; matVars.lp = matVars.lowpass_hz; matVars.baseline = matVars.baseline_s;
    matVars.t0 = matVars.start_s; matVars.t1 = matVars.end_s; matVars.min_spacing = matVars.min_spacing_s;
    if isfield(res, 'svdNoise')   % absent only in a hand-built res
        matVars.svd_applied = res.svdApplied; matVars.svd_rank = res.svdRank; matVars.svd_rank_auto = res.svdRankAuto;
        matVars.svd_n_directions = res.svdNDirections; matVars.svd_singular_values = res.svdSingularValues;
        matVars.svd_noise = res.svdNoise;
        matVars.svd = res.svdApplied; matVars.svd_dirs = res.svdNDirections; matVars.svd_s = res.svdSingularValues;   % old key names
    end
    matVars.channels = names; matVars.channel_nodes = test.channelNodes; matVars.channel_dirs = test.channelDirs;
    outPath = fullfile(outDir, 'transient_results.mat');
    save(outPath, '-struct', 'matVars', '-v7');   % Octave's default is text, which MATLAB and scipy cannot read
    written{end + 1} = outPath;

    units = test.units;
    header = {'event', 't_s', 'norm_mm', 'channel', 'node', 'dx', 'dy', 'dz', ['acc_' units], 'disp_mm'};
    if hasControl
        header = [header, {['acc_rel_' units], 'disp_rel_mm', ['acc_elastic_' units], 'disp_elastic_mm'}];
    end
    outPath = fullfile(outDir, 'transient_events.csv');
    fid = fopen(outPath, 'w', 'n', 'UTF-8');
    fprintf(fid, '%s\n', strjoin(cellfun(@csvCell, header, 'UniformOutput', false), ','));
    for eventNumber = 1:numel(res.events)
        event = res.events(eventNumber);
        sample = event.sampleIndex;
        for c = resp
            d = test.channelDirs(c, :);
            vals = [res.acc(sample, c), res.dispMm(sample, c)];
            if hasControl
                vals = [vals, res.accRel(sample, c), res.dispRelMm(sample, c), res.accElastic(sample, c), res.dispElasticMm(sample, c)]; %#ok<AGROW>
            end
            fprintf(fid, '%d,%.6f,%.6g,%s,%d,%g,%g,%g,%s\n', eventNumber, event.t, event.normMm, csvCell(names{c}), ...
                test.channelNodes(c), d(1), d(2), d(3), strjoin(arrayfun(@(value) sprintf('%.6g', value), vals, 'UniformOutput', false), ','));
        end
    end
    fclose(fid);
    written{end + 1} = outPath;

    displaySamples = ods.transientDisplayIndices(numel(res.t), allEvents(res), maxPoints);   % as the viewer
    if hasControl, dispEventView = res.dispElasticMm; else, dispEventView = res.dispMm; end
    historyHeader = [{'t_s'}, cellfun(@(nm) sprintf('%s_%s_disp_mm', nm, res.eventView), names(resp), 'UniformOutput', false)];
    outPath = fullfile(outDir, 'transient_time_histories.csv');
    fid = fopen(outPath, 'w', 'n', 'UTF-8');
    fprintf(fid, '%s\n', strjoin(cellfun(@csvCell, historyHeader, 'UniformOutput', false), ','));
    M = [res.t(displaySamples), dispEventView(displaySamples, resp)];
    fmt = ['%.9f', repmat(',%.7g', 1, numel(resp)), '\n'];
    fprintf(fid, fmt, M.');
    fclose(fid);
    written{end + 1} = outPath;
end

function ev = allEvents(res)
% The events with and without the SVD cleaning: the samples the viewer and the CSV keep.
    ev = res.events;
    if isfield(res, 'eventsRaw'), ev = [ev, res.eventsRaw, res.eventsSvd]; end
end

function s = csvCell(s)
% One CSV field from user text, safe to open in a spreadsheet: the rule of Python's
% ods.pipeline.csv_cell (and ods.exportResults). A leading = + - @ (or tab / CR) gets a '
% prefix; a comma, quote or line break makes the field quoted as in RFC 4180.
    s = char(s);
    if ~isempty(s) && any(s(1) == ['=+-@' char(9) char(13)])
        s = ['''' s];
    end
    if any(ismember(s, [',"' char(13) char(10)]))
        s = ['"' strrep(s, '"', '""') '"'];
    end
end
