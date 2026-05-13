# XYdraw Editor — renderer3d.py
# 3-D projection utilities — exact port of the ESP32 XYdraw library maths.
#
# Pipeline (mirrors XYdraw::threeD_line):
#   1. Translate world point relative to camera
#   2. Rotate into camera space:
#        Ry(−yaw) → Rx(−pitch) → Rz(−roll)
#   3. Near-plane clip  (cz ≥ NEAR)
#   4. Perspective:  proj = FOCAL * c[xy] / cz,  then + 128  (→ 0-255 range)
#
# Y-axis on the oscilloscope:  DAC 0 = bottom,  DAC 255 = top.
# On the editor canvas we invert Y when converting to pixel coords.

import math

FOCAL = 128.0
NEAR  = 1.0


# ─────────────────────────────────────────────────────────────────────────────
# Core: world point → camera space
# ─────────────────────────────────────────────────────────────────────────────

def world_to_cam(wx, wy, wz, cam_x, cam_y, cam_z,
                 cam_x_dir, cam_y_dir, cam_z_dir):
    """Return (cx, cy, cz) in camera space."""
    pitch = math.radians(cam_x_dir)
    yaw   = math.radians(cam_y_dir)
    roll  = math.radians(cam_z_dir)

    cp, sp = math.cos(pitch), math.sin(pitch)
    cy_r, sy_r = math.cos(yaw),   math.sin(yaw)
    cr, sr     = math.cos(roll),  math.sin(roll)

    tx = wx - cam_x;  ty = wy - cam_y;  tz = wz - cam_z

    # Step 1  Ry(−yaw)
    rx1 = cy_r * tx - sy_r * tz
    ry1 = ty
    rz1 = sy_r * tx + cy_r * tz

    # Step 2  Rx(−pitch)
    ry2 =  cp * ry1 + sp * rz1
    rz2 = -sp * ry1 + cp * rz1

    # Step 3  Rz(−roll)
    cx =  cr * rx1 + sr * ry2
    cy = -sr * rx1 + cr * ry2
    cz =  rz2

    return cx, cy, cz


# ─────────────────────────────────────────────────────────────────────────────
# Perspective project one world point
# Returns (proj_x, proj_y, cz) in oscilloscope coords (0-255),
# or None if behind the near plane.
# ─────────────────────────────────────────────────────────────────────────────

def project_point(wx, wy, wz, cam_x, cam_y, cam_z,
                  cam_x_dir, cam_y_dir, cam_z_dir):
    cx, cy, cz = world_to_cam(wx, wy, wz, cam_x, cam_y, cam_z,
                               cam_x_dir, cam_y_dir, cam_z_dir)
    if cz < NEAR:
        return None
    proj_x = FOCAL * cx / cz + 128.0
    proj_y = FOCAL * cy / cz + 128.0
    return proj_x, proj_y, cz


# ─────────────────────────────────────────────────────────────────────────────
# Liang-Barsky 2-D clipper (mirrors the C++ lb_clip_screen)
# ─────────────────────────────────────────────────────────────────────────────

def lb_clip(sx, sy, ex, ey,
            xmin=-128.0, xmax=127.0, ymin=-128.0, ymax=127.0):
    """Clip line segment to screen rectangle.
    Returns (sx,sy,ex,ey) clipped, or None if entirely outside."""
    dx = ex - sx;  dy = ey - sy
    t0 = 0.0;      t1 = 1.0

    for p, q in ((-dx, sx - xmin), (dx, xmax - sx),
                 (-dy, sy - ymin), (dy, ymax - sy)):
        if abs(p) < 1e-7:
            if q < 0: return None
            continue
        r = q / p
        if p < 0:
            if r > t0: t0 = r
        else:
            if r < t1: t1 = r
        if t0 > t1:
            return None

    return (sx + t0*dx, sy + t0*dy,
            sx + t1*dx, sy + t1*dy)


# ─────────────────────────────────────────────────────────────────────────────
# Project a 3-D line segment → canvas pixel segments
# Returns list of (sx_px, sy_px, ex_px, ey_px) tuples to draw,
# using the same pipeline as the ESP32 library.
# canvas_scale converts oscilloscope coords (0-255) to pixels.
# ─────────────────────────────────────────────────────────────────────────────

def project_line(wx0, wy0, wz0, wx1, wy1, wz1,
                 cam_x, cam_y, cam_z, cam_x_dir, cam_y_dir, cam_z_dir,
                 canvas_w, canvas_h):
    """Project a 3-D world-space line segment to canvas coordinates.
    Returns (x0,y0,x1,y1) pixel coords or None."""
    cx0, cy0, cz0 = world_to_cam(wx0, wy0, wz0, cam_x, cam_y, cam_z,
                                  cam_x_dir, cam_y_dir, cam_z_dir)
    cx1, cy1, cz1 = world_to_cam(wx1, wy1, wz1, cam_x, cam_y, cam_z,
                                  cam_x_dir, cam_y_dir, cam_z_dir)

    # Near-plane clip
    if cz0 < NEAR and cz1 < NEAR:
        return None
    if cz0 < NEAR:
        t = (NEAR - cz0) / (cz1 - cz0)
        cx0 += t*(cx1-cx0); cy0 += t*(cy1-cy0); cz0 = NEAR
    elif cz1 < NEAR:
        t = (NEAR - cz1) / (cz0 - cz1)
        cx1 += t*(cx0-cx1); cy1 += t*(cy0-cy1); cz1 = NEAR

    # Perspective
    psx = FOCAL * cx0 / cz0;  psy = FOCAL * cy0 / cz0
    pex = FOCAL * cx1 / cz1;  pey = FOCAL * cy1 / cz1

    # 2-D screen clip (centred coords: −128..127)
    clipped = lb_clip(psx, psy, pex, pey)
    if clipped is None:
        return None
    psx, psy, pex, pey = clipped

    # Convert centred 0-255 coords → canvas pixels (Y inverted)
    sx_w = psx + 128.0;  sy_w = psy + 128.0
    ex_w = pex + 128.0;  ey_w = pey + 128.0
    scale_x = canvas_w / 256.0
    scale_y = canvas_h / 256.0
    return (sx_w * scale_x,
            (255 - sy_w) * scale_y,
            ex_w * scale_x,
            (255 - ey_w) * scale_y)


# ─────────────────────────────────────────────────────────────────────────────
# Orbit camera helpers
# ─────────────────────────────────────────────────────────────────────────────

def orbit_cam_pos(cx, cy, cz, radius, orbit_yaw_deg, orbit_pitch_deg):
    """Return (cam_x, cam_y, cam_z) for an orbit camera."""
    y = math.radians(orbit_yaw_deg)
    p = math.radians(orbit_pitch_deg)
    cam_x = cx + radius * math.sin(y) * math.cos(p)
    cam_y = cy + radius * math.sin(p)
    cam_z = cz - radius * math.cos(y) * math.cos(p)
    return cam_x, cam_y, cam_z


def orbit_cam_angles(cam_x, cam_y, cam_z, cx, cy, cz):
    """Return (cam_x_dir, cam_y_dir, cam_z_dir=0) to look from cam toward center."""
    dx = cx - cam_x
    dy = cy - cam_y
    dz = cz - cam_z
    horiz = math.sqrt(dx*dx + dz*dz)
    yaw   = math.degrees(math.atan2(dx, dz))
    pitch = -math.degrees(math.atan2(dy, horiz + 1e-9))
    return pitch, yaw, 0.0


# ─────────────────────────────────────────────────────────────────────────────
# Ray → world-plane intersection for click-to-place
# ─────────────────────────────────────────────────────────────────────────────

def ray_plane_xz(screen_x_osc, screen_y_osc,
                 cam_x, cam_y, cam_z, cam_x_dir, cam_y_dir, cam_z_dir,
                 plane_y=0):
    """Given oscilloscope screen coords (0-255), return world (wx, plane_y, wz)
    where the camera ray hits the horizontal plane Y=plane_y, or None."""
    pitch = math.radians(cam_x_dir)
    yaw   = math.radians(cam_y_dir)
    roll  = math.radians(cam_z_dir)

    cp, sp = math.cos(pitch), math.sin(pitch)
    cy_r, sy_r = math.cos(yaw),  math.sin(yaw)
    cr, sr     = math.cos(roll), math.sin(roll)

    # Camera-space ray direction (before roll=0 simplification kept general)
    dc_x = (screen_x_osc - 128.0) / FOCAL
    dc_y = (screen_y_osc - 128.0) / FOCAL
    dc_z = 1.0

    # Rz(roll): cam→world step 1
    a_x = cr*dc_x - sr*dc_y
    a_y = sr*dc_x + cr*dc_y
    a_z = dc_z

    # Rx(pitch)
    b_x = a_x
    b_y = cp*a_y - sp*a_z
    b_z = sp*a_y + cp*a_z

    # Ry(yaw)
    d_x =  cy_r*b_x + sy_r*b_z
    d_y =  b_y
    d_z = -sy_r*b_x + cy_r*b_z

    if abs(d_y) < 1e-9:
        return None
    t = (plane_y - cam_y) / d_y
    if t < 0:
        return None
    return (cam_x + t*d_x, plane_y, cam_z + t*d_z)
