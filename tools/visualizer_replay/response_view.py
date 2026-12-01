"""Bucketed, whitelisted native response summaries without raw audio or geometry."""
from __future__ import annotations

import math

from core.visualizer_engine.native_schema import schema_for_mode, validate_record_head

_SCALARS = {
    "oscilloscope": ("u_widen", "u_bright", "u_hot", "u_bloom_strength", "osc_segments"),
    "sphere": ("sphere_u_size_pulse", "sphere_u_incoming_drive", "sphere_u_tracer_drive", "sphere_u_cohort_count"),
    "shockwave_grid": ("sky_u_midband", "sky_u_beat_pulse", "basin_u_event_count"),
    "extruded_bubble": ("specks_u_particle_activity", "beads_u_chain_activity", "bead_instances", "speck_count",
                        "trail_instances", "shells_floats", "clusters_floats"),
    "bubble": ("u_bubble_count",),
    "waveform_ribbon": ("ribbon_instances", "ribbon_vertices", "strays_vertices", "bursts_instances"),
    "spectrum": ("bar_count",),
    "extruded_spectrum": ("bar_instances",),
    "devcurve": (),
}
_ARRAYS = {
    "sphere": ("sphere_u_section_drives",),
    "shockwave_grid": ("basin_u_reaction", "basin_u_reaction_bands", "basin_u_reaction_forms",
                       "basin_u_reaction_drives"),
    "devcurve": tuple(f"u_devcurve_curve_{lane}" for lane in ("bass", "vocals", "mids", "transients")),
}
_SPECIAL = {"spectrum": ("bars", "bars_len", "peaks", "peaks_len"),
            "extruded_spectrum": ("bars", "bars_floats"), "bubble": ("u_bubbles_pos",),
            "waveform_ribbon": ("ribbon_knot_floats", "ribbon_pulse_floats", "ribbon_u_pulse_rim")}
_DERIVED = {'waveform_ribbon': ('ribbon.valid_knots', 'ribbon.pulse_samples'),
            'extruded_bubble': ('shells.positive_instances',)}
_LIMITATIONS = {"bubble": "Counts and pooled radii only; no individual geometry or trajectories.",
                "extruded_bubble": "Activity/count context and positive used standalone-shell physical radii only; "
                "not projected size, visibility, energy or total population. No coordinates, trajectories, "
                "cluster members, opacity or unused capacity.",
                "waveform_ribbon": "Structural draw counts, retained valid knot half-width/emission and strength-gated "
                "Pulse Rim field only; not acoustic energy, visible contribution or event counts. "
                "No coordinates, chronology, raw geometry, burst or cohort rows."}


class ResponseView:
    """Collect selected input indices exactly once, without retaining individual inputs."""

    def __init__(self, mode, start_input, end_input, bucket_inputs=90):
        if mode not in _SCALARS:
            raise ValueError(f"unsupported response mode {mode!r}")
        if any(isinstance(v, bool) or not isinstance(v, int) for v in (start_input, end_input, bucket_inputs)):
            raise ValueError("input bounds and bucket width must be integers")
        if start_input < 0 or end_input <= start_input or bucket_inputs <= 0:
            raise ValueError("invalid input range or bucket width")
        self.mode, self.start, self.end, self.width = mode, start_input, end_input, bucket_inputs
        self.schema = schema_for_mode(mode)
        self.names = _SCALARS[mode] + _ARRAYS.get(mode, ()) + _SPECIAL.get(mode, ())
        self._next = start_input
        self._buckets = []

    @staticmethod
    def _finite(value):
        value = float(value)
        if not math.isfinite(value):
            raise ValueError("non-finite response field")
        return value

    def _pool(self, metrics, name, values):
        values = tuple(self._finite(value) for value in values)
        if values:
            # Divide before summing so a finite mean does not overflow its intermediate sum.
            try:
                mean = math.fsum(value / len(values) for value in values)
            except OverflowError as exc:
                raise ValueError("response mean overflow") from exc
            metrics[name + ".mean"] = self._finite(mean)
            metrics[name + ".max"] = max(values)
            if self.mode == "devcurve":
                metrics[name + ".range"] = self._finite(max(values) - min(values))

    def _values(self, payload):
        validate_record_head(payload, self.schema)
        data = self.schema.layout.unpack(payload, names=self.names)
        for name, kind, limit in self.schema.checks:
            if name in data and kind == "at_most" and data[name] > limit:
                raise ValueError(f"{name} exceeds its native bound")
        metrics = {name: self._finite(data[name]) for name in _SCALARS[self.mode]}
        for name in _ARRAYS.get(self.mode, ()):
            value = data[name]
            self._pool(metrics, name, value if isinstance(value, tuple) else (value,))
        if self.mode == "spectrum":
            for name in ("bars", "peaks"):
                used = data[name + "_len"]
                if used > len(data[name]):
                    raise ValueError(f"{name} length exceeds capacity")
                self._pool(metrics, name, data[name][:used])
        elif self.mode == "extruded_spectrum":
            from rendering.native.extruded_spectrum_values import BAR_FLOATS

            used = data["bars_floats"]
            if used > len(data["bars"]) or used % BAR_FLOATS or data["bar_instances"] * BAR_FLOATS > used:
                raise ValueError("invalid Extruded Spectrum bar length")
            rows = data["bars"][:data["bar_instances"] * BAR_FLOATS]
            self._pool(metrics, "bars.level", rows[0::BAR_FLOATS])
            self._pool(metrics, "bars.peak", rows[1::BAR_FLOATS])
        elif self.mode == "bubble":
            count = data["u_bubble_count"]
            if count > len(data["u_bubbles_pos"]):
                raise ValueError("bubble count exceeds position capacity")
            self._pool(metrics, "bubble.radius", (row[2] for row in data["u_bubbles_pos"][:count]))
        elif self.mode == "waveform_ribbon":
            self._waveform_values(metrics, data, payload)
        elif self.mode == "extruded_bubble":
            self._shell_values(metrics, data, payload)
        return metrics

    def _shell_values(self, metrics, data, payload):
        """The actual standalone-shell stream's used physical-radius lane; never unpack its fixed capacity."""
        import numpy as np
        from rendering.gl_programs.extruded_bubble_scene import SHELL_FLOATS

        field = self.schema.layout.field('shells')
        used = data['shells_floats']
        if used > field.count or used % SHELL_FLOATS:
            raise ValueError('invalid Extruded Bubble shell length')
        values = np.frombuffer(memoryview(payload)[field.offset:field.offset + used * 4], dtype='<f4')
        radii = values[3::SHELL_FLOATS]  # aSphere.w; the nominal lens radius is a different lane
        if not np.isfinite(radii).all():
            raise ValueError('non-finite used Extruded Bubble shell radius')
        positive = radii[radii > 0]
        metrics['shells.positive_instances'] = float(len(positive))
        self._pool(metrics, 'shells.radius', positive)

    def _waveform_values(self, metrics, data, payload):
        """Read only used stream bytes; never expand fixed native capacities into Python tuples."""
        import numpy as np
        from core.ribbon_geometry import MAX_PATH_SAMPLES
        from core.ribbon_packet import KNOT_ROWS, METADATA_BYTES, RIBBON_BYTES

        def stream(name, used):
            field = self.schema.layout.field(name)
            if used > field.count:
                raise ValueError(f'{name} length exceeds capacity')
            return np.frombuffer(memoryview(payload)[field.offset:field.offset + used * 4], dtype='<f4')

        used, count = data['ribbon_knot_floats'], data['ribbon_instances']
        if used * 4 != count * RIBBON_BYTES:
            raise ValueError('invalid Waveform knot length')
        paths = stream('ribbon_knots', used).reshape(count, RIBBON_BYTES // 16, 4)
        widths, emission = [], []
        for path in paths:
            header = (path[0, 0], path[1, 1], path[1, 2])
            if any(not math.isfinite(float(v)) or float(v) != int(v) for v in header):
                raise ValueError('invalid Waveform ring header')
            retained, start, capacity = (int(v) for v in header)
            if not 2 <= capacity <= MAX_PATH_SAMPLES or not 0 <= start < capacity or not 0 <= retained <= capacity:
                raise ValueError('invalid Waveform ring bounds')
            knots = path[METADATA_BYTES // 16:].reshape(MAX_PATH_SAMPLES, KNOT_ROWS, 4)
            for offset in range(retained):
                knot = knots[(start + offset) % capacity]
                valid = self._finite(knot[1, 2])
                if valid > .5:
                    widths.append(knot[0, 3])
                    emission.append(knot[3, 3])
        self._pool(metrics, 'ribbon.half_width', widths)
        self._pool(metrics, 'ribbon.emission', emission)
        metrics['ribbon.valid_knots'] = float(len(widths))
        strength = self._finite(data['ribbon_u_pulse_rim'][2])
        pulse_used = data['ribbon_pulse_floats']
        metrics['ribbon.pulse_samples'] = float(pulse_used if strength > 0 else 0)
        if strength > 0:
            if not pulse_used:
                raise ValueError('active Waveform Pulse Rim has no samples')
            self._pool(metrics, 'ribbon.pulse', stream('ribbon_pulse', pulse_used))

    def add(self, index, native):
        if isinstance(index, bool) or not isinstance(index, int) or index != self._next or index >= self.end:
            raise ValueError("response inputs must be contiguous and inside the selected range")
        if not isinstance(native, dict) or not isinstance(native.get("drawn"), bool):
            raise ValueError("response input needs a drawn boolean")
        metrics = self._values(native["record"]) if native["drawn"] else {}
        if (index - self.start) % self.width == 0:
            self._buckets.append({"start_input": index, "end_input": min(index + self.width, self.end),
                                  "count": 0, "drawn": 0, "undrawn": 0, "metrics": {}})
        bucket = self._buckets[-1]
        bucket["count"] += 1
        bucket["drawn" if native["drawn"] else "undrawn"] += 1
        for name, value in metrics.items():
            stats = bucket["metrics"].setdefault(name, {"count": 0, "min": value, "max": value, "mean": 0.0})
            stats["count"] += 1
            stats["min"] = min(stats["min"], value)
            stats["max"] = max(stats["max"], value)
            count = stats["count"]
            stats["mean"] = self._finite(stats["mean"] * ((count - 1) / count) + value / count)
        self._next += 1

    def entry(self):
        if self._next != self.end:
            raise ValueError("response input range is incomplete")
        buckets = []
        for bucket in self._buckets:
            metrics = {name: dict(s) for name, s in bucket["metrics"].items()}
            buckets.append({**bucket, "metrics": metrics})
        return {"format": "native_response_view", "version": 1, "mode": self.mode,
                "schema_id": self.schema.schema_id, "layout_fingerprint": self.schema.layout.fingerprint(),
                "start_input": self.start, "end_input": self.end, "bucket_inputs": self.width,
                "limitations": _LIMITATIONS.get(self.mode, "Aggregates only; not a pixel or audio oracle."),
                "buckets": buckets}


def _pool_groups(mode):
    names = _ARRAYS.get(mode, ()) + {"spectrum": ("bars", "peaks"),
        "extruded_spectrum": ("bars.level", "bars.peak"), "bubble": ("bubble.radius",),
        "waveform_ribbon": ("ribbon.half_width", "ribbon.emission", "ribbon.pulse"),
        "extruded_bubble": ("shells.radius",)}.get(mode, ())
    suffixes = ("mean", "max", "range") if mode == 'devcurve' else ("mean", "max")
    return {name: {name + '.' + suffix for suffix in suffixes} for name in names}


def _metric_names(mode):
    return set(_SCALARS[mode]) | set(_DERIVED.get(mode, ())), set().union(*_pool_groups(mode).values())


def _validated_view(view):
    """Validate only the public format; never return unvalidated values to a caller."""
    keys = {"format", "version", "mode", "schema_id", "layout_fingerprint", "start_input", "end_input",
            "bucket_inputs", "limitations", "buckets"}
    if (not isinstance(view, dict) or set(view) != keys or view["format"] != "native_response_view"
            or type(view["version"]) is not int or view["version"] != 1):
        raise ValueError("invalid response view format")
    mode = view["mode"]
    if not isinstance(mode, str) or mode not in _SCALARS:
        raise ValueError("unknown response view mode")
    schema = schema_for_mode(mode)
    if (type(view["schema_id"]) is not int or view["schema_id"] != schema.schema_id
            or view["layout_fingerprint"] != schema.layout.fingerprint()):
        raise ValueError("response view schema differs")
    start, end, width = (view[k] for k in ("start_input", "end_input", "bucket_inputs"))
    if any(type(v) is not int for v in (start, end, width)) or start < 0 or end <= start or width <= 0:
        raise ValueError("invalid response view range")
    expected_limit = _LIMITATIONS.get(mode, "Aggregates only; not a pixel or audio oracle.")
    if view["limitations"] != expected_limit or not isinstance(view["buckets"], list):
        raise ValueError("invalid response view metadata")
    buckets = view["buckets"]
    if len(buckets) != (end - start + width - 1) // width:
        raise ValueError("invalid response bucket count")
    scalars, pooled = _metric_names(mode)
    groups = _pool_groups(mode)
    fixed = set().union(*(groups[name] for name in _ARRAYS.get(mode, ())))
    for index, bucket in enumerate(buckets):
        if not isinstance(bucket, dict) or set(bucket) != {"start_input", "end_input", "count", "drawn", "undrawn", "metrics"}:
            raise ValueError("invalid response bucket")
        lo, hi = start + index * width, min(start + (index + 1) * width, end)
        count, drawn, undrawn = (bucket[k] for k in ("count", "drawn", "undrawn"))
        if (type(bucket["start_input"]) is not int or type(bucket["end_input"]) is not int
                or (bucket["start_input"], bucket["end_input"]) != (lo, hi)
                or any(type(v) is not int or v < 0 for v in (count, drawn, undrawn))
                or count != hi - lo or drawn + undrawn != count):
            raise ValueError("invalid response bucket span or counts")
        metrics = bucket["metrics"]
        if not isinstance(metrics, dict) or not set(metrics) <= scalars | pooled:
            raise ValueError("unknown response metric")
        if (drawn and not scalars | fixed <= set(metrics)) or (not drawn and metrics):
            raise ValueError("missing required response metrics")
        for name, stats in metrics.items():
            if not isinstance(stats, dict) or set(stats) != {"count", "min", "max", "mean"}:
                raise ValueError("invalid response statistics")
            n = stats["count"]
            if type(n) is not int or n <= 0 or n > drawn or (name in scalars | fixed and n != drawn):
                raise ValueError("invalid response statistic count")
            values = [stats[k] for k in ("min", "max", "mean")]
            try:
                valid = all(not isinstance(v, bool) and isinstance(v, (float, int)) and math.isfinite(v)
                            for v in values)
            except OverflowError:
                valid = False
            if not valid:
                raise ValueError("invalid response statistic values")
            low, high, mean = values
            tolerance = 1e-12 * max(1.0, abs(low), abs(high))
            if low > high or mean < low - tolerance or mean > high + tolerance:
                raise ValueError("invalid response statistic order")
        for group in groups.values():
            present = group & set(metrics)
            if present and (present != group or len({metrics[name]['count'] for name in present}) != 1):
                raise ValueError('incomplete response metric group')
        count_name = {"bubble": "u_bubble_count", "extruded_spectrum": "bar_instances",
                      "extruded_bubble": "shells.positive_instances"}.get(mode)
        if drawn and count_name is not None:
            positive = metrics[count_name]["max"] > 0
            present = pooled & set(metrics)
            if (positive and present != pooled) or (not positive and present):
                raise ValueError("response pools disagree with instance count")
            if positive and metrics[count_name]["min"] > 0 and any(metrics[name]["count"] != drawn for name in present):
                raise ValueError("response pool count disagrees with instance count")
        if mode == 'extruded_bubble' and drawn:
            from rendering.gl_programs.extruded_bubble_scene import SHELL_FLOATS

            used = metrics['shells_floats']
            count = metrics['shells.positive_instances']
            if (any(used[k] < 0 or used[k] % SHELL_FLOATS for k in ('min', 'max'))
                    or used['max'] > schema.layout.field('shells').count
                    or any(count[k] < 0 or count[k] != int(count[k]) for k in ('min', 'max'))
                    or count['max'] > used['max'] / SHELL_FLOATS
                    or any(metrics[name]['min'] <= 0 for name in pooled & set(metrics))):
                raise ValueError('invalid Extruded Bubble shell response count or radius')
        if mode == 'extruded_spectrum':
            present = pooled & set(metrics)
            if present and (present != pooled or len({metrics[name]['count'] for name in present}) != 1):
                raise ValueError('inconsistent Extruded Spectrum response groups')
        if mode == 'waveform_ribbon':
            knots = groups['ribbon.half_width'] | groups['ribbon.emission']
            present = knots & set(metrics)
            if present and (present != knots or len({metrics[name]['count'] for name in present}) != 1):
                raise ValueError('inconsistent Waveform knot response groups')
            for count_name, group in (('ribbon.valid_knots', knots),
                                      ('ribbon.pulse_samples', groups['ribbon.pulse'])):
                if not drawn:
                    continue
                positive = metrics[count_name]['max'] > 0
                if (bool(group & set(metrics)) != positive
                        or positive and metrics[count_name]['min'] > 0
                        and any(metrics[name]['count'] != drawn for name in group)):
                    raise ValueError('Waveform response pools disagree with used sample count')
    return view


def compare_views(accepted, current, max_changes=20):
    """Compare validated bucket summaries; reject incompatible or malformed inputs."""
    if type(max_changes) is not int or max_changes < 0:
        raise ValueError("max_changes must be a nonnegative integer")
    left, right = _validated_view(accepted), _validated_view(current)
    identity = ("format", "version", "mode", "schema_id", "layout_fingerprint", "start_input", "end_input", "bucket_inputs")
    if any(left[k] != right[k] for k in identity):
        raise ValueError("response views are incompatible")
    changes, changed_buckets, changed_metrics = [], 0, 0
    for index, (a, b) in enumerate(zip(left["buckets"], right["buckets"])):
        delta = []
        for key in ("drawn", "undrawn"):
            if a[key] != b[key]:
                delta.append({"bucket": index, "metric": key, "before": a[key], "after": b[key]})
        for name in sorted(set(a["metrics"]) | set(b["metrics"])):
            before, after = a["metrics"].get(name), b["metrics"].get(name)
            if before != after:
                delta.append({"bucket": index, "metric": name, "before": before, "after": after})
        if delta:
            changed_buckets += 1
            changed_metrics += len(delta)
            changes.extend(delta[:max(0, max_changes - len(changes))])
    return {"identical": changed_metrics == 0, "changed_buckets": changed_buckets,
            "changed_metrics": changed_metrics, "changes": changes, "truncated": changed_metrics > len(changes)}
