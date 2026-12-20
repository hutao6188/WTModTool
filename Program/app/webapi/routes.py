# -*- coding: utf-8 -*-
"""Handler 路由表：按源码顺序保序的 ``(predicate, handler 方法名)`` 列表 + 分发器。

**顺序即优先级**（与重构前 do_GET/do_POST 的 if 链等价；长前缀/短前缀的相对优先级
也由这个顺序决定，例如 /api/ammo-chain/repair 排在 /api/ammo-chain 之前）。
由 tools/split_backend.py --phase D 机械提取，勿手改。
"""
_WT_CONT = object()   # 分支体自然结束（fall through）→ 继续求值后续路由
_WT_STOP = object()   # 分支体 bare return → 直接结束 do_GET/do_POST（原语义返回 None）


def _dispatch(handler, p, table, *args):
    """按顺序分发；返回 ``_WT_CONT`` 表示整张表都没命中（由调用方走 404 兜底）。"""
    for _test, _name in table:
        if not _test(handler, p):
            continue
        r = getattr(handler, _name)(p, *args)
        if r is _WT_STOP:
            return _WT_STOP
        if r is _WT_CONT:
            continue
        return r
    return _WT_CONT


_GET_ROUTES = [
    (lambda h, p: p in ('/', '/index.html'), "_route_get_1"),  # 原 do_GET L612
    (lambda h, p: p in ('/favicon.ico', '/favicon.svg'), "_route_get_2"),  # 原 do_GET L615
    (lambda h, p: p.startswith('/vendor/'), "_route_get_3"),  # 原 do_GET L619
    (lambda h, p: p.startswith('/i18n/'), "_route_get_4"),  # 原 do_GET L630
    (lambda h, p: p.startswith('/js/'), "_route_get_5"),  # 原 do_GET L643
    (lambda h, p: p == '/api/status', "_route_get_6"),
    (lambda h, p: p == '/api/schema', "_route_get_schema"),  # task-16：字段/参数契约一次性下发  # 原 do_GET L667
    (lambda h, p: p == '/api/sync', "_route_get_7"),  # 原 do_GET L669
    (lambda h, p: p == '/api/cross-nation', "_route_get_8"),  # 原 do_GET L676
    (lambda h, p: p == '/api/cross-mod', "_route_get_9"),  # 原 do_GET L683
    (lambda h, p: p == '/api/pending', "_route_get_10"),  # 原 do_GET L714
    (lambda h, p: p == '/api/noloadoutbr', "_route_get_11"),  # 原 do_GET L719
    (lambda h, p: p == '/api/backend-catalogs', "_route_get_12"),  # 原 do_GET L721
    (lambda h, p: p == '/api/aces-fix', "_route_get_13"),  # 原 do_GET L726
    (lambda h, p: p == '/api/country-changes', "_route_get_14"),  # 原 do_GET L728
    (lambda h, p: p == '/api/config', "_route_get_15"),  # 原 do_GET L738
    (lambda h, p: p == '/api/shutdown', "_route_get_16"),  # 原 do_GET L745
    (lambda h, p: p.startswith('/api/img/'), "_route_get_17"),  # 原 do_GET L752
    (lambda h, p: p.startswith('/api/icon/'), "_route_get_18"),  # 原 do_GET L758
    (lambda h, p: p.startswith('/api/ammoicon/'), "_route_get_19"),  # 原 do_GET L767
    (lambda h, p: p.startswith('/api/unitimg/'), "_route_get_20"),  # 原 do_GET L779
    (lambda h, p: p == '/api/units', "_route_get_21"),  # 原 do_GET L790
    (lambda h, p: p == '/api/techtree', "_route_get_22"),  # 原 do_GET L794
    (lambda h, p: p == '/api/attachables', "_route_get_23"),  # 原 do_GET L801
    (lambda h, p: p == '/api/ammo-chain/repair', "_route_get_24"),  # 原 do_GET L805
    (lambda h, p: p == '/api/ammo-chain', "_route_get_25"),  # 原 do_GET L811
    (lambda h, p: p == '/api/modification-sync', "_route_get_26"),  # 原 do_GET L816
    (lambda h, p: p == '/api/materials-detail', "_route_get_27"),  # 原 do_GET L823
    (lambda h, p: p == '/api/materials', "_route_get_28"),  # 原 do_GET L827
    (lambda h, p: p == '/api/weaponnames', "_route_get_29"),  # 原 do_GET L831
    (lambda h, p: p == '/api/fieldoptions', "_route_get_30"),  # 原 do_GET L835
    (lambda h, p: p == '/api/explosives', "_route_get_31"),  # 原 do_GET L839
    (lambda h, p: p == '/api/overheat', "_route_get_32"),  # 原 do_GET L843
    (lambda h, p: p == '/api/ammo-library', "_route_get_33"),  # 原 do_GET L847
    (lambda h, p: p == '/api/ammo-catalog', "_route_get_34"),  # 原 do_GET L851
    (lambda h, p: p == '/api/flag/list', "_route_get_35"),  # 原 do_GET L855
    (lambda h, p: p.startswith('/api/flag/'), "_route_get_36"),  # 原 do_GET L861
    (lambda h, p: p == '/api/ammo-detail', "_route_get_37"),  # 原 do_GET L878
    (lambda h, p: p == '/api/slope-effect', "_route_get_38"),  # 原 do_GET L888
    (lambda h, p: p == '/api/rack-library', "_route_get_39"),  # 原 do_GET L895
    (lambda h, p: p.startswith('/api/radar-sources'), "_route_get_radar_sources"),
    (lambda h, p: p.startswith('/api/assets/'), "_route_get_assets"),
    (lambda h, p: p.startswith('/api/tank/'), "_route_get_40"),  # 原 do_GET L899
    (lambda h, p: p.startswith('/api/export/'), "_route_get_41"),  # 原 do_GET L903
    (lambda h, p: p.startswith('/api/unit/'), "_route_get_42"),  # 原 do_GET L915
    (lambda h, p: p.startswith('/api/ammo/'), "_route_get_43"),  # 原 do_GET L919
    (lambda h, p: p.startswith('/api/radar-simple/'), "_route_get_44"),  # 原 do_GET L923
    (lambda h, p: p.startswith('/api/air-simple/'), "_route_get_45"),  # 原 do_GET L937
    (lambda h, p: p.startswith('/api/air/'), "_route_get_46"),  # 原 do_GET L951
    (lambda h, p: p.startswith('/api/electronics/'), "_route_get_47"),  # 原 do_GET L955
    (lambda h, p: p.startswith('/api/devices/'), "_route_get_48"),  # 原 do_GET L959
    (lambda h, p: p.startswith('/api/avionics/'), "_route_get_49"),  # 原 do_GET L963
    (lambda h, p: p.startswith('/api/aps/'), "_route_get_50"),  # 原 do_GET L967
    (lambda h, p: p.startswith('/api/airhardpoints/'), "_route_get_51"),  # 原 do_GET L971
    (lambda h, p: p.startswith('/api/mesh/'), "_route_get_52"),  # 原 do_GET L975
    (lambda h, p: p == '/api/meshinfo', "_route_get_53"),  # 原 do_GET L1015
    (lambda h, p: p == '/api/backups', "_route_get_54"),  # 原 do_GET L1017
    (lambda h, p: p == '/api/backups/export', "_route_get_backup_export"),  # fix344（5.3.3）：备份导出 zip
    (lambda h, p: p == '/api/profile-check', "_route_get_profile_check"),
    (lambda h, p: p == '/api/errors', "_route_get_55"),  # 原 do_GET L1025
    (lambda h, p: p == '/api/update/check', "_route_get_56"),  # 原 do_GET L1036
    (lambda h, p: p == '/api/gui-patch', "_route_get_gui_patch"),  # fix300：GUI 界面补丁状态
    (lambda h, p: p == '/api/jobs' or p.startswith('/api/jobs/'), "_route_get_jobs"),  # fix339：装机 job 进度
    (lambda h, p: p == '/api/glossary', "_route_get_glossary"),  # fix340（1.1）：参数术语表
    (lambda h, p: p == '/api/history', "_route_get_history"),  # fix342：字段级历史
    (lambda h, p: p == '/api/factory-reset/info', "_route_get_factory_info"),  # fix342：一键回原厂预检
]


_POST_ROUTES = [
    (lambda h, p: p == '/api/fix_acl', "_route_post_1"),  # 原 do_POST L1073
    (lambda h, p: p == '/api/launch_game', "_route_post_2"),  # 原 do_POST L1094
    (lambda h, p: p == '/api/shutdown', "_route_post_3"),  # 原 do_POST L1147
    (lambda h, p: p == '/api/config', "_route_post_4"),  # 原 do_POST L1155
    (lambda h, p: p == '/api/pending', "_route_post_5"),  # 原 do_POST L1159
    (lambda h, p: p == '/api/draft', "_route_post_draft"),  # fix338（4.3）：草稿恢复/丢弃/查询
    (lambda h, p: p == '/api/save', "_route_post_6"),  # 原 do_POST L1175
    (lambda h, p: p == '/api/install', "_route_post_7"),  # 原 do_POST L1205
    (lambda h, p: p == '/api/restore', "_route_post_8"),  # 原 do_POST L1223
    (lambda h, p: p == '/api/backups/cleanup', "_route_post_9"),  # 原 do_POST L1248
    (lambda h, p: p == '/api/reload', "_route_post_10"),  # 原 do_POST L1259
    (lambda h, p: p == '/api/cross-mod', "_route_post_11"),  # 原 do_POST L1270
    (lambda h, p: p == '/api/modification-sync/unpollute', "_route_post_12"),  # 原 do_POST L1294
    (lambda h, p: p == '/api/modification-sync/repair-all', "_route_post_13"),  # 原 do_POST L1306
    (lambda h, p: p == '/api/modification-sync/catalog-repair', "_route_post_14"),  # 原 do_POST L1315
    (lambda h, p: p == '/api/modification-sync/repair', "_route_post_15"),  # 原 do_POST L1319
    (lambda h, p: p == '/api/backend-catalogs/repair', "_route_post_16"),  # 原 do_POST L1326
    (lambda h, p: p == '/api/noloadoutbr', "_route_post_17"),  # 原 do_POST L1335
    (lambda h, p: p == '/api/aces-fix', "_route_post_18"),  # 原 do_POST L1344
    (lambda h, p: p == '/api/update/apply', "_route_post_19"),  # 原 do_POST L1350
    (lambda h, p: p == '/api/ammo-chain/repair', "_route_post_20"),  # A3：历史缺陷修复（GET→POST）
    (lambda h, p: p == '/api/profile-clean', "_route_post_profile_clean"),
    (lambda h, p: p == '/api/gui-patch', "_route_post_gui_patch"),  # fix300：GUI 界面补丁 应用/还原
    (lambda h, p: p.startswith('/api/jobs/') and p.endswith('/cancel'), "_route_post_job_cancel"),  # fix339：取消装机 job
    (lambda h, p: p == '/api/backups/pin', "_route_post_backup_pin"),  # fix341：备份 pin
    (lambda h, p: p == '/api/history/undo', "_route_post_history_undo"),  # fix342：历史撤销
    (lambda h, p: p == '/api/factory-reset', "_route_post_factory_reset"),  # fix342：一键回原厂
    (lambda h, p: p == '/api/backups/verify', "_route_post_backup_verify"),  # fix341：立即校验备份
    (lambda h, p: p == '/api/backups/import', "_route_post_backup_import"),  # fix344（5.3.3）：导入备份 zip
]
