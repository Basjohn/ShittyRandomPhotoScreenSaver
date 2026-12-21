"""Actual route resources for diagnostic delivery replay; independent of the drift geometry arena."""
from __future__ import annotations

import hashlib
from pathlib import Path

VERSION = 1
RESOURCE_MODES = {"waveform_ribbon", "extruded_spectrum", "sphere", "shockwave_grid"}


def _integer(value, name, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"invalid resource {name}: {value!r}")
    return value


def layout(declaration):
    """Validate the recorded f32 declaration and reconstruct the production layout type."""
    from rendering.native.mode import MeshAttribute, RecordLayout

    if not isinstance(declaration, dict) or set(declaration) != {"stride", "attributes"}:
        raise ValueError("invalid recorded mesh layout")
    stride = _integer(declaration["stride"], "stride", 1)
    attributes = declaration["attributes"]
    if not isinstance(attributes, list) or not attributes:
        raise ValueError("recorded mesh layout has no attributes")
    names, built = set(), []
    for attribute in attributes:
        if not isinstance(attribute, dict) or set(attribute) != {"name", "components", "offset"}:
            raise ValueError("invalid recorded mesh attribute")
        name = attribute["name"]
        if not isinstance(name, str) or not name or name in names:
            raise ValueError("invalid or duplicate recorded mesh attribute name")
        names.add(name)
        offset = _integer(attribute["offset"], "attribute offset")
        built.append(MeshAttribute(name, _integer(attribute["components"], "components", 1), offset))
    return RecordLayout(stride, tuple(built))


def mesh(owner, name, vertices, declaration, *, instances=None, instance_layout=None, storage=False, weld=False):
    return {"op": "mesh", "owner": owner, "name": str(name), "vertices": bytes(vertices),
            "layout": declaration.declaration(), "instances": None if instances is None else bytes(instances),
            "instance_layout": None if instance_layout is None else instance_layout.declaration(),
            "storage": bool(storage), "weld": bool(weld)}


def texture(owner, name, pixels, size, *, mips=False, in_frame=False, format="rgba8"):
    return {"op": "texture", "owner": owner, "name": str(name), "pixels": bytes(pixels), "size": list(size),
            "mips": bool(mips), "in_frame": bool(in_frame), "format": format}


class ResourceWriter:
    """Keep calls in order, including calls before the first retained input and on undrawn inputs."""

    def __init__(self, folder):
        self.stream = (Path(folder) / "resources.bin").open("wb")
        self.pending = []
        self.live = {}
        self.started = False
        self.initial = []

    def record(self, operation):
        self.pending.append(operation)
        key = (operation["owner"], operation["op"].removeprefix("remove_"), operation["name"])
        self.live.pop(key, None)
        if not operation["op"].startswith("remove_"):
            self.live[key] = operation

    def _encode(self, operation):
        out = dict(operation)
        for key in ("vertices", "instances", "pixels"):
            payload = out.get(key)
            if payload is not None:
                out[key] = {"offset": self.stream.tell(), "size": len(payload),
                            "sha256": hashlib.sha256(payload).hexdigest()}
                self.stream.write(payload)
        return out

    def line(self, retained):
        if not retained:
            self.pending = []
            return []
        operations, self.pending = self.pending, []
        if not self.started:
            # A trimmed stream begins with its live state. At input zero preserve every actual call, including removes.
            self.started = True
            operations = self.initial + operations
            self.initial = []
        return [self._encode(operation) for operation in operations]

    def skip(self):
        self.line(False)
        if not self.started:
            self.initial = list(self.live.values())

    def close(self):
        self.stream.close()


class ResourceReplay:
    """Validate before native work, revalidate applied batches, and restore only live resources to a fresh item."""

    def __init__(self, folder, header, inputs):
        version = header.get("resources")
        self.path = Path(folder) / "resources.bin"
        self.offset = 0
        self.total = 0
        self.versioned = version is not None
        if version is None:
            if header.get("mode") in RESOURCE_MODES:
                raise ValueError("delivery lacks actual resource history; regenerate with native_record_identity --deliveries")
            if any(row.get("resources") for row in inputs):
                raise ValueError("resource operations lack their versioned sidecar declaration")
            self.operations = {}
        else:
            if (not isinstance(version, dict) or type(version.get("version")) is not int
                    or version != {"version": VERSION, "file": "resources.bin"}):
                raise ValueError("unsupported delivery resource format; regenerate deliveries")
            try:
                self.total = self.path.stat().st_size
                source = self.path.open("rb")
            except OSError as exc:
                raise ValueError("delivery resource sidecar is missing or unreadable; regenerate deliveries") from exc
            self.operations = {}
            end, previous = 0, -1
            present = set()
            programs = {}
            with source:
                for row in inputs:
                    index = _integer(row["input"], "input")
                    if index <= previous or not isinstance(row.get("resources", []), list):
                        raise ValueError("resource deliveries require ordered unique inputs and operation lists")
                    previous = index
                    if "programs" in row:
                        values = row["programs"]
                        if not isinstance(values, dict) or any(
                                not isinstance(owner, str) or not owner.isdecimal() or int(owner) < 1
                                or str(int(owner)) != owner or type(epoch) is not int or epoch < 0
                                for owner, epoch in values.items()):
                            raise ValueError("invalid recorded program epochs")
                        if any(values.get(owner, -1) < epoch for owner, epoch in programs.items()):
                            raise ValueError("recorded program epochs went backwards or lost an item")
                        programs = values
                    if row.get("drawn"):
                        _integer(row.get("resource_owner"), "drawn item identity", 1)
                        if programs.get(str(row["resource_owner"]), 0) < 1:
                            raise ValueError("delivery lacks drawn program epoch; regenerate deliveries")
                    for operation in row.get("resources", []):
                        decoded, end = self._decode(operation, source, end, self.total)
                        key = (decoded["owner"], decoded["op"].removeprefix("remove_"), decoded["name"])
                        if decoded["op"].startswith("remove_"):
                            if key not in present:
                                raise ValueError(f"recorded removal of absent resource {key}")
                            present.remove(key)
                        else:
                            present.add(key)
                    # Retain metadata only. Replay rereads and validates the exact bytes it applies; historical
                    # replacements do not accumulate in memory (live state plus one operation's payload).
                    self.operations[index] = row.get("resources", [])
            if end != self.total:
                raise ValueError("delivery resource sidecar has unreferenced bytes")
        self.live = {}
        self.item = None
        self.owner = None
        self.program_epoch = None

    @staticmethod
    def _decode(value, source, end, total):
        if not isinstance(value, dict):
            raise ValueError("invalid resource operation")
        value = dict(value)
        kind = value.get("op")
        base = {"op", "owner", "name"}
        keys = {"mesh": base | {"vertices", "layout", "instances", "instance_layout", "storage"},
                "texture": base | {"pixels", "size", "mips", "in_frame", "format"},
                "remove_mesh": base, "remove_texture": base}
        if kind == "mesh":
            value.setdefault("weld", False)      # deliveries from before ABI 82 name none
            keys["mesh"] |= {"weld"}
        if kind not in keys or set(value) != keys[kind]:
            raise ValueError("invalid resource operation fields")
        _integer(value["owner"], "owner", 1)
        if not isinstance(value["name"], str) or not value["name"]:
            raise ValueError("invalid resource name")
        for name in ("vertices", "instances", "pixels"):
            if name not in value or value[name] is None:
                continue
            span = value[name]
            if not isinstance(span, dict) or set(span) != {"offset", "size", "sha256"}:
                raise ValueError("invalid resource byte span")
            offset = _integer(span["offset"], "offset")
            size = _integer(span["size"], "byte count")
            if offset != end or offset + size > total:
                raise ValueError("missing, truncated or unordered resource payload")
            source.seek(offset)
            data = source.read(size)
            if len(data) != size or hashlib.sha256(data).hexdigest() != span["sha256"]:
                raise ValueError("corrupt resource payload")
            value[name], end = data, offset + size
        if kind == "mesh":
            value["layout"] = layout(value["layout"])
            if not isinstance(value["vertices"], bytes) or len(value["vertices"]) % value["layout"].stride:
                raise ValueError("mesh bytes do not match the recorded layout")
            if (value["instances"] is None) != (value["instance_layout"] is None):
                raise ValueError("mesh instance bytes require their layout")
            if value["instance_layout"] is not None:
                value["instance_layout"] = layout(value["instance_layout"])
                if len(value["instances"]) % value["instance_layout"].stride:
                    raise ValueError("instance bytes do not match the recorded layout")
            if type(value["storage"]) is not bool or type(value["weld"]) is not bool:
                raise ValueError("invalid mesh storage policy")
        if kind == "texture":
            sizes = value["size"]
            if not isinstance(sizes, list) or len(sizes) != 2:
                raise ValueError("invalid recorded texture size")
            width, height = (_integer(v, "texture dimension", 1) for v in sizes)
            texel = {"rgba8": 4, "rgba16f": 8, "rgba32f": 16, "r32f": 4}.get(value["format"])
            if texel is None or not isinstance(value["pixels"], bytes) or len(value["pixels"]) != width * height * texel:
                raise ValueError("texture bytes do not match their size/format")
            if any(type(value[k]) is not bool for k in ("mips", "in_frame")):
                raise ValueError("invalid texture upload policy")
            if value["mips"] and value["format"] in ("rgba32f", "r32f"):
                raise ValueError("32-bit float texture cannot request mips")
        return value, end

    @staticmethod
    def _apply(item, operation):
        values = {k: v for k, v in operation.items() if k not in ("owner", "op", "name")}
        if operation["op"] == "mesh":
            vertices, declaration = values.pop("vertices"), values.pop("layout")
            item.mesh(operation["name"], vertices, declaration, **values)
        elif operation["op"] == "texture":
            pixels, size = values.pop("pixels"), values.pop("size")
            item.texture(operation["name"], pixels, tuple(size), **values)
        else:
            getattr(item, operation["op"])(operation["name"])

    def advance(self, row):
        operations = self.operations.get(row["input"], ())
        if not operations:
            return
        decoded = []
        offset = self.offset
        with self.path.open("rb") as source:
            if self.path.stat().st_size != self.total:
                raise ValueError("resource sidecar size changed during replay")
            for encoded in operations:
                operation, offset = self._decode(encoded, source, offset, self.total)
                decoded.append(operation)
        # A changed later payload must refuse this entire input before any of its calls reach the native item.
        self.offset = offset
        for operation in decoded:
            self._accept(operation)

    def _accept(self, operation):
        key = (operation["owner"], operation["op"].removeprefix("remove_"), operation["name"])
        if operation["op"].startswith("remove_"):
            if key not in self.live:
                raise ValueError(f"recorded removal of absent resource {key}")
            del self.live[key]
        else:
            self.live.pop(key, None)
            self.live[key] = operation
        if self.item is not None and operation["owner"] == self.owner:
            self._apply(self.item, operation)

    def fence_programs(self, programs):
        """An undrawn program edge must stop applying calls to the old program before the next eligible draw."""
        if self.item is not None and self.program_epoch != (programs or {}).get(str(self.owner)):
            self.detach()

    def attach(self, item, owner, program_epoch=None):
        if self.versioned and owner is None:
            raise ValueError("delivery lacks resource item identity; regenerate deliveries")
        self.item, self.owner = item, owner
        self.program_epoch = program_epoch
        for (resource_owner, _kind, _name), operation in self.live.items():
            if resource_owner == owner:
                self._apply(item, operation)

    def detach(self):
        self.item = self.owner = None
        self.program_epoch = None
