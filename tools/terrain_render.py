#!/usr/bin/env python3
"""terrain_render.py — 把 ``terrain_codec.MapTerrain`` 画成带坐标标注的地形诊断 PNG。

坐标协议（SPEC §2，唯一权威，本文件不改坐标、不改标签语义）::

    显示格 (x, y)：0 <= x < SizeW, 0 <= y < SizeH；render 的入参、刻度、sector 都用它。
    iso 记录 (iso_x, iso_y)：[IsoMapPack5] 的空间。
    投影：  x = (iso_x - iso_y + (W-1)) // 2
            y = (iso_x + iso_y - (W+1)) // 2
    逆投影（ground 记录）：iso_x = x + y + 1, iso_y = y - x + W
    sector：sector_size（默认 16，可参数化），col = x//sector_size -> A..Z,AA..,
            row = y//sector_size + 1

画布几何（SPEC §9）：

* top 视图：每格 ``scale x scale`` 正方形。
* iso 视图：每格 60x30 * scale 菱形，按 ``(x+y)`` 递增排序绘制，
  垂直偏移 ``-effective_z*15*scale``（恰为半个菱形高，一级高差压半格）。

为什么 iso 的 scale 与 top 分开求：菱形宽度是 top 格子的 60 倍，两者共用一个
scale 时，一个较宽的窗口 iso 就有上万像素宽，只能整体降 scale 到 2，
把 top 压成 2px/格、完全不可读。这里改成每个视图各自求“塞得进 max_edge 的
最大 scale”，再保证拼起来的整图仍 <= max_edge；两者都只降不升，降了会打印提示。

图层顺序（两个视图一致）：底色填充 -> 细格线 -> 高差线 -> 不可通行红边 ->
sector 粗白线 -> 刻度/sector/相对坐标文字 -> DIAGONAL_PINCH 品红环。
“不可通行”的红是**预混色**而不是 alpha 叠层：ImageDraw 在 RGBA 上是覆盖而不是
混合，预先按 45% 红混进填充色得到的视觉与半透明叠色一致，还省掉一张全图 alpha 层。
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass

__all__ = ["render_png", "MAX_EDGE", "LAST_RENDER_INFO"]

# ---------------------------------------------------------------------------
# 依赖：Pillow 只在 render 时需要，缺库时不能把 terrain_codec 的其它子命令一起拖死。
# ---------------------------------------------------------------------------

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover - 取决于本机环境
    Image = ImageDraw = ImageFont = None
    _PIL_HINT = (
        "rendering needs Pillow: python -m pip install Pillow"
        " (or python -m pip install -r tools/requirements.txt)"
    )
else:
    _PIL_HINT = None

# ---------------------------------------------------------------------------
# 常量与配色
# ---------------------------------------------------------------------------

DEFAULT_TICK_STEP = 4
LOCAL_LABEL_MAX = 24  # 只有 <=24x24 的小窗口才标 a1,b2... 相对坐标
MAX_EDGE = 6000       # 整图最大边默认值，超出自动降 scale
MIN_SCALE = 0.25      # 超大区域允许低于 1，否则整图无法塞进 max_edge
MARGIN = 16
GAP = 28

DIAMOND_W = 60
DIAMOND_H = 30
Z_STEP = 15          # == DIAMOND_H / 2：一级高差 = 半个菱形高

EMPTY_TAG = "NO_RECORD"    # 有 MapCell 但 ground/pair 都是 None
MISSING_TAG = "NO_CELL"    # mt.cells 里干脆没有这个键

#: SPEC §9 固定色 + 其余 terrain_tag 的补色（HEIGHT/BRIDGE/... 由 §6.1 产生）。
TAG_COLORS = {
    "WATER": (34, 96, 190),
    "CLIFF": (138, 92, 52),
    "RAMP": (235, 140, 40),
    "SHORE": (62, 196, 196),
    "GRASS": (72, 148, 72),
    "ROUGH_GRASS": (100, 168, 62),
    "SAND": (222, 200, 140),
    "ROAD": (152, 152, 152),
    "CLEAR_UNPAINTED": (76, 80, 52),
    "UNPAINTED": (76, 80, 52),
    "UNKNOWN": (230, 0, 230),
    "BLANK": (62, 62, 62),
    "HEIGHT": (126, 112, 92),
    "WATERFALL": (96, 150, 220),
    "BRIDGE": (176, 160, 120),
    "TUNNEL": (92, 82, 72),
    "CROPS": (176, 176, 84),
    "OTHER": (110, 110, 110),
    EMPTY_TAG: (48, 48, 52),
    MISSING_TAG: (30, 30, 34),
}

#: 图例里 tag 的固定顺序，避免不同区域看图例还得重新找颜色。
TAG_ORDER = (
    "WATER", "CLIFF", "RAMP", "SHORE", "GRASS", "ROUGH_GRASS", "SAND", "ROAD",
    "CLEAR_UNPAINTED", "BLANK", "UNKNOWN", "HEIGHT", "WATERFALL", "BRIDGE",
    "TUNNEL", "CROPS", "OTHER", EMPTY_TAG, MISSING_TAG,
)

BLOCK_RED = (220, 40, 40)
GRID_COLOR = (88, 88, 96)
SECTOR_COLOR = (255, 255, 255)
Z1_COLOR = (255, 215, 0)     # |Δz| == 1
Z2_COLOR = (255, 140, 0)     # |Δz| >= 2
PINCH_COLOR = (255, 0, 255)
BG_COLOR = (24, 24, 28)
TEXT_COLOR = (255, 255, 255)
CHIP_BG = (14, 14, 17)

_BLOCKED_HINTS = ("BLOCKED_WATER", "BLOCKED_CLIFF", "BLOCKED_HEIGHT")

FORMULA = (
    "projection: display(x,y) <- iso record: "
    "x=(iso_x-iso_y+W-1)//2, y=(iso_x+iso_y-(W+1))//2; "
    "ground inverse: iso_x=x+y+1, iso_y=y-x+W; "
    "canvas: top c=(x-x0)*s, r=(y-y0)*s; "
    "iso cx=(x-y)*30*s, cy=(x+y)*15*s-z*15*s"
)

FONT_CANDIDATES = (
    r"C:\Windows\Fonts\consola.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
)
CJK_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhl.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
)

#: 给 CLI/调用方看的最近一次渲染信息（scale 是否被降、整图尺寸等）。
LAST_RENDER_INFO: dict = {}

# ---------------------------------------------------------------------------
# terrain_codec 懒加载（旧名 map_codec 作为兼容回退）
# ---------------------------------------------------------------------------

_CODEC = None
_CODEC_TRIED = False


def _codec():
    """返回 terrain_codec 模块（含 tag_for_tile/is_blocked/neighbors4）。

    优先 ``terrain_codec``，旧安装/旧调用方只留 ``map_codec`` 时回退到它；
    拿不到返回 None。延迟导入有两个“为什么”：一是 terrain_render 必须能对任何
    符合 SPEC 的假对象渲染，不能被尚不存在的 codec 卡死；二是本文件本身不复制
    地形表，能用的判定全部走 codec 的实现。
    """
    global _CODEC, _CODEC_TRIED
    if _CODEC_TRIED:
        return _CODEC
    _CODEC_TRIED = True
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    mod = None
    for name in ("terrain_codec", "map_codec"):
        try:
            mod = __import__(name)  # type: ignore
            break
        except Exception:
            mod = None
    _CODEC = mod
    return _CODEC


# ---------------------------------------------------------------------------
# 字体
# ---------------------------------------------------------------------------

_FONT_CACHE: dict = {}
_SCRATCH = None


def _font(size):
    size = max(6, int(round(size)))
    key = ("ui", size)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    font = None
    for path in FONT_CANDIDATES:
        try:
            font = ImageFont.truetype(path, size)
            break
        except (OSError, ValueError):
            font = None
    if font is None:
        try:
            font = ImageFont.load_default(size)
        except TypeError:  # Pillow < 10.1 没有 size 参数
            font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _cjk_font(size):
    size = max(6, int(round(size)))
    key = ("cjk", size)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    font = None
    for path in CJK_FONT_CANDIDATES:
        try:
            font = ImageFont.truetype(path, size)
            break
        except (OSError, ValueError):
            font = None
    if font is None:
        font = _font(size)
    _FONT_CACHE[key] = font
    return font


def _has_cjk(text):
    return any(ord(ch) > 0x2E80 for ch in text)


def _scratch_draw():
    global _SCRATCH
    if _SCRATCH is None:
        _SCRATCH = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    return _SCRATCH


def _text_size(font, text):
    if not text:
        return 0, 0
    box = _scratch_draw().textbbox((0, 0), text, font=font, stroke_width=1)
    return box[2] - box[0], box[3] - box[1]


def _clampi(value, low, high):
    return max(low, min(high, int(round(value))))


def _sizes(scale, iso):
    """每个视图、每个 scale 一套字号；字号必须跟着几何走，否则小格子会糊成一片。"""
    if iso:
        return {
            "tick": _clampi(1.2 * scale, 9, 18),
            "local": _clampi(8.0 * scale, 11, 44),
            "sector": _clampi(8.0 * scale, 12, 44),
        }
    return {
        "tick": _clampi(0.7 * scale, 7, 14),
        "local": _clampi(0.55 * scale, 7, 12),
        "sector": _clampi(0.95 * scale, 10, 22),
    }


# ---------------------------------------------------------------------------
# 构造数据（只读 MapTerrain）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Region:
    x0: int
    y0: int
    x1: int
    y1: int
    sector_size: int = 16
    tick_step: int = DEFAULT_TICK_STEP

    @property
    def nw(self):
        return self.x1 - self.x0 + 1

    @property
    def nh(self):
        return self.y1 - self.y0 + 1


@dataclass(frozen=True)
class _DrawCell:
    x: int
    y: int
    cell: object
    z: int
    tag: str
    blocked: bool
    pinch: bool


def _eff_z(cell):
    if cell is None:
        return 0
    z = getattr(cell, "effective_z", 0)
    try:
        return int(z or 0)
    except (TypeError, ValueError):
        return 0


def _tag_of(cell):
    if cell is None:
        return MISSING_TAG
    ground = getattr(cell, "ground", 0)
    if ground is None and getattr(cell, "pair", None) is None:
        # 空显示格（Desert500 之类）：没有记录可按，按空白画深灰，绝不碰 ground.*。
        return EMPTY_TAG
    return getattr(cell, "terrain_tag", None) or "UNKNOWN"


def _is_blocked(mt, cell):
    if cell is None or _tag_of(cell) == EMPTY_TAG:
        return False
    codec = _codec()
    fn = getattr(codec, "is_blocked", None) if codec is not None else None
    if fn is not None:
        try:
            return bool(fn(mt, cell))
        except Exception:
            pass
    # 拿不到 codec 时退回 passable_hint（SPEC §6.2 前 3 项就是 is_blocked 的定义），
    # 这里不复制地形表，只是读模型字段。
    return (getattr(cell, "passable_hint", "") or "") in _BLOCKED_HINTS


def _collect(mt, reg):
    cells = []
    for y in range(reg.y0, reg.y1 + 1):
        for x in range(reg.x0, reg.x1 + 1):
            cell = mt.cells.get((x, y))
            cells.append(
                _DrawCell(
                    x=x,
                    y=y,
                    cell=cell,
                    z=_eff_z(cell),
                    tag=_tag_of(cell),
                    blocked=_is_blocked(mt, cell),
                    pinch=(getattr(cell, "passable_hint", "") or "") == "DIAGONAL_PINCH",
                )
            )
    return cells


def _region(mt, x0, y0, x1, y1, sector_size=None,
            tick_step=DEFAULT_TICK_STEP):
    try:
        width = int(getattr(mt, "width"))
        height = int(getattr(mt, "height"))
    except (TypeError, ValueError):
        raise ValueError("MapTerrain is missing usable width/height") from None
    if width <= 0 or height <= 0:
        raise ValueError(f"bad MapTerrain size: {width}x{height}")
    if sector_size is None:
        sector_size = getattr(mt, "sector_size", None) or 16
    try:
        sector_size = int(sector_size)
        tick_step = int(tick_step)
    except (TypeError, ValueError):
        raise ValueError(
            f"sector_size/tick_step must be integers: "
            f"{sector_size!r}/{tick_step!r}") from None
    if not 1 <= sector_size <= 256:
        raise ValueError(f"sector_size must be 1..256, got {sector_size}")
    if tick_step < 1:
        raise ValueError(f"tick_step must be >= 1, got {tick_step}")

    def clip_bounds(lo, hi, limit):
        try:
            lo = 0 if lo is None else int(lo)
            hi = limit if hi is None else int(hi)
        except (TypeError, ValueError):
            raise ValueError(f"region coords must be integers: {(lo, hi)!r}") from None
        if hi < 0 or lo > limit:
            raise ValueError(f"render region {lo}..{hi} outside 0..{limit}")
        a = min(max(lo, 0), limit)
        b = min(max(hi, 0), limit)
        if b < a:
            raise ValueError(f"empty render region: {lo}..{hi}")
        return a, b

    cx0, cx1 = clip_bounds(x0, x1, width - 1)
    cy0, cy1 = clip_bounds(y0, y1, height - 1)
    return _Region(cx0, cy0, cx1, cy1, sector_size, tick_step)


# ---------------------------------------------------------------------------
# 配色
# ---------------------------------------------------------------------------


def _tag_color(tag):
    return TAG_COLORS.get(tag, TAG_COLORS["OTHER"])


def _shade(color, z, zmin, zmax):
    """同色系明暗：低 z 压暗、高 z 提亮；区域内没有高差时保持不变。"""
    if zmax <= zmin:
        return color
    t = (z - zmin) / float(zmax - zmin)
    factor = 0.80 + 0.38 * t
    return tuple(max(0, min(255, int(round(c * factor)))) for c in color)


def _tint_blocked(color):
    """20% 红预混 —— 只做“染一层红”的暗示。

    为什么不是 45%：水 (34,96,190) 混 45% 红会变成 ~(109,71,108) 的紫，
    和 UNKNOWN 的品红 (230,0,230) 撞色，整片水看起来像未知地形。
    现在红主要由 blocked 外沿描边表达，填充只保 20% 让水仍是蓝、崖仍是棕。
    """
    return tuple(
        int(round(c * 0.80 + r * 0.20)) for c, r in zip(color, BLOCK_RED)
    )


def _fill_color(dc, zmin, zmax):
    color = _tag_color(dc.tag)
    color = _shade(color, dc.z, zmin, zmax)
    if dc.blocked:
        color = _tint_blocked(color)
    return color


# ---------------------------------------------------------------------------
# 面板几何
# ---------------------------------------------------------------------------


@dataclass
class _Panel:
    view: str
    scale: float
    grid_w: int
    grid_h: int
    tick_w: int
    tick_h: int
    name_h: int
    width: int
    height: int
    hw: float
    hh: float
    min_cx: float = 0.0
    min_cy: float = 0.0
    gx: float = 0.0
    gy: float = 0.0
    ox: float = 0.0
    oy: float = 0.0
    top: float = 0.0
    inset: bool = False
    sizes: dict = None


def _panel(reg, scale, iso, kmin, kmax):
    scale = float(scale)
    half_w = DIAMOND_W / 2.0 * scale
    half_h = DIAMOND_H / 2.0 * scale
    if iso:
        grid_w = int(round((reg.nw + reg.nh) * half_w))
        grid_h = int(round((kmax - kmin + 2) * half_h))
        min_cx = (reg.x0 - reg.y1) * half_w
        min_cy = kmin * half_h
    else:
        grid_w = int(round(reg.nw * scale))
        grid_h = int(round(reg.nh * scale))
        half_w = half_h = 0.0
        min_cx = min_cy = 0.0
    grid_w = max(1, grid_w)
    grid_h = max(1, grid_h)
    sizes = _sizes(scale, iso)
    tick_font = _font(sizes["tick"])
    tick_w = _text_size(tick_font, "y=0000")[0] + 6
    tick_h = max(sizes["tick"], _text_size(tick_font, "0")[1]) + 5
    name_h = _text_size(tick_font, "TOP")[1] + 5
    return _Panel(
        view="iso" if iso else "top",
        scale=scale,
        grid_w=grid_w,
        grid_h=grid_h,
        tick_w=tick_w,
        tick_h=tick_h,
        name_h=name_h,
        width=tick_w + grid_w,
        height=name_h + tick_h + grid_h,
        hw=half_w,
        hh=half_h,
        min_cx=min_cx,
        min_cy=min_cy,
        sizes=sizes,
    )


# ---------------------------------------------------------------------------
# 图例
# ---------------------------------------------------------------------------


def _legend_items(present):
    items = []
    for tag in TAG_ORDER:
        if tag in present:
            items.append(("swatch", _tag_color(tag), tag))
    items.append(("line", GRID_COLOR, 1, "cell grid"))
    items.append(("line", SECTOR_COLOR, 3, "sector boundary (sector_size)"))
    items.append(("line", Z1_COLOR, 3, "height step |dz|=1"))
    items.append(("line", Z2_COLOR, 4, "height step |dz|>=2"))
    items.append(("blocked", _tag_color("WATER"),
                  "blocked: water/cliff/height (20% red + red edge)"))
    items.append(("ring", PINCH_COLOR, "DIAGONAL_PINCH"))
    items.append(("text", None, "same tag: brightness follows z"))
    return items


def _legend_item_width(item, font):
    kind = item[0]
    if kind == "text":
        return _text_size(font, item[2])[0]
    if kind == "swatch":
        label_w = _text_size(font, item[2])[0]
        return 18 + 6 + label_w
    if kind == "line":
        return 26 + 6 + _text_size(font, item[3])[0]
    return 18 + 6 + _text_size(font, item[2])[0]


def _wrap_formula(text, font, width):
    if _text_size(font, text)[0] <= width:
        return [text]
    parts = [p.strip() for p in text.split(";") if p.strip()]
    lines, cur = [], ""
    for part in parts:
        piece = part if not cur else f"{cur}; {part}"
        if cur and _text_size(font, piece)[0] > width:
            lines.append(cur + ";")
            cur = part
        else:
            cur = piece
    if cur:
        lines.append(cur)
    return lines


def _wrap_plain(text, font, width):
    """按空格软换行；单个 token 本身超宽时按字符硬切（CJK 标题没有空格）。"""
    words = str(text).split(" ")
    lines, cur = [], ""
    for word in words:
        piece = word if not cur else f"{cur} {word}"
        if _text_size(font, piece)[0] <= width or not cur:
            if _text_size(font, piece)[0] > width and not cur:
                chunk = ""
                for ch in word:
                    if chunk and _text_size(font, chunk + ch)[0] > width:
                        lines.append(chunk)
                        chunk = ch
                    else:
                        chunk += ch
                cur = chunk
            else:
                cur = piece
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def _legend_layout(present, width, size=12):
    font = _font(size)
    formula_font = _font(max(9, size - 2))
    width = max(120, width)
    rows, cur, used = [], [], 0
    for item in _legend_items(present):
        w = _legend_item_width(item, font)
        if cur and used + w > width:
            rows.append(cur)
            cur, used = [], 0
        cur.append(item)
        used += w + 16
    if cur:
        rows.append(cur)
    formula_lines = _wrap_formula(FORMULA, formula_font, width)
    row_h = max(20, size + 8)
    formula_h = max(15, max(9, size - 2) + 4)
    height = len(rows) * row_h + len(formula_lines) * formula_h + 8
    return {
        "rows": rows,
        "formula": formula_lines,
        "height": height,
        "font": font,
        "formula_font": formula_font,
        "row_h": row_h,
        "formula_h": formula_h,
    }


def _draw_legend(d, x, y, layout):
    font = layout["font"]
    row_h = layout["row_h"]
    for row in layout["rows"]:
        cx = x
        cy = y + row_h // 2
        for item in row:
            kind = item[0]
            if kind == "swatch":
                d.rectangle(
                    [cx, cy - 6, cx + 16, cy + 6],
                    fill=item[1], outline=(0, 0, 0), width=1,
                )
                _text(d, (cx + 22, cy), item[2], font, anchor="lm", stroke=2)
            elif kind == "line":
                color, width, label = item[1], item[2], item[3]
                d.line([(cx, cy), (cx + 24, cy)], fill=color, width=width)
                _text(d, (cx + 30, cy), label, font, anchor="lm", stroke=2)
            elif kind == "blocked":
                # 图例用“水色 + 红边”示意，别拿紫色块（紫会和 UNKNOWN 撞色）。
                d.rectangle([cx, cy - 6, cx + 16, cy + 6],
                            fill=item[1], outline=BLOCK_RED, width=2)
                _text(d, (cx + 22, cy), item[2], font, anchor="lm", stroke=2)
            elif kind == "ring":
                color, label = item[1], item[2]
                d.ellipse([cx + 1, cy - 7, cx + 15, cy + 7], outline=color, width=2)
                d.ellipse([cx + 7, cy - 1, cx + 9, cy + 1], fill=color)
                _text(d, (cx + 22, cy), label, font, anchor="lm", stroke=2)
            else:
                _text(d, (cx, cy), item[2], font, anchor="lm", stroke=2)
            cx += _legend_item_width(item, font) + 16
        y += row_h
    for line in layout["formula"]:
        _text(d, (x, y + 2), line, layout["formula_font"], anchor="la", stroke=1)
        y += layout["formula_h"]


# ---------------------------------------------------------------------------
# 文字工具
# ---------------------------------------------------------------------------


def _text(d, xy, text, font, fill=TEXT_COLOR, anchor="la", stroke=2):
    if not text:
        return
    use = _cjk_font(getattr(font, "size", 12)) if _has_cjk(text) else font
    d.text(
        xy, text, font=use, fill=fill, anchor=anchor,
        stroke_width=stroke, stroke_fill=(0, 0, 0),
    )


def _chip_text(d, xy, text, font, anchor="mm"):
    if not text:
        return
    use = _cjk_font(getattr(font, "size", 12)) if _has_cjk(text) else font
    box = d.textbbox(xy, text, font=use, anchor=anchor, stroke_width=1)
    d.rectangle([box[0] - 3, box[1] - 2, box[2] + 3, box[3] + 2], fill=CHIP_BG)
    _text(d, xy, text, use, anchor=anchor, stroke=1)


# ---------------------------------------------------------------------------
# sector 辅助
# ---------------------------------------------------------------------------


def _sector_letter(col):
    letters = ""
    while True:
        letters = chr(ord("A") + col % 26) + letters
        col = col // 26 - 1
        if col < 0:
            break
    return letters


def _sector_name(reg, x, y):
    size = reg.sector_size
    return f"{_sector_letter(x // size)}{y // size + 1}"


def _sector_blocks(reg):
    size = reg.sector_size
    blocks = []
    first_x = reg.x0 // size * size
    first_y = reg.y0 // size * size
    for sy in range(first_y, reg.y1 + 1, size):
        for sx in range(first_x, reg.x1 + 1, size):
            blocks.append((
                sx, sy,
                max(sx, reg.x0), max(sy, reg.y0),
                min(sx + size - 1, reg.x1), min(sy + size - 1, reg.y1),
            ))
    return blocks


def _spaced(pairs, gap):
    """按间距筛掉会叠字的刻度：低 scale 下固定步进必然互相压住。

    pairs 是 [(沿轴像素位置, 载荷)]。优先保住了坐标可读性，不改变 tick_step 的基准。
    """
    out = []
    last = None
    for pos, item in pairs:
        if last is not None and abs(pos - last) < gap:
            continue
        out.append(item)
        last = pos
    return out


def _local_label(reg, x, y):
    return f"{chr(ord('a') + (x - reg.x0))}{y - reg.y0 + 1}"


# ---------------------------------------------------------------------------
# 布局
# ---------------------------------------------------------------------------


def _set_origin(p, reg):
    """把面板的格原点换算成画布像素原点。"""
    if p.view == "top":
        p.ox = p.gx - reg.x0 * p.scale
        p.oy = p.gy - reg.y0 * p.scale
    else:
        p.ox = p.gx + p.hw - p.min_cx
        p.oy = p.gy + p.hh - p.min_cy


def _build_layout(reg, view, scale_top, scale_iso, kmin, kmax, present, head, sub, legend):
    panels = {}
    if view in ("top", "both"):
        panels["top"] = _panel(reg, scale_top, False, kmin, kmax)
    if view in ("iso", "both"):
        panels["iso"] = _panel(reg, scale_iso, True, kmin, kmax)

    # both 模式下 top 只有 iso 的 ~1/10 宽，并排会让 top 变成左边一条 444px 的小图。
    # 因此 top 面板不足整图 20% 宽时，改成叠在 iso 左上角的 inset（iso 左上角本来就是
    # 菱形包围盒里的空白，不会盖住地形），并给它一块底色板 + 自己的标题。
    inset = bool(
        view == "both"
        and "top" in panels
        and "iso" in panels
        and panels["top"].width < 0.20 * (
            panels["top"].width + GAP + panels["iso"].width + 2 * MARGIN
        )
    )
    if inset:
        content_w = panels["iso"].width
    else:
        content_w = sum(p.width for p in panels.values())
        if len(panels) > 1:
            content_w += GAP
    total_w = content_w + 2 * MARGIN

    # 标题/图例字号跟着画幅走：iso 面板动辄 4000+ px，固定 12px 的字等于不可读；
    # 反过来画幅很窄时也得缩字+换行，否则标题直接被画布裁掉。
    span = total_w - 2 * MARGIN
    title_size = _clampi(span / 160.0, 12, 46)
    title_font = _font(title_size)
    title_lines = _wrap_plain(head, title_font, span)
    while len(title_lines) > 3 and title_size > 11:
        title_size -= 1
        title_font = _font(title_size)
        title_lines = _wrap_plain(head, title_font, span)

    sub_size = _clampi(span / 250.0, 10, 26)
    sub_font = _font(sub_size)
    sub_lines = _wrap_plain(sub, sub_font, span)
    while len(sub_lines) > 3 and sub_size > 10:
        sub_size -= 1
        sub_font = _font(sub_size)
        sub_lines = _wrap_plain(sub, sub_font, span)

    title_lh = _text_size(title_font, "Ay")[1] + 4
    sub_lh = _text_size(sub_font, "Ay")[1] + 3
    title_h = len(title_lines) * title_lh + 6
    sub_h = len(sub_lines) * sub_lh + 4

    legend_size = _clampi(span / 240.0, 10, 24)
    legend_layout = None
    legend_h = 0
    if legend:
        legend_layout = _legend_layout(present, span, legend_size)
        legend_h = legend_layout["height"] + 10

    panels_h = max(p.height for p in panels.values())
    panel_top = MARGIN + title_h + sub_h + 12
    if inset:
        # 先画 iso，再画 top；top 带底色板，压住 iso 左上角的空白。
        order = ["iso", "top"]
        iso = panels["iso"]
        iso.top = panel_top + (panels_h - iso.height) // 2
        iso.gx = MARGIN + iso.tick_w
        iso.gy = iso.top + iso.name_h + iso.tick_h
        _set_origin(iso, reg)
        top = panels["top"]
        top.inset = True
        top.top = iso.top + 8
        top.gx = MARGIN + 12 + top.tick_w
        top.gy = top.top + top.name_h + top.tick_h
        _set_origin(top, reg)
        content_bottom = max(iso.top + iso.height, top.top + top.height)
    else:
        order = [v for v in ("top", "iso") if v in panels]
        x = MARGIN
        for name in order:
            p = panels[name]
            # 面板竖直居中：top 通常远矮于 iso，贴顶会留下一大块空白。
            top_of_panel = panel_top + (panels_h - p.height) // 2
            p.gx = x + p.tick_w
            p.gy = top_of_panel + p.name_h + p.tick_h
            _set_origin(p, reg)
            p.top = top_of_panel
            x += p.width + GAP
        content_bottom = panel_top + panels_h + 10
    legend_y = content_bottom + 10
    total_h = legend_y + legend_h + MARGIN

    return {
        "size": (int(total_w), int(total_h)),
        "panels": panels,
        "order": order,
        "inset": inset,
        "title_font": title_font,
        "sub_font": sub_font,
        "title_lines": title_lines,
        "sub_lines": sub_lines,
        "title_lh": title_lh,
        "sub_lh": sub_lh,
        "title_y": MARGIN,
        "sub_y": MARGIN + title_h,
        "panel_top": panel_top,
        "legend": legend_layout,
        "legend_x": MARGIN,
        "legend_y": legend_y,
        "content_w": total_w - 2 * MARGIN,
    }


def _close_enough(size, max_edge=MAX_EDGE):
    return max(size) <= max_edge


def _fit_scales(reg, view, scale, kmin, kmax, present, head, sub, legend,
                max_edge=MAX_EDGE):
    """每个视图各自求能塞进 ``max_edge`` 的最大 scale；两者都只降不升。"""
    s_top = s_iso = float(scale)
    layout = _build_layout(reg, view, s_top, s_iso, kmin, kmax, present, head, sub, legend)
    guard = 0
    while not _close_enough(layout["size"], max_edge) and guard < 400:
        guard += 1
        panels = layout["panels"]
        if view == "top":
            if s_top <= MIN_SCALE:
                break
            s_top = max(MIN_SCALE, round(s_top - (1.0 if s_top > 4 else 0.5), 2))
        elif view == "iso":
            if s_iso <= MIN_SCALE:
                break
            s_iso = max(MIN_SCALE, round(s_iso - (1.0 if s_iso > 4 else 0.5), 2))
        else:
            def edge(name):
                p = panels[name]
                return max(p.width, p.height)

            if edge("top") >= edge("iso") and s_top > MIN_SCALE:
                s_top = max(MIN_SCALE, round(s_top - (1.0 if s_top > 4 else 0.5), 2))
            elif s_iso > MIN_SCALE:
                s_iso = max(MIN_SCALE, round(s_iso - (1.0 if s_iso > 4 else 0.5), 2))
            elif s_top > MIN_SCALE:
                s_top = max(MIN_SCALE, round(s_top - 0.5, 2))
            else:
                break
        layout = _build_layout(reg, view, s_top, s_iso, kmin, kmax, present, head, sub, legend)
    return s_top, s_iso, layout


# ---------------------------------------------------------------------------
# 绘制：top
# ---------------------------------------------------------------------------


def _draw_top(d, p, reg, cells, idx, zmin, zmax, show_local):
    s = p.scale
    ox, oy = p.ox, p.oy
    half = s / 2.0

    for dc in cells:
        left = ox + dc.x * s
        top = oy + dc.y * s
        d.rectangle(
            [left, top, left + max(1.0, s), top + max(1.0, s)],
            fill=_fill_color(dc, zmin, zmax),
        )

    for i in range(reg.nw + 1):
        xx = ox + (reg.x0 + i) * s
        d.line([(xx, oy + reg.y0 * s), (xx, oy + (reg.y1 + 1) * s)],
               fill=GRID_COLOR, width=1)
    for j in range(reg.nh + 1):
        yy = oy + (reg.y0 + j) * s
        d.line([(ox + reg.x0 * s, yy), (ox + (reg.x1 + 1) * s, yy)],
               fill=GRID_COLOR, width=1)

    z_width = max(2, _clampi(s / 4.0, 2, 6))
    for dc in cells:
        ax = ox + dc.x * s
        ay = oy + dc.y * s
        for dx, dy in ((1, 0), (0, 1)):
            nb = idx.get((dc.x + dx, dc.y + dy))
            if nb is None:
                continue
            delta = abs(nb.z - dc.z)
            if delta < 1:
                continue
            color = Z1_COLOR if delta == 1 else Z2_COLOR
            if dx:
                xx = ox + (dc.x + 1) * s
                d.line([(xx, ay), (xx, ay + s)], fill=color, width=z_width)
            else:
                yy = oy + (dc.y + 1) * s
                d.line([(ax, yy), (ax + s, yy)], fill=color, width=z_width)

    edge_w = max(1, _clampi(s / 8.0, 1, 3))
    for dc in cells:
        if not dc.blocked:
            continue
        left = ox + dc.x * s
        top = oy + dc.y * s
        right = left + max(1.0, s)
        bottom = top + max(1.0, s)
        # 只画 blocked 区域的**外沿**：整片水/崖逐格描边会变成红网，把底色和格线全盖掉。
        for dx, dy, seg in (
            (1, 0, [(right, top), (right, bottom)]),
            (-1, 0, [(left, top), (left, bottom)]),
            (0, 1, [(left, bottom), (right, bottom)]),
            (0, -1, [(left, top), (right, top)]),
        ):
            nb = idx.get((dc.x + dx, dc.y + dy))
            if nb is not None and nb.blocked:
                continue
            d.line(seg, fill=BLOCK_RED, width=edge_w)

    sector_w = max(2, _clampi(s / 3.0, 2, 8))
    for bx in range(reg.x0, reg.x1 + 2):
        if bx % reg.sector_size:
            continue
        xx = ox + bx * s
        d.line([(xx, oy + reg.y0 * s), (xx, oy + (reg.y1 + 1) * s)],
               fill=SECTOR_COLOR, width=sector_w)
    for by in range(reg.y0, reg.y1 + 2):
        if by % reg.sector_size:
            continue
        yy = oy + by * s
        d.line([(ox + reg.x0 * s, yy), (ox + (reg.x1 + 1) * s, yy)],
               fill=SECTOR_COLOR, width=sector_w)

    tick_font = _font(p.sizes["tick"])
    xticks = _spaced(
        [(ox + x * s + half, x) for x in range(reg.x0, reg.x1 + 1)
         if x % reg.tick_step == 0],
        _text_size(tick_font, "x=000")[0] + 2,
    )
    for x in xticks:
        _text(d, (ox + x * s + half, oy + reg.y0 * s - 3),
              f"x={x}", tick_font, anchor="md", stroke=1)
    yticks = _spaced(
        [(oy + y * s + half, y) for y in range(reg.y0, reg.y1 + 1)
         if y % reg.tick_step == 0],
        _text_size(tick_font, "y=000")[1] + 2,
    )
    for y in yticks:
        _text(d, (ox + reg.x0 * s - 3, oy + y * s + half),
              f"y={y}", tick_font, anchor="rm", stroke=1)

    sector_font = _font(p.sizes["sector"])
    for _sx, _sy, bx0, by0, bx1, by1 in _sector_blocks(reg):
        cx = ox + (bx0 + bx1 + 1) * s / 2.0
        cy = oy + (by0 + by1 + 1) * s / 2.0
        _chip_text(d, (cx, cy), _sector_id_by_block(reg, bx0, by0),
                   sector_font)

    if show_local:
        local_font = _font(p.sizes["local"])
        for dc in cells:
            left = ox + dc.x * s
            top = oy + dc.y * s
            _text(d, (left + 1, top), _local_label(reg, dc.x, dc.y),
                  local_font, anchor="la", stroke=1)

    _draw_pinch(d, p, cells, iso=False)


# ---------------------------------------------------------------------------
# 绘制：iso
# ---------------------------------------------------------------------------


def _iso_points(p, x, y, z):
    cx = p.ox + (x - y) * p.hw
    cy = p.oy + (x + y - z) * p.hh
    return cx, cy


def _iso_poly(cx, cy, hw, hh):
    return [
        (cx, cy - hh),
        (cx + hw, cy),
        (cx, cy + hh),
        (cx - hw, cy),
    ]


def _draw_iso(d, p, reg, cells, idx, zmin, zmax, show_local):
    ordered = sorted(cells, key=lambda c: (c.x + c.y, c.y))
    hw, hh = p.hw, p.hh

    for dc in ordered:
        cx, cy = _iso_points(p, dc.x, dc.y, dc.z)
        d.polygon(_iso_poly(cx, cy, hw, hh), fill=_fill_color(dc, zmin, zmax))

    # 崖面填充：投影只做“抬高”，高台与低邻之间会露出画布底色。补一张从本格下沿拉到
    # 低邻边的四边面（比本格暗 45%），高差才看得懂；坐标、标签、线型都不变。
    for dc in ordered:
        cx, cy = _iso_points(p, dc.x, dc.y, dc.z)
        e = (cx + hw, cy)
        so = (cx, cy + hh)
        w = (cx - hw, cy)
        for dx, dy, top_edge in (
            (1, 0, (e, so)),
            (0, 1, (so, w)),
        ):
            nb = idx.get((dc.x + dx, dc.y + dy))
            if nb is None or nb.z >= dc.z:
                continue
            drop = (dc.z - nb.z) * hh
            a, b = top_edge
            quad = [a, b, (b[0], b[1] + drop), (a[0], a[1] + drop)]
            face = tuple(int(round(c * 0.55)) for c in _fill_color(dc, zmin, zmax))
            d.polygon(quad, fill=face)

    for dc in ordered:
        cx, cy = _iso_points(p, dc.x, dc.y, dc.z)
        poly = _iso_poly(cx, cy, hw, hh)
        d.line(poly + [poly[0]], fill=GRID_COLOR, width=1)

    z_width = max(2, _clampi(hh / 3.0, 2, 8))
    for dc in ordered:
        cx, cy = _iso_points(p, dc.x, dc.y, dc.z)
        for dx, dy, edge in ((1, 0, "e"), (0, 1, "s")):
            nb = idx.get((dc.x + dx, dc.y + dy))
            if nb is None:
                continue
            delta = abs(nb.z - dc.z)
            if delta < 1:
                continue
            color = Z1_COLOR if delta == 1 else Z2_COLOR
            if edge == "e":
                seg = [(cx + hw, cy), (cx, cy + hh)]
            else:
                seg = [(cx, cy + hh), (cx - hw, cy)]
            d.line(seg, fill=color, width=z_width)

    edge_w = max(1, _clampi(hh / 8.0, 1, 4))
    for dc in ordered:
        if not dc.blocked:
            continue
        cx, cy = _iso_points(p, dc.x, dc.y, dc.z)
        n, e = (cx, cy - hh), (cx + hw, cy)
        s_, w_ = (cx, cy + hh), (cx - hw, cy)
        # 同 top：只描 blocked 区域外沿，避免整片水变成红色菱形网。
        for dx, dy, seg in (
            (1, 0, [e, s_]),
            (-1, 0, [n, w_]),
            (0, 1, [s_, w_]),
            (0, -1, [n, e]),
        ):
            nb = idx.get((dc.x + dx, dc.y + dy))
            if nb is not None and nb.blocked:
                continue
            d.line(seg, fill=BLOCK_RED, width=edge_w)

    sector_w = max(2, _clampi(p.scale, 2, 10))
    for dc in ordered:
        cx, cy = _iso_points(p, dc.x, dc.y, dc.z)
        if dc.x % reg.sector_size == 0:
            d.line([(cx, cy - hh), (cx - hw, cy)], fill=SECTOR_COLOR, width=sector_w)
        if (dc.x + 1) % reg.sector_size == 0:
            d.line([(cx, cy + hh), (cx + hw, cy)], fill=SECTOR_COLOR, width=sector_w)
        if dc.y % reg.sector_size == 0:
            d.line([(cx, cy - hh), (cx + hw, cy)], fill=SECTOR_COLOR, width=sector_w)
        if (dc.y + 1) % reg.sector_size == 0:
            d.line([(cx, cy + hh), (cx - hw, cy)], fill=SECTOR_COLOR, width=sector_w)

    tick_font = _font(p.sizes["tick"])
    x_ticks = []
    for x in range(reg.x0, reg.x1 + 1):
        if x % reg.tick_step:
            continue
        dc = idx.get((x, reg.y0))
        z = dc.z if dc is not None else 0
        cx, cy = _iso_points(p, x, reg.y0, z)
        x_ticks.append((cx, (x, cx, cy)))
    for x, cx, cy in _spaced(x_ticks, _text_size(tick_font, "x=000")[0] + 2):
        _text(d, (cx, cy - hh - 3), f"x={x}", tick_font, anchor="md", stroke=1)

    y_ticks = []
    for y in range(reg.y0, reg.y1 + 1):
        if y % reg.tick_step:
            continue
        dc = idx.get((reg.x0, y))
        z = dc.z if dc is not None else 0
        cx, cy = _iso_points(p, reg.x0, y, z)
        y_ticks.append((cx, (y, cx, cy)))
    for y, cx, cy in _spaced(y_ticks, _text_size(tick_font, "y=000")[0] + 2):
        _text(d, (cx - hw - 4, cy), f"y={y}", tick_font, anchor="rm", stroke=1)

    sector_font = _font(p.sizes["sector"])
    for _sx, _sy, bx0, by0, bx1, by1 in _sector_blocks(reg):
        mx = bx0 + (bx1 - bx0) // 2
        my = by0 + (by1 - by0) // 2
        dc = idx.get((mx, my))
        z = dc.z if dc is not None else 0
        cx, cy = _iso_points(p, mx, my, z)
        _chip_text(d, (cx, cy), _sector_id_by_block(reg, mx, my),
                   sector_font)

    if show_local:
        local_font = _font(p.sizes["local"])
        for dc in ordered:
            cx, cy = _iso_points(p, dc.x, dc.y, dc.z)
            _text(d, (cx, cy - hh + 3), _local_label(reg, dc.x, dc.y),
                  local_font, anchor="ma", stroke=1)

    _draw_pinch(d, p, ordered, iso=True)


# ---------------------------------------------------------------------------
# 查找/标记
# ---------------------------------------------------------------------------


def _sector_id_by_block(reg, x, y):
    # Derive from reg, not MapCell.sector_id: render_png may override
    # sector_size independently of the model that built the cells.
    return _sector_name(reg, x, y)


def _draw_pinch(d, p, cells, iso):
    for dc in cells:
        if not dc.pinch:
            continue
        if iso:
            cx, cy = _iso_points(p, dc.x, dc.y, dc.z)
            radius = max(3.0, p.hh * 0.55)
        else:
            cx = p.ox + dc.x * p.scale + p.scale / 2.0
            cy = p.oy + dc.y * p.scale + p.scale / 2.0
            radius = max(3.0, p.scale * 0.4)
        width = max(2, int(round(radius / 3.0)))
        d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                  outline=PINCH_COLOR, width=width)
        dot = max(1.0, radius * 0.18)
        d.ellipse([cx - dot, cy - dot, cx + dot, cy + dot], fill=PINCH_COLOR)


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------


def _coerce_mt(mt, sector_size=None):
    if isinstance(mt, (str, bytes, os.PathLike)):
        codec = _codec()
        if codec is None or not hasattr(codec, "load_terrain"):
            raise RuntimeError(
                "mt is a path but terrain_codec.load_terrain is unavailable")
        kwargs = {} if sector_size is None else {"sector_size": sector_size}
        return codec.load_terrain(os.fspath(mt), **kwargs)
    if not hasattr(mt, "cells"):
        raise TypeError(
            "mt must be terrain_codec.MapTerrain (needs .cells/.width/.height)")
    return mt


def render_png(mt, out_path, *, x0=None, y0=None, x1=None, y1=None,
               view="both", scale=12, title=None, legend=True,
               local_labels=True, sector_size=None, tick_step=4,
               max_edge=6000) -> str:
    """把地图区域画成带坐标标注的诊断 PNG，返回输出路径。

    mt 必须是 ``terrain_codec.MapTerrain``；``x0..x1, y0..y1`` 是显示格闭区间
    （调用方已裁剪，这里仍做过界裁剪）。view: ``top`` / ``iso`` / ``both``。
    ``sector_size`` 默认取 ``mt.sector_size``；``tick_step`` 控制刻度步进；
    整图超过 ``max_edge`` 时自动降该视图的 scale，并打印一行提示。
    """
    if Image is None:
        raise RuntimeError(_PIL_HINT or "rendering needs Pillow: python -m pip install Pillow")
    try:
        max_edge = int(max_edge)
    except (TypeError, ValueError):
        raise ValueError(f"max_edge must be an integer, got {max_edge!r}") from None
    if max_edge < 1:
        raise ValueError(f"max_edge must be >= 1, got {max_edge}")

    mt = _coerce_mt(mt, sector_size)
    if view not in ("top", "iso", "both"):
        raise ValueError(f"view must be top/iso/both, got {view!r}")
    reg = _region(mt, x0, y0, x1, y1, sector_size=sector_size,
                  tick_step=tick_step)
    cells = _collect(mt, reg)
    idx = {(dc.x, dc.y): dc for dc in cells}
    zs = [dc.z for dc in cells]
    zmin = min(zs) if zs else 0
    zmax = max(zs) if zs else 0
    ks = [dc.x + dc.y - dc.z for dc in cells]
    kmin = min(ks) if ks else 0
    kmax = max(ks) if ks else 0
    present = {dc.tag for dc in cells}
    show_local = bool(local_labels) and reg.nw <= LOCAL_LABEL_MAX and reg.nh <= LOCAL_LABEL_MAX

    requested = max(MIN_SCALE, float(scale))
    head, sub = _title_text(mt, reg, zmin, zmax, title)
    s_top, s_iso, layout = _fit_scales(
        reg, view, requested, kmin, kmax, present, head, sub, legend,
        max_edge=max_edge,
    )
    width, height = layout["size"]
    img = Image.new("RGB", (width, height), BG_COLOR)
    d = ImageDraw.Draw(img)

    _draw_title(d, layout)

    for name in layout["order"]:
        p = layout["panels"][name]
        if p.inset:
            _draw_plate(d, p)
        _text(d, (p.gx - p.tick_w, p.top),
              "TOP / overhead" if name == "top" else "ISO / 60x30 diamond, z*-15*s",
              _font(max(11, p.sizes["tick"])), anchor="la", stroke=1)
        if name == "top":
            _draw_top(d, p, reg, cells, idx, zmin, zmax, show_local)
        else:
            _draw_iso(d, p, reg, cells, idx, zmin, zmax, show_local)

    if legend and layout["legend"] is not None:
        _draw_legend(d, layout["legend_x"], layout["legend_y"], layout["legend"])

    out_path = os.fspath(out_path)
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    img.save(out_path, "PNG", optimize=True)

    info = {
        "path": out_path,
        "size": (width, height),
        "view": view,
        "region": (reg.x0, reg.y0, reg.x1, reg.y1),
        "sector_size": reg.sector_size,
        "tick_step": reg.tick_step,
        "max_edge": max_edge,
        "scale": (s_top if view in ("top", "both") else s_iso),
        "inset": bool(layout.get("inset")),
        "scale_requested": requested,
        "scale_top": s_top,
        "scale_iso": s_iso,
        "reduced": (s_top != requested) or (s_iso != requested),
        "cells": len(cells),
        "z": (zmin, zmax),
    }
    globals()["LAST_RENDER_INFO"] = info

    if info["reduced"]:
        print(
            f"[terrain_render] max edge limited to {max_edge}px: scale reduced to "
            f"top={s_top:g} iso={s_iso:g} (requested {requested:g}), "
            f"image {width}x{height}"
        )
    if max(width, height) > max_edge:
        print(
            f"[terrain_render] WARNING: image {width}x{height} still exceeds "
            f"{max_edge}px at minimum scale"
        )
    return out_path


def _draw_plate(d, p, pad=6):
    """inset 面板的底色板：压住 iso 左上角的空白，并给出清晰边界。"""
    left = p.gx - p.tick_w - pad
    top = p.top - pad
    d.rectangle(
        [left, top, left + p.width + 2 * pad, p.top + p.height + pad],
        fill=BG_COLOR, outline=(122, 122, 136), width=2,
    )


def _title_text(mt, reg, zmin, zmax, title):
    name = os.path.basename(str(getattr(mt, "path", "") or "map"))
    theater = str(getattr(mt, "theater", "") or "?")
    head = (
        f"{name}  |  x={reg.x0}..{reg.x1}  y={reg.y0}..{reg.y1}  "
        f"({reg.nw}x{reg.nh} cells)  |  z={zmin}..{zmax}  |  theater={theater}"
    )
    if title:
        head = f"{title}  |  {head}"
    sub = (
        "(x,y) = display cell, 0-based inclusive; z = effective_z "
        "(iso vertical shift -z*15*scale px; same-tag brightness follows z); "
        "local labels a1,b2... are relative to the region corner"
    )
    return head, sub


def _draw_title(d, layout):
    y = layout["title_y"]
    for line in layout["title_lines"]:
        _text(d, (MARGIN, y), line, layout["title_font"], anchor="la", stroke=2)
        y += layout["title_lh"]
    y = layout["sub_y"]
    for line in layout["sub_lines"]:
        _text(d, (MARGIN, y), line, layout["sub_font"], anchor="la", stroke=1)
        y += layout["sub_lh"]


# ---------------------------------------------------------------------------
# 自测用 CLI（terrain_codec 的 render 子命令会直接调 render_png）
# ---------------------------------------------------------------------------


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Render a terrain_codec map region to an annotated PNG.",
    )
    ap.add_argument("--src", required=True, help=".yrm/.mpr/.map 路径")
    ap.add_argument("--out", required=True, help="输出 PNG")
    ap.add_argument("--bbox", help="x0,y0,x1,y1（显示格闭区间；省略=全图）")
    ap.add_argument("--view", default="both", choices=("top", "iso", "both"))
    ap.add_argument("--scale", type=int, default=12)
    ap.add_argument("--sector-size", type=int, default=None,
                    help="sector edge in cells (1..256, default: map's 16)")
    ap.add_argument("--tick-step", type=int, default=DEFAULT_TICK_STEP)
    ap.add_argument("--max-edge", type=int, default=MAX_EDGE)
    ap.add_argument("--title")
    ap.add_argument("--no-legend", action="store_true")
    ap.add_argument("--no-local-labels", action="store_true")
    args = ap.parse_args(argv)

    codec = _codec()
    if codec is None or not hasattr(codec, "load_terrain"):
        print("terrain_codec.py 不存在或缺少 load_terrain", file=sys.stderr)
        return 2
    default_sector = getattr(codec, "DEFAULT_SECTOR_SIZE", 16)
    sector_size = default_sector if args.sector_size is None else args.sector_size
    mt = codec.load_terrain(args.src, sector_size=sector_size)
    x0 = y0 = x1 = y1 = None
    if args.bbox:
        parts = [p for p in args.bbox.replace(" ", "").split(",") if p]
        if len(parts) != 4:
            print("--bbox 需要 x0,y0,x1,y1 四个整数", file=sys.stderr)
            return 2
        x0, y0, x1, y1 = (int(p) for p in parts)
    path = render_png(
        mt, args.out, x0=x0, y0=y0, x1=x1, y1=y1,
        view=args.view, scale=args.scale, title=args.title,
        legend=not args.no_legend, local_labels=not args.no_local_labels,
        sector_size=args.sector_size, tick_step=args.tick_step,
        max_edge=args.max_edge,
    )
    info = LAST_RENDER_INFO
    print(f"wrote {path}  {info['size'][0]}x{info['size'][1]}px  "
          f"cells={info['cells']}  z={info['z'][0]}..{info['z'][1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
