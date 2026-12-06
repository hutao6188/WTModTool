# -*- coding: utf-8 -*-
"""科技树布局算法 —— `scripts/shop/shoptree.nut` 的逐行移植（Squirrel → Python）。

输入：一个国家/类型的 airList（list of range），每个 range 是节点 list，
节点字段见 `server.Store.shop_tree()`：
    { id, rank:int, reqAir:str|None, hasReqAir:bool, premium:bool,
      children:[{id,rank},...] }

输出：
    { rows, cols, ranksHeight, ranks, sectionsPos, sectionsResearchable,
      tree:[[cell|None]*cols]*rows, lines:[{r0,c0,r1,c1,type}] }

对照 shoptree.nut：
    getBranchesTbl          :122-238
    makeTblByBranch         : 63-120
    checkBranchPos/getGoodBranchPos : 22-61
    calculateRanksAndSectionsPos    :183-260
    generatePageTreeByRank  :295-357
    generateTreeData        :373-427
    fillLinesInPage         :263-333
"""

RANK_K = 0.0          # shoptree.nut: `const rankK = 0.0`


def _rank_of(node):
    r = node.get("rank")
    return int(r) if isinstance(r, int) and r > 0 else 1


def _has_req(node):
    """Squirrel: `"reqAir" in item`"""
    return bool(node.get("hasReqAir"))


def _req(node):
    """Squirrel 里 reqAir 的值：缺省为 null，存在可能是 '' 。"""
    return node.get("reqAir") if _has_req(node) else None


def _is_group(node):
    return len(node.get("children") or []) > 0


# ---------------------------------------------------------------- branches

def _childs_init(range_data):
    for it in range_data:
        it["_childs"] = 0
        it["_used"] = False
        it["_header"] = False


def append_branches(range_data, head_idx, branches, br_idx, prev_item=None):
    if range_data[head_idx]["_used"]:
        return
    if prev_item is not None:
        # 子分支的头，其 reqAir 被改写成父节点名（Squirrel 直接改 item.reqAir）
        range_data[head_idx]["reqAir"] = prev_item["id"]
        range_data[head_idx]["hasReqAir"] = True

    headers = []
    cur = []
    idx = head_idx
    guard = 0
    while idx >= 0:
        guard += 1
        if guard > 4096:
            break
        item = range_data[idx]
        item["_used"] = True
        cur.append(item)

        search = item["id"]
        nxt = list(br_idx.get(search, []))
        if idx < len(range_data) - 1 and not _has_req(range_data[idx + 1]):
            nxt.append(idx + 1)

        if not nxt:
            idx = -1
        elif range_data[nxt[0]]["_used"]:
            idx = -1                      # 游戏里是 fatal（成环），这里直接断
        elif len(nxt) == 1:
            idx = nxt[0]
        else:
            idx = nxt[-1]
            for i in range(len(nxt) - 2, -1, -1):
                a, b = range_data[nxt[i]], range_data[idx]
                if (a["_childs"] > b["_childs"]
                        or (a["_childs"] == b["_childs"] and _rank_of(a) > _rank_of(b))):
                    idx = nxt[i]
            for j in nxt:
                if j != idx:
                    headers.append({"prev": item, "id": j})

    last = cur[-1]
    if (branches and _rank_of(cur[0]) == _rank_of(last)
            and (_req(last) is None or _req(last) == "")):
        placed = False
        prev_branch = branches[-1]
        for b_idx, b_item in enumerate(prev_branch):
            if _req(b_item) == "" and _rank_of(b_item) >= _rank_of(cur[0]):
                branches[-1] = prev_branch[:b_idx] + cur + prev_branch[b_idx:]
                placed = True
                break
        if not placed:
            branches[-1].extend(cur)
    else:
        branches.append(cur)

    for h in reversed(headers):
        append_branches(range_data, h["id"], branches, br_idx, h["prev"])


def get_branches_tbl(range_data):
    """返回 [[node,...], ...]，每个内层 list 是一条研发分支。"""
    if len(range_data) < 2:
        return [list(range_data)]

    _childs_init(range_data)
    add_count = {}
    br_idx = {}

    max_count_id = len(range_data) - 1
    for i in range(len(range_data) - 1, -1, -1):
        item = range_data[i]
        item["_header"] = (i == 0)          # shoptree.nut: `item.header <- i == 0`
        if i < len(range_data) - 1 and not _has_req(range_data[i + 1]):
            item["_childs"] += range_data[i + 1]["_childs"] + (1 + RANK_K * _rank_of(range_data[i + 1]))
        if item["id"] in add_count:
            item["_childs"] += add_count.pop(item["id"])
        item_req = item.get("futureReqAir") or _req(item)
        if item_req is not None:
            if item_req == "":
                item["_header"] = True
            else:
                add_count[item_req] = (item["_childs"] + (1 + RANK_K * _rank_of(item))
                                       + add_count.get(item_req, 0))
                br_idx.setdefault(item_req, []).append(i)
        if item["_childs"] > range_data[max_count_id]["_childs"]:
            max_count_id = i

    branches = []
    append_branches(range_data, max_count_id, branches, br_idx)
    for i in range(len(range_data) - 1, -1, -1):
        if range_data[i]["_header"]:
            append_branches(range_data, i, branches, br_idx)
    return branches


# ---------------------------------------------------------------- branch table

def make_tbl_by_branch(branch, ranks_height, head_row=None):
    """返回 {offset, tbl:[[node]|[]]}；行号对齐到 ranks_height[rank-1]。"""
    if not branch:
        return None
    res = {"offset": head_row if head_row is not None else 0, "tbl": []}
    for item in branch:
        r = _rank_of(item)
        want = ranks_height[r - 1] if 0 <= r - 1 < len(ranks_height) else 0
        if want > len(res["tbl"]):
            res["tbl"].extend([[] for _ in range(want - len(res["tbl"]))])
        res["tbl"].append([item])
    return res


def check_branch_pos(tree, branch, row, col):
    for i in range(len(branch)):
        gi = i + row
        if gi < 0 or gi >= len(tree):
            return False
        idx_max = len(branch[i])
        room = len(tree[gi]) - col
        if idx_max > room:
            idx_max = room
        for j in range(idx_max):
            if tree[gi][j + col] is not None and branch[i][j] is not None:
                return False
    return True


def get_good_branch_pos(tree, branch, offset, header_pos):
    if header_pos:
        if check_branch_pos(tree, branch, header_pos[0], header_pos[1]):
            return header_pos[1]
        col_offset = 0
        pos = 0
        guard = 0
        while guard < 512:
            guard += 1
            col_offset = -col_offset + (1 if col_offset <= 0 else 0)
            pos = col_offset + header_pos[1]
            if 0 <= pos < len(tree[0]) and check_branch_pos(tree, branch, offset, pos):
                return pos
            if pos >= len(tree[0]) and col_offset > len(tree[0]):
                break
    else:
        for col in range(len(tree[0])):
            if check_branch_pos(tree, branch, offset, col):
                return col
    return len(tree[0])


def _find_req_pos(tree, name):
    for r, row in enumerate(tree):
        for c, cell in enumerate(row):
            if cell is not None and cell["id"] == name:
                return [r, c]
    return None


# ---------------------------------------------------------------- ranks/sections

def calculate_ranks_and_sections_pos(air_list, max_rank):
    res = [0] * (max_rank + 1)
    fake_res = [0] * (max_rank + 1)
    sections_pos = [0, len(air_list)] if air_list else [0]
    found_premium = False

    for range_idx, range_data in enumerate(air_list):
        range_ranks = [0] * (max_rank + 1)
        branches = get_branches_tbl(range_data)
        for branch in branches:
            for item in branch:
                r = _rank_of(item)
                if 0 <= r <= max_rank:
                    range_ranks[r] += 1
            for rank_num in range(max_rank + 1):
                if res[rank_num] < range_ranks[rank_num]:
                    res[rank_num] = range_ranks[rank_num]

            if not found_premium:
                for item in branch:
                    if item.get("premium"):
                        sections_pos.insert(1, range_idx)
                        found_premium = True
                        break

    if found_premium and len(sections_pos) > 1 and sections_pos[1] == 0:
        sections_pos.pop(0)

    for i in range(len(res) - 1, -1, -1):
        start = 0
        for j in range(i + 1):
            start += res[j] + fake_res[j]
        res[i] = start

    sections_researchable = [True] * max(0, len(sections_pos) - 1)
    if found_premium and sections_researchable:
        sections_researchable[-1] = False

    return {
        "ranksHeight": res,
        "fakeRanksRowsCount": fake_res,
        "sectionsPos": sections_pos,
        "sectionsResearchable": sections_researchable,
    }


# ---------------------------------------------------------------- tree

def generate_page_tree_by_rank(air_list, ranks_height):
    tree_size = ranks_height[-1] if ranks_height else 0
    tree = [[] for _ in range(tree_size)]

    for range_data in air_list:
        branches = get_branches_tbl(range_data)
        range_tree = [[] for _ in range(tree_size)]

        for b_idx, branch in enumerate(branches):
            head_pos = None
            if b_idx != 0 and _has_req(branch[0]):
                head_pos = _find_req_pos(range_tree, _req(branch[0]) or "")
            config = make_tbl_by_branch(branch, ranks_height, head_pos[0] if head_pos else None)
            if config is None:
                continue
            first_col = get_good_branch_pos(range_tree, config["tbl"], config["offset"], head_pos)

            width = 0
            for item in config["tbl"]:
                width = max(width, first_col + len(item))
            width = max(width, len(range_tree[0]) if range_tree else 0)

            for i in range(len(range_tree)):
                if len(range_tree[i]) < width:
                    range_tree[i].extend([None] * (width - len(range_tree[i])))
                add_idx = i - config["offset"]
                if 0 <= add_idx < len(config["tbl"]):
                    for j, item in enumerate(config["tbl"][add_idx]):
                        if item is not None:
                            range_tree[i][j + first_col] = item

        for r in range(len(tree)):
            tree[r].extend(range_tree[r] if r < len(range_tree) else [])
    return tree


def fill_lines_in_page(tree):
    """返回 [{r0,c0,r1,c1,type}]，type ∈ vertical/horizontal/double。"""
    req_airs = {}
    for i in range(len(tree) - 1, -1, -1):
        for j in range(len(tree[i]) - 1, -1, -1):
            cell = tree[i][j]
            if cell is None:
                continue
            need = []
            if cell.get("futureReqAir"):
                need.append(cell["futureReqAir"])
            rq = _req(cell)
            if rq:
                need.append(rq)
            for nm in need:
                req_airs.setdefault(nm, []).append({"cell": cell, "pos": [i, j]})

    lines = []
    for i in range(len(tree) - 1, -1, -1):
        for j in range(len(tree[i]) - 1, -1, -1):
            cell = tree[i][j]
            if cell is None:
                continue
            search = cell.get("searchReqName") or cell["id"]
            if search not in req_airs:
                continue
            for req in req_airs[search]:
                r0, c0 = i, j
                r1, c1 = req["pos"][0], req["pos"][1]
                if c0 == c1:
                    typ = "vertical"
                elif r0 == r1:
                    typ = "horizontal"
                else:
                    typ = "double"
                lines.append({"r0": r0, "c0": c0, "r1": r1, "c1": c1, "type": typ})
            del req_airs[search]
    return lines


def build_layout(air_list, unit_premium=None):
    """主入口：airList → 完整布局（供 /api/techtree 使用）。"""
    if not air_list:
        return None
    max_rank = 1
    for range_data in air_list:
        for node in range_data:
            max_rank = max(max_rank, _rank_of(node))
    max_rank = max(max_rank, 8)

    ranks = calculate_ranks_and_sections_pos(air_list, max_rank)
    tree = generate_page_tree_by_rank(air_list, ranks["ranksHeight"])
    lines = fill_lines_in_page(tree)

    rows = len(tree)
    cols = max((len(r) for r in tree), default=0)

    # 去掉尾部空行
    while rows > 0 and all(all(c is None for c in tree[rows - 1]) for _ in [0]):
        if any(tree[rows - 1]):
            break
        rows -= 1
        tree = tree[:rows]

    cells = []
    for r in range(rows):
        for c in range(len(tree[r])):
            node = tree[r][c]
            if node is None:
                continue
            cells.append({
                "id": node["id"],
                "rank": _rank_of(node),
                "premium": bool(node.get("premium")),
                "row": r,
                "col": c,
                "group": _is_group(node),
                "children": [{"id": ch["id"], "rank": ch.get("rank")} for ch in (node.get("children") or [])],
            })

    # ---- 连线 ----
    # 1) 显式 reqAir 依赖（可能跨列/double）
    # 2) 同列相邻节点自动连成一条「研发链」（本离线 shop.blk 多数节点没写 reqAir，
    #    游戏正式 shop.blk 里每个后继都写了 reqAir，这里按列顺序补出同样的竖直箭头）
    seen = set()
    out_lines = []
    for ln in lines:
        key = (ln["r0"], ln["c0"], ln["r1"], ln["c1"])
        if key in seen:
            continue
        seen.add(key)
        out_lines.append(ln)
    by_col = {}
    for cell in cells:
        by_col.setdefault(cell["col"], []).append(cell)
    for col, cs in by_col.items():
        cs.sort(key=lambda x: x["row"])
        for a, b in zip(cs, cs[1:]):
            key = (a["row"], col, b["row"], col)
            if key in seen or a["row"] == b["row"]:
                continue
            seen.add(key)
            out_lines.append({"r0": a["row"], "c0": col, "r1": b["row"], "c1": col, "type": "vertical"})

    return {
        "rows": rows,
        "cols": cols,
        "ranksHeight": ranks["ranksHeight"],
        "ranks": [i for i in range(1, max_rank + 1)
                  if i - 1 < len(ranks["ranksHeight"]) - 1
                  and ranks["ranksHeight"][i] > ranks["ranksHeight"][i - 1]],
        "sectionsPos": ranks["sectionsPos"],
        "sectionsResearchable": ranks["sectionsResearchable"],
        "lines": out_lines,
        "cells": cells,
    }
