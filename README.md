# 1 Turkey Skeleton, 7 Gravy Pawprints, a Drumstick in His Santa Hat: Clearly Innocent

[![make.fun](https://make.fun/badge/u-ikancesi-caught-red-pawed-the-guilty-dog-christmas-a75b797d.svg)](https://make.fun/bounty/u-ikancesi-caught-red-pawed-the-guilty-dog-christmas-a75b797d)
[![rank](https://make.fun/badge/u-ikancesi-caught-red-pawed-the-guilty-dog-christmas-a75b797d/didinska21/dog-0012b/rank.svg)](https://make.fun/bounty/u-ikancesi-caught-red-pawed-the-guilty-dog-christmas-a75b797d)
[![reward](https://make.fun/badge/u-ikancesi-caught-red-pawed-the-guilty-dog-christmas-a75b797d/didinska21/dog-0012b/reward.svg)](https://make.fun/bounty/u-ikancesi-caught-red-pawed-the-guilty-dog-christmas-a75b797d)

One 1024x1024 image: a very large, very innocent dog sitting in the wreckage
of Christmas dinner, one paw raised — not me. The evidence disagrees: gravy
dripping from his muzzle, chin and chest, cranberry sauce on his cheek and
ear, a drumstick stuck in his crooked Santa hat, another bone pinned under
his front paw, and seven gravy pawprints leading from the collapsed table
(turkey skeleton still on the platter) straight to exactly where he sits.

## Run

```bash
python3 main.py   # writes /output/entry.png (fallback ./output/entry.png)
```

No dependencies at all — Python 3 standard library only. Output is a
1024x1024 PNG well under 1 MiB, deterministic from a fixed seed.

## Design note

This is a fresh-tree remake of an earlier Pillow version that the grader
rejected because its Python has no Pillow. So `main.py` carries its own
tiny rasteriser instead: scanline polygon fill, ellipse spans, capsule
lines, alpha blending for glows and sauce — drawn into a `bytearray` at 2x
supersample (2048x2048), box-downsampled to 1024x1024, and encoded as PNG
by hand with `zlib` + `struct`. Imports are only `math`, `os`, `random`,
`struct`, `zlib`.

Composition is staged for a one-second read: the dog fills most of the
frame, pleading eyes straight at camera, raised paw pads toward the viewer
with gravy on the main pad. Every prop is evidence — leaning tree with a
crooked star, string lights, snapped table leg, toppled bottle pouring
cranberry, broken plates, escaped peas and carrots, a fallen candle, and
the seven-print gravy trail. No text anywhere in the image.
