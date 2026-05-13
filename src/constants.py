# XYdraw Editor — constants.py
BG_DARK   = "#0e1612"
BG_PANEL  = "#1c2a24"
BG_WIDGET = "#263e36"
BG_INPUT  = "#141f18"
BG_HOVER  = "#305842"
BG_SEL    = "#0c6a4c"
FG_NORMAL = "#b0f4dc"
FG_BRIGHT = "#eafff8"
FG_DIM    = "#4ecc8e"
FG_TITLE  = "#e2fff6"
BORDER    = "#2a6e5a"
ACCENT    = "#16ac84"
ACCENT2   = "#22fc94"
CANVAS_BG = "#060a08"
COLOR_2D_DEFAULT   = "#20eeb2"
COLOR_3D_DEFAULT   = "#ffe050"
COLOR_SEL          = "#ff7840"
COLOR_HOVER_2D     = "#66f4cc"
COLOR_HOVER_3D     = "#f4ff98"
COLOR_BEZ_HANDLE   = "#ff3366"
COLOR_BEZ_LINE     = "#cc4455"
# Grid: 8x8 oscilloscope-style cells, dim dotted lines
COLOR_GRID         = "#182e22"    # normal grid lines (both editors)
COLOR_GRID_MID     = "#204636"    # center cross lines (slightly brighter)
COLOR_GRID_3D      = "#134E3D"    # 3D floor grid
COLOR_AXIS         = "#123e30"

CANVAS_2D_PX  = 512
CANVAS_3D_PX  = 512
WORLD_2D      = 256
SCALE_2D      = CANVAS_2D_PX / WORLD_2D

SIDEBAR_W_DEFAULT = 230
SIDEBAR_W_MIN     = 140
SIDEBAR_W_MAX     = 480
TOOLBAR_H         = 44
STATUS_H          = 28

HIT_PX     = 8
HANDLE_PX  = 5       # half-size of resize handles in canvas pixels
MAX_UNDO   = 80

FOCAL_3D = 128.0
NEAR_3D  = 1.0

# Coordinate system limits (int16_t)
INT16_MIN = -32768
INT16_MAX =  32767