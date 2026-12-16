function [acc, dispMm] = integrateAccel(varargin)
%INTEGRATEACCEL Deprecated: use ods.filterAndIntegrate (same arguments and outputs).
%   [acc, dispMm] = ods.integrateAccel(...) warns (ods:deprecated:integrateAccel) and calls
%   ods.filterAndIntegrate. Kept through 0.7.x; removed in 0.8.0 (issue #35).
    warning('ods:deprecated:integrateAccel', 'ods.integrateAccel is deprecated and will be removed in 0.8.0; use ods.filterAndIntegrate');
    [acc, dispMm] = ods.filterAndIntegrate(varargin{:});
end
