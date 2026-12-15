function [P, singularValues, nDirections, svdRank, rankAuto] = svdProjector(x, svdRank, columns)
%SVDPROJECTOR Projector onto the dominant right singular vectors of x(:, columns) (twin of Python's svd_projector).
%   [P, singularValues, nDirections, svdRank, rankAuto] = ods.svdProjector(x)
%   [...] = ods.svdProjector(x, svdRank, columns)   % svdRank: [] for automatic; columns: [] for all
%   P (nc x nc) = V_r V_r' is symmetric and idempotent, whatever signs the singular vectors get.
%   singularValues (s): descending. nDirections (n): non-null directions (s > 1e-6 s_1; rigid-body
%   removal leaves nc - 6). The automatic rank keeps s_i > omega(beta) median(s_1..s_n), with the
%   paper's aspect ratio beta = n/N (aspectRatio in the code: beta is a MATLAB function)
%   (Gavish & Donoho 2014, optimal hard threshold for an unknown noise level): uncorrelated sensor
%   noise spreads evenly over all directions and forms the median; the motion stands above it.
%   V and s come from the eigen-decomposition of the small Gram matrix x'x rather than a full SVD
%   (which also builds the N x nc U); squaring resolves s only to ~1.5e-8 s_1, hence the 1e-6
%   null tolerance. See docs/method.md section 8.
    if nargin < 2, svdRank = []; end
    if nargin < 3, columns = []; end
    if ~ismatrix(x) || size(x, 2) == 0
        error('ods:svdProjector', 'svdProjector needs an (N, channels) array with at least one channel');
    end
    G = x.' * x;
    if ~isempty(columns), G = G(columns, columns); end
    [V, W] = eig((G + G.') / 2);
    [eigvals, order] = sort(diag(W), 'descend');
    V = V(:, order);
    singularValues = sqrt(max(eigvals, 0));
    if singularValues(1) > 0
        nDirections = sum(singularValues > 1e-6 * singularValues(1));
    else
        nDirections = 0;
    end
    if nDirections == 0
        rankAuto = 0;
    else
        aspectRatio = nDirections / max(size(x, 1), nDirections);
        omega = 0.56 * aspectRatio ^ 3 - 0.95 * aspectRatio ^ 2 + 1.82 * aspectRatio + 1.43;
        rankAuto = sum(singularValues(1:nDirections) > omega * median(singularValues(1:nDirections)));
    end
    if isempty(svdRank)
        svdRank = rankAuto;
    elseif ~(isscalar(svdRank) && isnumeric(svdRank) && isfinite(svdRank) && svdRank == round(svdRank) && svdRank >= 1 && svdRank <= nDirections)
        error('ods:svdProjector', 'svdRank must be an integer from 1 to %d (the non-null directions of the data)', nDirections);
    end
    Vr = V(:, 1:svdRank);
    P = Vr * Vr.';
end
