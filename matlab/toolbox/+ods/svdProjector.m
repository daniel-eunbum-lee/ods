function [P, s, dirs, rank, rankAuto] = svdProjector(x, rank, columns)
%SVDPROJECTOR Projector onto the dominant right singular vectors of x(:, columns) (twin of Python's svd_projector).
%   [P, s, dirs, rank, rankAuto] = ods.svdProjector(x)
%   [...] = ods.svdProjector(x, rank, columns)   % rank: [] for automatic; columns: [] for all
%   P (nc x nc) = V_r V_r' is symmetric and idempotent, whatever signs the singular vectors get.
%   s: singular values, descending. dirs: non-null directions (s > 1e-6 s_1; rigid-body removal
%   leaves nc - 6). The automatic rank keeps s_i > omega(beta) median(s_1..s_dirs), beta = dirs/N
%   (Gavish & Donoho 2014, optimal hard threshold for an unknown noise level): uncorrelated sensor
%   noise spreads evenly over all directions and forms the median; the motion stands above it.
%   V and s come from the eigen-decomposition of the small Gram matrix x'x rather than a full SVD
%   (which also builds the N x nc U); squaring resolves s only to ~1.5e-8 s_1, hence the 1e-6
%   null tolerance. See docs/method.md section 8.
    if nargin < 2, rank = []; end
    if nargin < 3, columns = []; end
    if ~ismatrix(x) || size(x, 2) == 0
        error('ods:svdProjector', 'svdProjector needs an (N, channels) array with at least one channel');
    end
    G = x.' * x;
    if ~isempty(columns), G = G(columns, columns); end
    [V, W] = eig((G + G.') / 2);
    [w, order] = sort(diag(W), 'descend');
    V = V(:, order);
    s = sqrt(max(w, 0));
    if s(1) > 0
        dirs = sum(s > 1e-6 * s(1));
    else
        dirs = 0;
    end
    if dirs == 0
        rankAuto = 0;
    else
        beta = dirs / max(size(x, 1), dirs);
        omega = 0.56 * beta ^ 3 - 0.95 * beta ^ 2 + 1.82 * beta + 1.43;
        rankAuto = sum(s(1:dirs) > omega * median(s(1:dirs)));
    end
    if isempty(rank)
        rank = rankAuto;
    elseif ~(isscalar(rank) && isnumeric(rank) && isfinite(rank) && rank == round(rank) && rank >= 1 && rank <= dirs)
        error('ods:svdProjector', 'svdRank must be an integer from 1 to %d (the non-null directions of the data)', dirs);
    end
    Vr = V(:, 1:rank);
    P = Vr * Vr.';
end
