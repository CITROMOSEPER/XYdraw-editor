# XYdraw Editor — importer3d.py
# OBJ and STL importers for 3D objects.
#
# Unit convention:
#   The mesh is centred at the world origin and auto-scaled so its longest
#   dimension fits AUTOSCALE_TARGET world units. The dialog's Scale (%)
#   applies an additional multiplier on top of that baseline
#   (100 % = keep the auto-scaled result).
#
# Axis convention:
#   XYdraw uses Y-up.  STL files use Z-up (the format specification mandates
#   no particular convention, but virtually all CAD/slicer software writes
#   Z-up STL).  After parsing, STL triangles are remapped:
#       editor_x = stl_x   (unchanged)
#       editor_y = stl_z   (STL up    → editor up)
#       editor_z = stl_y   (STL depth → editor depth)
#   OBJ files have no mandated axis convention so no remapping is applied.
#
# Fan-triangulation:
#   Polygon3D is a single triangle. Faces with >3 vertices are fan-triangulated:
#   [v0,v1,v2,v3] → (v0,v1,v2), (v0,v2,v3).
#
# Performance warning:
#   The DAC renders one dot-sequence per polygon edge per frame, so meshes with
#   many triangles degrade quickly on real oscilloscope hardware. A warning fires
#   above POLY_WARN_LIMIT triangles.

import struct, os
from project import Polygon3D

INT16_MAX        = 32767
INT16_MIN        = -32768
POLY_WARN_LIMIT  = 200
AUTOSCALE_TARGET = 200   # world units for the longest bounding-box dimension


def _clamp_i16(v):
    return max(INT16_MIN, min(INT16_MAX, int(round(v))))


def _swap_yz(triangles):
    """
    Remap STL's Z-up coordinate system to XYdraw's Y-up system.

    STL convention  →  XYdraw convention
        X (right)   →  X (right)   [unchanged]
        Y (depth)   →  Z (depth)
        Z (up)      →  Y (up)

    Only called for STL imports; OBJ has no mandated axis convention.
    """
    result = []
    for tri in triangles:
        result.append(tuple(
            (v[0], v[2], v[1]) for v in tri   # new: (x, z, y)
        ))
    return result


def _center_and_autoscale(triangles, target_size=AUTOSCALE_TARGET):
    """
    Translate the mesh bounding-box centroid to the world origin and uniformly
    scale so the longest axis equals target_size world units.

    Returns (scaled_triangles, scale_factor_applied).

    Without this step, meshes stored in metres (e.g. Blender's default) have
    sub-unit vertex coordinates that _clamp_i16() rounds to zero, making the
    entire import invisible.
    """
    if not triangles:
        return triangles, 1.0
    all_verts = [v for tri in triangles for v in tri]
    min_x = min(v[0] for v in all_verts); max_x = max(v[0] for v in all_verts)
    min_y = min(v[1] for v in all_verts); max_y = max(v[1] for v in all_verts)
    min_z = min(v[2] for v in all_verts); max_z = max(v[2] for v in all_verts)
    cx = (min_x + max_x) / 2
    cy = (min_y + max_y) / 2
    cz = (min_z + max_z) / 2
    max_dim = max(max_x - min_x, max_y - min_y, max_z - min_z)
    scale = (target_size / max_dim) if max_dim > 1e-9 else 1.0
    scaled = []
    for tri in triangles:
        scaled.append(tuple(
            ((v[0] - cx) * scale, (v[1] - cy) * scale, (v[2] - cz) * scale)
            for v in tri
        ))
    return scaled, scale


def _fan_triangulate(face_indices, vertices):
    """Fan-triangulate a polygon face given 0-based vertex indices."""
    tris = []
    v0 = vertices[face_indices[0]]
    for i in range(1, len(face_indices) - 1):
        tris.append((v0, vertices[face_indices[i]], vertices[face_indices[i+1]]))
    return tris


# ── OBJ parser ────────────────────────────────────────────────────────────────

def parse_obj(path):
    """
    Parse a Wavefront OBJ file.
    Returns (triangles, warnings) where each triangle is
    ((x,y,z),(x,y,z),(x,y,z)) in raw file units.
    """
    vertices = []
    triangles = []
    warnings = []
    skipped = 0

    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if parts[0] == "v":
                try:
                    vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
                except (IndexError, ValueError):
                    warnings.append(f"Line {lineno}: malformed vertex, skipped.")
            elif parts[0] == "f":
                # Accept "v", "v/vt", "v/vt/vn", "v//vn" — take first field only
                try:
                    idxs = [int(p.split("/")[0]) for p in parts[1:]]
                    resolved = [
                        idx - 1 if idx > 0 else len(vertices) + idx
                        for idx in idxs
                    ]
                    if len(resolved) < 3:
                        warnings.append(f"Line {lineno}: face has <3 vertices, skipped.")
                        continue
                    triangles.extend(_fan_triangulate(resolved, vertices))
                except (IndexError, ValueError):
                    skipped += 1

    if skipped:
        warnings.append(f"{skipped} face line(s) could not be parsed and were skipped.")
    return triangles, warnings


# ── STL parser ────────────────────────────────────────────────────────────────

def _is_binary_stl(path):
    """
    Distinguish binary from ASCII STL.

    A binary STL file is at least 84 + N*50 bytes, where N is the triangle
    count stored at byte offset 80. Many CAD tools (SolidWorks, Fusion 360,
    etc.) append extra metadata *after* the triangle records, making the file
    *larger* than the minimum — the old strict equality check (±4 bytes)
    rejected those files, causing them to be parsed as ASCII and producing
    "No triangles found".

    ASCII STL files start with printable text; the 4 bytes at offset 80
    interpreted as a little-endian uint32 yield a count that makes the
    expected minimum size astronomically large (>> actual file size), so the
    check reliably returns False for ASCII files.
    """
    size = os.path.getsize(path)
    if size < 84:
        return False
    with open(path, "rb") as f:
        f.read(80)
        count = struct.unpack("<I", f.read(4))[0]
    expected_min = 84 + count * 50
    # File must be at least as large as the triangle data requires.
    # Extra bytes beyond that are silently tolerated (vendor metadata, etc.).
    return size >= expected_min


def _parse_stl_binary(path):
    triangles = []
    warnings = []
    with open(path, "rb") as f:
        f.read(80)                              # 80-byte header (ignored)
        count = struct.unpack("<I", f.read(4))[0]
        for _ in range(count):
            data = f.read(50)
            if len(data) < 50:
                warnings.append("Truncated STL binary — file may be corrupt.")
                break
            # 12 bytes normal (ignored) + 3 × 12 bytes vertices + 2 bytes attr
            vals = struct.unpack_from("<12f", data, 0)
            triangles.append((
                (vals[3],  vals[4],  vals[5]),
                (vals[6],  vals[7],  vals[8]),
                (vals[9],  vals[10], vals[11]),
            ))
    return triangles, warnings


def _parse_stl_ascii(path):
    triangles = []
    warnings = []
    current = []
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        for lineno, line in enumerate(f, 1):
            tok = line.strip().lower()
            if tok.startswith("vertex"):
                parts = tok.split()
                try:
                    current.append((float(parts[1]), float(parts[2]), float(parts[3])))
                except (IndexError, ValueError):
                    warnings.append(f"Line {lineno}: malformed vertex.")
            elif tok.startswith("endfacet"):
                if len(current) == 3:
                    triangles.append(tuple(current))
                elif current:
                    warnings.append(
                        f"Near line {lineno}: facet had {len(current)} vertices, skipped."
                    )
                current = []
    return triangles, warnings


def parse_stl(path):
    if _is_binary_stl(path):
        return _parse_stl_binary(path)
    return _parse_stl_ascii(path)


# ── Public entry point ────────────────────────────────────────────────────────

def import_file(path):
    """
    Parse an OBJ or STL file and return (polygon3d_list, warnings_list, auto_scale).

    polygon3d_list — Polygon3D objects, centred at the world origin and scaled
                     so the longest bounding-box dimension equals
                     AUTOSCALE_TARGET world units. Coordinates are clamped to
                     int16 AFTER scaling, so sub-unit source units (metres,
                     inches, …) are handled correctly.
                     STL files additionally have Y and Z swapped to convert
                     from Z-up to XYdraw's Y-up coordinate system.
    warnings_list  — may be non-empty even on success.
    auto_scale     — the scale factor that was automatically applied (for
                     display in the import dialog).

    Raises ValueError on unsupported format or empty file.
    """
    ext = os.path.splitext(path)[1].lower()
    if ext == ".obj":
        raw_tris, warnings = parse_obj(path)
    elif ext == ".stl":
        raw_tris, warnings = parse_stl(path)
        # STL is Z-up; XYdraw is Y-up — swap Y and Z before centering/scaling
        # so all subsequent operations work in the correct coordinate space.
        raw_tris = _swap_yz(raw_tris)
    else:
        raise ValueError(f"Unsupported format '{ext}'. Use .obj or .stl")

    if not raw_tris:
        raise ValueError("No triangles found — is the file empty or in an unsupported variant?")

    # Auto-scale BEFORE clamping to int16.  Without this, meshes in metres
    # (sub-unit vertex coords) all collapse to the origin after rounding.
    scaled_tris, auto_scale = _center_and_autoscale(raw_tris)

    polys = []
    for (p1, p2, p3) in scaled_tris:
        polys.append(Polygon3D(
            _clamp_i16(p1[0]), _clamp_i16(p1[1]), _clamp_i16(p1[2]),
            _clamp_i16(p2[0]), _clamp_i16(p2[1]), _clamp_i16(p2[2]),
            _clamp_i16(p3[0]), _clamp_i16(p3[1]), _clamp_i16(p3[2]),
        ))

    if len(polys) > POLY_WARN_LIMIT:
        warnings.insert(0,
            f"This mesh has {len(polys)} triangles. The oscilloscope renderer "
            f"becomes unreadable above ~{POLY_WARN_LIMIT} triangles per object. "
            f"Consider simplifying in a 3D editor (e.g. Blender's Decimate "
            f"modifier) before importing."
        )

    return polys, warnings, auto_scale