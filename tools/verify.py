#!/usr/bin/env python3
"""Assert that dist/*.otf really is upstream/*.otf rebuilt by
tools/build.py at the given k.

Checks, in order of what they protect against:
  * glyphs-untouched   every glyph's bounds and advance equals upstream -- the
                       only external proof that the em trick did not move
                       outlines or metrics, and the check that catches a
                       FontMatrix that disagrees with unitsPerEm
  * metadata           upem, FontMatrix, bboxes, timestamps, revision and name
                       IDs match what build.py promises (regressions there are
                       silent: fonts still render, caches just misbehave)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

# 版本号只在 build.py 里定义一处，避免改 K 时两边不同步
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import EPOCH_1904, FONT_REVISION  # noqa: E402

failures: list[str] = []
added_glyphs: dict[str, int] = {}


def check(name: str, ok: bool, detail: str = "") -> None:
    if not ok:
        failures.append(f"{name}{': ' + detail if detail else ''}")


def glyph_sig(font: TTFont) -> dict[str, tuple[tuple[int, ...] | None, int]]:
    glyphset = font.getGlyphSet()
    sig = {}
    for name in font.getGlyphOrder():
        pen = BoundsPen(glyphset)
        glyphset[name].draw(pen)
        bounds = tuple(round(v) for v in pen.bounds) if pen.bounds else None
        sig[name] = (bounds, font["hmtx"][name][0])
    return sig


def verify(upstream_path: Path, built_path: Path, k: float, epoch: int) -> None:
    up, out = TTFont(upstream_path), TTFont(built_path)
    tag = built_path.name
    upem_in, upem_out = up["head"].unitsPerEm, out["head"].unitsPerEm

    # glyphs / metrics untouched. 新增字形（合字、补齐缺字）允许存在，
    # 但上游已有的字形不许消失、也不许被改动。
    a, b = glyph_sig(up), glyph_sig(out)
    missing = [n for n in a if n not in b]
    check(f"{tag}: 上游字形没有丢失", not missing, f"{missing[:5]}")
    moved = [n for n in a if n in b and a[n] != b[n]]
    check(f"{tag}: 已有字形的轮廓与 advance 未被改动", not moved,
          f"{len(moved)} 个字形不同: {moved[:5]}")
    added_glyphs[tag] = sum(1 for n in b if n not in a)

    # em
    check(f"{tag}: unitsPerEm", upem_out == round(upem_in / k),
          f"{upem_out} != round({upem_in}/{k})")

    # CFF FontMatrix must agree with unitsPerEm
    if "CFF " in out:
        matrix = out["CFF "].cff.topDictIndex[0].FontMatrix[0]
        check(f"{tag}: FontMatrix", abs(matrix - 1.0 / upem_out) < 1e-9,
              f"{matrix} != 1/{upem_out}")

    # bboxes
    head = out["head"]
    head_box = (head.xMin, head.yMin, head.xMax, head.yMax)
    if "CFF " in out:
        cff_box = tuple(round(v) for v in out["CFF "].cff.topDictIndex[0].FontBBox)
        check(f"{tag}: CFF FontBBox == head bbox", cff_box == head_box,
              f"{cff_box} != {head_box}")

    # metadata
    check(f"{tag}: 时间戳", head.created == head.modified == epoch + EPOCH_1904,
          f"{head.created}/{head.modified}")
    check(f"{tag}: fontRevision", abs(head.fontRevision - FONT_REVISION) < 1e-3,
          str(head.fontRevision))
    names = out["name"]
    check(f"{tag}: name ID 5", names.getDebugName(5) == f"Version {FONT_REVISION:.3f}",
          repr(names.getDebugName(5)))
    ids = {r.platformID: r.toUnicode() for r in names.names if r.nameID == 3}
    check(f"{tag}: name ID 3 跨平台一致", len(set(ids.values())) == 1, str(ids))
    unique = names.getDebugName(3) or ""
    check(f"{tag}: name ID 3 记录 k 与 em",
          f"k={upem_in / upem_out:.3f}" in unique and f"em={upem_out}" in unique,
          repr(unique))
    check(f"{tag}: post.isFixedPitch", out["post"].isFixedPitch == 1,
          str(out["post"].isFixedPitch))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=float, required=True)
    ap.add_argument("--epoch", type=int, required=True)
    ap.add_argument("--vendor", type=Path, default=Path("upstream"))
    ap.add_argument("--out", type=Path, default=Path("dist"))
    args = ap.parse_args(argv)

    sources = sorted(args.vendor.glob("*.otf"))
    if not sources:
        print(f"没有找到输入字体: {args.vendor}", file=sys.stderr)
        return 2
    for src in sources:
        built = args.out / src.name
        if not built.exists():
            failures.append(f"{built}: 缺失")
            continue
        verify(src, built, args.k, args.epoch)

    if failures:
        print("校验失败:")
        for f in failures:
            print(f"  - {f}")
        return 1
    extra = sum(added_glyphs.values())
    suffix = f", 新增字形 {extra} 个" if extra else ""
    print(f"校验通过: {len(sources)} 个字体, k={args.k}{suffix}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
