#!/usr/bin/env python3
"""Rebuild a Monego OTF from upstream/ (the frozen upstream originals).

The font is edited as a pipeline: every change is a `@step` function and the
steps run in registration order. Order matters (scaling the em changes what
the later metadata fixes should report), so steps are not selectable from the
command line -- add a function here when a new transformation is needed,
e.g. ligatures, extra glyphs, a per-glyph tweak.

Current steps:
  1. scale_em      raise unitsPerEm so the font draws k times smaller at the
                   same point size, without touching a single outline point
  2. fix_cff_matrix the CFF FontMatrix must agree with unitsPerEm, or outlines
                   and hmtx advances disagree
  3. fix_bbox      recompute CFF FontBBox and head bbox from the real glyphs
  4. fix_metadata  head timestamps, fontRevision, name IDs, post.isFixedPitch
"""

from __future__ import annotations

import argparse
import dataclasses
import os
import sys
from typing import Callable

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

# Fixed so that rebuilding is byte-identical (see `make check`).
DEFAULT_EPOCH = 1764806400  # 2025-12-04T00:00:00Z
FONT_REVISION = 1.1
EPOCH_1904 = 2082844800  # head timestamps count from 1904, not 1970


@dataclasses.dataclass
class Ctx:
    k: float
    epoch: int
    old_upem: int = 0
    new_upem: int = 0
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)


# 解锁顺序：STEPS 的顺序就是执行顺序，顺序本身是设计的一部分：
#   * 以后加字形的步骤（合字、补字形）必须放在 scale_em 之前——那时坐标还在
#     上游的 2048 upem 单位里，会被缩放自动带上；放在之后就得自己按 2133 设计。
#   * fix_bbox 必须排在所有改动字形的步骤之后，否则包围盒会陈旧。
# 不引入命令行开关：任何“可选步骤”都会让上面两条依赖关系失控。
STEPS: list[Callable[[TTFont, Ctx], None]] = []


def step(fn: Callable[[TTFont, Ctx], None]) -> Callable[[TTFont, Ctx], None]:
    STEPS.append(fn)
    return fn


def glyph_bounds(font: TTFont) -> tuple[int, int, int, int]:
    glyphset = font.getGlyphSet()
    box = None
    for name in font.getGlyphOrder():
        pen = BoundsPen(glyphset)
        glyphset[name].draw(pen)
        if pen.bounds is None:
            continue
        x0, y0, x1, y1 = pen.bounds
        box = (x0, y0, x1, y1) if box is None else (
            min(box[0], x0), min(box[1], y0), max(box[2], x1), max(box[3], y1))
    return tuple(round(v) for v in box)  # type: ignore[return-value]


@step
def scale_em(font: TTFont, ctx: Ctx) -> None:
    """Rendered size is always coords/unitsPerEm*ppem, so raising unitsPerEm
    shrinks every glyph and every metric at once while leaving the outlines
    byte-for-byte alone (hmtx, hhea, OS/2 and hint zones all are in font units).
    """
    ctx.old_upem = font["head"].unitsPerEm
    ctx.new_upem = round(ctx.old_upem / ctx.k)
    font["head"].unitsPerEm = ctx.new_upem


@step
def fix_cff_matrix(font: TTFont, ctx: Ctx) -> None:
    if "CFF " not in font:
        return
    scale = 1.0 / ctx.new_upem
    font["CFF "].cff.topDictIndex[0].FontMatrix = [scale, 0, 0, scale, 0, 0]


@step
def fix_bbox(font: TTFont, ctx: Ctx) -> None:
    """Upstream ships a stale CFF FontBBox: Regular/Italic/Bold carry the value
    from when the font was 1000 upem (and Regular's xMax is wrong on top),
    while head bbox is correct. Both are in font units, so recompute both.
    """
    ctx.bbox = glyph_bounds(font)
    head = font["head"]
    head.xMin, head.yMin, head.xMax, head.yMax = ctx.bbox
    if "CFF " in font:
        font["CFF "].cff.topDictIndex[0].FontBBox = list(ctx.bbox)


@step
def fix_metadata(font: TTFont, ctx: Ctx) -> None:
    head = font["head"]
    # Upstream: created=3674760000 (year 2086), modified=2082844800 (1904-01-01).
    head.created = head.modified = ctx.epoch + EPOCH_1904
    head.fontRevision = FONT_REVISION

    family = font["name"].getDebugName(1)
    style = font["name"].getDebugName(2)
    full = family if style == "Regular" else f"{family} {style}"
    unique = (f"{family.replace(' ', '')}-{style.replace(' ', '')}"
              f";em={ctx.new_upem};k={ctx.k:.3f}")
    replacements = {
        3: unique,                                    # unique identifier
        4: full,                                      # full name
        5: f"Version {FONT_REVISION:.3f}",            # version string
        6: f"{family.replace(' ', '')}-{style.replace(' ', '')}",  # PostScript name
    }
    for record in list(font["name"].names):
        if record.nameID in replacements:
            record.string = replacements[record.nameID]

    # TrueType only wants "nonzero means fixed pitch"; 65536 is not a value.
    if "post" in font:
        font["post"].isFixedPitch = 1


def build(src: str, dst: str, k: float, epoch: int) -> Ctx:
    font = TTFont(src)
    ctx = Ctx(k=k, epoch=epoch)
    for fn in STEPS:
        fn(font, ctx)
    # fontTools 在 save() 时用 SOURCE_DATE_EPOCH（缺省则当前时间）重写
    # head.modified，所以 --epoch 必须同时喂给它，否则同样的参数会产出不同字节。
    os.environ["SOURCE_DATE_EPOCH"] = str(ctx.epoch)
    font.save(dst)
    return ctx


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--k", type=float, default=0.96,
                    help="rendered size factor at the same point size (default 0.96)")
    ap.add_argument("--epoch", type=int,
                    default=int(os.environ.get("SOURCE_DATE_EPOCH", DEFAULT_EPOCH)),
                    help="build timestamp, kept fixed for reproducibility")
    args = ap.parse_args(argv)

    ctx = build(args.src, args.dst, args.k, args.epoch)
    print(f"{os.path.basename(args.dst)}: upem {ctx.old_upem} -> {ctx.new_upem} "
          f"(k={ctx.old_upem / ctx.new_upem:.4f}) bbox {ctx.bbox}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
