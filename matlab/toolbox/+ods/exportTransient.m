function written = exportTransient(res, outDir, maxPoints)
%EXPORTTRANSIENT Write transient_results.mat + CSVs (same CSV layout as Python's export_transient).
%   written = ods.exportTransient(res, outDir)
%   written = ods.exportTransient(res, outDir, maxPoints)   % rows kept in the time-history CSV (4000)
%   transient_results.mat holds everything under the Python NPZ names (event_index is 1-based);
%   transient_events.csv lists every response channel at each event in each view;
%   transient_time_histories.csv is the event-view displacement, decimated as the viewer.
    if nargin < 3 || isempty(maxPoints), maxPoints = 4000; end
    if ~exist(outDir, 'dir'), mkdir(outDir); end
    t = res.test;
    names = t.channelNames;
    resp = t.responses;
    hasControl = ~isempty(t.control);
    written = {};

    r = struct();
    r.t = res.t; r.acc = res.acc; r.disp_mm = res.disp;
    if hasControl
        r.acc_rel = res.accRel; r.disp_rel_mm = res.dispRel;
        r.acc_elastic = res.accEl; r.disp_elastic_mm = res.dispEl;
        r.table_acc = res.tableAcc; r.table_disp_mm = res.tableDisp;
        r.rigid_R = res.rigidR; r.control_channels = t.controls;
        r.reference_role = 'control';
    else
        r.reference_role = 'reference';
    end
    r.event_view = res.eventView;
    r.event_index = [res.events.index];
    r.event_t = [res.events.t];
    r.event_norm_mm = [res.events.normMm];
    r.event_channel = [res.events.channel];
    r.hp = res.hp;
    if isempty(res.lp), r.lp = NaN; else, r.lp = res.lp; end
    r.baseline = res.baseline; r.t0 = res.window(1); r.t1 = res.window(2);
    r.min_spacing = res.minSpacing; r.fs = t.fs; r.units = t.units;
    if isfield(res, 'svdNoise')   % absent only in a hand-built res
        r.svd = res.svd; r.svd_rank = res.svdRank; r.svd_rank_auto = res.svdRankAuto;
        r.svd_dirs = res.svdDirs; r.svd_s = res.svdS; r.svd_noise = res.svdNoise;
    end
    r.channels = names; r.channel_nodes = t.channelNodes; r.channel_dirs = t.channelDirs;
    p = fullfile(outDir, 'transient_results.mat');
    save(p, '-struct', 'r', '-v7');   % Octave's default is text, which MATLAB and scipy cannot read
    written{end + 1} = p;

    u = t.units;
    header = {'event', 't_s', 'norm_mm', 'channel', 'node', 'dx', 'dy', 'dz', ['acc_' u], 'disp_mm'};
    if hasControl
        header = [header, {['acc_rel_' u], 'disp_rel_mm', ['acc_elastic_' u], 'disp_elastic_mm'}];
    end
    p = fullfile(outDir, 'transient_events.csv');
    fid = fopen(p, 'w', 'n', 'UTF-8');
    fprintf(fid, '%s\n', strjoin(cellfun(@csvCell, header, 'UniformOutput', false), ','));
    for k = 1:numel(res.events)
        e = res.events(k);
        i = e.index;
        for c = resp
            d = t.channelDirs(c, :);
            vals = [res.acc(i, c), res.disp(i, c)];
            if hasControl
                vals = [vals, res.accRel(i, c), res.dispRel(i, c), res.accEl(i, c), res.dispEl(i, c)]; %#ok<AGROW>
            end
            fprintf(fid, '%d,%.6f,%.6g,%s,%d,%g,%g,%g,%s\n', k, e.t, e.normMm, csvCell(names{c}), ...
                t.channelNodes(c), d(1), d(2), d(3), strjoin(arrayfun(@(v) sprintf('%.6g', v), vals, 'UniformOutput', false), ','));
        end
    end
    fclose(fid);
    written{end + 1} = p;

    idx = ods.transientDisplayIndices(numel(res.t), allEvents(res), maxPoints);   % as the viewer
    if hasControl, uev = res.dispEl; else, uev = res.disp; end
    head = [{'t_s'}, cellfun(@(nm) sprintf('%s_%s_disp_mm', nm, res.eventView), names(resp), 'UniformOutput', false)];
    p = fullfile(outDir, 'transient_time_histories.csv');
    fid = fopen(p, 'w', 'n', 'UTF-8');
    fprintf(fid, '%s\n', strjoin(cellfun(@csvCell, head, 'UniformOutput', false), ','));
    M = [res.t(idx), uev(idx, resp)];
    fmt = ['%.9f', repmat(',%.7g', 1, numel(resp)), '\n'];
    fprintf(fid, fmt, M.');
    fclose(fid);
    written{end + 1} = p;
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
