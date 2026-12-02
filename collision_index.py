# -*- coding: utf-8 -*-
"""
collision_index.py — War Thunder `<model>_collision` triangle-index (connectivity) decoder.

Decodes the per-node "recursive tag tree" bitstream (aces.exe 0x145264B50) into the
flat uint16 triangle-index list of a collision node. Pair with collision_decode.py
(vertices) to reconstruct the full mesh.

Format (reverse-engineered from aces.exe, see notes at bottom):

  Per-node geometry layout (offsets relative to the vertex-tab magic `t`):
      t+0x00  u32  magic 0x694C4264
      t+0x04  u16  version (2)
      t+0x06  u8   8
      t+0x07  u8   0x1c
      t+0x08  u32  count   = 16*#internal + 28*#leaf   (decoder checksum / budget)
      t+0x0c  u32  count2  = vertex count
      t+0x10  24B  bbox (6 f32)
      t+0x28  u32  extra (v2)
      t+0x2c  count2*8 B  21-bit packed vertices
      t+0x2c+count2*8 ...  index bitstream (recursive tag tree)

  Recursive tag tree (bitstream):
      read u8 tag
      tag in [1..252]  -> internal node, recurse `tag` children (pre-order)
      tag == 0 / 255   -> 16-byte leaf  (v0,v1,v2,v3 = 4 little-endian u32)
      tag == 253 / 254 -> 8-byte leaf   (v0,v1; v2 = 0x20000000 if tag==253 else 0; v3 = 0)
      tag == 255       -> empty leaf (no triangles)
      budget += 16 (internal) or 28 (leaf); stop decoding trees when budget >= count

  Leaf -> triangles (v0..v3, sign-extend helper `sext(x,bits)`):
      base = v1 & 0xFFFFFF
      A    = sext13(v0        & 0x1FFF)
      B    = sext13((v0 >> 13) & 0x1FFF)
      C    = sext13(((v1>>24) << 5) | ((v0 >> 26) & 0x1F))
      G    = v2 & 0xFFFF
      D    = sext13((v2 >> 16) & 0x1FFF)
      E    = sext13(v3        & 0x1FFF)
      F    = sext13((v3 >> 13) & 0x1FFF)
      sw1  = (v2 >> 29) & 1     # swap A<->B in tri #2
      sw2  = (v2 >> 30) & 1     # swap D<->E in tri #4

      tri1 = (base, base+A, base+B)
      if C != B: tri2 = (base+(B if sw1 else A), base+(A if sw1 else B), base+C)
      if D != E:
          tri3 = (base+G, base+G+D, base+G+E)
          if F != E: tri4 = (base+G+(E if sw2 else D), base+G+(D if sw2 else E), base+G+F)

  The output is a flat list of uint16 indices, `index_count` entries (= node-table +4 field),
  i.e. 3 per triangle.

Verification on tiger H collision (198 nodes): every node decodes to exactly
`u32(node+4)` uint16 indices; all indices < count2; no degenerate triangles; every
node is a closed manifold (each edge shared by exactly 2 triangles, V-E+F=2).
Total = 20,842 triangles / 62,526 indices.  (The node-table +4 field is the uint16
INDEX COUNT, so tri_count = field / 3 — not field/6.)
"""
import struct


def sext(x, bits):
    x &= (1 << bits) - 1
    if x & (1 << (bits - 1)):
        x -= (1 << bits)
    return x


def decode_index_stream(data, bs, count):
    """Decode the tag tree starting at byte offset `bs` of `data` (budget `count`).

    Returns the flat list of uint16 triangle indices (3 per triangle) and the
    number of bytes consumed.
    """
    pos = [bs]
    budget = [0]
    out = []

    def rd(n):
        v = data[pos[0]:pos[0] + n]
        pos[0] += n
        return v

    def tree():
        tag = rd(1)[0]
        al = (tag + 3) & 0xFF
        if al > 3:                       # internal node: tag 1..252
            budget[0] += 16
            for _ in range(tag):
                tree()
            return
        budget[0] += 28
        if al > 1:                       # 16-byte leaf: tag 0 / 255
            v0, v1, v2, v3 = struct.unpack_from('<4I', rd(16), 0)
        else:                            # 8-byte leaf: tag 253 / 254
            v0, v1 = struct.unpack_from('<2I', rd(8), 0)
            v2 = 0x20000000 if tag == 253 else 0
            v3 = 0
        if tag == 255:                   # empty leaf
            return
        base = v1 & 0xFFFFFF
        A = sext(v0 & 0x1FFF, 13)
        B = sext((v0 >> 13) & 0x1FFF, 13)
        C = sext(((v1 >> 24) << 5) | ((v0 >> 26) & 0x1F), 13)
        G = v2 & 0xFFFF
        D = sext((v2 >> 16) & 0x1FFF, 13)
        E = sext(v3 & 0x1FFF, 13)
        F = sext((v3 >> 13) & 0x1FFF, 13)
        sw1 = (v2 >> 29) & 1
        sw2 = (v2 >> 30) & 1
        out.append((base, base + A, base + B))
        if C != B:
            a = A if not sw1 else B
            b = B if not sw1 else A
            out.append((base + a, base + b, base + C))
        if D != E:
            out.append((base + G, base + G + D, base + G + E))
            if F != E:
                dd = D if not sw2 else E
                ee = E if not sw2 else D
                out.append((base + G + dd, base + G + ee, base + G + F))

    while budget[0] < count:
        tree()
    return [x for t in out for x in t], pos[0] - bs
