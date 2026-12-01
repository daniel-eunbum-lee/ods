function Trel = relativeTransmissibility(T, dirs, excitation, scale)
%RELATIVETRANSMISSIBILITY Remove the rigid table motion: T_rel = T - d.e per channel.
%   T is nf x nch, dirs nch x 3, excitation 1x3. A sensor along the excitation sees the
%   table at T = 1, so T - 1 is the motion relative to the fixture. A cross-axis sensor
%   (d.e = 0) has nothing to subtract; a skewed one subtracts its projection.
%
%   Trel = ods.relativeTransmissibility(T, dirs, excitation, scale) with scale (nf x 1): the
%   table motion per unit of T's input when that is not 1. With several controls T is per
%   unit of the combined control level, and the table moves s(f).
    rigid = (dirs * excitation(:))';
    if nargin < 4 || isempty(scale)
        Trel = T - rigid;
    else
        Trel = T - scale(:) * rigid;
    end
end
