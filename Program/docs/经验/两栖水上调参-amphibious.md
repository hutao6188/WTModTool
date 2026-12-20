# 两栖 / 水上调参（fix353，参考 ZLT11B 调参手册）

## 数据

`unit blk / VehiclePhys / floats`:
- `volume`: list[Float4(x, y, z, 体积)]
- `waterJet`: list[{exhaustNode, intake, thrust, reverseMult}]（通常 2 具）

我们的 F:：`cn_ztl_11`（11 volumes / thrust 30000×2）、`cn_zbd_04a`（11 / 30000×2）、`cn_zbd_04`（11 / 43700×2）、`cn_type_63_I`（10 / 31000×2）。`hullWaterCoeff` 无。

手册结论：**水中极速主要看 waterJet.thrust**（每次 +5~10% 小步）；floats 主要是吃水/姿态/稳性；hullWaterCoeff 微调（6.0~7.0）。

## kind `amphibious`（app/kinds/engine.py）

payload: `{unit, thrust?: 数字|[左,右], reverseMult?, volumes?:[[x,y,z,v]…] 全量替换, addVolumes?:[[…]…] 追加, hullWaterCoeff?}`

坑：`W.first(fl,"waterJet")` 会返回列表第 0 个 dict（W.first 对 list 取 [0]）→ 要用 `fl.get(Name.of("waterJet"))` / `fl.get(Name.of("volume"))`。

## 读 tank_page

`app/store/readers/tank.py::_amphibious_info(t)` → `tank_page["amphibious"] = {has, waterJet, volumes, hullWaterCoeff}`。
tank_page 有缓存（按 _edit_epoch）→ selftest 里读新值用 `_tank_page_impl(U)`。

## UI（power.js / 06-collect.js）

动力页（坦克）折叠区「两栖 / 水上推进」：thrust / reverseMult 输入；×1.1 ×1.05 ×0.9 快捷；浮箱 volume 4 分量列表；「＋ 加一个浮箱」按钮（data-amph-volnew）。
collector 合成 `{kind:'amphibious',unit,thrust:[…],reverseMult?,volumes:[[…]…]}`。

## 应用的调整（cn_ztl_11，照 ZLT11B 手册）

thrust 30000×2 → 510000×2；volume 11 → 15（+ [4.2,1.5,1.0,1.6],[4.2,1.5,-1.0,1.6],[-4.6,1.4,1.0,1.0],[-4.6,1.4,-1.0,1.0]）；reverseMult 0.2 不变。
