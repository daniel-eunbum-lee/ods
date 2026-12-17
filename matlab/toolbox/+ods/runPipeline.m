function res = runPipeline(test, opts)
%RUNPIPELINE Test data -> spectra -> relative/elastic views -> peaks.
%   res = ods.runPipeline(test)
%   res = ods.runPipeline(test, opts) with optional fields
%     df (0.625 Hz), bandHz ([20 2000] Hz), prominenceDb (3), minCoh (0.5)
%   The old option name band still works through 0.7.x with a warning (ods:deprecated:band);
%   giving band and bandHz together is an error.
%
%   Fields of res: test, spectra (see computeSpectra), Trel, Telastic (nf x nch),
%   dispMmPerUnit, dispElasticMmPerUnit (nf x nch, mm per unit of input acceleration),
%   rigidProjector (nresp x nresp), peaks (see findPeaks), bandHz, controlAsd (combined control
%   ASD in table units, units^2/Hz) and controlScale (the real per-bin scale s applied to T; 1
%   for one control). Several controls (test.controls, test.controlScheme 'average' or 'max'):
%   the phase comes from test.control and |T| is scaled to the combined control level,
%   s = sqrt((Gpp/gp^2)/controlAsd). Field data (test.control empty, a role=reference channel
%   instead): Trel, Telastic, dispElasticMmPerUnit, rigidProjector, controlAsd and controlScale
%   are [], and dispMmPerUnit is the absolute displacement per unit reference acceleration.
%   Through 0.7.x res also carries the old field names (sp, Tel, disp, dispEl, rigidR, band,
%   Gctrl, ctrlScale) with the same values; they go in 0.8.0.
%   Errors (ods:runPipeline): df not a positive number; a control, or the field reference,
%   that is constant or not finite (no reference signal).

    if nargin < 2, opts = struct(); end
    opts = ods.renameOptions(opts, {'band', 'bandHz'}, 'ods.runPipeline');
    % Old field names, kept beside the new ones through 0.7.x (issue #35)
    oldFields = {'sp', 'spectra'; 'Tel', 'Telastic'; 'disp', 'dispMmPerUnit'; 'dispEl', 'dispElasticMmPerUnit'; ...
        'rigidR', 'rigidProjector'; 'band', 'bandHz'; 'Gctrl', 'controlAsd'; 'ctrlScale', 'controlScale'};
    df = getOpt(opts, 'df', 0.625);
    bandHz = getOpt(opts, 'bandHz', [20 2000]);
    prominenceDb = getOpt(opts, 'prominenceDb', 3);
    minCoh = getOpt(opts, 'minCoh', 0.5);

    if ~(isnumeric(df) && isscalar(df) && df > 0)   % df > 0 is false for NaN
        if isnumeric(df), shown = mat2str(df); else, shown = class(df); end
        error('ods:runPipeline', 'df must be a positive frequency resolution (Hz), got %s', shown);
    end
    nfft = 2 ^ ceil(log2(test.fs / df));
    if ~isfield(test, 'reference') || isempty(test.reference)   % hand-built struct
        if isempty(test.control)
            error('ods:runPipeline', 'test has neither a control nor a reference channel (see ods.loadTest)');
        end
        test.reference = test.control;
    end
    if ~isfield(test, 'controls'), test.controls = test.control; end   % hand-built struct
    test = excitationAxisOf(test);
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
        if ~(std(test.data(:, test.reference)) > 0)   % also catches NaN
            error('ods:runPipeline', 'Reference channel ''%s'' is constant (or not finite): no reference signal', ...
                test.channelNames{test.reference});
        end
        spectra = ods.computeSpectra(test.data, test.reference, test.fs, nfft);
        others = setdiff(1:numel(test.channelNames), test.reference);
        res.test = test;
        res.spectra = spectra;
        res.Trel = [];
        res.Telastic = [];
        res.dispMmPerUnit = ods.accelToDisplacement(spectra.T, spectra.f, test.units);
        res.dispElasticMmPerUnit = [];
        res.rigidProjector = [];
        res.peaks = ods.findPeaks(spectra.f, spectra.T(:, others), spectra.coh(:, others), bandHz, prominenceDb, minCoh, [], ...
            spectra.Gxx(:, others));
        res.bandHz = bandHz;
        res.controlAsd = [];
        res.controlScale = [];
        res = ods.withOldFields(res, oldFields);
        return
    end
    for c = test.controls   % every control must carry a signal, not only the phase reference
        if ~(std(test.data(:, c)) > 0)
            error('ods:runPipeline', 'Control channel ''%s'' is constant (or not finite): no reference signal', ...
                test.channelNames{c});
        end
    end
    spectra = ods.computeSpectra(test.data, test.control, test.fs, nfft);
    % H1 is referenced to what the control reads, (d_ctrl . e) * table acceleration. Rescale
    % so T is per unit table acceleration along e; otherwise an inverted (-Z) or skewed
    % control breaks the relative view and the base-node motion.
    severalControls = numel(test.controls) > 1;
    gains = test.channelDirs(test.controls, :) * test.excitationAxis(:);
    for j = 1:numel(gains)
        if abs(gains(j)) < 0.5
            name = 'Control';
            if severalControls, name = sprintf('Control ''%s''', test.channelNames{test.controls(j)}); end
            error('ods:runPipeline', ['%s direction is %.0f deg from the excitation axis; ' ...
                'check its direction in channels.csv and excitation_axis in test.json'], ...
                name, acosd(min(1, abs(gains(j)))));
        end
    end
    phaseRefGain = gains(test.controls == test.control);
    % b = phaseRefGain * a_table, so H1 against b is T_true / phaseRefGain: multiply to get T per unit a_table.
    spectra.T = spectra.T * phaseRefGain;
    Ttable = spectra.T;   % per unit table acceleration (at the phase reference), before scaling
    % Several controls: the phase stays referenced to control p, but the magnitude is rescaled
    % per bin to the control ASD the controller held to the profile (average or max of the
    % controls), so |T| reads "per unit of controlled level". controlScale is real, so the
    % phase is untouched; one control gives controlScale = 1 exactly.
    controlAsd = ods.combineControls(spectra.Gxx, test.controls, gains, test.controlScheme);
    if severalControls
        controlScale = sqrt((spectra.Gxx(:, test.control) / phaseRefGain ^ 2) ./ controlAsd);
        controlScale(~isfinite(controlScale) | ~(controlAsd > 0)) = 1;
        spectra.T = spectra.T .* controlScale;
        % The table moves rigidly by controlScale (per unit controlled level) along e: subtract controlScale (d.e).
        Trel = ods.relativeTransmissibility(spectra.T, test.channelDirs, test.excitationAxis, controlScale);
    else
        controlScale = ones(size(spectra.f(:)));
        Trel = ods.relativeTransmissibility(spectra.T, test.channelDirs, test.excitationAxis);
    end
    Trel(:, test.control) = 0;   % the phase reference: zero relative motion by definition

    [~, loc] = ismember(test.channelNodes(resp), test.nodeIds);
    R = ods.rigidBodyProjector(test.nodeXyz(loc, :), test.channelDirs(resp, :));
    Telastic = zeros(size(Trel));
    Telastic(:, resp) = Trel(:, resp) * R.';   % table motion is rigid too, so T or T_rel give the same

    res.test = test;
    res.spectra = spectra;
    res.Trel = Trel;
    res.Telastic = Telastic;
    res.dispMmPerUnit = ods.accelToDisplacement(Trel, spectra.f, test.units);
    res.dispElasticMmPerUnit = ods.accelToDisplacement(Telastic, spectra.f, test.units);
    res.rigidProjector = R;
    % Peaks come from T per unit table motion: controlScale(f) follows the control spectra, not the unit.
    % Under max control a fixture resonance dips controlScale, which flattens a real mode on its flank
    % (parity-multi at df 2 Hz loses the 224 Hz mode if peaks are picked from the scaled T).
    % controlScale is one real number per bin, so MPC and the |T|^2-weighted coherence are unaffected.
    res.peaks = ods.findPeaks(spectra.f, Ttable(:, resp), spectra.coh(:, resp), bandHz, prominenceDb, minCoh);
    res.bandHz = bandHz;
    res.controlAsd = controlAsd;
    res.controlScale = controlScale;
    res = ods.withOldFields(res, oldFields);
end

function v = getOpt(opts, name, default)
    if isfield(opts, name) && ~isempty(opts.(name))
        v = opts.(name);
    else
        v = default;
    end
end

function test = excitationAxisOf(test)
% A test struct built by hand before 0.7 may carry only the old field excitation.
    if ~isfield(test, 'excitationAxis') && isfield(test, 'excitation')
        warning('ods:deprecated:excitation', 'test.excitation is deprecated and will be removed in 0.8.0; use test.excitationAxis');
        test.excitationAxis = test.excitation;
    end
end
