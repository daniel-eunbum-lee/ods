function res = runPipeline(test, opts)
%RUNPIPELINE Test data -> spectra -> relative/elastic views -> peaks.
%   res = ods.runPipeline(test)
%   res = ods.runPipeline(test, opts) with optional fields
%     df (0.625 Hz), band ([20 2000] Hz), prominenceDb (3), minCoh (0.5)
%
%   Fields of res: test, sp (see computeSpectra), Trel, Tel, disp, dispEl (mm per unit
%   input), rigidR, peaks (see findPeaks), band, Gctrl (combined control ASD in table units,
%   units^2/Hz) and ctrlScale (the real per-bin scale s applied to T; 1 for one control).
%   Several controls (test.controls, test.controlScheme 'average' or 'max'): the phase comes
%   from test.control and |T| is scaled to the combined control level, s = sqrt((Gpp/gp^2)/Gctrl).
%   Field data (test.control empty, a role=reference channel instead): Trel, Tel, dispEl and
%   rigidR, Gctrl and ctrlScale are [], and disp is the absolute displacement per unit
%   reference acceleration.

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
    if ~isfield(test, 'controls'), test.controls = test.control; end   % hand-built struct
    test.controls = reshape(test.controls, 1, []);   % a column would make "for c = controls" run once
    if ~isempty(test.control) && ~ismember(test.control, test.controls)
        error('ods:runPipeline', 'The control (phase reference) must be one of test.controls');
    end
    if ~isfield(test, 'controlScheme'), test.controlScheme = ''; end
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
        res.Gctrl = [];
        res.ctrlScale = [];
        return
    end
    for c = test.controls   % every control must carry a signal, not only the phase reference
        if ~(std(test.data(:, c)) > 0)
            error('ods:runPipeline', 'Control channel ''%s'' is constant (or not finite): no reference signal', ...
                test.channelNames{c});
        end
    end
    sp = ods.computeSpectra(test.data, test.control, test.fs, nfft);
    % H1 is referenced to what the control reads, (d_ctrl . e) * table acceleration. Rescale
    % so T is per unit table acceleration along e; otherwise an inverted (-Z) or skewed
    % control breaks the relative view and the base-node motion.
    multi = numel(test.controls) > 1;
    gains = test.channelDirs(test.controls, :) * test.excitation(:);
    for j = 1:numel(gains)
        if abs(gains(j)) < 0.5
            name = 'Control';
            if multi, name = sprintf('Control ''%s''', test.channelNames{test.controls(j)}); end
            error('ods:runPipeline', ['%s direction is %.0f deg from the excitation axis; ' ...
                'check its direction in channels.csv and excitation_axis in test.json'], ...
                name, acosd(min(1, abs(gains(j)))));
        end
    end
    gain = gains(test.controls == test.control);
    % b = gain * a_table, so H1 against b is T_true / gain: multiply to get T per unit a_table.
    sp.T = sp.T * gain;
    Ttable = sp.T;   % per unit table acceleration (at the phase reference), before scaling
    % Several controls: the phase stays referenced to control p, but the magnitude is rescaled
    % per bin to the control ASD the controller held to the profile (average or max of the
    % controls), so |T| reads "per unit of controlled level". s is real, so the phase is
    % untouched; one control gives s = 1 exactly.
    Gctrl = ods.combineControls(sp.Gxx, test.controls, gains, test.controlScheme);
    if multi
        s = sqrt((sp.Gxx(:, test.control) / gain ^ 2) ./ Gctrl);
        s(~isfinite(s) | ~(Gctrl > 0)) = 1;
        sp.T = sp.T .* s;
        % The table moves rigidly by s (per unit controlled level) along e: subtract s (d.e).
        Trel = ods.relativeTransmissibility(sp.T, test.channelDirs, test.excitation, s);
    else
        s = ones(size(sp.f(:)));
        Trel = ods.relativeTransmissibility(sp.T, test.channelDirs, test.excitation);
    end
    Trel(:, test.control) = 0;   % the phase reference: zero relative motion by definition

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
    % Peaks come from T per unit table motion: s(f) follows the control spectra, not the unit.
    % Under max control a fixture resonance dips s, which flattens a real mode on its flank
    % (parity-multi at df 2 Hz loses the 224 Hz mode if peaks are picked from the scaled T).
    % s is one real number per bin, so MPC and the |T|^2-weighted coherence are unaffected.
    res.peaks = ods.findPeaks(sp.f, Ttable(:, resp), sp.coh(:, resp), band, promDb, minCoh);
    res.band = band;
    res.Gctrl = Gctrl;
    res.ctrlScale = s;
end

function v = getOpt(opts, name, default)
    if isfield(opts, name) && ~isempty(opts.(name))
        v = opts.(name);
    else
        v = default;
    end
end
