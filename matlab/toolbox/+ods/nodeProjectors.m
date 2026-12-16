function proj = nodeProjectors(nodeIds, channelNodes, channelDirs, channels)
%NODEPROJECTORS Per node: channel indices and a 3 x k pseudo-inverse (sensors -> xyz).
%   proj is a struct array with fields nodeId, channelIdx (channel indices), P (3 x k). Through
%   0.7.x each element also carries the old field name idx with the same value.
%   Each sensor reads d . u, so k sensors at a node give D u = s with D (k x 3). The
%   pseudo-inverse gives least-squares u for >= 3 non-coplanar directions and the
%   minimum-norm u otherwise, i.e. unmeasured directions come out as zero motion.
    proj = struct('nodeId', {}, 'channelIdx', {}, 'P', {});
    for i = 1:numel(nodeIds)
        nodeChannels = channels(channelNodes(channels) == nodeIds(i));
        if isempty(nodeChannels), continue; end
        D = channelDirs(nodeChannels, :);
        tol = 1e-6 * max(svd(D));
        proj(end + 1) = struct('nodeId', nodeIds(i), 'channelIdx', nodeChannels(:)', 'P', pinv(D, tol)); %#ok<AGROW>
    end
    proj = ods.withOldFields(proj, {'idx', 'channelIdx'});   % old name, through 0.7.x
end
