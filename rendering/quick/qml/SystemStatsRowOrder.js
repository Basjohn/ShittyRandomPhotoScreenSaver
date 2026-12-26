.pragma library

// Where a System Stats row stands, on the card and over the fullscreen Visualizer alike. The order is the model's
// (``rowOrder``: the rows the user chose, top to bottom). The GPU's row holds ``gpuPlace`` of a row while it comes or
// goes, so those after it glide; the others hold a whole one. Rows of one height count as 1 (``sizeOf`` left out).

// What stands before the row ``id``: rows, or with ``sizeOf(id)`` the sum of their sizes.
function before(order, id, gpuPlace, sizeOf) {
    let sum = 0.0
    for (const other of order) {
        if (other === id)
            return sum
        sum += (other === "gpu" ? gpuPlace : 1.0) * (sizeOf ? sizeOf(other) : 1.0)
    }
    return sum
}

// All of them together.
function total(order, gpuPlace, sizeOf) { return before(order, "", gpuPlace, sizeOf) }

// The rows over the fullscreen Visualizer, in card units: as high as what each has to say, and its bar where it has one.
const compactSizes = {"cpu": 56.0, "gpu": 56.0, "memory": 66.0, "uptime": 42.0, "network": 58.0}
const compactGap = 8.0
function compactHeight(order, gpuPlace) {
    return Math.max(1.0, total(order, gpuPlace, id => compactSizes[id] + compactGap) - compactGap)
}
