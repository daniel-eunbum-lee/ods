function model = synthBoxModel()
%SYNTHBOXMODEL 9-node lumped-mass box on 4 corner isolators (same model as Python).
%   * 8 corners joined by axial bar springs (12 edges + 6 face diagonals): stiff box,
%     elastic modes from ~220 Hz up.
%   * 4 isolators (axis-aligned kx/ky/kz) from the bottom corners to the table:
%     rigid-body modes 33-87 Hz.
%   * Top-panel centre node on bushings soft in Z only: "panel drum" mode ~283 Hz.
%   * +0.8 kg on one top corner so bounce/pitch/roll couple under single-axis input.
%   Units: m, kg, N/m. Fields: nodeIds, nodeXyzM (n x 3, m), M, K, lines, baseIds, baseXyz,
%   zetaRigid, zetaElastic, rigidCutoffHz. Through 0.7.x model also carries the old field name
%   coords with the same value.
    boxXM = 0.30; boxYM = 0.20; boxZM = 0.15;
    corners = [0 0 0; boxXM 0 0; boxXM boxYM 0; 0 boxYM 0];
    nodeXyzM = [corners; corners(:, 1:2), repmat(boxZM, 4, 1); boxXM / 2, boxYM / 2, boxZM];
    n = size(nodeXyzM, 1);

    massesKg = repmat(0.35, n, 1);
    massesKg(7) = massesKg(7) + 0.80;
    massesKg(9) = 0.20;
    M = diag(repelem(massesKg, 3));

    K = zeros(3 * n);
    kBarNPerM = 1.0e7;
    edges = [1 2; 2 3; 3 4; 4 1; 5 6; 6 7; 7 8; 8 5; 1 5; 2 6; 3 7; 4 8];
    diagonals = [1 3; 5 7; 1 6; 2 7; 3 8; 4 5];
    bars = [edges; diagonals];
    for e = 1:size(bars, 1)
        a = bars(e, 1); b = bars(e, 2);
        u = nodeXyzM(b, :) - nodeXyzM(a, :);
        u = u / norm(u);
        K = assemblePair(K, a, b, kBarNPerM * (u' * u));
    end
    kIsoNPerM = diag([5.0e4, 5.0e4, 1.2e5]);       % grounded: acts on motion relative to the table
    for i = 1:4
        d = 3 * i - 2:3 * i;
        K(d, d) = K(d, d) + kIsoNPerM;
    end
    for c = 5:8
        K = assemblePair(K, 9, c, diag([2.0e6, 2.0e6, 1.5e5]));
    end

    isolatorHeightM = 0.03;
    model.nodeIds = (1:n)';
    model.nodeXyzM = nodeXyzM;
    model.M = M;
    model.K = K;
    model.baseIds = (101:104)';
    model.baseXyz = corners - [0 0 isolatorHeightM];
    model.lines = [edges; 5 9; 6 9; 7 9; 8 9; (101:104)', (1:4)'; 101 102; 102 103; 103 104; 104 101];
    model.zetaRigid = 0.04;
    model.zetaElastic = 0.02;
    model.rigidCutoffHz = 200;
    model.coords = model.nodeXyzM;   % old name, through 0.7.x (issue #35)
end

function K = assemblePair(K, i, j, ke)
    a = 3 * i - 2:3 * i;
    b = 3 * j - 2:3 * j;
    K(a, a) = K(a, a) + ke;
    K(b, b) = K(b, b) + ke;
    K(a, b) = K(a, b) - ke;
    K(b, a) = K(b, a) - ke;
end
