function opts = renameOptions(opts, renames, caller)
%RENAMEOPTIONS Accept old option names through 0.7.x: warn and move each to its new name (issue #35).
%   opts = ods.renameOptions(opts, renames, caller) with renames an n x 2 cellstr {old, new; ...}
%   and caller the function name the messages use. For each old field present in the struct
%   opts it warns with identifier ods:deprecated:<old> (naming the new option and 0.8.0, when
%   the old name goes) and moves the value to the new field. Giving both the old and the new
%   name is an error (ods:deprecated:both). Internal helper.
    for k = 1:size(renames, 1)
        oldName = renames{k, 1};
        newName = renames{k, 2};
        if ~isfield(opts, oldName), continue; end
        if isfield(opts, newName)
            error('ods:deprecated:both', '%s: give option %s or its deprecated old name %s, not both', caller, newName, oldName);
        end
        warning(['ods:deprecated:' oldName], ...
            '%s: option %s is deprecated and will be removed in 0.8.0; use %s', caller, oldName, newName);
        opts.(newName) = opts.(oldName);
        opts = rmfield(opts, oldName);
    end
end
