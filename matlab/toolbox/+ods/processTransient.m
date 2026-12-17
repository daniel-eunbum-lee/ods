function res = processTransient(testDir, outDir, opts)
%PROCESSTRANSIENT One call from a test folder to all time-domain outputs (twin of `ods transient`).
%   res = ods.processTransient(testDir)                      % outputs to ./outputs
%   res = ods.processTransient(testDir, outDir, opts)
%   opts fields (all optional): startS, endS, highpassHz, lowpassHz, baselineS, nEvents, minSpacingS, svd, svdRank (see runTransient),
%   maxPoints (4000, samples kept in the viewer and time-history CSV), title and
%   allowOutsideLinks (see loadTest).
%   Writes transient_results.mat, transient_events.csv, transient_time_histories.csv and
%   ods_transient_viewer.html, and prints a summary.
    if nargin < 2 || isempty(outDir), outDir = 'outputs'; end
    if nargin < 3, opts = struct(); end
    tic;
    test = ods.loadTest(testDir, opts);
    res = ods.runTransient(test, opts);
    maxPoints = 4000;
    if isfield(opts, 'maxPoints') && ~isempty(opts.maxPoints), maxPoints = opts.maxPoints; end
    files = ods.exportTransient(res, outDir, maxPoints);
    [~, name] = fileparts(regexprep(char(testDir), '[\\/]+$', ''));
    if isfield(opts, 'title') && ~isempty(opts.title), name = opts.title; end
    files{end + 1} = ods.buildTransientViewer(res, fullfile(outDir, 'ods_transient_viewer.html'), name, maxPoints);
    if isempty(res.lowpassHz), lp = 'none'; else, lp = sprintf('%g Hz', res.lowpassHz); end
    fprintf(['%d channels, fs %g Hz, window %g-%g s (%d samples), high-pass %g Hz, low-pass %s, ' ...
        'baseline %g s, %.1f s\n'], numel(test.channelNames), test.fs, res.windowS(1), res.windowS(2), ...
        numel(res.t), res.highpassHz, lp, res.baselineS, toc);
    noRank = ~(isfield(opts, 'svdRank') && ~isempty(opts.svdRank)) && res.svdRankAuto == 0 && res.svdNDirections > 0;
    if noRank
        if res.svdApplied, state = 'none'; else, state = 'off'; end
        fprintf('SVD noise removal: %s (no direction stands above the noise; the data are unchanged either way)\n', state);
    elseif res.svdApplied
        if isfield(opts, 'svdRank') && ~isempty(opts.svdRank), how = sprintf('set by svdRank; auto %d', res.svdRankAuto); else, how = 'auto'; end
        fprintf('SVD noise removal: rank %d of %d (%s)\n', res.svdRank, res.svdNDirections, how);
    else
        fprintf('SVD noise removal: off (rank %d of %d in the viewer''s switch)\n', res.svdRank, res.svdNDirections);
    end
    fprintf('%d events (%s displacement): %s\n', numel(res.events), res.eventView, strjoin(arrayfun(@(e) ...
        sprintf('%.4f s (%.3g mm)', e.t, e.normMm), res.events, 'UniformOutput', false), ', '));
    fprintf('  wrote %s\n', files{:});
end
