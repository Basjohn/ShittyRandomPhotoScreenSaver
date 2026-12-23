.pragma library

// Pure retained column projection. Called by ordinary geometry bindings when their inputs change and by the
// selected Edit layer once to predict a discrete reorder. No saved state, provider, item or cadence lives here.
// ``order`` holds the columns that take room (openColumns).
function project(order, widths, gaps, geometry, normalizationWidth, laneWidth) {
    const result = {}
    let start = 0.0
    for (let i = 0; i < order.length; ++i) {
        const role = order[i]
        const authoredWidth = Math.max(1.0, Number(widths[role]))
        const record = geometry ? geometry[role] : null
        const scale = record && record.width_scale !== undefined ? Number(record.width_scale) : 1.0
        const offset = record && record.x_offset !== undefined ? Number(record.x_offset) : 0.0
        const x = Math.max(0.0, Math.min(Math.max(0.0, laneWidth - 1.0),
                                        start + offset * normalizationWidth))
        result[role] = {x: x, width: Math.max(1.0, Math.min(laneWidth - x, authoredWidth * scale))}
        start += authoredWidth
        if (i + 1 < order.length) {
            const pair = role + ":" + order[i + 1]
            start += Number(gaps[pair] !== undefined ? gaps[pair] : gaps.defaultGap)
        }
    }
    return result
}

// The columns of an order that take room. A column that Settings switched off (``shown[role] === false``) gives its
// own up and the others close up; unless it has a saved record: somebody then arranged the whole row around it, and
// that arrangement stays as it is.
function openColumns(order, shown, geometry) {
    return order.filter(function(role) {
        return shown[role] !== false || !!(geometry && geometry[role])
    })
}

function swapped(order, source, target) {
    const result = order.slice()
    const first = result.indexOf(source), second = result.indexOf(target)
    if (first < 0 || second < 0 || first === second)
        throw new Error("Invalid semantic column swap")
    result[first] = target
    result[second] = source
    return result
}
