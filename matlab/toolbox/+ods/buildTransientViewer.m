function outPath = buildTransientViewer(res, outPath, title, maxPoints)
%BUILDTRANSIENTVIEWER Write the standalone time-domain viewer page (same page as the Python tool).
%   ods.buildTransientViewer(res, outPath, title, maxPoints)   % maxPoints: samples kept (4000)
%   Reuses toolbox/resources/transient_viewer_template.html (a copy of the Python template, kept
%   identical by a Python test). Only the absolute acceleration and displacement and the table
%   motion are embedded; the page derives the relative and elastic views. They keep 7 significant
%   figures: the elastic part can be ~1e-3 of the absolute motion it is the difference of.
%   The arrays are embedded without the SVD cleaning, with its noise matrix and both event lists,
%   so the page can switch the cleaning on and off; it opens in the state res.svd names.
    if nargin < 3 || isempty(title), title = 'Shock test'; end
    if nargin < 4 || isempty(maxPoints), maxPoints = 4000; end
    t = res.test;
    n = numel(res.t);
    hasSvd = isfield(res, 'svdNoise');   % absent only in a hand-built res
    allEv = res.events;
    if hasSvd, allEv = [allEv, res.eventsRaw, res.eventsSvd]; end
    idx = ods.transientDisplayIndices(n, allEv, maxPoints);
    step = max(1, ceil(n / maxPoints));
    hasControl = ~isempty(t.control);
    nch = numel(t.channelNames);
    if hasControl
        ctrl0 = t.control - 1; excitation = t.excitation;
    else
        ctrl0 = -1; excitation = zeros(1, 0);
    end
    if isempty(res.lp), lp = 'null'; else, lp = num(res.lp); end
    meta = sprintf(['{"title":%s,"fs":%s,"units":%s,"excitation":%s,"control":%d,"controls":%s,' ...
        '"hp":%s,"lp":%s,"baseline":%s,"window":%s,"min_spacing":%s,"event_view":%s,"n_samples":%d,"step":%d,' ...
        '"svd":%s,"svd_rank":%d,"svd_dirs":%d}'], ...
        jstr(title), num(t.fs), jstr(t.units), arr(excitation, '%.6g'), ctrl0, ...
        arr(reshape(t.controls, 1, []) - 1, '%d'), num(res.hp), lp, num(round(res.baseline * 1e6) / 1e6), ...
        arr(round(res.window * 1e6) / 1e6, '%.10g'), num(res.minSpacing), jstr(res.eventView), n, step, ...
        jbool(hasSvd && res.svd), svdField(res, 'svdRank'), svdField(res, 'svdDirs'));

    chParts = cell(1, nch);
    for c = 1:nch
        chParts{c} = sprintf('{"name":%s,"node":%d,"dir":%s}', jstr(t.channelNames{c}), ...
            t.channelNodes(c), arr(round(t.channelDirs(c, :) * 1e6) / 1e6, '%.6g'));
    end
    nodeParts = cell(1, numel(t.nodeIds));
    for i = 1:numel(t.nodeIds)
        nodeParts{i} = sprintf('{"id":%d,"x":%s,"y":%s,"z":%s,"base":%s}', t.nodeIds(i), ...
            num(t.nodeXyz(i, 1)), num(t.nodeXyz(i, 2)), num(t.nodeXyz(i, 3)), jbool(t.nodeIsBase(i)));
    end
    lineParts = cell(1, size(t.lines, 1));
    for i = 1:size(t.lines, 1)
        lineParts{i} = sprintf('[%d,%d]', t.lines(i, 1), t.lines(i, 2));
    end
    proj = ods.nodeProjectors(t.nodeIds, t.channelNodes, t.channelDirs, t.responses);
    projParts = cell(1, numel(proj));
    for j = 1:numel(proj)
        projParts{j} = sprintf('"%d":{"idx":%s,"P":%s}', proj(j).nodeId, ...
            arr(proj(j).idx - 1, '%d'), mat(round(proj(j).P * 1e8) / 1e8, '%.8g'));
    end
    if hasSvd
        evSvd = res.eventsSvd; evRaw = res.eventsRaw; svdN = mat(round(res.svdNoise * 1e10) / 1e10, '%.10g');
        accRaw = res.acc; dispRaw = res.disp;
        if res.svd, accRaw = res.accRaw; dispRaw = res.dispRaw; end   % the cleaning is a projection: not invertible
    else
        evSvd = res.events; evRaw = res.events; svdN = '[]'; accRaw = res.acc; dispRaw = res.disp;
    end
    if isempty(res.rigidR), rigidR = '[]'; else, rigidR = mat(round(res.rigidR * 1e8) / 1e8, '%.8g'); end

    json = ['{"meta":' meta, ...
        ',"t":' arr(res.t(idx), '%.9g'), ...
        ',"acc":' mat(accRaw(idx, :).', '%.7g'), ...
        ',"disp":' mat(dispRaw(idx, :).', '%.7g'), ...
        ',"rigidR":' rigidR, ...
        ',"svdN":' svdN, ...
        ',"events":' eventsJson(evSvd, idx), ...
        ',"eventsRaw":' eventsJson(evRaw, idx), ...
        ',"ch":[' strjoin(chParts, ',') ']', ...
        ',"nodes":[' strjoin(nodeParts, ',') ']', ...
        ',"lines":[' strjoin(lineParts, ',') ']', ...
        ',"resp":' arr(t.responses - 1, '%d'), ...
        ',"proj":{' strjoin(projParts, ',') '}'];
    if hasControl
        json = [json ',"tableAcc":' arr(res.tableAcc(idx), '%.7g') ',"tableDisp":' arr(res.tableDisp(idx), '%.7g')];
    end
    json = [json '}'];
    % Escape every < > & so nothing in a name can end or confuse the data block (as Python's embed_json).
    json = strrep(strrep(strrep(json, '&', '\u0026'), '<', '\u003c'), '>', '\u003e');

    here = fileparts(mfilename('fullpath'));
    template = fullfile(here, '..', 'resources', 'transient_viewer_template.html');
    % The Content-Security-Policy allows the script by a hash of its exact LF text.
    template = strrep(ods.readText(template), sprintf('\r\n'), sprintf('\n'));
    html = strrep(template, '/*__ODS_DATA__*/', json);
    outDir = fileparts(outPath);
    if ~isempty(outDir) && ~exist(outDir, 'dir'), mkdir(outDir); end
    fid = fopen(outPath, 'w', 'n', 'UTF-8');
    fprintf(fid, '%s', html);
    fclose(fid);
end

function s = eventsJson(events, idx)
    parts = cell(1, numel(events));
    for k = 1:numel(events)
        e = events(k);
        parts{k} = sprintf('{"i":%d,"t":%s,"norm":%s,"ch":%d}', find(idx == e.index) - 1, ...
            num(e.t), num(e.normMm), e.channel - 1);
    end
    s = ['[' strjoin(parts, ',') ']'];
end

function v = svdField(res, name)
    v = 0;
    if isfield(res, name), v = res.(name); end
end

% ---- tiny JSON writers, as in ods.buildViewer (numbers must be finite: NaN/Inf are not JSON)

function s = num(v)
    if ~isfinite(v), v = 0; end
    s = sprintf('%.10g', v);
end

function s = arr(v, fmt)
    v = v(:)';
    v(~isfinite(v)) = 0;
    if isempty(v)
        s = '[]';
    elseif numel(v) == 1
        s = ['[' sprintf(fmt, v) ']'];
    else
        s = ['[' sprintf(fmt, v(1)) sprintf([',' fmt], v(2:end)) ']'];
    end
end

function s = mat(M, fmt)
    rows = cell(1, size(M, 1));
    for i = 1:size(M, 1)
        rows{i} = arr(M(i, :), fmt);
    end
    s = ['[' strjoin(rows, ',') ']'];
end

function s = jstr(txt)
    txt = char(txt);
    txt = strrep(txt, '\', '\\');
    txt = strrep(txt, '"', '\"');
    txt = regexprep(txt, '[\x00-\x1F]', ' ');
    s = ['"' txt '"'];
end

function s = jbool(b)
    if b, s = 'true'; else, s = 'false'; end
end
