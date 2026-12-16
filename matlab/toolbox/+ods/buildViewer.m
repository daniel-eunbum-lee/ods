function outPath = buildViewer(res, outPath, viewerTitle)
%BUILDVIEWER Write the standalone HTML ODS viewer (same page as the Python tool).
%   ods.buildViewer(res, outPath, viewerTitle)
%   Reuses the viewer template in toolbox/resources (a copy of python/src/ods/viewer_template.html,
%   kept identical by a Python test) and embeds the data as
%   JSON. The JSON is written by hand rather than with jsonencode so that 1-element
%   arrays stay arrays and the output is identical in MATLAB and Octave.
    if nargin < 3, viewerTitle = 'Shaker test'; end
    test = res.test;
    spectra = res.spectra;
    inView = spectra.f >= res.bandHz(1) * 0.8 & spectra.f <= res.bandHz(2);
    binToDisplayIndex = zeros(size(spectra.f));
    binToDisplayIndex(inView) = 0:nnz(inView) - 1;      % JS uses 0-based bins
    nch = numel(test.channelNames);

    if strcmpi(test.units, 'g'), toSi = ods.G0(); else, toSi = 1; end
    if ~isfield(test, 'reference'), test.reference = test.control; end   % hand-built struct
    if ~isfield(test, 'controls'), test.controls = test.control; end
    if ~isfield(test, 'controlScheme') || isempty(test.controlScheme), scheme = 'single'; else, scheme = test.controlScheme; end
    severalControls = numel(test.controls) > 1;
    if isempty(test.control), scheme = 'none'; end
    if isempty(test.control)
        % Field data: control -1 tells the page to offer the Absolute view only.
        control0 = -1;
        inputRms = std(test.data(:, test.reference), 1);   % rms at the reference sensor
        excitation = zeros(1, 0);
    elseif severalControls   % rms of the combined control spectrum the controller held to the profile
        control0 = test.control - 1;
        inputRms = sqrt(sum(res.controlAsd(2:end)) * (spectra.f(2) - spectra.f(1)));
        excitation = test.excitationAxis;
    else
        control0 = test.control - 1;
        inputRms = std(test.data(:, test.control), 1) / max(abs(test.channelDirs(test.control, :) * test.excitationAxis(:)), 0.5);   % table rms
        excitation = test.excitationAxis;
    end
    metaJson = sprintf(['{"title":%s,"fs":%s,"df":%s,"nAvg":%d,"units":%s,"toSi":%s,' ...
        '"excitation":%s,"bandHz":%s,"control":%d,"reference":%d,"controls":%s,"controlScheme":%s,"inputRms":%s}'], ...
        jsonString(viewerTitle), jsonNumber(test.fs), jsonNumber(spectra.f(2) - spectra.f(1)), spectra.nAvg, ...
        jsonString(test.units), jsonNumber(toSi), ...
        jsonArray(excitation, '%.6g'), jsonArray(res.bandHz, '%.6g'), control0, test.reference - 1, ...
        jsonArray(reshape(test.controls, 1, []) - 1, '%d'), jsonString(scheme), jsonNumber(inputRms));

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

    pkParts = {};
    for peak = res.peaks
        if inView(peak.binIndex)
            pkParts{end + 1} = sprintf('{"bin":%d,"f":%s,"indicatorDb":%s,"coh":%s}', binToDisplayIndex(peak.binIndex), ...
                jsonNumber(peak.f), jsonNumber(peak.indicatorDb), jsonNumber(peak.cohWeighted)); %#ok<AGROW>
        end
    end

    Tview = spectra.T(inView, :);
    json = ['{"meta":' metaJson, ...
        ',"f":' jsonArray(spectra.f(inView), '%.7g'), ...
        ',"channels":[' strjoin(chParts, ',') ']', ...
        ',"Tre":' jsonMatrix(real(Tview).', '%.5g'), ...
        ',"Tim":' jsonMatrix(imag(Tview).', '%.5g'), ...
        ',"coh":' jsonMatrix(spectra.coh(inView, :).', '%.4g'), ...
        ',"nodes":[' strjoin(nodeParts, ',') ']', ...
        ',"lines":[' strjoin(lineParts, ',') ']', ...
        ',"responses":' jsonArray(test.responses - 1, '%d'), ...
        ',"rigidProjector":' jsonMatrix(round(res.rigidProjector * 1e8) / 1e8, '%.8g'), ...
        ',"projectors":{' strjoin(projParts, ',') '}', ...
        ',"peaks":[' strjoin(pkParts, ',') ']'];
    if severalControls   % table motion per unit of controlled level, for the relative view and base nodes
        json = [json ',"tableScale":' jsonArray(res.controlScale(inView), '%.6g')];
    end
    if isempty(test.control)   % field data: peaks come from the response ASDs, so plot those
        json = [json ',"asd":' jsonMatrix(spectra.Gxx(inView, :).', '%.5g')];
    end
    json = [json '}'];
    % Escape every < (not only </): "<!--<script" in a name would otherwise switch the HTML parser
    % into a state where the page's own </script> no longer ends the data block. \u003c etc. are
    % plain JSON escapes, so JSON.parse returns the original text. (Same as Python's embed_json.)
    json = strrep(strrep(strrep(json, '&', '\u0026'), '<', '\u003c'), '>', '\u003e');

    here = fileparts(mfilename('fullpath'));
    template = fullfile(here, '..', 'resources', 'viewer_template.html');
    % The page's Content-Security-Policy allows its script by a hash of the exact LF text, so a
    % template checked out with CRLF line endings must be written back with LF.
    template = strrep(ods.readText(template), sprintf('\r\n'), sprintf('\n'));
    html = strrep(template, '/*__ODS_DATA__*/', json);

    outDir = fileparts(outPath);
    if ~isempty(outDir) && ~exist(outDir, 'dir'), mkdir(outDir); end
    fid = fopen(outPath, 'w', 'n', 'UTF-8');
    fprintf(fid, '%s', html);
    fclose(fid);
end

% ---- tiny JSON writers (numbers must be finite; NaN/Inf are not valid JSON)

function s = jsonNumber(v)
    if ~isfinite(v), v = 0; end
    s = sprintf('%.10g', v);
end

function s = jsonArray(v, fmt)
    v = v(:)';
    v(~isfinite(v)) = 0;
    if isempty(v)
        s = '[]';
    elseif numel(v) == 1   % sprintf(',%d', []) gives ',' -> "[x,]", invalid JSON
        s = ['[' sprintf(fmt, v) ']'];
    else
        s = ['[' sprintf(fmt, v(1)) sprintf([',' fmt], v(2:end)) ']'];
    end
end

function s = jsonMatrix(M, fmt)
% 2-D matrix as an array of row arrays.
    rows = cell(1, size(M, 1));
    for i = 1:size(M, 1)
        rows{i} = jsonArray(M(i, :), fmt);
    end
    s = ['[' strjoin(rows, ',') ']'];
end

function s = jsonString(txt)
    txt = char(txt);   % a string-class title would otherwise make ['"' txt '"'] a string array
    txt = strrep(txt, '\', '\\');
    txt = strrep(txt, '"', '\"');
    txt = regexprep(txt, '[\x00-\x1F]', ' ');   % raw control characters are invalid in JSON
    s = ['"' txt '"'];
end

function s = jsonBool(b)
    if b, s = 'true'; else, s = 'false'; end
end
