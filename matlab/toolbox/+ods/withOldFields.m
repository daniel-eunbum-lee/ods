function s = withOldFields(s, renames)
%WITHOLDFIELDS Add each old field name beside its new one, through 0.7.x (issue #35, D-29).
%   s = ods.withOldFields(s, renames) with s a struct or struct array and renames an n x 2
%   cellstr {old, new; ...}. Each old field gets a copy of the new field's value (MATLAB shares
%   the data in memory until one of them is changed, but save writes both), so code that reads
%   the old name keeps working; the toolbox itself reads only the new names. The old fields go in
%   0.8.0. Internal helper.
    for k = 1:size(renames, 1)
        oldName = renames{k, 1};
        newName = renames{k, 2};
        if isempty(s)   % add the field to an empty struct array, keeping its size
            emptySize = size(s);
            s(1).(oldName) = [];
            s(1) = [];
            s = reshape(s, emptySize);
        else
            [s.(oldName)] = s.(newName);
        end
    end
end
