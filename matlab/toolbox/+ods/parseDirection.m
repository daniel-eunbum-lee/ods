function vector = parseDirection(dirText)
%PARSEDIRECTION '+X', '-z', 'Y' or 'dx dy dz' -> 1x3 unit vector (global axes).
    spec = upper(strtrim(dirText));
    axisChar = regexprep(spec, '^[+-]', '');
    names = 'XYZ';
    if numel(axisChar) == 1 && any(axisChar == names)
        vector = double(names == axisChar);
        if spec(1) == '-'
            vector = -vector;
        end
        return
    end
    parts = strsplit(strtrim(strrep(spec, ',', ' ')));
    vector = str2double(parts);
    if numel(vector) ~= 3 || any(isnan(vector)) || norm(vector) == 0
        error('ods:parseDirection', 'Bad direction ''%s'': use +X/-Y/Z or three components', dirText);
    end
    vector = vector / norm(vector);
end
