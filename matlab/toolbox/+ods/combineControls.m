function controlAsd = combineControls(Gxx, controls, gains, scheme)
%COMBINECONTROLS The control ASD a vibration controller holds to the profile, in table units.
%   controlAsd = ods.combineControls(Gxx, controls, gains, scheme) with Gxx (nf x nch), controls the
%   control columns, gains = d.e per control and scheme 'average' or 'max'. Each control's ASD
%   is divided by its gain^2 (a sensor at an angle to the excitation reads g x the table) and
%   the results are averaged or maxed line by line, as controllers do. One control: its
%   ASD / g^2 (scheme ignored). Returns nf x 1, units^2/Hz.
    G = Gxx(:, controls) ./ (gains(:)' .^ 2);
    if size(G, 2) == 1
        controlAsd = G;
    elseif strcmp(scheme, 'average')
        controlAsd = mean(G, 2);
    elseif strcmp(scheme, 'max')
        controlAsd = max(G, [], 2);
    else
        error('ods:combineControls', 'Unknown control_scheme ''%s''', char(scheme));
    end
end
