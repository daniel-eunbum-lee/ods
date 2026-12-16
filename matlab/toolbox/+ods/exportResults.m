function written = exportResults(res, outDir)
%EXPORTRESULTS Write ods_results.mat + CSVs (same CSV layout as the Python tool).
%   written = ods.exportResults(res, outDir) returns a cellstr of written paths.
%   ods_results.mat uses the Python NPZ names; through 0.7.x it also carries the old key names
%   rigid_R, Gctrl and ctrl_scale with the same values (they go in 0.8.0).
    if ~exist(outDir, 'dir'), mkdir(outDir); end
    test = res.test;
    spectra = res.spectra;
    names = test.channelNames;
    resp = test.responses;
    written = {};

    hasControl = ~isempty(test.control);
    if ~isfield(test, 'reference'), test.reference = test.control; end   % hand-built struct
    if ~isfield(test, 'controls'), test.controls = test.control; end
    if ~isfield(test, 'controlScheme') || isempty(test.controlScheme), test.controlScheme = 'single'; end
    severalControls = hasControl && numel(test.controls) > 1;

    % --- everything, as MATLAB arrays
    % Relative / elastic arrays exist only with a control (shaker test); field data leaves them out.
    matVars = struct();
    matVars.f = spectra.f; matVars.T = spectra.T;
    matVars.disp_mm_per_unit = res.dispMmPerUnit;
    if hasControl
        matVars.T_rel = res.Trel; matVars.T_elastic = res.Telastic;
        matVars.disp_elastic_mm_per_unit = res.dispElasticMmPerUnit; matVars.rigid_projector = res.rigidProjector;
        matVars.reference_role = 'control';
        matVars.control_channels = test.controls;   % 1-based, the phase reference is reference_channel
        matVars.control_scheme = test.controlScheme;
        matVars.control_asd = res.controlAsd; matVars.control_scale = res.controlScale;
        % Old key names, with the same values, through 0.7.x (issue #35, D-19)
        matVars.rigid_R = res.rigidProjector; matVars.Gctrl = res.controlAsd; matVars.ctrl_scale = res.controlScale;
    else
        matVars.reference_role = 'reference';
    end
    matVars.reference_channel = test.reference;
    matVars.coherence = spectra.coh; matVars.Gbb = spectra.Gbb; matVars.Gxx = spectra.Gxx;
    matVars.channels = names; matVars.channel_nodes = test.channelNodes; matVars.channel_dirs = test.channelDirs;
    peakBins = [res.peaks.binIndex];
    matVars.peak_f = [res.peaks.f]; matVars.peak_index = peakBins;
    matVars.peak_mpc_abs = [res.peaks.mpc]; matVars.peak_coh_weighted = [res.peaks.cohWeighted];
    matVars.peak_shapes_mm_per_unit = res.dispMmPerUnit(peakBins, :);
    if hasControl
        matVars.peak_shapes_elastic_mm_per_unit = res.dispElasticMmPerUnit(peakBins, :);
    end
    matVars.nfft = spectra.nfft; matVars.n_avg = spectra.nAvg; matVars.fs = test.fs;
    outPath = fullfile(outDir, 'ods_results.mat');
    save(outPath, '-struct', 'matVars', '-v7');
    written{end + 1} = outPath;

    upToFmax = spectra.f <= res.bandHz(2);
    f = spectra.f(upToFmax);
    asdUnit = [test.units '^2/Hz'];

    outPath = fullfile(outDir, 'transmissibility.csv');
    writeTable(outPath, [{'f_hz'}, strcat(names, '_mag'), strcat(names, '_phase_deg')], ...
        [f, abs(spectra.T(upToFmax, :)), angle(spectra.T(upToFmax, :)) * 180 / pi]);
    written{end + 1} = outPath;
    outPath = fullfile(outDir, 'coherence.csv');
    writeTable(outPath, [{'f_hz'}, names], [f, spectra.coh(upToFmax, :)]);
    written{end + 1} = outPath;
    outPath = fullfile(outDir, 'asd.csv');
    asdHead = [{'f_hz'}, strcat(names, ['_' asdUnit])];
    asdCols = [f, spectra.Gxx(upToFmax, :)];
    if severalControls   % the combined control spectrum the controller held
        asdHead{end + 1} = ['control_' test.controlScheme '_' asdUnit];
        asdCols = [asdCols, res.controlAsd(upToFmax)];
    end
    writeTable(outPath, asdHead, asdCols);
    written{end + 1} = outPath;

    outPath = fullfile(outDir, 'ods_peaks.csv');
    fid = fopen(outPath, 'w', 'n', 'UTF-8');
    header = {'peak', 'f_hz', 'mpc_abs', 'channel', 'node', 'dx', 'dy', 'dz', 'T_mag', 'T_phase_deg'};
    if hasControl
        header = [header, {'T_rel_mag', 'T_rel_phase_deg', ['disp_rel_mm_per_' test.units], 'disp_rel_phase_deg', ...
            ['disp_elastic_mm_per_' test.units], 'disp_elastic_phase_deg'}];
    else   % field data: absolute displacement per unit of reference acceleration
        header = [header, {['disp_mm_per_' test.units '_ref'], 'disp_phase_deg'}];
    end
    header{end + 1} = 'coherence';
    fprintf(fid, '%s\n', strjoin(cellfun(@csvCell, header, 'UniformOutput', false), ','));
    magPhase = @(z) sprintf('%.6g,%.2f', abs(z), angle(z) * 180 / pi);
    for peakNumber = 1:numel(res.peaks)
        peak = res.peaks(peakNumber);
        binIndex = peak.binIndex;
        for c = resp
            d = test.channelDirs(c, :);
            if hasControl
                vals = [magPhase(spectra.T(binIndex, c)) ',' magPhase(res.Trel(binIndex, c)) ',' ...
                    magPhase(res.dispMmPerUnit(binIndex, c)) ',' magPhase(res.dispElasticMmPerUnit(binIndex, c))];
            else
                vals = [magPhase(spectra.T(binIndex, c)) ',' magPhase(res.dispMmPerUnit(binIndex, c))];
            end
            fprintf(fid, '%d,%.3f,%.3f,%s,%d,%g,%g,%g,%s,%.4f\n', peakNumber, peak.f, peak.mpc, csvCell(names{c}), ...
                test.channelNodes(c), d(1), d(2), d(3), vals, spectra.coh(binIndex, c));
        end
    end
    fclose(fid);
    written{end + 1} = outPath;
end

function writeTable(filePath, header, M)
    fid = fopen(filePath, 'w', 'n', 'UTF-8');
    fprintf(fid, '%s\n', strjoin(cellfun(@csvCell, header, 'UniformOutput', false), ','));
    fmt = [repmat('%.6g,', 1, size(M, 2) - 1), '%.6g\n'];
    fprintf(fid, fmt, M.');
    fclose(fid);
end

function s = csvCell(s)
% One CSV field from user text (a channel name or units), safe to open in a spreadsheet; the
% same rule as Python's ods.pipeline.csv_cell. A leading = + - @ (or tab / CR) makes Excel and
% LibreOffice evaluate the cell as a formula, so it gets a ' prefix; a comma, quote or line break
% would shift the columns, so such a field is quoted as in RFC 4180.
    s = char(s);
    if ~isempty(s) && any(s(1) == ['=+-@' char(9) char(13)])
        s = ['''' s];
    end
    if any(ismember(s, [',"' char(13) char(10)]))
        s = ['"' strrep(s, '"', '""') '"'];
    end
end
