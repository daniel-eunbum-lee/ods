function res = runPipeline(test, opts)
%RUNPIPELINE Test data -> spectra -> relative/elastic views -> peaks.
%   res = ods.runPipeline(test)
%   res = ods.runPipeline(test, opts) with optional fields
%     df (0.625 Hz), band ([20 2000] Hz), prominenceDb (3), minCoh (0.5)
%
%   Fields of res: test, sp (see computeSpectra), Trel, Tel, disp, dispEl (mm per unit
%   input), rigidR, peaks (see findPeaks), band.
%   Field data (test.control empty, a role=reference channel instead): Trel, Tel, dispEl and
%   rigidR are [], and disp is the absolute displacement per unit reference acceleration.

    if nargin < 2, opts = struct(); end
    df = getOpt(opts, 'df', 0.625);
    band = getOpt(opts, 'band', [20 2000]);
    promDb = getOpt(opts, 'prominenceDb', 3);
    minCoh = getOpt(opts, 'minCoh', 0.5);

    nfft = 2 ^ ceil(log2(test.fs / df));
    if ~isfield(test, 'reference') || isempty(test.reference)   % hand-built struct
        if isempty(test.control)
            error('ods:runPipeline', 'test has neither a control nor a reference channel (see ods.loadTest)');
        end
        test.reference = test.control;
    end
    resp = test.responses;
    if isempty(test.control)
        % Field data: H1 against the reference, per unit acceleration of the reference sensor along
        % its own axis. No table motion is known, so there is no relative or elastic view. Peaks
        % come from the response ASDs: T is a ratio to another response channel, whose peaks
        % mark dips in the reference as much as resonances.
        sp = ods.computeSpectra(test.data, test.reference, test.fs, nfft);
        others = setdiff(1:numel(test.channelNames), test.reference);
        res.test = test;
        res.sp = sp;
        res.Trel = [];
        res.Tel = [];
        res.disp = ods.accelToDisplacement(sp.T, sp.f, test.units);
        res.dispEl = [];
        res.rigidR = [];
        res.peaks = ods.findPeaks(sp.f, sp.T(:, others), sp.coh(:, others), band, promDb, minCoh, [], ...
            sp.Gxx(:, others));
        res.band = band;
        return
    end
    sp = ods.computeSpectra(test.data, test.control, test.fs, nfft);
    % H1 is referenced to what the control reads, (d_ctrl . e) * table acceleration. Rescale
    % so T is per unit table acceleration along e; otherwise an inverted (-Z) or skewed
    % control breaks the relative view and the base-node motion.
    gain = test.channelDirs(test.control, :) * test.excitation(:);
    if abs(gain) < 0.5
        error('ods:runPipeline', ['Control direction is %.0f deg from the excitation axis; ' ...
            'check its direction in channels.csv and excitation_axis in test.json'], ...
            acosd(min(1, abs(gain))));
    end
    % b = gain * a_table, so H1 against b is T_true / gain: multiply to get T per unit a_table.
    sp.T = sp.T * gain;
    Trel = ods.relativeTransmissibility(sp.T, test.channelDirs, test.excitation);
    Trel(:, test.control) = 0;   % the control is the reference: zero relative motion

    [~, loc] = ismember(test.channelNodes(resp), test.nodeIds);
    R = ods.rigidBodyProjector(test.nodeXyz(loc, :), test.channelDirs(resp, :));
    Tel = zeros(size(Trel));
    Tel(:, resp) = Trel(:, resp) * R.';   % table motion is rigid too, so T or T_rel give the same

    res.test = test;
    res.sp = sp;
    res.Trel = Trel;
    res.Tel = Tel;
    res.disp = ods.accelToDisplacement(Trel, sp.f, test.units);
    res.dispEl = ods.accelToDisplacement(Tel, sp.f, test.units);
    res.rigidR = R;
    res.peaks = ods.findPeaks(sp.f, sp.T(:, resp), sp.coh(:, resp), band, promDb, minCoh);
    res.band = band;
end

function v = getOpt(opts, name, default)
    if isfield(opts, name) && ~isempty(opts.(name))
        v = opts.(name);
    else
        v = default;
    end
end
