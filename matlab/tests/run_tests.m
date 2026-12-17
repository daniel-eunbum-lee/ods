function varargout = run_tests(mode)
%RUN_TESTS Test suite for the MATLAB ODS port (works in MATLAB and GNU Octave).
%   From the repository root:   addpath matlab/tests; run_tests   (or: cd matlab; buildtool test)
%   run_tests()         run everything, print PASS/FAIL per test, error if any test fails
%   run_tests('names')  return the test names (cell array) without running anything
%   run_tests(name)     run one test by name and error if it fails
%   To also save JUnit/coverage reports to a temporary folder, use run_all_tests instead.
%   Uses plain asserts (no matlab.unittest) so Octave can run it too. Includes a parity
%   test against results produced by the Python implementation on the same data
%   (testdata/data/parity, regenerate with `cd python && uv run python ../testdata/generate/make_parity_fixture.py`).
    here = fileparts(mfilename('fullpath'));
    addpath(fullfile(here, '..', 'toolbox'));
    tests = {@testSdofH1, @testSpectraErrors, @testRelativeTransmissibility, @testDisplacementUnits, ...
        @testMpcMac, @testRigidBodyProjector, @testNodeProjectors, @testParseDirection, ...
        @testFindPeaksPlateau, @testFindPeaksBandEdge, @testSplitCsvLine, @testSkewedControl, ...
        @testExcitationAxis, @testReferenceRole, @testMultiControl, @testUntrustedInput, @testInputChecks, @testSafeOutput, ...
        @testSynthModel, @testModalTransmissibility, ...
        @testTransientFilter, @testTransientViews, @testTransientField, @testTransientSafeOutput, @testTransientSvd, ...
        @testTransientMemoryEstimate, ...
        @testSharedCases, @testEndToEndSynthetic, @testPublicNames, @testDeprecatedNames};
    names = cellfun(@func2str, tests, 'UniformOutput', false);
    if nargin > 0
        if strcmp(mode, 'names')
            varargout{1} = names;
            return
        end
        k = find(strcmp(names, mode));
        if isempty(k)
            error('ods:tests', 'unknown test "%s"', mode);
        end
        tests{k}();
        return
    end
    nFail = 0;
    for i = 1:numel(tests)
        name = func2str(tests{i});
        try
            tests{i}();
            fprintf('  PASS  %s\n', name);
        catch err
            nFail = nFail + 1;
            fprintf('  FAIL  %s\n        %s\n', name, err.message);
        end
    end
    fprintf('%d passed, %d failed\n', numel(tests) - nFail, nFail);
    if nFail > 0
        error('ods:tests', '%d test(s) failed', nFail);
    end
end

% ------------------------------------------------------------------ helpers

function copyFolderFiles(src, dst)
    % Copies the files directly inside src (the test folders have no subfolders) into dst.
    % Not copyfile: GNU Octave's copyfile hands the paths to a shell, so a checkout whose folder
    % name contains $( ) or a backtick would break or run that text as a command.
    if ~exist(dst, 'dir')
        mkdir(dst);
    end
    items = dir(src);
    for i = 1:numel(items)
        if ~items(i).isdir
            copyOneFile(fullfile(src, items(i).name), fullfile(dst, items(i).name));
        end
    end
end

function copyOneFile(src, dst)
    in = fopen(src, 'rb');
    check(in > 0, 'cannot read %s', src);
    bytes = fread(in, Inf, '*uint8');
    fclose(in);
    out = fopen(dst, 'wb');
    check(out > 0, 'cannot write %s', dst);
    fwrite(out, bytes, 'uint8');
    fclose(out);
end

function check(cond, msg, varargin)
    if ~cond
        error('ods:check', msg, varargin{:});
    end
end

function checkClose(a, b, rtol, atol, what)
    check(numel(a) == numel(b), '%s: %d vs %d elements', what, numel(a), numel(b));
    bad = find(isnan(a(:)) ~= isnan(b(:)), 1);   % max() skips NaN, so check it explicitly
    check(isempty(bad), '%s: element %d is NaN in only one input', what, bad);
    err = abs(a(:) - b(:));
    err(isnan(err)) = 0;                          % NaN in both: treat as equal
    tol = atol + rtol * abs(b(:));
    if isempty(err), return; end
    [worst, i] = max(err - tol);
    check(worst <= 0, '%s: element %d differs by %.3g (tol %.3g)', what, i, err(i), tol(i));
end

function T = sdofT(f, fn, zeta)
    w = 2 * pi * f; wn = 2 * pi * fn;
    T = (wn ^ 2 + 2i * zeta * wn * w) ./ (wn ^ 2 - w .^ 2 + 2i * zeta * wn * w);
end

% ------------------------------------------------------------------ spectra

function testSdofH1()
    fs = 2048; n = 2 ^ 18; fn = 100; zeta = 0.05;
    try, rng(0); catch, randn('state', 0); end %#ok<RAND>
    b = randn(n, 1);
    fFull = (0:n / 2)' * fs / n;
    B = fft(b);
    H = sdofT(fFull, fn, zeta);
    Y = B(1:n / 2 + 1) .* H;
    x = real(ifft([Y; conj(Y(end - 1:-1:2))]));
    x = x + 1e-3 * randn(n, 1);
    sp = ods.computeSpectra([b, x], 1, fs, 2048);
    band = sp.f > 10 & sp.f < 800;
    Ttrue = sdofT(sp.f(band), fn, zeta);
    relErr = abs(sp.T(band, 2) - Ttrue) ./ abs(Ttrue);
    check(median(relErr) < 0.01, 'median H1 error %.3g', median(relErr));
    check(max(relErr) < 0.08, 'max H1 error %.3g', max(relErr));
    checkClose(sp.T(band, 1), ones(nnz(band), 1), 0, 1e-12, 'control vs itself');
    check(min(sp.coh(band, 2)) > 0.98, 'coherence %.3f', min(sp.coh(band, 2)));
end

function testSpectraErrors()
    threw = false;
    try
        ods.computeSpectra(zeros(100, 2), 1, 1000, 256);
    catch
        threw = true;
    end
    check(threw, 'short record should raise');
end

% ------------------------------------------------------------------ shapes

function testRelativeTransmissibility()
    T = ones(4, 3);
    dirs = [0 0 1; 1 0 0; 0 -0.6 0.8];
    rel = ods.relativeTransmissibility(T, dirs, [0 0 1]);
    checkClose(rel(1, :), [0 1 0.2], 0, 1e-12, 'relative T');
end

function testDisplacementUnits()
    d = ods.accelToDisplacement([1; 1], [0; 10], 'g');
    check(d(1) == 0, 'DC bin should be 0');
    checkClose(d(2), -9.80665 / (2 * pi * 10) ^ 2 * 1e3, 1e-12, 0, '1 g at 10 Hz');
    checkClose(d(2), -2.484, 0, 1e-3, '1 g at 10 Hz in mm');
    dSi = ods.accelToDisplacement([1; 1], [0; 10], 'm/s^2');
    checkClose(dSi(2), d(2) / 9.80665, 1e-12, 0, 'SI units');
end

function testMpcMac()
    realShape = [1 -2 0.5] * exp(0.7i);
    checkClose(ods.mpc(realShape), 1, 1e-12, 0, 'MPC of rotated real shape');
    checkClose(ods.mpc([1 1i -1 -1i]), 0, 0, 1e-12, 'MPC of travelling wave');
    checkClose(ods.mac(realShape, 3 * realShape), 1, 1e-12, 0, 'MAC self');
    checkClose(ods.mac([1 0], [0 1]), 0, 0, 1e-15, 'MAC orthogonal');
end

function testRigidBodyProjector()
    try, rng(2); catch, randn('state', 2); end %#ok<RAND>
    pos = repelem(2 * rand(5, 3) - 1, 3, 1);
    dirs = repmat(eye(3), 5, 1);
    R = ods.rigidBodyProjector(pos, dirs);
    t = randn(1, 3); th = randn(1, 3);
    rigid = sum(dirs .* (t + cross(repmat(th, 15, 1), pos - mean(pos, 1), 2)), 2);
    checkClose(R * rigid, zeros(15, 1), 0, 1e-10, 'rigid motion removed');
    checkClose(trace(R), 15 - 6, 0, 1e-9, 'projector rank');
end

function testNodeProjectors()
    dirs = [1 0 0; 0 1 0; 0 0 1; 0 0 -1];
    proj = ods.nodeProjectors([1; 2], [1; 1; 1; 2], dirs, 1:4);
    checkClose(proj(1).P * [1; 2; 3], [1; 2; 3], 0, 1e-12, 'triax node');
    checkClose(proj(2).P * 4, [0; 0; -4], 0, 1e-12, 'single -Z sensor');
end

function testParseDirection()
    checkClose(ods.parseDirection('-y'), [0 -1 0], 0, 0, '-y');
    checkClose(ods.parseDirection('1 1 0'), [1 1 0] / sqrt(2), 0, 1e-15, 'vector');
    threw = false;
    try, ods.parseDirection('Q'); catch, threw = true; end
    check(threw, 'bad direction should raise');
end

function testFindPeaksPlateau()
    % One isolated peak with a 3-bin flat top; expect its (floor) midpoint, as scipy.
    f = (0:99)';
    x = zeros(100, 1); x(40:42) = 10; x(39) = 5; x(43) = 5;
    T = 10 .^ (x / 20);
    peaks = ods.findPeaks(f, T, ones(100, 1), [0 99], 3, 0.5, 1);
    check(numel(peaks) == 1 && peaks(1).binIndex == 41, 'plateau peak index');
end

function testFindPeaksBandEdge()
    % A curve falling across the band edge must not report a peak at the first in-band bin.
    f = (0:199)';
    x = -0.2 * f; x(120:122) = x(120:122) + [6; 12; 6];   % bump centred on f = 120 Hz
    T = 10 .^ (x / 20);
    peaks = ods.findPeaks(f, T, ones(200, 1), [60 199], 3, 0.5, 1);
    check(numel(peaks) == 1 && peaks(1).f == 120, 'band-edge peaks: %s', mat2str([peaks.f]));
end

function testSplitCsvLine()
    p = ods.splitCsvLine(' a , "b,c" ,"say ""hi""",');
    check(isequal(p, {'a', 'b,c', 'say "hi"', ''}), 'splitCsvLine: %s', strjoin(p, '|'));
end

% ------------------------------------------------------------------ synthetic model

function testSynthModel()
    m = ods.synthBoxModel();
    checkClose(m.K, m.K.', 0, 1e-6, 'K symmetric');
    check(min(eig(m.K)) > 0, 'isolators ground every rigid-body DOF');
    checkClose(trace(m.M) / 3, 3.8, 1e-12, 0, 'total mass');
    modes = ods.synthModes(m, [0 0 1]);
    checkClose(modes.fn(3), 54.6, 0, 0.1, 'bounce frequency');
    checkClose(modes.phi.' * m.M * modes.phi, eye(27), 0, 1e-9, 'mass normalisation');
end

function testModalTransmissibility()
    modes = struct('fn', 50, 'zeta', 0.03, 'phi', 1, 'participation', 1);
    f = linspace(1, 500, 200)';
    T = ods.synthTransmissibility(modes, 1, f);
    checkClose(T(:), sdofT(f, 50, 0.03), 1e-12, 1e-12, 'modal = classic SDOF');
end

% ------------------------------------------------------------------ parity + end to end

function testSkewedControl()
    % A control tilted to read g = +/-0.8 of the table must give the same views (issue #12).
    here = fileparts(mfilename('fullpath'));
    test = ods.loadTest(fullfile(here, '..', '..', 'testdata', 'data', 'parity'));
    opts = struct('df', 4, 'bandHz', [20 450]);
    base = ods.runPipeline(test, opts);
    resp = test.responses;
    for g = [0.8, -0.8]
        sk = test;
        sk.data(:, sk.control) = g * sk.data(:, sk.control);
        sk.channelDirs(sk.control, :) = [0.6 0 g];
        r = ods.runPipeline(sk, opts);
        checkClose(r.spectra.T(:, resp), base.spectra.T(:, resp), 1e-9, 1e-12, sprintf('T, g = %g', g));
        checkClose(r.Trel, base.Trel, 1e-9, 1e-12, sprintf('T_rel, g = %g', g));
        checkClose(r.Telastic, base.Telastic, 1e-9, 1e-12, sprintf('Telastic, g = %g', g));
        checkClose(r.spectra.T(2:end, sk.control), g * ones(numel(r.spectra.f) - 1, 1), 0, 1e-12, ...
            sprintf('control column, g = %g', g));
    end
end

function testExcitationAxis()
    % Signed axes are accepted; anything else must raise instead of silently using the control's direction.
    here = fileparts(mfilename('fullpath'));
    d = tempname();
    copyFolderFiles(fullfile(here, '..', '..', 'testdata', 'data', 'parity'), d);
    cleaner = onCleanup(@() rmdir(d, 's'));
    good = {'"-z"', [0 0 -1]; '"+Z"', [0 0 1]; '" z "', [0 0 1]; 'null', [0 0 1]};   % null = not set -> control's +Z
    for i = 1:size(good, 1)
        writeJson(d, good{i, 1});
        t = ods.loadTest(d);
        checkClose(t.excitationAxis, good{i, 2}, 0, 0, ['excitation_axis ' good{i, 1}]);
    end
    for bad = {'"vertical"', '""', '"--Z"', '"+-Z"', '90', '["Z"]', 'true', '{}'}
        writeJson(d, bad{1});
        threw = false;
        try
            ods.loadTest(d);
        catch err
            threw = ~isempty(strfind(err.message, 'excitation_axis')); %#ok<STREMP>
        end
        check(threw, 'excitation_axis %s should raise', bad{1});
    end
end

function testReferenceRole()
    % Field data: one role=reference channel instead of a control (Python: tests/test_reference_role.py).
    % Loading rules, Absolute view only, and the outputs that leave out relative / elastic.
    here = fileparts(mfilename('fullpath'));
    src = fullfile(here, '..', '..', 'testdata', 'data', 'parity-field');
    test = ods.loadTest(src);
    check(isempty(test.control) && strcmp(test.channelNames{test.reference}, 'N5Z'), 'reference N5Z, no control');
    check(isempty(test.excitationAxis), 'no excitation axis without a control');
    check(numel(test.responses) == numel(test.channelNames), 'the reference is part of the shape');

    res = ods.runPipeline(test, struct('df', 4, 'bandHz', [20 450]));
    check(isempty(res.Trel) && isempty(res.Telastic) && isempty(res.dispElasticMmPerUnit) && isempty(res.rigidProjector), 'no rel / el view');
    checkClose(res.spectra.T(2:end, test.reference), ones(numel(res.spectra.f) - 1, 1), 0, 1e-12, 'T of the reference');
    U = ods.nodeShapes(res, res.peaks(1).binIndex, 'abs');
    check(all(isfinite(U(:))), 'abs node shapes');
    threw = false;
    try
        ods.nodeShapes(res, res.peaks(1).binIndex, 'rel');
    catch err
        threw = strcmp(err.identifier, 'ods:nodeShapes');
    end
    check(threw, 'the rel view needs a control');

    d = tempname();
    cleaner = onCleanup(@() rmdir(d, 's'));
    files = ods.exportResults(res, fullfile(d, 'out'));
    check(numel(files) == 5, 'export file count');
    r = load(fullfile(d, 'out', 'ods_results.mat'));
    check(~isfield(r, 'T_rel') && ~isfield(r, 'rigid_projector') && ~isfield(r, 'rigid_R') && strcmp(r.reference_role, 'reference'), ...
        'field export leaves out relative / elastic');
    txt = ods.readText(fullfile(d, 'out', 'ods_peaks.csv'));
    lines = regexp(txt, '\n', 'split');
    check(~isempty(strfind(lines{1}, 'disp_mm_per_g_ref,disp_phase_deg,coherence')) && ...
        isempty(strfind(lines{1}, 'elastic')), 'field peak table header: %s', lines{1}); %#ok<STREMP>
    check(numel(regexp(lines{2}, ',', 'split')) == numel(regexp(lines{1}, ',', 'split')), 'peak row width');
    html = ods.readText(ods.buildViewer(res, fullfile(d, 'out', 'v.html'), 'field'));
    check(~isempty(strfind(html, '"control":-1,"reference":')) && ~isempty(strfind(html, '"asd":[')), ...
        'viewer data marks field data'); %#ok<STREMP>
    tbl = ods.compareTruth(res, writeTruthLike(d, res));

    % A node with a single sensor (node 5: N5Z only) must still give valid viewer JSON ("[x]", not "[x,]")
    one = res;
    keepCh = ~(one.test.channelNodes == 5) | strcmp(one.test.channelNames(:), 'N5Z');
    html1 = ods.readText(ods.buildViewer(ods.runPipeline(dropChannels(one.test, find(~keepCh)), ...
        struct('df', 4, 'bandHz', [20 450])), fullfile(d, 'out', 'v1.html'), 'one'));
    check(isempty(regexp(html1, ',\]', 'once')), 'viewer JSON has no "[x,]"');
    % Field data has no table: a reference on a base node (CTRL, node 100) moves with its sensor
    copyFolderFiles(fullfile(here, '..', '..', 'testdata', 'data', 'parity'), fullfile(d, 'b'));
    b = fullfile(d, 'b');
    writeText(fullfile(b, 'channels.csv'), strrep(ods.readText(fullfile(b, 'channels.csv')), ...
        'CTRL,100,+Z,control', 'CTRL,100,+Z,reference'));
    writeJson(b, 'null');
    rb = ods.runPipeline(ods.loadTest(b), struct('df', 4, 'bandHz', [20 450]));
    [Ub, idsB, measB] = ods.nodeShapes(rb, rb.peaks(1).binIndex, 'abs');
    i100 = find(idsB == 100);
    check(measB(i100) && abs(Ub(i100, 3)) > 0, 'base-node reference is drawn from its sensor');
    bare = rmfield(test, 'reference');
    threw = false;
    try
        ods.runPipeline(bare, struct('df', 4));
    catch err
        threw = strcmp(err.identifier, 'ods:runPipeline');
    end
    check(threw, 'a field struct without a reference gives a clear error');
    check(all(isnan(tbl(:, 4))) && all(isfinite(tbl(:, 3))), 'compareTruth: abs MAC only');

    % Loading rules on edited copies of channels.csv / test.json
    copyFolderFiles(src, fullfile(d, 't'));
    t = fullfile(d, 't');
    chText = ods.readText(fullfile(src, 'channels.csv'));
    writeText(fullfile(t, 'channels.csv'), strrep(chText, 'N5Z,5,+Z,reference', 'N5Z,5,+Z,response'));
    checkLoadFails(t, 'no control or reference', 'found 0 control and 0 reference');
    writeText(fullfile(t, 'channels.csv'), strrep(chText, 'N1Z,1,+Z,response', 'N1Z,1,+Z,reference'));
    checkLoadFails(t, 'two references', 'found 0 control and 2 reference');
    writeText(fullfile(t, 'channels.csv'), strrep(chText, 'N1Z,1,+Z,response', 'N1Z,1,+Z,control'));
    checkLoadFails(t, 'control and reference', 'both role=control and role=reference');
    writeText(fullfile(t, 'channels.csv'), chText);
    writeJson(t, '"Z"');
    checkLoadFails(t, 'excitation_axis with a reference', 'excitation_axis applies only');
    writeJson(t, 'null');
    loaded = ods.loadTest(t);
    check(isempty(loaded.control), 'excitation_axis null is fine for field data');
end

function testMultiControl()
    % Several role=control channels combined as a controller does (Python: tests/test_multi_control.py).
    % The shared case parity-box-multi checks the numbers against Python; this checks the rules.
    here = fileparts(mfilename('fullpath'));
    src = fullfile(here, '..', '..', 'testdata', 'data', 'parity-multi');
    opts = struct('df', 4, 'bandHz', [20 450]);
    test = ods.loadTest(src);
    check(isequal(test.channelNames(test.controls), {'CTRL3', 'CTRL', 'CTRL2'}), 'every control, in column order');
    check(strcmp(test.channelNames{test.control}, 'CTRL') && test.reference == test.control, 'named phase reference');
    check(strcmp(test.controlScheme, 'max') && ~any(ismember(test.controls, test.responses)), 'scheme; controls not in the shape');

    res = ods.runPipeline(test, opts);
    gains = test.channelDirs(test.controls, :) * test.excitationAxis(:);
    checkClose(res.controlAsd, max(res.spectra.Gxx(:, test.controls) ./ (gains' .^ 2), [], 2), 1e-12, 0, 'controlAsd = max of the controls');
    check(all(res.controlScale <= 1 + 1e-12), 'max scheme: s <= 1');
    check(all(res.Trel(:, test.control) == 0), 'phase reference has no relative motion');
    [~, k] = min(abs(res.spectra.f - 180));
    [U, ids] = ods.nodeShapes(res, k, 'abs');
    i100 = find(ids == 100);
    sc = ods.accelToDisplacement(1, res.spectra.f(k), test.units);
    checkClose(U(i100, :), test.excitationAxis * sc * res.controlScale(k), 1e-12, 0, 'base node moves s x table');
    Ur = ods.nodeShapes(res, k, 'rel');
    check(all(Ur(i100, :) == 0), 'base node at rest in rel');

    d = tempname();
    cleaner = onCleanup(@() rmdir(d, 's'));
    ods.exportResults(res, fullfile(d, 'out'));
    r = load(fullfile(d, 'out', 'ods_results.mat'));
    check(strcmp(r.control_scheme, 'max') && isequal(r.control_channels(:)', test.controls) && ...
        r.reference_channel == test.control, 'export: controls, scheme, phase reference');
    check(isequal(r.control_asd, res.controlAsd) && isequal(r.control_scale, res.controlScale), 'export: control_asd, control_scale');
    asdHead = regexp(ods.readText(fullfile(d, 'out', 'asd.csv')), '\n', 'split');
    check(~isempty(regexp(asdHead{1}, ',control_max_g\^2/Hz$', 'once')), 'asd.csv control column: %s', asdHead{1});
    html = ods.readText(ods.buildViewer(res, fullfile(d, 'out', 'v.html'), 'multi'));
    check(~isempty(strfind(html, '"controls":[0,1,29],"controlScheme":"max"')) && ~isempty(strfind(html, '"tableScale":[')), ...
        'viewer meta has controls, scheme and scale'); %#ok<STREMP>

    % Identical controls (exact copies of CTRL, one inverted): s = 1 and the one-control result
    single = ods.runPipeline(ods.loadTest(fullfile(here, '..', '..', 'testdata', 'data', 'parity')), opts);
    c = single.test.control;
    t3 = single.test;
    t3.data = [t3.data, t3.data(:, c), -t3.data(:, c)];
    t3.channelNames = [t3.channelNames, {'CTRL2', 'CTRL3'}];
    t3.channelNodes = [t3.channelNodes; 101; 103];
    t3.channelDirs = [t3.channelDirs; 0 0 1; 0 0 -1];
    t3.controls = [c, numel(t3.channelNames) - 1, numel(t3.channelNames)];
    t3.controlScheme = 'average';
    r3 = ods.runPipeline(t3, opts);
    checkClose(r3.controlScale(2:end), ones(numel(r3.spectra.f) - 1, 1), 1e-12, 0, 'identical controls: s = 1');
    rs = single.test.responses;
    checkClose(r3.Telastic(:, rs), single.Telastic(:, rs), 1e-9, 1e-12, 'identical controls: elastic view unchanged');
    check(isequal([r3.peaks.f], [single.peaks.f]), 'identical controls: same peaks');
    check(numel(single.controlScale) == numel(single.spectra.f) && all(single.controlScale == 1), 'one control: s = 1');

    % Loading rules on edited copies of test.json / channels.csv
    copyFolderFiles(src, fullfile(d, 't'));
    t = fullfile(d, 't');
    base = '{"fs": 1024, "units": "g", "excitation_axis": "Z", "time_file": "time.mat"';
    writeText(fullfile(t, 'test.json'), [base '}']);
    checkLoadFails(t, 'several controls without a scheme', '3 channels have role=control: set control_scheme');
    loaded = ods.loadTest(fullfile(src));   % untouched source still loads
    check(numel(loaded.controls) == 3, 'source loads');
    writeText(fullfile(t, 'test.json'), [base ', "control_scheme": "rms"}']);
    checkLoadFails(t, 'unknown scheme', 'control_scheme must be ''average'' or ''max''');
    writeText(fullfile(t, 'test.json'), [base ', "control_scheme": "max", "control_reference": "N1Z"}']);
    checkLoadFails(t, 'phase reference not a control', 'control_reference must name a role=control channel');
    writeText(fullfile(t, 'test.json'), [base ', "control_scheme": "Average"}']);
    loaded = ods.loadTest(t);
    check(strcmp(loaded.controlScheme, 'average') && strcmp(loaded.channelNames{loaded.control}, 'CTRL3'), ...
        'scheme is case-insensitive; phase reference defaults to the first control');
    chText = ods.readText(fullfile(src, 'channels.csv'));
    writeText(fullfile(t, 'channels.csv'), strrep(chText, 'CTRL2,101,+Z,control', 'CTRL2,101,+X,control'));
    threw = false;
    try
        ods.runPipeline(ods.loadTest(t), opts);
    catch err
        threw = ~isempty(strfind(err.message, 'Control ''CTRL2'' direction is 90 deg')); %#ok<STREMP>
    end
    check(threw, 'a skewed control is named');
    writeText(fullfile(t, 'channels.csv'), [chText 'CTRL4,102,+Z,control' char(10)]);
    checkLoadFails(t, 'a control missing from the time data', 'not in the time data: CTRL4');
    writeText(fullfile(t, 'channels.csv'), chText);
    writeText(fullfile(t, 'test.json'), [base ', "control_scheme": 2}']);
    checkLoadFails(t, 'numeric scheme', 'control_scheme must be ''average'' or ''max''');
    % One constant control among several is named
    tc = test;
    tc.data(:, tc.controls(3)) = 0;
    threw = false;
    try
        ods.runPipeline(tc, opts);
    catch err
        threw = ~isempty(strfind(err.message, 'Control channel ''CTRL2'' is constant')); %#ok<STREMP>
    end
    check(threw, 'a constant control is named');
    % Peaks come from the unscaled T: at df 2 Hz the scaled one loses the real 224 Hz mode
    r2 = ods.runPipeline(test, struct('df', 2, 'bandHz', [20 450]));
    s2 = ods.runPipeline(single.test, struct('df', 2, 'bandHz', [20 450]));
    check(any([r2.peaks.f] == 224) && isequal([r2.peaks.f], [s2.peaks.f]), 'df 2 Hz peaks include 224 Hz');
    % Field data must not carry control settings
    f = fullfile(d, 'f');
    copyFolderFiles(fullfile(here, '..', '..', 'testdata', 'data', 'parity-field'), f);
    writeText(fullfile(f, 'test.json'), '{"fs": 1024, "units": "g", "time_file": "time.mat", "control_scheme": "max"}');
    checkLoadFails(f, 'scheme without a control', 'control_scheme applies only to a shaker test');
    writeText(fullfile(f, 'test.json'), '{"fs": 1024, "units": "g", "time_file": "time.mat", "control_reference": "N1Z"}');
    checkLoadFails(f, 'phase reference without a control', 'control_reference applies only to a shaker test');
end

function t = dropChannels(t, cols)
    % The test struct without the given channel columns (reference index kept consistent).
    keep = setdiff(1:numel(t.channelNames), cols);
    refName = t.channelNames{t.reference};
    t.data = t.data(:, keep);
    t.channelNames = t.channelNames(keep);
    t.channelNodes = t.channelNodes(keep);
    t.channelDirs = t.channelDirs(keep, :);
    t.reference = find(strcmp(t.channelNames, refName));
    t.responses = 1:numel(keep);
end

function p = writeTruthLike(d, res)
    % A truth.mat whose "modes" are the ODS itself at each peak: enough to exercise compareTruth.
    t = res.test;
    nodeIds = t.nodeIds;
    phi = zeros(3 * numel(nodeIds), numel(res.peaks));
    for i = 1:numel(res.peaks)
        for c = t.responses
            [~, a] = max(abs(t.channelDirs(c, :)));
            phi(3 * (find(nodeIds == t.channelNodes(c), 1) - 1) + a, i) = real(res.spectra.T(res.peaks(i).binIndex, c));
        end
    end
    fn = [res.peaks.f]'; %#ok<NASGU>
    node_ids = nodeIds; %#ok<NASGU>
    p = fullfile(d, 'truth.mat');
    save(p, 'fn', 'phi', 'node_ids', '-v7');
end

function writeText(p, txt)
    fid = fopen(p, 'w');
    fprintf(fid, '%s', txt);
    fclose(fid);
end

function writeJson(d, axisJson)
    fid = fopen(fullfile(d, 'test.json'), 'w');
    fprintf(fid, '{"fs": 1024, "units": "g", "excitation_axis": %s, "time_file": "time.mat"}', axisJson);
    fclose(fid);
end

function writeTimeFileJson(d, timeFileJson)
    fid = fopen(fullfile(d, 'test.json'), 'w');
    fprintf(fid, '{"fs": 1024, "units": "g", "excitation_axis": "Z", "time_file": %s}', timeFileJson);
    fclose(fid);
end

function checkLoadFails(d, what, msgPart)
    threw = false;
    try
        ods.loadTest(d);
    catch err
        threw = strcmp(err.identifier, 'ods:loadTest') && ~isempty(strfind(err.message, msgPart)); %#ok<STREMP>
    end
    check(threw, '%s should be rejected with a message containing "%s"', what, msgPart);
end

function testUntrustedInput()
    % A test folder may come from someone else (Python: tests/test_input_safety.py). time_file must
    % stay inside the folder, the .mat may only hold numeric data/fs and text channels, and the
    % geometry must be finite.
    here = fileparts(mfilename('fullpath'));
    src = fullfile(here, '..', '..', 'testdata', 'data', 'parity');
    d = tempname();
    copyFolderFiles(src, d);
    cleaner = onCleanup(@() rmdir(d, 's'));
    % JSON text, so backslashes are doubled: "\\\\evil..." is the UNC path \\evil...
    bad = {'"//evil.example/share/time.mat"', '"\\\\evil.example\\share\\time.mat"', '"C:/data/time.mat"', ...
        '"C:time.mat"', '"/tmp/time.mat"', '"../parity/time.mat"', '"sub\\..\\..\\time.mat"', ...
        '"secret.txt"', '"time.npz"', '"NUL.mat"', '"sub/con.csv"', '""', '5', 'null'};
    for k = 1:numel(bad)
        writeTimeFileJson(d, bad{k});
        checkLoadFails(d, ['time_file ' bad{k}], 'time_file');
    end
    mkdir(fullfile(d, 'raw'));
    movefile(fullfile(d, 'time.mat'), fullfile(d, 'raw', 'time.mat'));
    writeTimeFileJson(d, '"raw/time.mat"');
    t = ods.loadTest(d);
    check(size(t.data, 2) == 28, 'a time_file in a subfolder loads');
    movefile(fullfile(d, 'raw', 'time.mat'), fullfile(d, 'time.mat'));
    writeTimeFileJson(d, '"time.mat"');

    % .mat contents: other variables are ignored, a non-numeric "data" is refused before use
    s = load(fullfile(src, 'time.mat'));
    data = s.data; channels = s.channels; fs = s.fs; other = 'never read'; %#ok<NASGU>
    save(fullfile(d, 'time.mat'), '-v7', 'data', 'channels', 'fs', 'other');
    ods.loadTest(d);
    data = num2cell(s.data(1:8, :)); %#ok<NASGU>
    save(fullfile(d, 'time.mat'), '-v7', 'data', 'channels', 'fs');
    checkLoadFails(d, 'a cell array as data', 'data');
    copyOneFile(fullfile(src, 'time.mat'), fullfile(d, 'time.mat'));

    % non-finite coordinates
    geo = ods.readText(fullfile(src, 'geometry.csv'));
    rows = regexp(geo, '\n', 'split');
    parts = regexp(rows{2}, ',', 'split');
    parts{2} = 'nan';
    rows{2} = strjoin(parts, ',');
    fid = fopen(fullfile(d, 'geometry.csv'), 'w');
    fprintf(fid, '%s', strjoin(rows, sprintf('\n')));
    fclose(fid);
    checkLoadFails(d, 'a nan coordinate', 'non-finite');
end

function testInputChecks()
    % D-05: MATLAB refuses the input Python refuses (Python: tests/test_input_validation.py and
    % tests/test_input_safety.py), with an error naming the same condition.
    here = fileparts(mfilename('fullpath'));
    src = fullfile(here, '..', '..', 'testdata', 'data', 'parity');
    d = tempname();
    copyFolderFiles(src, d);
    cleaner = onCleanup(@() rmdir(d, 's'));
    checkLoadFails(fullfile(d, 'no such folder'), 'a missing folder', 'Test folder not found');
    s = load(fullfile(src, 'time.mat'));

    % sample rate (DSR-CHK-03): test.json wins over the file, so each value is tried there
    for fsJson = {'0', '-1024'}
        writeTestJson(d, ['"fs": ' fsJson{1} ', ']);
        checkLoadFails(d, ['fs ' fsJson{1}], 'positive number');
    end
    for fsJson = {'"1024"', '[1024, 2048]', 'true'}
        writeTestJson(d, ['"fs": ' fsJson{1} ', ']);
        checkLoadFails(d, ['fs ' fsJson{1}], 'must be a number');
    end
    writeTestJson(d, '');   % no fs in test.json: the one in time.mat is used
    saveTime(d, s.data, s.channels, NaN);
    checkLoadFails(d, 'fs NaN in time.mat', 'positive number');
    saveTime(d, s.data, s.channels, Inf);
    checkLoadFails(d, 'fs Inf in time.mat', 'positive number');
    writeTestJson(d, '"fs": 1024, ');

    % columns and samples (DSR-CHK-02), non-finite samples (DSR-CHK-01)
    saveTime(d, s.data(:, 1:end - 1), s.channels, s.fs);
    checkLoadFails(d, 'fewer data columns than channel names', 'channel names but data has shape');
    saveTime(d, zeros(0, size(s.data, 2)), s.channels, s.fs);
    checkLoadFails(d, 'a record with no samples', 'channel names but data has shape');
    data = s.data;
    data(5, 3) = NaN;
    data(7, 9) = -Inf;
    saveTime(d, data, s.channels, s.fs);
    checkLoadFails(d, 'NaN and -Inf samples', sprintf('NaN or infinite samples in channel(s) %s, %s', s.channels{3}, s.channels{9}));
    copyOneFile(fullfile(src, 'time.mat'), fullfile(d, 'time.mat'));
    t = ods.loadTest(d);
    check(size(t.data, 2) == numel(s.channels), 'the restored folder loads');

    % the same for a CSV time file
    writeTestJson(d, '"fs": 1024, ', 'time.csv');
    header = strjoin(s.channels, ',');
    writeLines(fullfile(d, 'time.csv'), [header; cellstr(num2str(s.data(1:64, :), '%.6g,'))]);   % rows end in a comma
    t = ods.loadTest(d);
    check(isequal(size(t.data), [64, numel(s.channels)]), 'a CSV with a trailing comma on each row loads');
    writeLines(fullfile(d, 'time.csv'), [{strjoin(s.channels(1:end - 1), ',')}; cellstr(num2str(s.data(1:64, :), '%.6g,'))]);
    checkLoadFails(d, 'fewer CSV names than data columns', 'channel names but the first data row has');
    rows = cellstr(num2str(s.data(1:64, :), '%.6g,'));
    rows{end} = regexprep(rows{end}, '(,[^,]*){3}$', ',');   % cut off mid-write
    writeLines(fullfile(d, 'time.csv'), [header; rows]);
    checkLoadFails(d, 'a CSV whose last row is short', 'channel names but the last data row has');
    writeLines(fullfile(d, 'time.csv'), {header});
    checkLoadFails(d, 'a CSV with a header and no data', 'channel names but data has shape');
    rows = cellstr(num2str(s.data(1:64, :), '%.6g,'));
    rows{10} = regexprep(rows{10}, '^[^,]*', 'NaN');
    writeLines(fullfile(d, 'time.csv'), [header; rows]);
    checkLoadFails(d, 'a NaN in the CSV', ['NaN or infinite samples in channel(s) ' s.channels{1}]);
    delete(fullfile(d, 'time.csv'));
    writeTestJson(d, '"fs": 1024, ');

    % a second variable of the same name in a MAT file (DSR-SAFE-04): append one more element
    data = zeros(1, 1); %#ok<NASGU>
    extra = [tempname() '.mat'];
    save(extra, '-v7', 'data');
    bytes = readBytes(extra);
    delete(extra);
    out = fopen(fullfile(d, 'time.mat'), 'ab');
    fwrite(out, bytes(129:end), 'uint8');   % without its 128-byte file header
    fclose(out);
    checkLoadFails(d, 'a second "data" variable', 'more than one variable with the same name');
    copyOneFile(fullfile(src, 'time.mat'), fullfile(d, 'time.mat'));
    if ~exist('OCTAVE_VERSION', 'builtin')   % Octave cannot write a string array to a MAT file
        % A MATLAB object (here a string array) adds an unnamed element that whos does not list.
        saveTime(d, s.data, string(s.channels), s.fs);
        t = ods.loadTest(d);
        check(isequal(t.channelNames, s.channels(:)'), 'channels saved as a string array load');
        copyOneFile(fullfile(src, 'time.mat'), fullfile(d, 'time.mat'));
    end

    % a link leading outside the folder (DSR-SAFE-02, D-40): refused unless the user allows it
    checkFails(@() ods.loadTest(d, struct('allowOutsideLinks', 'yes')), 'ods:loadTest');
    checkFails(@() ods.loadTest(d, struct('allowOutsideLinks', NaN)), 'ods:loadTest');
    if ~ispc   % creating a link on Windows needs developer mode
        outside = tempname();
        copyFolderFiles(src, outside);
        cleanOutside = onCleanup(@() rmdir(outside, 's'));
        delete(fullfile(d, 'time.mat'));
        [status, msg] = system(sprintf('ln -s ''%s'' ''%s''', fullfile(outside, 'time.mat'), fullfile(d, 'time.mat')));
        check(status == 0, 'cannot create a link: %s', msg);
        checkLoadFails(d, 'a time file linked from outside', 'time.mat is a link to a file outside the test folder');
        startFolder = pwd;
        startPath = path();
        addpath(here);   % a relative entry such as addpath('matlab/tests') stops resolving after cd
        startWarnings = warning('off', 'all');   % GNU Octave warns about that entry at every cd
        restoreFolder = onCleanup(@() restoreFolderAndPath(startFolder, startPath, startWarnings));
        cd(d);   % a relative folder is relative to pwd (MATLAB's Java would use its start folder)
        checkLoadFails('.', 'the same folder given as .', 'time.mat is a link to a file outside the test folder');
        [parent, leaf] = fileparts(d);
        cd(parent);
        checkLoadFails(leaf, 'the same folder given by a relative name', 'time.mat is a link to a file outside the test folder');
        t = ods.loadTest(leaf, struct('allowOutsideLinks', true));
        check(isequal(t.data, double(s.data)), 'the linked time file loads from a relative folder when allowed');
        clear restoreFolder   % back to the start folder, path and warnings
        t = ods.loadTest(d, struct('allowOutsideLinks', true));
        check(isequal(t.data, double(s.data)), 'the linked time file loads when allowed');
        outDir = tempname();
        cleanOut = onCleanup(@() rmdir(outDir, 's'));
        evalc('ods.process(d, outDir, struct(''allowOutsideLinks'', true, ''df'', 4))');   % its summary is not needed
        check(exist(fullfile(outDir, 'ods_results.mat'), 'file') == 2, 'ods.process passes allowOutsideLinks to loadTest');
        mkdir(fullfile(d, 'raw'));
        [status, msg] = system(sprintf('ln -s ''%s'' ''%s''', fullfile(outside, 'time.mat'), fullfile(d, 'raw', 'inside.mat')));
        check(status == 0, 'cannot create a link: %s', msg);
        delete(fullfile(d, 'time.mat'));
        [status, msg] = system(sprintf('ln -s ''%s'' ''%s''', fullfile(d, 'raw', 'inside.mat'), fullfile(d, 'time.mat')));
        check(status == 0, 'cannot create a link: %s', msg);
        checkLoadFails(d, 'a chain of links that ends outside', 'outside the test folder');
        delete(fullfile(d, 'time.mat'));
        delete(fullfile(d, 'raw', 'inside.mat'));
        copyOneFile(fullfile(src, 'time.mat'), fullfile(d, 'raw', 'inside.mat'));
        [status, msg] = system(sprintf('ln -s ''%s'' ''%s''', fullfile(d, 'raw', 'inside.mat'), fullfile(d, 'time.mat')));
        check(status == 0, 'cannot create a link: %s', msg);
        t = ods.loadTest(d);
        check(size(t.data, 2) == numel(s.channels), 'a link that stays inside the folder is accepted');
    end

    % frequency resolution (DSR-CHK-05) and a constant reference (DSR-CHK-04)
    test = ods.loadTest(src);
    for df = {0, -1, NaN, 'fine', [1 2]}
        checkFails(@() ods.runPipeline(test, struct('df', df)), 'ods:runPipeline');
    end
    field = ods.loadTest(fullfile(src, '..', 'parity-field'));
    field.data(:, field.reference) = 1;
    checkFails(@() ods.runPipeline(field, struct('df', 4)), 'ods:runPipeline');
    try
        ods.runPipeline(field, struct('df', 4));
    catch err
        check(~isempty(strfind(err.message, sprintf('Reference channel ''%s'' is constant', field.channelNames{field.reference}))), ...
            'the constant reference is named: %s', err.message); %#ok<STREMP>
    end
end

function restoreFolderAndPath(folder, searchPath, warningState)
    cd(folder);
    path(searchPath);
    warning(warningState);
end

function writeTestJson(d, fsPart, timeFile)
    if nargin < 3, timeFile = 'time.mat'; end
    fid = fopen(fullfile(d, 'test.json'), 'w');
    fprintf(fid, '{%s"units": "g", "excitation_axis": "Z", "time_file": "%s"}', fsPart, timeFile);
    fclose(fid);
end

function saveTime(d, data, channels, fs) %#ok<INUSD> saved by name
    save(fullfile(d, 'time.mat'), '-v7', 'data', 'channels', 'fs');
end

function writeLines(filePath, textLines)
    fid = fopen(filePath, 'w');
    fprintf(fid, '%s\n', textLines{:});
    fclose(fid);
end

function bytes = readBytes(filePath)
    in = fopen(filePath, 'rb');
    bytes = fread(in, Inf, '*uint8');
    fclose(in);
end

function testSafeOutput()
    % Channel names and units end up in CSV files and the HTML viewer: they must not become
    % spreadsheet formulas, shift CSV columns, or act as markup (Python: tests/test_input_safety.py).
    here = fileparts(mfilename('fullpath'));
    test = ods.loadTest(fullfile(here, '..', '..', 'testdata', 'data', 'parity'));
    resp = test.responses;
    test.channelNames{resp(1)} = '=HYPERLINK("x")';
    test.channelNames{resp(2)} = 'a,b';
    test.channelNames{resp(3)} = '<!--<script>';
    res = ods.runPipeline(test, struct('df', 4, 'bandHz', [20 450]));
    res.test.units = 'g,=x';
    d = tempname();
    cleaner = onCleanup(@() rmdir(d, 's'));
    ods.exportResults(res, d);

    lines = regexp(ods.readText(fullfile(d, 'transmissibility.csv')), '\n', 'split');
    header = lines{1};
    check(~isempty(strfind(header, '"''=HYPERLINK(""x"")_mag"')), 'formula name gets a '' prefix and quotes'); %#ok<STREMP>
    check(~isempty(strfind(header, ',"a,b_mag",')), 'a name with a comma is quoted'); %#ok<STREMP>
    peaks = regexp(ods.readText(fullfile(d, 'ods_peaks.csv')), '\n', 'split');
    check(~isempty(strfind(peaks{1}, ',"disp_rel_mm_per_g,=x",')), 'units with a comma are quoted'); %#ok<STREMP>

    html = ods.readText(ods.buildViewer(res, fullfile(d, 'v.html'), '<b>title</b>'));
    check(~any(html == char(13)), 'viewer written with LF only (its CSP hashes the LF script)');
    tag = '<script id="ods-data" type="application/json">';
    i0 = strfind(html, tag) + numel(tag);
    i1 = strfind(html(i0:end), '</script>');
    block = html(i0:i0 + i1(1) - 2);
    check(~any(block == '<') && ~any(block == '>') && ~any(block == '&'), 'no markup characters in the data block');
    check(~isempty(strfind(block, '\u003c!--\u003cscript\u003e')), 'markup in a name is escaped'); %#ok<STREMP>
    check(numel(strfind(html, '</script>')) == 2, 'nothing injected after the data block');
end

function testTransientFilter()
    % Zero-phase band-pass, the integration scale (1 g at 50 Hz = 99.36 um, in antiphase) and
    % the event rule (Python: tests/test_transient.py).
    nfft = 4096; fs = 1000;
    f = (0:nfft / 2)' * fs / nfft;
    H = ods.transientFilter(nfft, fs, 10, 200);
    check(H(1) == 0 && isreal(H), 'H real with H(0) = 0');
    [~, k] = min(abs(f - 10)); checkClose(H(k), 1 / sqrt(2), 0, 0.01, 'H at hp');
    [~, k] = min(abs(f - 200)); checkClose(H(k), 1 / sqrt(2), 0, 0.01, 'H at lp');
    fs = 5120;
    t = (0:4 * fs - 1)' / fs;
    a = sin(2 * pi * 50 * t);
    [acc, d] = ods.filterAndIntegrate(a, fs, 2, [], 'g', 0);
    mid = fs + 1:3 * fs;
    B = [sin(2 * pi * 50 * t(mid)), cos(2 * pi * 50 * t(mid))];
    sc = B \ d(mid);
    expected = ods.G0() / (2 * pi * 50) ^ 2 * 1e3;
    checkClose(sc(1), -expected, 2e-3, 0, 'sine displacement amplitude and sign');
    check(abs(sc(2)) < 1e-3 * expected, 'no quadrature part');
    check(max(abs(acc(mid) - a(mid))) < 1e-3, '50 Hz is in the pass band');
    v = [0 1 0 5 0 0 4 4 0 3 0 0];
    check(isequal(ods.findEvents(v, 10, 1), [4 7 10 2]), 'events largest first, plateau at its start');
    check(isequal(ods.findEvents(v, 10, 3), [4 7 10]), 'events at least minSpacingSamples apart');
    check(isempty(ods.findEvents(zeros(1, 5), 3, 1)), 'no events in a flat line');
end

function test = shockTest()
    here = fileparts(mfilename('fullpath'));
    test = ods.loadTest(fullfile(here, '..', '..', 'testdata', 'data', 'parity-shock'));
end

function testTransientMemoryEstimate()
    % The same values as Python's test_window_memory_estimate_matches_matlab_at_the_limit, so both
    % languages accept the same windows (issue #41).
    limit = 8 * 2^30;
    check(ods.transientMemoryBytes(1000, 3) == 489216, 'small window: the filtering stage dominates');
    check(ods.transientMemoryBytes(100000, 64) == 614400000, '12 N x nch double arrays');
    check(ods.transientMemoryBytes(1398101, 64) <= limit && ods.transientMemoryBytes(1398102, 64) > limit, ...
        '64 channels: the limit falls between 1398101 and 1398102 samples');
    check(ods.transientMemoryBytes(2^24, 2) <= limit && ods.transientMemoryBytes(2^24 + 1, 2) > limit, ...
        'two channels: the FFT padding doubles one sample past 2^24');
    check(ods.transientMemoryBytes(int32(1398102), int32(64)) == ods.transientMemoryBytes(1398102, 64), ...
        'integer-class sizes give the same estimate (no int32 saturation)');
    checkFails(@() ods.transientMemoryBytes(0, 3), 'ods:transientMemoryBytes');
    checkFails(@() ods.transientMemoryBytes(1000, 2.5), 'ods:transientMemoryBytes');
end

function testTransientViews()
    % Pure rigid motion has no elastic part; an inverted control gives the same views; bad
    % options are rejected by name.
    test = shockTest();
    fs = test.fs; n = size(test.data, 1);
    t = (0:n - 1)' / fs;
    hs = @(t0, w, p) p * sin(pi * (t - t0) / w) .* (t >= t0 & t <= t0 + w);
    b = hs(0.1, 0.011, 20);
    v = [hs(0.12, 0.02, 3), -hs(0.13, 0.03, 2), zeros(n, 1)];
    alpha = [zeros(n, 1), hs(0.11, 0.025, 40), hs(0.14, 0.02, -25)];
    rig = test;
    for c = 1:size(test.data, 2)
        d = test.channelDirs(c, :);
        if c == test.control
            rig.data(:, c) = b * (d * test.excitationAxis(:));
        else
            p = test.nodeXyz(test.nodeIds == test.channelNodes(c), :);
            accv = b * test.excitationAxis(:)' + v + cross(alpha, repmat(p, n, 1), 2);
            rig.data(:, c) = accv * d';
        end
    end
    r = ods.runTransient(rig, struct('highpassHz', 4));   % 0.5 s record: highpassHz >= 4 avoids the short-window warning
    resp = test.responses;
    check(max(max(abs(r.dispRelMm(:, resp)))) > 0.01, 'rigid motion is there in the relative view');
    check(max(abs(r.dispElasticMm(:))) < 1e-9 * max(abs(r.dispRelMm(:))), 'rigid motion has no elastic part');

    ref = ods.runTransient(test);
    inv = test;
    inv.data(:, test.control) = -test.data(:, test.control);
    inv.channelDirs(test.control, :) = -test.channelDirs(test.control, :);
    r = ods.runTransient(inv);
    check(max(abs(r.dispElasticMm(:) - ref.dispElasticMm(:))) < 1e-9 * max(abs(ref.dispElasticMm(:))), 'inverted control: same elastic view');
    check(isequal([r.events.sampleIndex], [ref.events.sampleIndex]), 'inverted control: same events');
    check(strcmp(ref.eventView, 'elastic') && numel(ref.events) == 5, 'five elastic events by default');

    lastwarn('');
    ods.runTransient(test, struct('startS', 0.08, 'endS', 0.2));   % prints the expected warning
    [msg, id] = lastwarn();
    check(strcmp(id, 'ods:runTransient:shortWindow') && ~isempty(strfind(msg, '2/hp')), 'short window warns'); %#ok<STREMP>
    bad = {struct('highpassHz', 0), 'highpassHz must'; struct('highpassHz', 10, 'lowpassHz', 5), 'lowpassHz must'; ...
        struct('startS', 0.3, 'endS', 0.3), 'Window must'; struct('startS', 0.3, 'endS', 0.31), 'at least 64'; ...
        struct('baselineS', -1), 'baselineS must'};
    for i = 1:size(bad, 1)
        try
            ods.runTransient(test, bad{i, 1});
            check(false, 'option %d should be rejected', i);
        catch err
            check(~isempty(strfind(err.message, bad{i, 2})), 'message "%s" lacks "%s"', err.message, bad{i, 2}); %#ok<STREMP>
        end
    end
end

function testTransientField()
    % Without a control: absolute view only, and (before the SVD cleaning, whose subspace then
    % comes from the absolute acceleration) the absolute motion does not depend on the roles.
    test = shockTest();
    shaker = ods.runTransient(test, struct('svd', false));
    keep = setdiff(1:numel(test.channelNames), test.control);
    f = test;
    f.data = test.data(:, keep);
    f.channelNames = test.channelNames(keep);
    f.channelNodes = test.channelNodes(keep);
    f.channelDirs = test.channelDirs(keep, :);
    f.control = [];
    f.controls = zeros(1, 0);
    f.reference = find(strcmp(f.channelNames, 'N5Z'));
    f.responses = 1:numel(keep);
    f.excitationAxis = zeros(1, 0);
    r = ods.runTransient(f);
    check(isempty(r.dispElasticMm) && isempty(r.rigidProjector) && strcmp(r.eventView, 'absolute'), 'absolute view only');
    checkClose(r.dispRawMm, shaker.dispMm(:, keep), 0, 1e-12, 'absolute displacement is role-independent');
    N = r.svdNoise;
    checkClose(r.dispMm, r.dispRawMm - r.dispRawMm * N, 0, 1e-12, 'field data cleaned with I - P');
    [P, ~, ~, ~, ~] = ods.svdProjector(r.accRaw);
    checkClose(eye(size(N)) - N, P, 0, 1e-12, 'field subspace from the absolute acceleration');
    d = tempname();
    cleaner = onCleanup(@() rmdir(d, 's'));
    ods.exportTransient(r, d);
    fid = fopen(fullfile(d, 'transient_results.mat'), 'r');
    head = fread(fid, [1 19], '*char');
    fclose(fid);
    check(strcmp(head, 'MATLAB 5.0 MAT-file'), 'transient_results.mat is a v7 MAT-file (readable by MATLAB and scipy)');
    m = load(fullfile(d, 'transient_results.mat'));
    check(~isfield(m, 'disp_elastic_mm') && strcmp(m.reference_role, 'reference'), 'no elastic arrays saved');
    html = ods.readText(ods.buildTransientViewer(r, fullfile(d, 'v.html')));
    check(~isempty(strfind(html, '"control":-1')), 'viewer told there is no control'); %#ok<STREMP>
end

function testTransientSafeOutput()
    % Hostile channel names stay in their own CSV cell and cannot act as markup in the viewer.
    test = shockTest();
    resp = test.responses;
    test.channelNames{resp(1)} = '=HYPERLINK("x")';
    test.channelNames{resp(2)} = '<!--<script>';
    r = ods.runTransient(test, struct('nEvents', 2));
    d = tempname();
    cleaner = onCleanup(@() rmdir(d, 's'));
    ods.exportTransient(r, d, 100);
    ev = ods.readText(fullfile(d, 'transient_events.csv'));
    check(~isempty(strfind(ev, ',"''=HYPERLINK(""x"")",')), 'formula name defused and quoted'); %#ok<STREMP>
    lines = regexp(strtrim(ev), '\n', 'split');
    check(numel(lines) == 1 + 2 * numel(resp), 'one row per event and response channel');
    hist = ods.readText(fullfile(d, 'transient_time_histories.csv'));
    check(numel(regexp(strtrim(hist), '\n', 'split')) <= 1 + 100 + 2, 'time histories decimated');
    html = ods.readText(ods.buildTransientViewer(r, fullfile(d, 'v.html'), '<b>title</b>', 100));
    check(~any(html == char(13)), 'viewer written with LF only (its CSP hashes the LF script)');
    tag = '<script id="ods-data" type="application/json">';
    i0 = strfind(html, tag) + numel(tag);
    i1 = strfind(html(i0:end), '</script>');
    block = html(i0:i0 + i1(1) - 2);
    check(~any(block == '<') && ~any(block == '>') && ~any(block == '&'), 'no markup characters in the data block');
    check(numel(strfind(html, '</script>')) == 2, 'nothing injected after the data block');
end

function testTransientSvd()
    % SVD noise removal: the projector, the consistency of the cleaning across views, the switch
    % off, the rank option and its errors, the few-directions warning, and the saved fields.
    rng(0);
    [Q, ~] = qr(randn(30, 4), 0);
    x = (randn(2000, 4) .* [10 6 3 1.5]) * Q.' + 0.01 * randn(2000, 30);
    [P, s, nDirections, svdRank, rankAuto] = ods.svdProjector(x);
    check(nDirections == 30 && svdRank == 4 && rankAuto == 4, 'auto rank finds the four signal directions');
    checkClose(P, P.', 0, 1e-12, 'P symmetric');
    checkClose(P * P, P, 0, 1e-12, 'P idempotent');
    checkClose(P * Q, Q, 0, 1e-3, 'signal directions kept');
    checkClose(s, svd(x), 1e-8, 0, 'singular values match svd()');
    checkClose(ods.svdProjector(-x), P, 0, 1e-12, 'sign-independent');
    [P2, ~, ~, r2] = ods.svdProjector(x, 2);
    check(r2 == 2 && abs(trace(P2) - 2) < 1e-12, 'rank override');
    [Pc, sc] = ods.svdProjector([ones(2000, 1), x], [], 2:31);
    checkClose(Pc, P, 0, 1e-12, 'columns: Gram of the whole array, then the columns');
    checkClose(sc, s, 0, 1e-10 * s(1), 'columns: same singular values');   % Gram: error ~eps*s1^2/s_i, so compare against s_1
    for bad = {0, 31, 2.5, true}
        try
            ods.svdProjector(x, bad{1});
            check(false, 'rank should be rejected');
        catch err
            check(~isempty(strfind(err.message, 'svdRank must be an integer from 1 to 30')), 'bad rank message: %s', err.message); %#ok<STREMP>
        end
    end

    test = shockTest();
    on = ods.runTransient(test);
    off = ods.runTransient(test, struct('svd', false));
    resp = test.responses;
    N = on.svdNoise;
    R = on.rigidProjector;
    check(on.svdApplied && ~off.svdApplied && isempty(off.accRaw), 'svd flag and raw copies');
    checkClose(on.accRaw, off.acc, 0, 0, 'raw copy is the uncleaned data');
    checkClose(N, off.svdNoise, 0, 0, 'noise matrix computed with the switch off too');
    checkClose(R * N, N, 0, 1e-10, 'noise lies in the elastic subspace');
    rigid = test.channelDirs(resp, :) * test.excitationAxis(:);
    check(max(abs(N * rigid)) < 1e-10 * norm(rigid), 'the table translation is not noise');
    f = {'acc', 'dispMm', 'accRel', 'dispRelMm', 'accElastic', 'dispElasticMm'};
    for k = 1:numel(f)
        a = off.(f{k});
        checkClose(on.(f{k})(:, resp), a(:, resp) - a(:, resp) * N, 0, 1e-12 * max(abs(a(:))), ['cleaned ' f{k}]);
        checkClose(on.(f{k})(:, test.controls), a(:, test.controls), 0, 0, ['control untouched in ' f{k}]);
    end
    check(isequal([on.events.sampleIndex], [on.eventsSvd.sampleIndex]) ...
        && isequal([off.events.sampleIndex], [off.eventsRaw.sampleIndex]) ...
        && isequal([on.eventsRaw.sampleIndex], [off.eventsRaw.sampleIndex]), 'event sets');
    r6 = ods.runTransient(test, struct('svdRank', 6));
    check(r6.svdRank == 6 && abs(trace(R - r6.svdNoise) - 6) < 1e-9, 'svdRank option');
    bad = {struct('svd', 'yes'), 'svd must'; struct('svdRank', 0), 'svdRank must be a positive'; ...
        struct('svdRank', 2.5), 'svdRank must be a positive'; struct('svdRank', 40), 'svdRank must be an integer from 1 to'};
    for i = 1:size(bad, 1)
        try
            ods.runTransient(test, bad{i, 1});
            check(false, 'option %d should be rejected', i);
        catch err
            check(~isempty(strfind(err.message, bad{i, 2})), 'message "%s" lacks "%s"', err.message, bad{i, 2}); %#ok<STREMP>
        end
    end

    keep = [test.control, resp(1:12)];   % the control and 12 responses: 12 - 6 = 6 directions
    few = test;
    few.data = test.data(:, keep);
    few.channelNames = test.channelNames(keep);
    few.channelNodes = test.channelNodes(keep);
    few.channelDirs = test.channelDirs(keep, :);
    few.control = 1; few.controls = 1; few.reference = 1; few.responses = 2:13;
    lastwarn('');
    rf = ods.runTransient(few);
    [~, id] = lastwarn();
    check(strcmp(id, 'ods:runTransient:fewDirections') && rf.svdNDirections < 10, 'few directions warn');
    lastwarn('');
    ods.runTransient(few, struct('svdRank', 2));
    [~, id] = lastwarn();
    check(isempty(id), 'no warning with svdRank set');

    noisy = test;   % responses that are pure noise: no direction stands above it
    noisy.data(:, resp) = 0.01 * randn(size(test.data, 1), numel(resp));
    lastwarn('');
    rn = ods.runTransient(noisy);
    [~, id] = lastwarn();
    check(strcmp(id, 'ods:runTransient:noStructure') && rn.svdRankAuto == 0 && rn.svdRank == rn.svdNDirections, 'rank 0 warns and keeps all');
    rnOff = ods.runTransient(noisy, struct('svd', false));
    check(max(abs(rn.svdNoise(:))) < 1e-12 && isequal(rn.dispElasticMm, rnOff.dispElasticMm), 'rank 0 leaves the data unchanged');

    d = tempname();
    cleaner = onCleanup(@() rmdir(d, 's'));
    ods.exportTransient(on, d);
    m = load(fullfile(d, 'transient_results.mat'));
    check(m.svd_applied && m.svd_rank == on.svdRank && m.svd_n_directions == on.svdNDirections, 'svd fields saved');
    checkClose(m.svd_noise, N, 0, 0, 'noise matrix saved');
    html = ods.readText(ods.buildTransientViewer(off, fullfile(d, 'v.html')));
    check(~isempty(strfind(html, '"svd":false')) && ~isempty(strfind(html, '"svdNoise":[[')) ...
        && ~isempty(strfind(html, '"eventsRaw":[')), 'viewer gets the switch data, opening off'); %#ok<STREMP>
end

function testSharedCases()
    % Runs every language-neutral case in testdata/cases (the Python runner reads the same files).
    % Comparison rule, per element: |actual - expected| <= atol + atol_fullscale*max|expected| + rtol*|expected|.
    here = fileparts(mfilename('fullpath'));
    root = fullfile(here, '..', '..', 'testdata');
    files = dir(fullfile(root, 'cases', '*.json'));
    check(~isempty(files), 'no shared cases found in %s', root);
    for k = 1:numel(files)
        spec = jsondecode(ods.readText(fullfile(root, 'cases', files(k).name)));
        check(strcmp(spec.id, files(k).name(1:end-5)), '%s: id must equal the file name', files(k).name);
        check(~isempty(spec.checks), '%s: a case with no checks would pass vacuously', spec.id);
        golden = load(fullfile(root, spec.expected));
        test = ods.loadTest(fullfile(root, spec.input));
        if isfield(spec, 'pipeline') && strcmp(spec.pipeline, 'transient')
            o = spec.options;
            svdOn = true; svdRank = [];
            if isfield(o, 'svd'), svdOn = o.svd; end
            if isfield(o, 'svd_rank'), svdRank = o.svd_rank; end   % JSON null decodes to []
            res = ods.runTransient(test, struct('startS', o.t0, 'endS', o.t1, 'highpassHz', o.hp, 'nEvents', o.n_events, ...
                'minSpacingS', o.min_spacing, 'svd', svdOn, 'svdRank', svdRank));
            actual = transientActuals(res);
        else
            res = ods.runPipeline(test, struct('df', spec.options.df, 'bandHz', spec.options.band(:)'));
            actual = sharedActuals(res);
        end
        for c = 1:numel(spec.checks)
            ch = spec.checks(c);
            check(isfield(actual, ch.quantity), '%s: runner does not expose quantity %s', spec.id, ch.quantity);
            e = double(golden.(ch.quantity)(:));
            atol = ch.atol + ch.atol_fullscale * max([abs(e(~isnan(e))); 0]);
            checkClose(double(actual.(ch.quantity)(:)), e, ch.rtol, atol, [spec.id ':' ch.quantity]);
        end
    end
end

function a = sharedActuals(res)
    % The quantities a case may check, under the names used in the golden files.
    a.f = res.spectra.f;
    a.T = res.spectra.T;
    a.coh = res.spectra.coh;
    a.Gbb = res.spectra.Gbb;
    a.Gxx = res.spectra.Gxx;
    a.T_rel = res.Trel;
    a.T_el = res.Telastic;
    a.disp = res.dispMmPerUnit;
    a.disp_el = res.dispElasticMmPerUnit;
    a.rigid_R = res.rigidProjector;
    a.Gctrl = res.controlAsd;
    a.ctrl_scale = res.controlScale;
    a.nfft = res.spectra.nfft;
    a.n_avg = res.spectra.nAvg;
    a.peak_index = [res.peaks.binIndex];
    a.peak_f = [res.peaks.f];
    a.peak_mpc = [res.peaks.mpc];
    a.peak_coh = [res.peaks.cohWeighted];
end

function a = transientActuals(res)
    % The quantities a "pipeline": "transient" case may check (event indices are 1-based).
    a.tr_t = res.t;
    a.tr_disp = res.dispMm;
    a.tr_acc_el = res.accElastic;
    a.tr_disp_el = res.dispElasticMm;
    a.tr_table_disp = res.tableDispMm;
    a.tr_event_index = [res.events.sampleIndex];
    a.tr_event_t = [res.events.t];
    if res.svdApplied, a.tr_disp_raw = res.dispRawMm; else, a.tr_disp_raw = res.dispMm; end
    a.tr_event_index_raw = [res.eventsRaw.sampleIndex];
    a.tr_svd_rank = res.svdRank;
    a.tr_svd_dirs = res.svdNDirections;
    a.tr_svd_s = res.svdSingularValues;
    a.tr_svd_noise = res.svdNoise;
end

function testEndToEndSynthetic()
    model = ods.synthBoxModel();
    sim = ods.synthSimulate(model, 'Z', 5120, 20, 3);
    checkClose(sim.grmsInput, 6.06, 0.03, 0, 'input grms');
    d = tempname();
    ods.synthWriteTest(d, model, sim);
    res = ods.runPipeline(ods.loadTest(d), struct('df', 1.25));
    tr = load(fullfile(d, 'truth.mat'));
    resp = res.test.responses;
    rows = zeros(numel(resp), 1);
    for m = 1:numel(resp)
        c = resp(m);
        [~, a] = max(abs(res.test.channelDirs(c, :)));
        rows(m) = 3 * (res.test.channelNodes(c) - 1) + a;
    end
    df = res.spectra.f(2);
    cases = {54.6, 'rel', 0.99; 283.3, 'el', 0.98; 348.7, 'el', 0.93};
    for i = 1:size(cases, 1)
        [fn, view, macMin] = cases{i, :};
        [~, p] = min(abs([res.peaks.f] - fn));
        pk = res.peaks(p);
        check(abs(pk.f - fn) <= 1.5 * df, 'peak near %.1f Hz found at %.2f', fn, pk.f);
        [~, j] = min(abs(tr.fn - fn));
        phi = tr.phi(rows, j);
        if strcmp(view, 'rel')
            v = ods.mac(res.dispMmPerUnit(pk.binIndex, resp), phi);
        else
            v = ods.mac(res.dispElasticMmPerUnit(pk.binIndex, resp), res.rigidProjector * phi);
        end
        check(v > macMin, 'MAC at %.1f Hz = %.3f (< %.2f)', fn, v, macMin);
    end
    % compareTruth loads only fn/phi/node ids from truth.mat and matches every peak
    tbl = ods.compareTruth(res, fullfile(d, 'truth.mat'));
    check(size(tbl, 1) == numel(res.peaks) && all(isfinite(tbl(:))), 'compareTruth table');
    % exports + viewer
    out = fullfile(d, 'out');
    files = ods.exportResults(res, out);
    check(numel(files) == 5, 'export file count');
    html = ods.readText(ods.buildViewer(res, fullfile(out, 'v.html'), 'test'));
    check(isempty(strfind(html, '/*__ODS_DATA__*/')), 'placeholder replaced'); %#ok<STREMP>
    check(~isempty(strfind(html, '"rigidProjector"')), 'viewer data embedded'); %#ok<STREMP>
    rmdir(d, 's');
end

function testPublicNames()
    % Characterization test: pins today's public names (issue #35), not correct behaviour; Python:
    % tests/test_public_names.py. A rename changes a list here on purpose, in the same commit
    % (docs/se/rename-inventory.md). Through 0.7.x result structs and MAT files keep the old
    % names beside the new ones, so both stay in the lists (D-15, D-19, D-26, D-29).
    here = fileparts(mfilename('fullpath'));
    data = fullfile(here, '..', '..', 'testdata', 'data');
    d = tempname();
    cleaner = onCleanup(@() rmdir(d, 's'));
    opts = struct('df', 4, 'bandHz', [20 450]);

    test = ods.loadTest(fullfile(data, 'parity'));
    checkNames(test, {'channelDirs', 'channelNames', 'channelNodes', 'control', 'controlScheme', 'controls', ...
        'data', 'excitationAxis', 'fs', 'lines', 'nodeIds', 'nodeIsBase', 'nodeXyz', 'reference', 'responses', 'units', ...
        'excitation'}, 'test');   % last: old name, through 0.7.x
    res = ods.runPipeline(test, opts);
    spectral = {'controlAsd', 'Telastic', 'Trel', 'bandHz', 'controlScale', 'dispMmPerUnit', 'dispElasticMmPerUnit', ...
        'peaks', 'rigidProjector', 'spectra', 'test', ...
        'Gctrl', 'Tel', 'band', 'ctrlScale', 'disp', 'dispEl', 'rigidR', 'sp'};   % second line: old names, through 0.7.x
    checkNames(res, spectral, 'spectral result');
    checkNames(res.spectra, {'Gbb', 'Gxx', 'T', 'coh', 'f', 'nAvg', 'nfft'}, 'spectra');
    checkNames(res.peaks, {'cohWeighted', 'f', 'binIndex', 'indicatorDb', 'mpc', 'coh', 'index'}, 'peaks');
    matField = {'Gbb', 'Gxx', 'T', 'channel_dirs', 'channel_nodes', 'channels', 'coherence', 'disp_mm_per_unit', ...
        'f', 'fs', 'n_avg', 'nfft', 'peak_coh_weighted', 'peak_f', 'peak_index', 'peak_mpc_abs', ...
        'peak_shapes_mm_per_unit', 'reference_channel', 'reference_role'};
    matControl = [matField, {'control_asd', 'T_elastic', 'T_rel', 'control_channels', 'control_scheme', 'control_scale', ...
        'disp_elastic_mm_per_unit', 'peak_shapes_elastic_mm_per_unit', 'rigid_projector', ...
        'Gctrl', 'ctrl_scale', 'rigid_R'}];   % last line: old key names, through 0.7.x
    ods.exportResults(res, fullfile(d, 'control'));
    checkNames(load(fullfile(d, 'control', 'ods_results.mat')), matControl, 'ods_results.mat (control)');

    res = ods.runPipeline(ods.loadTest(fullfile(data, 'parity-field')), opts);
    checkNames(res, spectral, 'field spectral result');
    ods.exportResults(res, fullfile(d, 'field'));
    checkNames(load(fullfile(d, 'field', 'ods_results.mat')), matField, 'ods_results.mat (field)');

    res = ods.runTransient(shockTest(), struct());
    checkNames(res, {'acc', 'accElastic', 'accRaw', 'accRel', 'baselineS', 'dispMm', 'dispElasticMm', 'dispRawMm', ...
        'dispRelMm', 'eventView', 'events', 'eventsRaw', 'eventsSvd', 'highpassHz', 'lowpassHz', 'minSpacingS', ...
        'rigidProjector', 'svdApplied', 'svdNDirections', 'svdNoise', 'svdRank', 'svdRankAuto', 'svdSingularValues', 't', ...
        'tableAcc', 'tableDispMm', 'test', 'windowS', ...
        'accEl', 'baseline', 'disp', 'dispEl', 'dispRaw', 'dispRel', 'hp', 'lp', 'minSpacing', 'rigidR', 'svd', 'svdDirs', ...
        'svdS', 'tableDisp', 'window'}, 'transient result');   % last two lines: old names, through 0.7.x
    checkNames(res.events, {'channel', 'sampleIndex', 'normMm', 't', 'index'}, 'events');
    ods.exportTransient(res, fullfile(d, 'shock'));
    checkNames(load(fullfile(d, 'shock', 'transient_results.mat')), {'acc', 'acc_elastic', 'acc_rel', 'baseline_s', ...
        'channel_dirs', 'channel_nodes', 'channels', 'control_channels', 'disp_elastic_mm', 'disp_mm', 'disp_rel_mm', ...
        'event_channel', 'event_index', 'event_norm_mm', 'event_t', 'event_view', 'fs', 'highpass_hz', 'lowpass_hz', ...
        'min_spacing_s', 'reference_role', 'rigid_projector', 'svd_applied', 'svd_n_directions', 'svd_noise', 'svd_rank', ...
        'svd_rank_auto', 'svd_singular_values', 't', 'start_s', 'end_s', 'table_acc', 'table_disp_mm', 'units', ...
        'baseline', 'hp', 'lp', 'min_spacing', 'rigid_R', 'svd', 'svd_dirs', 'svd_s', 't0', 't1'}, ...
        'transient_results.mat');   % last key line: old names, through 0.7.x

    checkNames(ods.synthBoxModel(), {'K', 'M', 'baseIds', 'baseXyz', 'nodeXyzM', 'lines', 'nodeIds', ...
        'rigidCutoffHz', 'zetaElastic', 'zetaRigid', 'coords'}, 'synthetic model');   % coords: old name, through 0.7.x
    proj = ods.nodeProjectors(test.nodeIds, test.channelNodes, test.channelDirs, test.responses);
    checkNames(proj, {'nodeId', 'channelIdx', 'P', 'idx'}, 'node projectors');   % idx: old name, through 0.7.x
end

function testDeprecatedNames()
    % Old public names keep working through 0.7.x (issue #35, DSR-MNT-10): each old option warns
    % with ods:deprecated:<old> and gives the result of the new one; an old and its new option
    % together is an error; result structs and MAT files carry each old field or key beside the
    % new one, equal to it; ods.integrateAccel warns and forwards. Python: tests/test_deprecated_names.py.
    here = fileparts(mfilename('fullpath'));
    data = fullfile(here, '..', '..', 'testdata', 'data');
    test = ods.loadTest(fullfile(data, 'parity'));
    opts = struct('df', 4, 'bandHz', [20 450]);
    res = ods.runPipeline(test, opts);
    [old, id] = withWarning(@() ods.runPipeline(test, struct('df', 4, 'band', [20 450])));
    check(strcmp(id, 'ods:deprecated:band') && isequaln(old, res), ...
        'runPipeline band: warns, same result (%s)', id);
    checkFails(@() ods.runPipeline(test, struct('band', [20 450], 'bandHz', [20 450])), 'ods:deprecated:both');
    checkOldFields(res, {'sp', 'spectra'; 'Tel', 'Telastic'; 'disp', 'dispMmPerUnit'; 'dispEl', 'dispElasticMmPerUnit'; ...
        'rigidR', 'rigidProjector'; 'band', 'bandHz'; 'Gctrl', 'controlAsd'; 'ctrlScale', 'controlScale'}, 'spectral result');
    checkOldFields(res.peaks, {'index', 'binIndex'; 'coh', 'cohWeighted'}, 'peaks');
    checkOldFields(test, {'excitation', 'excitationAxis'}, 'test');
    checkOldFields(ods.synthBoxModel(), {'coords', 'nodeXyzM'}, 'synthetic model');
    checkOldFields(ods.nodeProjectors(test.nodeIds, test.channelNodes, test.channelDirs, test.responses), ...
        {'idx', 'channelIdx'}, 'node projectors');
    handBuilt = rmfield(test, 'excitationAxis');   % a test struct built before 0.7
    [old, id] = withWarning(@() ods.runPipeline(handBuilt, opts));
    check(strcmp(id, 'ods:deprecated:excitation') && isequaln(rmfield(old, 'test'), rmfield(res, 'test')), 'test.excitation alone: warns, same result');

    shock = shockTest();
    newOpts = struct('startS', 0.05, 'endS', 0.45, 'highpassHz', 10, 'lowpassHz', 400, 'baselineS', 0.02, ...
        'minSpacingS', 0.02, 'svd', false);
    ref = ods.runTransient(shock, newOpts);
    renames = {'t0', 'startS'; 't1', 'endS'; 'hp', 'highpassHz'; 'lp', 'lowpassHz'; 'baseline', 'baselineS'; ...
        'minSpacing', 'minSpacingS'};
    for k = 1:size(renames, 1)
        o = rmfield(newOpts, renames{k, 2});
        o.(renames{k, 1}) = newOpts.(renames{k, 2});
        [r, id] = withWarning(@() ods.runTransient(shock, o));
        check(strcmp(id, ['ods:deprecated:' renames{k, 1}]) && isequaln(rmfield(r, 'test'), rmfield(ref, 'test')), ...
            'runTransient %s: warns, same result (%s)', renames{k, 1}, id);
    end
    checkFails(@() ods.runTransient(shock, struct('hp', 10, 'highpassHz', 10)), 'ods:deprecated:both');
    checkOldFields(ref, {'window', 'windowS'; 'hp', 'highpassHz'; 'lp', 'lowpassHz'; 'baseline', 'baselineS'; ...
        'disp', 'dispMm'; 'dispRel', 'dispRelMm'; 'accEl', 'accElastic'; 'dispEl', 'dispElasticMm'; ...
        'tableDisp', 'tableDispMm'; 'rigidR', 'rigidProjector'; 'minSpacing', 'minSpacingS'; 'svd', 'svdApplied'; ...
        'svdDirs', 'svdNDirections'; 'svdS', 'svdSingularValues'; 'dispRaw', 'dispRawMm'}, 'transient result');
    checkOldFields([ref.events, ref.eventsRaw, ref.eventsSvd], {'index', 'sampleIndex'}, 'events');
    noEvents = ods.runTransient(shock, struct('nEvents', 0, 'svd', false));
    noEvents = noEvents.events;   % an empty struct array
    check(isempty(noEvents) && isfield(noEvents, 'index') && isfield(noEvents, 'sampleIndex'), 'empty events carry both names');

    % MAT files carry each renamed key under its old name too, with the same value (D-19)
    d = tempname();
    cleaner = onCleanup(@() rmdir(d, 's'));
    ods.exportResults(res, fullfile(d, 'spectral'));
    checkOldFields(load(fullfile(d, 'spectral', 'ods_results.mat')), {'rigid_R', 'rigid_projector'; 'Gctrl', 'control_asd'; ...
        'ctrl_scale', 'control_scale'}, 'ods_results.mat');
    ods.exportTransient(ref, fullfile(d, 'transient'));
    checkOldFields(load(fullfile(d, 'transient', 'transient_results.mat')), {'hp', 'highpass_hz'; 'lp', 'lowpass_hz'; ...
        'baseline', 'baseline_s'; 't0', 'start_s'; 't1', 'end_s'; 'min_spacing', 'min_spacing_s'; 'svd', 'svd_applied'; ...
        'svd_dirs', 'svd_n_directions'; 'svd_s', 'svd_singular_values'; 'rigid_R', 'rigid_projector'}, 'transient_results.mat');

    a = randn(512, 2);
    [accNew, dispNew] = ods.filterAndIntegrate(a, 1024, 5, [], 'g', 0);
    lastwarn('');
    [accOld, dispOld] = ods.integrateAccel(a, 1024, 5, [], 'g', 0);
    [~, id] = lastwarn();
    check(strcmp(id, 'ods:deprecated:integrateAccel') && isequal(accOld, accNew) && isequal(dispOld, dispNew), ...
        'integrateAccel: warns, forwards (%s)', id);
end

function [out, id] = withWarning(fn)
    % Run fn, returning its output and the identifier of the last warning it issued.
    lastwarn('');
    out = fn();
    [~, id] = lastwarn();
end

function checkFails(fn, expectedId)
    try
        fn();
    catch err
        check(strcmp(err.identifier, expectedId), 'expected error %s, got %s', expectedId, err.identifier);
        return
    end
    error('ods:tests', 'expected error %s, got none', expectedId);
end

function checkOldFields(s, renames, what)
    % Every element of struct array s carries each old field, equal to its new one.
    for k = 1:size(renames, 1)
        check(isfield(s, renames{k, 1}) && isfield(s, renames{k, 2}), '%s: fields %s and %s', what, renames{k, 1}, renames{k, 2});
        for j = 1:numel(s)
            check(isequal(s(j).(renames{k, 1}), s(j).(renames{k, 2})), '%s(%d).%s equals .%s', what, j, renames{k, 1}, renames{k, 2});
        end
    end
end

function checkNames(s, expected, what)
    % The field names of struct s are exactly the expected ones, in any order.
    actual = sort(fieldnames(s));
    expected = sort(expected(:));
    extra = setdiff(actual, expected);
    missing = setdiff(expected, actual);
    check(isempty(extra) && isempty(missing), '%s names: unexpected {%s}, missing {%s}', what, ...
        strjoin(extra(:)', ' '), strjoin(missing(:)', ' '));
end
