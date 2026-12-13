# -*- coding: utf-8 -*-
"""WT DDSx/DDS → PNG（DXT5）小解码器（只读预览用）。"""
import base64
import io
import struct


def _dds_offset(data):
    for i in range(0, min(len(data), 512)):
        if data[i:i+4] == b"DDS ":
            return i
    return -1


def decode_dxt5(data):
    """返回 (width,height,png_bytes或None,note)。兼容 DDSx 包着 DDS。"""
    off = _dds_offset(data)
    if off < 0:
        return 0, 0, None, "未找到 DDS 头（纯 DDSx 容器，暂不支持）"
    hdr = data[off:off+128]
    try:
        height, width = struct.unpack_from("<II", hdr, 12)
        pf = hdr[84:88]
    except Exception as exc:
        return 0, 0, None, "DDS 头解析失败：%r" % (exc,)
    if pf not in (b"DXT5",):
        return width, height, None, "非 DXT5（%r）" % (pf,)
    # DXT5 block: alpha 8 bytes + color 8 bytes
    body = data[off+128:]
    bw, bh = (width+3)//4, (height+3)//4
    try:
        from PIL import Image
    except Exception as exc:
        return width, height, None, "PIL 不可用：%r" % (exc,)
    img = Image.new("RGBA", (width, height))
    px = img.load()
    need = bw*bh*16
    if len(body) < need:
        return width, height, None, "DXT5 数据不足（需要 %d，实有 %d）" % (need, len(body))
    def lerp(a,b,t): return tuple(int(a[i]+(b[i]-a[i])*t) for i in range(3))
    for by in range(bh):
        for bx in range(bw):
            blk = body[(by*bw+bx)*16:(by*bw+bx+1)*16]
            a0,a1 = blk[0],blk[1]
            ac = [a0,a1]+[0]*6
            if a0 > a1:
                ac[2]=(6*a0+1*a1)//7; ac[3]=(5*a0+2*a1)//7; ac[4]=(4*a0+3*a1)//7; ac[5]=(3*a0+4*a1)//7; ac[6]=(2*a0+5*a1)//7; ac[7]=(1*a0+6*a1)//7
            else:
                ac[2]=(4*a0+1*a1)//5; ac[3]=(3*a0+2*a1)//5; ac[4]=(2*a0+3*a1)//5; ac[5]=(1*a0+4*a1)//5; ac[6]=0; ac[7]=255
            abits = int.from_bytes(blk[2:8], "little")
            c0,c1 = struct.unpack_from("<HH", blk, 8)
            def rgb(c): return (((c>>11)&31)*255//31, ((c>>5)&63)*255//63, (c&31)*255//31)
            cols=[rgb(c0),rgb(c1)]
            if c0 > c1:
                cols += [tuple((2*cols[0][i]+cols[1][i])//3 for i in range(3)),
                         tuple((cols[0][i]+2*cols[1][i])//3 for i in range(3))]
            else:
                cols += [tuple((cols[0][i]+cols[1][i])//2 for i in range(3)), (0,0,0)]
            cbits = int.from_bytes(blk[8:12], "little")
            for py in range(4):
                for pxx in range(4):
                    x,y = bx*4+pxx, by*4+py
                    if x>=width or y>=height: continue
                    ai = (abits>>(3*(py*4+pxx))) & 7
                    ci = (cbits>>(2*(py*4+pxx))) & 3
                    r,g,b = cols[ci]
                    px[x,y] = (r,g,b,ac[ai])
    out = io.BytesIO(); img.save(out, format="PNG")
    return width, height, out.getvalue(), "ok"
