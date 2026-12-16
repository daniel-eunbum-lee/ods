function tbl = compareTruth(res, truthPath)
%COMPARETRUTH Match each ODS peak to the nearest true mode; print MAC per view.
%   tbl = ods.compareTruth(res, 'data/synthetic/truth.mat')
%   Columns of tbl: odsF, trueFn, macAbs, macRel, macEl, mpcAbs, cohWeighted.
%   macEl removes rigid-body motion from both the ODS and the true mode. Field data (no
%   control) has the absolute view only: macRel and macEl are NaN.
    % Load only the variables used: process() loads truth.mat from the test folder automatically,
    % and load() of a whole file would restore anything in it (an object runs its loadobj).
    vars = {'node_ids', 'nodeIds', 'fn', 'phi'};
    try
        varInfo = whos('-file', truthPath);
        varInfo = varInfo(ismember({varInfo.name}, vars));
        vars = {varInfo.name};
        if ~all(ismember({'fn', 'phi'}, vars))
            error('ods:compareTruth', '%s must contain "fn" and "phi"', truthPath);
        end
        for varNumber = 1:numel(varInfo)
            if ~any(strcmp(varInfo(varNumber).class, {'double', 'single', 'int8', 'uint8', 'int16', 'uint16', ...
                    'int32', 'uint32', 'int64', 'uint64', 'logical'}))
                error('ods:compareTruth', '%s: variable "%s" has class %s', truthPath, varInfo(varNumber).name, varInfo(varNumber).class);
            end
        end
    catch err
        if strcmp(err.identifier, 'ods:compareTruth'), rethrow(err); end
        % whos -file failed (some Octave versions): load the names as given, never the whole file
    end
    truth = load(truthPath, vars{:});
    if ~isfield(truth, 'fn') || ~isfield(truth, 'phi') || ~isnumeric(truth.fn) || ~isnumeric(truth.phi)
        error('ods:compareTruth', '%s must contain numeric "fn" and "phi"', truthPath);
    end
    if isfield(truth, 'node_ids'), ids = truth.node_ids(:); else, ids = truth.nodeIds(:); end
    test = res.test;
    resp = test.responses;
    hasControl = ~isempty(test.control);
    if ~hasControl   % a field reference may sit on a node the model does not have
        resp = resp(ismember(test.channelNodes(resp), ids));
    end
    rows = zeros(numel(resp), 1);
    signs = zeros(numel(resp), 1);
    for m = 1:numel(resp)
        c = resp(m);
        [~, a] = max(abs(test.channelDirs(c, :)));
        rows(m) = 3 * (find(ids == test.channelNodes(c), 1) - 1) + a;
        signs(m) = sign(test.channelDirs(c, a));
    end
    fn = truth.fn(:);
    tbl = zeros(numel(res.peaks), 7);
    fprintf('\nPeak vs. nearest true mode, MAC on measured DOFs for each view of the ODS:\n');
    fprintf('%9s %9s %7s %8s %8s %7s %8s %7s\n', 'ODS f', 'true fn', 'df', 'MAC abs', 'MAC rel', ...
        'MAC el', 'MPC abs', 'coh w');
    for i = 1:numel(res.peaks)
        peak = res.peaks(i);
        [~, j] = min(abs(fn - peak.f));
        phi = truth.phi(rows, j) .* signs;
        binIndex = peak.binIndex;
        if hasControl
            row = [peak.f, fn(j), ods.mac(res.spectra.T(binIndex, resp), phi), ods.mac(res.dispMmPerUnit(binIndex, resp), phi), ...
                ods.mac(res.dispElasticMmPerUnit(binIndex, resp), res.rigidProjector * phi), peak.mpc, peak.cohWeighted];
        else   % field data: absolute view only; the rel / el columns are NaN
            row = [peak.f, fn(j), ods.mac(res.spectra.T(binIndex, resp), phi), NaN, NaN, peak.mpc, peak.cohWeighted];
        end
        tbl(i, :) = row;
        fprintf('%9.2f %9.2f %+7.2f %8.3f %8.3f %7.3f %8.3f %7.3f\n', row(1), row(2), row(1) - row(2), row(3:end));
    end
end
