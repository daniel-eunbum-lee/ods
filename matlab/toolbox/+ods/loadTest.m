function test = loadTest(testDir)
%LOADTEST Load one shaker run: time histories + geometry.
%   test = ods.loadTest(testDir) reads the same folder layout as the Python tool:
%
%     test.json     {"fs":5120, "units":"g", "excitation_axis":"Z", "time_file":"time.mat",
%                    "control_scheme":"average"|"max",   (needed with several controls)
%                    "control_reference":"CTRL1"}        (optional phase reference; default the first control)
%     time.mat      data (N x nch), channels (cellstr), fs     -- or --
%     time.csv      header = channel names; optional first column "time" (s)
%     geometry.csv  node,x,y,z[,base]
%     channels.csv  channel,node,direction,role   (one or more role=control for a shaker test,
%                                                  or one role=reference for field data)
%     lines.csv     node_a,node_b                 (optional)
%
%   (time.npz is Python-only; convert with `ods synth --format mat` or save a .mat.)
%
%   Returned struct fields:
%     fs, units, excitationAxis (1x3), data (N x nch), channelNames (1 x nch cellstr),
%     channelNodes (nch x 1), channelDirs (nch x 3), control (the phase-reference control
%     column, [] for field data), controls (every control column, 1 x k), controlScheme
%     ('average', 'max', or '' when not set), reference (H1 column: the control, or the
%     role=reference channel), responses (shape channels: all but the controls), nodeIds,
%     nodeXyz, nodeIsBase, lines (L x 2). excitationAxis is 1x0 for field data (no table).
%     Through 0.7.x test also carries the old field name excitation with the same value.

    meta = struct();
    metaPath = fullfile(testDir, 'test.json');
    if exist(metaPath, 'file')
        meta = jsondecode(ods.readText(metaPath));
    end
    fsMeta = [];
    if isfield(meta, 'fs'), fsMeta = double(meta.fs); end

    if isfield(meta, 'time_file')
        timeFile = fullfile(testDir, checkTimeFile(meta.time_file));
    else
        timeFile = '';
        for cand = {'time.mat', 'time.csv'}
            if exist(fullfile(testDir, cand{1}), 'file')
                timeFile = fullfile(testDir, cand{1});
                break
            end
        end
        if isempty(timeFile)
            error('ods:loadTest', 'No time.mat or time.csv in %s', testDir);
        end
    end
    [data, names, fs] = loadTime(timeFile, fsMeta);

    % --- geometry
    geo = ods.readCsv(fullfile(testDir, 'geometry.csv'));
    nodeIds = str2double(column(geo, 'node'));
    nodeXyz = [str2double(column(geo, 'x')), str2double(column(geo, 'y')), str2double(column(geo, 'z'))];
    bad = ~isfinite(nodeIds) | any(~isfinite(nodeXyz), 2);   % NaN = not a number, or "nan"/"inf"
    if any(bad)
        ids = column(geo, 'node');
        error('ods:loadTest', 'geometry.csv has non-numeric or non-finite values for node(s) %s', ...
            strjoin(ids(bad)', ', '));
    end
    if any(strcmp(geo.header, 'base'))
        nodeIsBase = ismember(lower(column(geo, 'base')), {'1', 'true', 'yes'});
    else
        nodeIsBase = false(numel(nodeIds), 1);
    end

    % --- channels
    ch = ods.readCsv(fullfile(testDir, 'channels.csv'));
    chNames = column(ch, 'channel');
    chNodes = str2double(column(ch, 'node'));
    chDirs = column(ch, 'direction');
    if any(strcmp(ch.header, 'role'))
        chRoles = lower(column(ch, 'role'));
    else
        chRoles = repmat({'response'}, numel(chNames), 1);
    end

    [uniq, firstIdx] = unique(chNames);
    if numel(uniq) < numel(chNames)
        dup = chNames(setdiff(1:numel(chNames), firstIdx));
        error('ods:loadTest', 'Duplicate channel in channels.csv: %s', dup{1});
    end
    [found, loc] = ismember(names, chNames);
    if ~all(found)
        error('ods:loadTest', 'Channels in time data but not in channels.csv: %s', strjoin(names(~found), ', '));
    end
    missingNodes = setdiff(chNodes, nodeIds);
    if ~isempty(missingNodes)
        error('ods:loadTest', 'channels.csv references nodes missing from geometry.csv: %s', mat2str(missingNodes'));
    end

    nch = numel(names);
    test.channelNodes = chNodes(loc);
    test.channelDirs = zeros(nch, 3);
    for c = 1:nch
        test.channelDirs(c, :) = ods.parseDirection(chDirs{loc(c)});
    end
    absent = chNames(strcmp(chRoles, 'control') & ~ismember(chNames, names));
    if ~isempty(absent)   % dropping one silently would change the combined control spectrum
        error('ods:loadTest', 'role=control channel(s) in channels.csv but not in the time data: %s', strjoin(absent(:)', ', '));
    end
    controls = find(strcmp(chRoles(loc), 'control'));
    references = find(strcmp(chRoles(loc), 'reference'));
    if ~isempty(controls) && ~isempty(references)
        error('ods:loadTest', ['channels.csv has both role=control and role=reference: use control for a ' ...
            'shaker test (the table accelerometer) or reference for field data, not both']);
    end
    if numel(references) > 1 || (isempty(controls) && isempty(references))
        error('ods:loadTest', ['Need one or more channels with role=control (shaker test) or exactly one ' ...
            'with role=reference (field data), found %d control and %d reference'], numel(controls), numel(references));
    end
    controls = controls(:)';

    if nch <= numel(controls) || nch < 2
        error('ods:loadTest', 'Need at least one channel besides the control(s) or reference: there is nothing to compare with it');
    end

    % --- several controls: how the controller combined them, and which one sets the phase
    schemes = {'average', 'max'};
    if isempty(controls)
        for key = {'control_scheme', 'control_reference'}
            if isSet(meta, key{1})
                error('ods:loadTest', '%s applies only to a shaker test with role=control channel(s); remove it for field data', key{1});
            end
        end
    end
    scheme = '';
    if isSet(meta, 'control_scheme')
        raw = meta.control_scheme;
        if ischar(raw) && isrow(raw), scheme = lower(strtrim(raw)); end
        if ~any(strcmp(scheme, schemes))
            error('ods:loadTest', 'control_scheme must be ''average'' or ''max'', got %s', describe(raw));
        end
    elseif numel(controls) > 1
        error('ods:loadTest', ['%d channels have role=control: set control_scheme in test.json to ' ...
            '''average'' or ''max'', as the vibration controller combined them'], numel(controls));
    end
    control = [];
    if ~isempty(controls), control = controls(1); end
    if isSet(meta, 'control_reference')
        raw = meta.control_reference;
        k = [];
        if ischar(raw) && isrow(raw), k = find(strcmp(names(:)', raw), 1); end
        if isempty(k) || ~ismember(k, controls)
            error('ods:loadTest', 'control_reference must name a role=control channel, got %s', describe(raw));
        end
        control = k;
    end

    % --- lines
    test.lines = zeros(0, 2);
    linesPath = fullfile(testDir, 'lines.csv');
    if exist(linesPath, 'file')
        ln = ods.readCsv(linesPath);
        test.lines = [str2double(column(ln, 'node_a')), str2double(column(ln, 'node_b'))];
    end

    % --- excitation axis
    axisSet = isfield(meta, 'excitation_axis') && ~(isnumeric(meta.excitation_axis) && isempty(meta.excitation_axis));   % JSON null = not set; '' is an error, as in Python. (jsondecode gives [] for both null and an empty array, so [] is also 'not set' here, unlike Python.)
    if isempty(controls)
        % Field data: there is no table, so no input axis. Ignoring a value copied from a shaker
        % template would hide a channels.csv that was meant to mark a control.
        if axisSet
            error('ods:loadTest', ['excitation_axis applies only to a shaker test with a role=control channel; ' ...
                'remove it (or set it to null) for field data with role=reference']);
        end
        test.excitationAxis = zeros(1, 0);
    elseif axisSet
        raw = meta.excitation_axis;
        axisName = '';
        if ischar(raw) && (isrow(raw) || isempty(raw))   % numbers, arrays, objects are errors
            axisName = upper(strtrim(raw));
        elseif isnumeric(raw) || islogical(raw)
            raw = mat2str(raw);
        else
            raw = class(raw);
        end
        if isempty(regexp(axisName, '^[+-]?[XYZ]$', 'once'))
            % Silently falling back to the control's direction would hide a skewed control (#12).
            error('ods:loadTest', 'excitation_axis must be X, Y or Z (optionally signed), got %s', ...
                char(raw));
        end
        test.excitationAxis = ods.parseDirection(axisName);
    else
        test.excitationAxis = test.channelDirs(control, :);   % the phase-reference control's direction
    end

    test.fs = fs;
    test.units = 'g';
    if isfield(meta, 'units'), test.units = meta.units; end
    test.data = data;
    test.channelNames = names(:)';
    % control is [] for field data; reference is the column H1 is taken against (= the
    % phase-reference control on a shaker). A reference sits on the structure, so it stays in
    % responses (the shape channels); controls do not.
    test.control = control;
    test.controls = controls;
    test.controlScheme = scheme;
    if isempty(controls), test.reference = references; else, test.reference = control; end
    test.responses = setdiff(1:nch, controls);
    test.nodeIds = nodeIds(:);
    test.nodeXyz = nodeXyz;
    test.nodeIsBase = nodeIsBase(:);
    test.excitation = test.excitationAxis;   % old name, through 0.7.x (issue #35)
end

function c = column(tbl, name)
% Column of a readCsv table by (lower-case) header name, as an n x 1 cellstr.
    j = find(strcmp(tbl.header, name), 1);
    if isempty(j)
        error('ods:loadTest', 'Missing column "%s"', name);
    end
    c = tbl.cells(:, j);
end

function [data, names, fs] = loadTime(filePath, fsMeta)
    [~, ~, ext] = fileparts(filePath);
    fsFile = [];
    switch lower(ext)
        case '.mat'
            s = loadMat(filePath);
            data = double(s.data);
            names = s.channels;
            if ischar(names), names = cellstr(names); end
            names = strtrim(names(:)');
            if isfield(s, 'fs'), fsFile = double(s.fs); end
        case '.csv'
            checkSize(csvDataBytes(filePath), filePath);   % a text file cannot decompress: an estimate is enough
            fid = fopen(filePath, 'r', 'n', 'UTF-8');   % header line only: the file may be large
            header = fgetl(fid);
            fclose(fid);
            if ~isempty(header) && double(header(1)) == 65279   % Excel "CSV UTF-8" BOM
                header = header(2:end);
            end
            names = ods.splitCsvLine(header);
            data = dlmread(filePath, ',', 1, 0);
            data = data(:, 1:numel(names));  % dlmread can pad a trailing empty column
            if strcmpi(names{1}, 'time')
                % Span over count, not 1/median(diff): printed times are rounded, so the
                % individual steps are quantised and the median step can be off.
                t = data(:, 1);
                if numel(t) > 1 && t(end) > t(1)
                    fsFile = (numel(t) - 1) / (t(end) - t(1));
                end
                data = data(:, 2:end);
                names = names(2:end);
            end
        otherwise
            error('ods:loadTest', 'Unsupported time file %s (use .mat or .csv)', filePath);
    end
    % test.json wins, so a user can correct a wrong rate without rewriting the time file.
    fs = fsMeta;
    if isempty(fs), fs = fsFile; end
    if isempty(fs)
        error('ods:loadTest', 'Sample rate unknown: put "fs" in test.json or a "time" column in the CSV');
    end
end

function name = checkTimeFile(name)
% test.json's time_file must be a relative path inside the test folder. test.json travels with
% the data, possibly from someone else: an absolute path, a UNC path (//host/share/x.csv, which
% makes Windows connect to that host and send the user's login hash) or a '..' step would
% otherwise read files outside the folder.
    if isstring(name) && isscalar(name), name = char(name); end
    if ~ischar(name) || size(name, 1) ~= 1 || isempty(strtrim(name))
        if ischar(name), shown = ['''' name(:)' ''''];
        elseif isnumeric(name) || islogical(name), shown = mat2str(name);   % JSON null arrives as []
        else, shown = class(name);
        end
        error('ods:loadTest', 'time_file must be a file name, got %s', shown);
    end
    parts = regexp(name, '[\\/]', 'split');
    if any(name(1) == '/\') || ~isempty(regexp(name, '^[A-Za-z]:', 'once')) || any(strcmp(parts, '..'))
        error('ods:loadTest', 'time_file must be a relative path inside the test folder, got %s', name);
    end
    % Opening these on Windows reaches a device, whatever the folder or extension (NUL.csv is NUL).
    devices = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$'};
    for d = [num2cell('123456789'), {char(185), char(178), char(179)}]   % also superscript 1-3
        devices = [devices, {['COM' d{1}], ['LPT' d{1}]}]; %#ok<AGROW>
    end
    for i = 1:numel(parts)
        if any(strcmp(upper(strtrim(regexp(parts{i}, '^[^.:]*', 'match', 'once'))), devices))
            error('ods:loadTest', 'time_file must not name a Windows device (CON, NUL, COM1, ...), got %s', name);
        end
    end
    [~, ~, ext] = fileparts(strrep(name, '\', '/'));
    if ~any(strcmpi(ext, {'.mat', '.csv'}))
        error('ods:loadTest', 'time_file must end in .mat or .csv (.npz is Python-only), got %s', name);
    end
end

function s = loadMat(filePath)
% Load only data, channels and fs, after checking their classes and sizes as whos lists them.
% load(filePath) would restore every variable in the file, and loading an object runs its class's
% loadobj (if that class is on the path); a crafted file could also declare huge arrays.
% MATLAB's whos -file reads only the variable headers. GNU Octave lists a file by loading it, so
% there the checks run after the file has been read; they still refuse what it contains.
    wanted = {'data', 'channels', 'fs'};
    whosOk = true;
    try
        varInfo = whos('-file', filePath);
    catch
        whosOk = false;   % the checks after load still apply
    end
    if whosOk
        varInfo = varInfo(ismember({varInfo.name}, wanted));
        numeric = {'double', 'single', 'int8', 'uint8', 'int16', 'uint16', 'int32', 'uint32', ...
            'int64', 'uint64', 'logical'};
        total = 0;
        for k = 1:numel(varInfo)
            ok = any(strcmp(varInfo(k).class, numeric)) || (strcmp(varInfo(k).name, 'channels') && ...
                any(strcmp(varInfo(k).class, {'cell', 'char', 'string'})));
            if ~ok
                error('ods:loadTest', '%s: variable "%s" has class %s', filePath, varInfo(k).name, varInfo(k).class);
            end
            total = total + max(prod(varInfo(k).size) * 8, varInfo(k).bytes);   % data as double
        end
        checkSize(total, filePath);
        wanted = {varInfo.name};
    end
    if ~any(strcmp(wanted, 'data')) || ~any(strcmp(wanted, 'channels'))
        error('ods:loadTest', '%s must contain "data" and "channels"', filePath);
    end
    s = load(filePath, wanted{:});
    if ~isfield(s, 'data') || ~isfield(s, 'channels')
        error('ods:loadTest', '%s must contain "data" and "channels"', filePath);
    end
    if isstring(s.channels), s.channels = cellstr(s.channels); end
    if ~(isnumeric(s.data) || islogical(s.data)) || ~(iscellstr(s.channels) || ischar(s.channels)) || ...
            (isfield(s, 'fs') && ~isnumeric(s.fs))
        error('ods:loadTest', '%s: "data" and "fs" must be numeric and "channels" text', filePath);
    end
end

function nbytes = csvDataBytes(filePath)
% Estimated size of a time CSV as double: rows (file size / median line length) x columns.
    nbytes = 0;
    fid = fopen(filePath, 'r');
    if fid < 0, return; end
    cleaner = onCleanup(@() fclose(fid));
    fileInfo = dir(filePath);
    if isempty(fileInfo), return; end
    cap = 2^20;   % a file with no line breaks must not be read whole just to estimate its size
    header = fgets(fid, cap);
    lens = zeros(1, 0);
    for k = 1:200
        row = fgets(fid, cap);
        if ~ischar(row), break; end
        if ~isempty(strtrim(row)), lens(end + 1) = numel(row); end %#ok<AGROW>
    end
    if isempty(lens) || ~ischar(header), return; end
    lens = sort(lens);
    rows = (fileInfo(1).bytes - numel(header)) / lens(floor(numel(lens) / 2) + 1);
    nbytes = rows * (sum(header == ',') + 1) * 8;
end

function checkSize(nbytes, filePath)
% Largest time-data array accepted (bytes as double): 8 GiB is ~1e9 samples, e.g. 64 channels
% x 5120 Hz x 54 min. The same limit as Python's ods.io.MAX_TIME_DATA_BYTES; raise both if needed.
    maxBytes = 8 * 2^30;
    if nbytes > maxBytes
        error('ods:loadTest', '%s: time data would take %.3g GiB, above the %.3g GiB limit', ...
            filePath, nbytes / 2^30, maxBytes / 2^30);
    end
end

function tf = isSet(meta, key)
%ISSET True when test.json has key and it is not null. jsondecode gives [] for both null and an
%   empty array, so [] also counts as not set here (Python rejects an empty array).
    tf = isfield(meta, key) && ~(isnumeric(meta.(key)) && isempty(meta.(key)));
end

function txt = describe(raw)
%DESCRIBE A test.json value for an error message: 'text' quoted, anything else by value/class.
    if ischar(raw)
        txt = ['''' raw ''''];
    elseif isnumeric(raw) || islogical(raw)
        txt = mat2str(raw);
    else
        txt = class(raw);
    end
end
