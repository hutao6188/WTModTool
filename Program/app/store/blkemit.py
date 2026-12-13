# -*- coding: utf-8 -*-
"""明文 blk → WT 文本 blk（供 pkg_local 写回）。仅支持 parse_text_blk 能解析的类型。"""


class UnsupportedBlkValue(ValueError):
    pass


def _esc(s):
    # WT 文本 blk 只对双引号做转义；反斜杠按原样保留（实测 \\d 会被解析成两个字符）
    return str(s).replace('"', '\\"')

def _num(x):
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, float):
        return repr(float(x))
    return str(int(x))


def _fmt_value(v):
    t = type(v).__name__
    if t == "Str":
        return 't="%s"' % _esc(str(v))
    if t == "Bool":
        return "b=" + ("yes" if bool(v) else "no")
    if t == "Int":
        return "i=" + str(int(v))
    if t == "Float":
        return "r=" + repr(float(v))
    if t in ("Float2", "Float3", "Float4"):
        return "p" + t[-1] + "=" + ", ".join(repr(float(x)) for x in tuple(v))
    if t in ("Int2", "Int3", "Int4"):
        return "ip" + t[-1] + "=" + ", ".join(str(int(x)) for x in tuple(v))
    raise UnsupportedBlkValue("不支持写回的 blk 值类型：%s" % t)


def emit_text_blk(tree, indent="  "):
    """把 DictSection 树序列化为 WT 文本 blk。"""
    lines = []

    def sec(node, level):
        pad = indent * level
        for key in node.keys():
            ks = str(key)
            vals = node[ks]
            for v in vals:
                if isinstance(v, dict):
                    lines.append(pad + ks + "{")
                    sec(v, level + 1)
                    lines.append(pad + "}")
                else:
                    lines.append(pad + ks + ":" + _fmt_value(v))

    if not isinstance(tree, dict):
        raise UnsupportedBlkValue("根不是 section")
    sec(tree, 0)
    return "\n".join(lines) + "\n"
