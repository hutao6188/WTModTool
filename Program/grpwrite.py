# -*- coding: utf-8 -*-
"""GRP2 写回器 —— 把资源列表重新打包成载具模型包（.grp）。

格式依据 grp.py 的解析（已完全逆出）：
  header  0x00 "GRP2" ; 0x04 dataStartOfs-8 ; 0x08 dataStartOfs-4 ; 0x0C fileSize-0x10
          0x10 nameMapOff/Num ; 0x20 entriesOff/Num ; 0x30 resDataOff/Num （各带 u64 零）
  names   数据区前一段：NUL 分隔字符串；nameMap = num × u32 绝对偏移
  entries num × 0xC = { u32 classId, u32 dataOffset, u16 realResId, u16 resv }
  resData num × 0x18（本写回器原样保留）
  data    各资源原始字节（压缩资源保持其 8 字节头 + zstd 帧）

用法：
    from grpwrite import read_entries, write_grp, roundtrip_test
"""
import struct
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grp as G


def read_entries(path):
    """读出一个 .grp 的全部资源（名字 / classId / 原始字节）。"""
    g = G.TankGrp(path)
    b = g.buf
    res = []
    for e in g.entries:
        res.append({"name": e["name"], "classId": e["classId"],
                    "realResId": e["realResId"], "data": g.raw(e)})
    # 保留原 resData 表（写回时原样带回）
    res_data = b[g.resDataOff:g.resDataOff + g.resDataNum * 24]
    return {"entries": res, "resData": res_data,
            "resDataNum": g.resDataNum}


def write_grp(out_path, entries, res_data=b"", res_data_num=0, pad=16):
    """按 GRP2 布局写出模型包。entries=[{name,classId,realResId,data}]"""
    n = len(entries)
    # 1) 名字区
    names_off = 0x40
    names_blob = b""
    name_ofs = []
    for e in entries:
        name_ofs.append(names_off + len(names_blob))
        names_blob += e["name"].encode("latin-1") + b"\0"
    # 2) 表区（8 字节对齐）
    def align(x, a=8):
        return (x + a - 1) // a * a
    nameMapOff = align(names_off + len(names_blob))
    nameMap = b"".join(struct.pack("<I", o) for o in name_ofs)
    entriesOff = align(nameMapOff + len(nameMap))
    resDataOff = align(entriesOff + n * 12)
    resDataBlob = res_data if res_data else b"\0" * (res_data_num * 24)
    dataStart = align(resDataOff + len(resDataBlob))
    # 3) 数据区
    data_blob = b""
    entry_tbl = b""
    for e in entries:
        off = dataStart + len(data_blob)
        entry_tbl += struct.pack("<IIHH", e["classId"], off,
                                 e.get("realResId", 0) & 0xFFFF, 0)
        data_blob += e["data"]
    # 4) 头部
    total = dataStart + len(data_blob)
    head = bytearray(dataStart)
    head[0:4] = b"GRP2"
    struct.pack_into("<I", head, 0x04, dataStart - 8)
    struct.pack_into("<I", head, 0x08, dataStart - 4)
    struct.pack_into("<I", head, 0x0C, total - 0x10)
    struct.pack_into("<2I", head, 0x10, nameMapOff, n)
    struct.pack_into("<2I", head, 0x20, entriesOff, n)
    struct.pack_into("<2I", head, 0x30, resDataOff, res_data_num)
    head[names_off:names_off + len(names_blob)] = names_blob
    head[nameMapOff:nameMapOff + len(nameMap)] = nameMap
    head[entriesOff:entriesOff + n * 12] = entry_tbl
    head[resDataOff:resDataOff + len(resDataBlob)] = resDataBlob
    Path(out_path).write_bytes(bytes(head) + data_blob)
    return total


def roundtrip_test(src, out):
    """读出 → 写回 → 重新打开比对（名字/classId/资源字节全等）。"""
    info = read_entries(src)
    write_grp(out, info["entries"], info["resData"], info["resDataNum"])
    a = G.TankGrp(src)
    b = G.TankGrp(out)
    same_names = [e["name"] for e in a.entries] == [e["name"] for e in b.entries]
    same_cls = [e["classId"] for e in a.entries] == [e["classId"] for e in b.entries]
    same_res = True
    for name in [e["name"] for e in a.entries]:
        try:
            if a.resource(name) != b.resource(name):
                same_res = False
                break
        except Exception:
            same_res = False
            break
    return {"entries": len(a.entries), "names": same_names,
            "classId": same_cls, "resources": same_res,
            "src_size": len(a.buf), "out_size": len(b.buf)}


if __name__ == "__main__":
    import sys
    src = sys.argv[1] if len(sys.argv) > 1 else \
        r"F:\WarThunderOffline\client\content\base\res\aircrafts\a5m.grp"
    out = r"E:\DSH\_wt\WTModTool\_rt_test.grp"
    print(roundtrip_test(src, out))
