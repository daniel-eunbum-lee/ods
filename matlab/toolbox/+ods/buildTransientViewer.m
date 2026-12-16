function outPath = buildTransientViewer(res, outPath, viewerTitle, maxPoints)
%BUILDTRANSIENTVIEWER Write the standalone time-domain viewer page (same page as the Python tool).
%   ods.buildTransientViewer(res, outPath, viewerTitle, maxPoints)   % maxPoints: samples kept (4000)
%   Reuses toolbox/resources/transient_viewer_template.html (a copy of the Python template, kept
%   identical by a Python test). Only the absolute acceleration and displacement and the table
%   motion are embedded; the page derives the relative and elastic views. They keep 7 significant
%   figures: the elastic part can be ~1e-3 of the absolute motion it is the difference of.
%   The arrays are embedded without the SVD cleaning, with its noise matrix and both event lists,
%   so the page can switch the cleaning on and off; it opens in the state res.svdApplied names.
    if nargin < 3 || isempty(viewerTitle), viewerTitle = 'Shock test'; end
    if nargin < 4 || isempty(maxPoints), maxPoints = 4000; end
    test = res.test;
    nSamples = numel(res.t);
    hasSvd = isfield(res, 'svdNoise');   % absent only in a hand-built res
    allEvents = res.events;
    if hasSvd, allEvents = [allEvents, res.eventsRaw, res.eventsSvd]; end
    displaySamples = ods.transientDisplayIndices(nSamples, allEvents, maxPoints);
    decimationStep = max(1, ceil(nSamples / maxPoints));
    hasControl = ~isempty(test.control);
    nch = numel(test.channelNames);
    if hasControl
        control0 = test.control - 1; excitation = test.excitationAxis;
    else
        control0 = -1; excitation = zeros(1, 0);
    end
    if isempty(res.lowpassHz), lpJson = 'null'; else, lpJson = jsonNumber(res.lowpassHz); end
    metaJson = sprintf(['{"title":%s,"fs":%s,"units":%s,"excitation":%s,"control":%d,"controls":%s,' ...
        '"highpassHz":%s,"lowpassHz":%s,"baselineS":%s,"windowS":%s,"minSpacingS":%s,"eventView":%s,"nSamples":%d,"step":%d,' ...
        '"svd":%s,"svdRank":%d,"svdNDirections":%d}'], ...
        jsonString(viewerTitle), jsonNumber(test.fs), jsonString(test.units), jsonArray(excitation, '%.6g'), control0, ...
        jsonArray(reshape(test.controls, 1, []) - 1, '%d'), jsonNumber(res.highpassHz), lpJson, jsonNumber(round(res.baselineS * 1e6) / 1e6), ...
        jsonArray(round(res.windowS * 1e6) / 1e6, '%.10g'), jsonNumber(res.minSpacingS), jsonString(res.eventView), nSamples, decimationStep, ...
        jsonBool(hasSvd && res.svdApplied), svdField(res, 'svdRank'), svdField(res, 'svdNDirections'));

    chParts = cell(1, nch);
    for c = 1:nch
        chParts{c} = sprintf('{"name":%s,"node":%d,"dir":%s}', jsonString(test.channelNames{c}), ...
            test.channelNodes(c), jsonArray(round(test.channelDirs(c, :) * 1e6) / 1e6, '%.6g'));
    end
    nodeParts = cell(1, numel(test.nodeIds));
    for i = 1:numel(test.nodeIds)
        nodeParts{i} = sprintf('{"id":%d,"x":%s,"y":%s,"z":%s,"base":%s}', test.nodeIds(i), ...
            jsonNumber(test.nodeXyz(i, 1)), jsonNumber(test.nodeXyz(i, 2)), jsonNumber(test.nodeXyz(i, 3)), jsonBool(test.nodeIsBase(i)));
    end
    lineParts = cell(1, size(test.lines, 1));
    for i = 1:size(test.lines, 1)
        lineParts{i} = sprintf('[%d,%d]', test.lines(i, 1), test.lines(i, 2));
    end
    proj = ods.nodeProjectors(test.nodeIds, test.channelNodes, test.channelDirs, test.responses);
    projParts = cell(1, numel(proj));
    for j = 1:numel(proj)
        projParts{j} = sprintf('"%d":{"channelIdx":%s,"P":%s}', proj(j).nodeId, ...
            jsonArray(proj(j).channelIdx - 1, '%d'), jsonMatrix(round(proj(j).P * 1e8) / 1e8, '%.8g'));
    end
    if hasSvd
        evSvd = res.eventsSvd; evRaw = res.eventsRaw; svdNoiseJson = jsonMatrix(round(res.svdNoise * 1e10) / 1e10, '%.10g');
        accRaw = res.acc; dispRaw = res.dispMm;
        if res.svdApplied, accRaw = res.accRaw; dispRaw = res.dispRawMm; end   % the cleaning is a projection: not invertible
    else
        evSvd = res.events; evRaw = res.events; svdNoiseJson = '[]'; accRaw = res.acc; dispRaw = res.dispMm;
    end
    if isempty(res.rigidProjector), rigidRJson = '[]'; else, rigidRJson = jsonMatrix(round(res.rigidProjector * 1e8) / 1e8, '%.8g'); end

    json = ['{"meta":' metaJson, ...
        ',"t":' jsonArray(res.t(displaySamples), '%.9g'), ...
        ',"acc":' jsonMatrix(accRaw(displaySamples, :).', '%.7g'), ...
        ',"disp":' jsonMatrix(dispRaw(displaySamples, :).', '%.7g'), ...
        ',"rigidProjector":' rigidRJson, ...
        ',"svdNoise":' svdNoiseJson, ...
        ',"events":' eventsJson(evSvd, displaySamples), ...
        ',"eventsRaw":' eventsJson(evRaw, displaySamples), ...
        ',"channels":[' strjoin(chParts, ',') ']', ...
        ',"nodes":[' strjoin(nodeParts, ',') ']', ...
        ',"lines":[' strjoin(lineParts, ',') ']', ...
        ',"responses":' jsonArray(test.responses - 1, '%d'), ...
        ',"projectors":{' strjoin(projParts, ',') '}'];
    if hasControl
        json = [json ',"tableAcc":' jsonArray(res.tableAcc(displaySamples), '%.7g') ...
            ',"tableDisp":' jsonArray(res.tableDispMm(displaySamples), '%.7g')];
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

function s = eventsJson(eventList, displaySamples)
    parts = cell(1, numel(eventList));
    for eventNumber = 1:numel(eventList)
        event = eventList(eventNumber);
        parts{eventNumber} = sprintf('{"sample":%d,"t":%s,"normMm":%s,"channel":%d}', find(displaySamples == event.sampleIndex) - 1, ...
            jsonNumber(event.t), jsonNumber(event.normMm), event.channel - 1);
    end
    s = ['[' strjoin(parts, ',') ']'];
end

function v = svdField(res, name)
    v = 0;
    if isfield(res, name), v = res.(name); end
end

% ---- tiny JSON writers, as in ods.buildViewer (numbers must be finite: NaN/Inf are not JSON)

function s = jsonNumber(v)
    if ~isfinite(v), v = 0; end
    s = sprintf('%.10g', v);
end

function s = jsonArray(v, fmt)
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

function s = jsonMatrix(M, fmt)
    rows = cell(1, size(M, 1));
    for i = 1:size(M, 1)
        rows{i} = jsonArray(M(i, :), fmt);
    end
    s = ['[' strjoin(rows, ',') ']'];
end

function s = jsonString(txt)
    txt = char(txt);
    txt = strrep(txt, '\', '\\');
    txt = strrep(txt, '"', '\"');
    txt = regexprep(txt, '[\x00-\x1F]', ' ');
    s = ['"' txt '"'];
end

function s = jsonBool(b)
    if b, s = 'true'; else, s = 'false'; end
end
