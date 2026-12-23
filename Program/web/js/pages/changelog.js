export /* ============================================================================
 * WT 改模工具 · 更新通知 / 关于（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/changelog.js?v=3.9.6.3.dev"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore changelog。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* 更新日志多语言：正文/详情按当前界面语言取译文（i18n/data-changelog-<lang>.js，与 CHANGELOG_PAGES
   同序、同 14 页）。中文（默认）直接用原文；某语言缺页 / 文件没加载 → 回退中文原文，
   绝不空白，也不会因为 window.__I18N_CHANGELOG_* 不存在而抛错。
   语言在 i18n.js 里定下后切语言是整页 reload，所以此处不需要监听语言变化。 */
function clLang(){ return (window.I18N&&window.I18N.lang)||'zh'; }

export function clI18nArr(kind){
  const map={ body:{en:window.__I18N_CHANGELOG_EN,ja:window.__I18N_CHANGELOG_JA,
                    ko:window.__I18N_CHANGELOG_KO,ru:window.__I18N_CHANGELOG_RU},
              detail:{en:window.__I18N_CHANGELOG_DETAIL_EN,ja:window.__I18N_CHANGELOG_DETAIL_JA,
                      ko:window.__I18N_CHANGELOG_DETAIL_KO,ru:window.__I18N_CHANGELOG_DETAIL_RU} }[kind]||{};
  const a=map[clLang()];
  return Array.isArray(a)?a:null;
}

export function clI18nText(zh,kind,i){                 // zh=中文原文；kind=body/detail；i=页码
  if(clLang()==='zh') return zh||'';
  const a=clI18nArr(kind), v=a?a[i]:null;
  return (typeof v==='string'&&v.trim())?v:(zh||'');
}

export function clPageBody(i){                         // i = 页码（0 起）；页面不存在返回空串
  const p=CHANGELOG_PAGES[i];
  return p?clI18nText(p.body,'body',i):'';
}

export function clPageDetail(i){
  const p=CHANGELOG_PAGES[i];
  return (p&&p.detail)?clI18nText(p.detail,'detail',i):'';
}

export function clDetailOpen(){
  const p=CHANGELOG_PAGES[CL_PAGE];
  if(!p||!p.detail) return;
  const dlg=$('#clDlg'), mask=$('#clDlgMask'), body=$('#clDlgBody');
  if(!dlg||!mask||!body) return;
  CL_DETAIL_RETURN=document.activeElement;
  $('#clDlgTitle').textContent=p.v+' 详情';
  body.innerHTML=clPageDetail(CL_PAGE);               // 按当前语言取详情译文，缺译回退中文
  body.scrollTop=0;                                  // 每次打开从详情顶部看起
  mask.classList.add('open'); dlg.classList.add('open');
  const btn=$('#clDlgClose'); if(btn) btn.focus();
}

export function clDetailClose(){
  const dlg=$('#clDlg'), mask=$('#clDlgMask');
  if(dlg) dlg.classList.remove('open');
  if(mask) mask.classList.remove('open');
  if(CL_DETAIL_RETURN&&CL_DETAIL_RETURN.focus){ try{CL_DETAIL_RETURN.focus()}catch(_){} }
  CL_DETAIL_RETURN=null;
}

export function clDetailOpen_(){
  const dlg=$('#clDlg'); return !!(dlg&&dlg.classList.contains('open'));
}

export function showChangelog(){ CL_PAGE=0; clDetailClose(); renderChangelog(); }

export function renderChangelog(){
  const pages=CHANGELOG_PAGES, n=pages.length;
  const p=pages[CL_PAGE]||pages[0];
  const hasDetail=!!p.detail;
  $('#dlg').innerHTML=`<h3>WT 改模工具 · 更新日志
      <span class="badge" id="cl_page" title="按版本翻页：第 ${CL_PAGE+1} 页 / 共 ${n} 页">第 ${CL_PAGE+1} / ${n} 页</span></h3>
    <div class="changelog" id="cl_body" data-i18n-skip="1">${clPageBody(CL_PAGE)}</div>
    ${hasDetail?`<div class="cl-detailbar"><button type="button" class="ghost" id="cl_btn_detail"
      title="另开窗口看这一版的完整技术详情">详情</button></div>`:''}
    <div class="cl-pager">
      <button type="button" class="ghost" id="cl_prev" title="上一页（更新的版本）">← 上一页</button>
      <span class="sp"></span>
      <span class="cl-pos" id="cl_pos">${esc(p.v)} · 第 ${CL_PAGE+1} / ${n} 页</span>
      <span class="sp"></span>
      <button type="button" class="ghost" id="cl_next" title="下一页（更早的版本）">下一页 →</button>
    </div>
    <div class="foot"><button class="primary" data-close>关闭</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $('#dlg').scrollTop=0;                       // 打开 / 翻页都回到顶部
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  const prev=$('#cl_prev'), next=$('#cl_next');
  if(prev){ prev.disabled=CL_PAGE<=0; prev.onclick=()=>clGoPage(CL_PAGE-1); }        // 首页：上一页置灰
  if(next){ next.disabled=CL_PAGE>=n-1; next.onclick=()=>clGoPage(CL_PAGE+1); }      // 末页：下一页置灰
  const bd=$('#cl_btn_detail');
  if(bd) bd.onclick=clDetailOpen;
}

export function clGoPage(i){
  if(i<0||i>=CHANGELOG_PAGES.length) return;    // 首页/末页再点也不越界
  CL_PAGE=i;
  clDetailClose();                              // 翻页顺带收起详情
  renderChangelog();                            // 重渲染 → 回到顶部
}

/* ===== 自 legacy/03-app-main.js 迁入的「解析期绑定语句」
 * 行为等价：绑定从 03 解析期挪到本页脚本加载时，仍在用户可交互之前。
 * 二期 ESM 化时这些绑定改为 addEventListener 即可删除。 ===== */
$('#btnChangelog').onclick=showChangelog;
$('#clDlgMask').onclick=clDetailClose;      // 点遮罩关
$('#clDlgClose').onclick=clDetailClose;     // 右上 ✕ 关

/* ===== 自 /js/legacy/03-app-main.js 迁入（F2：消除页面间直接引用）===== */

/* ==================================================================== 更新通知 */
/* 一次只显示一个版本（分页）：头部「第 N / M 页」+ 版本号旁「最新」标签；
   「详情」= 另开一个二级模态窗（盖在更新日志之上、内部滚动），关闭后仍停在本页；
   「上一页 / 下一页」按版本翻页，翻页自动收起详情并回到顶部。
   数据按 新 → 旧 排；正文沿用原来的 .changelog h4 / h5 / ul 结构，详情里的表格用 .cld-body table。 */
const CHANGELOG_PAGES=[
  {v:'v3.9.14', body:`
    <h4>v3.9.14 · 2026-12-23 <span class="tag ok">最新</span></h4>
    <p>本版重点：<b>挂光学制导武器自动补导引头 optics（fix372）</b>、<b>顶栏新增「🧰 工具箱」按钮（fix373）</b>。</p>
    <ul>
      <li><b>GROM-B 导引头视角（fix372）</b>：挂载/换弹时自动检查弹体 gunnerOpticsName 与载具 gunnerOpticFps 是否匹配；目标没有同名 optics 时，从原生同弹载具复制（JH-7 ← J-22M1A/TV2），并校验 head 在目标模型里；不改 emitter/ShowNodes/trigger。已有坏档重新挂一次即可。</li>
      <li><b>顶栏工具箱（fix373）</b>：参数词典、复制载具、字体、修复权限、一键同步改装件账本、修复乘员经验溢出、真实历史/真实年份模组，从「⚙ 更多」迁入高亮「🧰 工具箱」；窄屏菜单自动防出屏，两菜单互斥。</li>
    </ul>
`},
  {v:'v3.9.13', body:`
    <h4>v3.9.13 · 2026-12-22</h4>
    <p>本版重点：<b>跨国副本 UI 图 / 装甲质量</b>、<b>安装假失败</b>、<b>3D 页与受击规则表排版</b>。</p>
    <ul>
      <li><b>跨国副本没有坦克小图（fix366）</b>：_cross_mod_sync_ui 只查 registry（新副本还没进）→ 再按 vehicles.json 的母体(src) 直接 copy_unit_ui_images 三张图。</li>
      <li><b>安装成功却弹「安装失败·服务未就绪」（fix367）</b>：装机重开归档短暂 not-ready 时 /api/jobs 回 503 → 前端把 running job 判 failed。服务端未就绪放行 /api/jobs；runJob 对 503 未就绪重试。</li>
      <li><b>装甲质量没啥用（fix368）</b>：armorQuality 这版游戏坦克件不读（80 台/6092 块 0 块有）→ 「质量」改写 genericArmorQuality + cumulativeArmorQuality，读侧 KE→CE→旧。</li>
      <li><b>受击规则表「跨部件目标」竖排（fix369）</b>：.mono 的 word-break:break-all + inline-flex 压缩 → 目标名 span nowrap。</li>
      <li><b>3D 页排版（fix370→回滚，fix371）</b>：保持 340px 数据 + 3D 并排；只把「受击强制切断」挪到 3D 下方整宽（#v3fx-bottom）。</li>
    </ul>
`},
  {v:'v3.9.12', body:`
    <h4>v3.9.12 · 2026-12-22</h4>
    <p>本版重点：<b>跨国副本改动回写修复</b>（工具里改副本的装甲/参数/弹药后「保存并安装」，游戏里不生效）。</p>
    <ul>
      <li><b>跨国副本回写（fix365）</b>：<code>_cross_flush_native()</code> 原来在 <code>Installer.run()</code> 清空 <code>edited</code> 之后才跑 → 永远回写 0 个 → 改副本装甲「没用」。改为装机前 <code>_cross_pending_native()</code> 先抓待回写字节（树用 <code>W.enc</code> 序列化），装完按快照写回 <code>Mod/wt_cross_nation/native/*.blk</code>。</li>
      <li>跨国车是<b>独立新车</b>：点自定义/跨国载具卡片 = 打开副本自己的 blk（不改母体）。</li>
    </ul>
`},
  {v:'v3.9.11', body:`
    <h4>v3.9.11 · 2026-12-21</h4>
    <p>本版重点：<b>挂载/吊舱修复</b>（空挂点崩溃、干扰吊舱、机炮吊舱）、<b>飞机「干扰措施」独立页签</b>、<b>一键还原数据源修复</b>。</p>
    <ul>
      <li><b>机炮读取失败（fix360）</b>：挂载矩阵/展开视图里空挂点 <code>a</code> 为 undefined 时仍读 <code>a.preset</code> → TypeError（fix351 回归）→ 改 <code>(a&amp;&amp;a.preset)||''</code>。</li>
      <li><b>干扰措施独立页签（fix361）</b>：飞机/直升机新增 <code>air_cm</code> 页签（火力组，武器挂载右边）；<code>renderAirCm</code> 独立读数据；武器挂载页只留一行提示。</li>
      <li><b>换干扰吊舱没功能（fix362）</b>：只换 blk 没改 trigger → 补 <code>trigger=countermeasures</code>、<code>bullets/bulletsCartridge</code>、<code>external/separate</code>、emitter；<code>weapon_trigger</code> 加 countermeasure 映射；wpcost <code>hasCountermeasures</code>。</li>
      <li><b>机炮吊舱同款（fix363）</b>：<code>weapon_trigger</code> gunpod→<code>additional gun</code>；<code>_apply_gunpod_entry</code> 从同机同 blk 模板抄 spread/dm/flash/bullets；无模板回退。</li>
      <li><b>一键还原（fix364）</b>：快照解码持 <code>aces.lock</code>（zstd dctx 竞态 ComposeError）；表条目 blkPath 必须 == unit blk 本体（703 条 fm/performance 子块不再误用）；extract_original_spec 同 stem 只认本体。</li>
    </ul>
`},
  {v:'v3.9.10', body:`
    <h4>v3.9.10 · 2026-12-21</h4>
    <p>本版重点：<b>内联 style → utility class</b> + <b>保存计数单一写入入口</b>。</p>
    <ul>
      <li><b>utility class（fix359）</b>：index.html 新增 22 个 <code>.u-*</code>（<code>!important</code> 保持 inline 优先级）；JS 里 213 处高频 <code>style</code> 改 class（<code>width:100%</code> / <code>grid-column:1/-1</code> / margin / padding / 颜色 …）；剩 ~298 处多声明 / 一次性的未动。</li>
      <li><b>P-03 唯一入口（fix359）</b>：新增 <code>setApplied</code> / <code>addApplied</code> / <code>setModsPending</code>；03-app-main 12 处 + 15 个文件 41 处改写；全站除 helper 外不再直接写 <code>appliedChanges</code> / <code>MODS_PENDING</code>（selftest 正则兜底）。</li>
    </ul>
`},
  {v:'v3.9.9', body:`
    <h4>v3.9.9 · 2026-12-21</h4>
    <p>本版重点：<b>导弹调参向导</b>、<b>UI / 交互优化第二批</b>（toast 队列、二级弹窗焦点圈定、缓存失效集中、跨页联动、按钮 busy 统一）、<b>静态门禁全绿</b>、<b>颜色令牌化</b>。</p>
    <ul>
      <li><b>导弹调参向导（fix354）</b>：弹药页导弹 →「导引头/制导/气动全量参数」顶部新增 4 组向导（转弯/过载、射程/能量、雷达/半主动导引头、红外导引头）37 项：字段 + 参考值（R-77-1 / AIM-120 / AIM-9M）+ 建议范围 + 「定位」跳转；按文档修订误导描述（CyMaxAoA 不是角度 / finsAoa 虚拟来流偏置 / finsLatAccel 是 Kfin 系数 / wingAreaMult 同时改 Sw·力臂·Kfin / fov 全角 / gateWidth 90° 不缩门…），新增 trackResetTimeMax、active 等。</li>
      <li><b>UI 交互第二批（fix355）</b>：toast 队列（错误插队、相同合并）；#clDlg / .cmp-big-dlg 焦点圈定与归还；#saveErrBar 走 CSS 令牌；invalidateClientCaches 集中失效（pending-change / installed / factory-reset）；check_web_surface 支持 UTF-8 BOM。</li>
      <li><b>跨页联动 + busy 统一（fix356）</b>：保存后受影响但不在当前页签的组记进 _STALE_LINKS，切到对应页签时 refetchData() 再 renderTab()；setBtnBusy 统一按钮 busy/禁用（#btnInstall 采用，button[data-busy] CSS）。</li>
      <li><b>门禁清零（fix357）</b>：weight.js 的 renderUnits 改 window[]、shared 库 import 放行、legacy 预算 2400→3200、补 hpAmmoCount 别名 → check_web_surface PASS 0 失败；dirtyParts() 统一保存计数 + #dirtyBadge data-parts/title。</li>
      <li><b>颜色令牌化（fix358）</b>：常用 hex（图表/状态色）→ CSS 变量，内联 style 高频模式 → 工具类。</li>
    </ul>
`},
  {v:'v3.9.8', body:`
      <h4>v3.9.8 · 2026-12-20</h4>
      <p>本版重点：<b>修复建议 Phase 0 / P1 / P2 大批落地</b> —— 挂载 / 弹药修复、术语词典与分层、服务端草稿、异步装机与回滚、备份增强（pin / 校验 / 导出导入 zip / 字段级历史 / 回原厂）、跨工具 lock 与磁盘预检、更新安全；另加<b>两栖 / 水上调参</b>。</p>
      <ul>
        <li><b>挂载 / 弹药修复（fix336–337）</b>：nest_rack 首次打开崩溃（_mod_weapons=None）；容器 trigger 递归（环/深度检测）；模板按弹药类别+族评分、icon 取被挂弹药、hardpoint_set_emitter；容器 bullets/amountPerTier/wpcost 统一同步（set_container_bullets）；装机/回滚前进程 + 容器占用预检；火箭弹巢→其他弹药套娃（Hawk T1A 实测成功）。</li>
        <li><b>术语词典与分层（fix340）</b>：data/field-glossary.json 105 条 / 6 域 + 「参数词典」弹窗 + 三域基础/高级分层 + 常用置顶卡。</li>
        <li><b>草稿与服务端恢复（fix338）</b>：/api/save 落草稿（data/drafts/current.json）、启动恢复条、baseVersion 409 冲突。</li>
        <li><b>异步装机（fix339）</b>：202 jobId、进度、安全点取消回滚、409 单写保护，前端进度弹窗。</li>
        <li><b>备份增强（fix341 / 342 / 344 / 348）</b>：pin / 校验 / changes.json / 安装历史；严格恢复（差异确认）；字段级历史 + 撤销；一键回原厂（默认 dry-run 确认）；备份导出 / 导入 zip；回滚（restore）异步 job。</li>
        <li><b>安全 / 锁 / 磁盘（fix343）</b>：跨工具 .wttool.lock；安装 / 回滚 / 回原厂 / 启动 / 退出的磁盘空间预检；更新器 TLS 严格、zip slip、路径白名单、sha256 钉死；安装器保留用户数据。</li>
        <li><b>界面小项（fix345 / 346）</b>：挂载矩阵叠放图标 + 数量角标、灰格点击提示、foldHints 豁免 details.fold；数值输入单位 / 合法范围 / 示例 + 越界即时标红。</li>
        <li><b>挂载 ＋1/－1 = 每挂架备弹 ±1（fix350–352）</b>：改 Weapon.bullets（容器走容器 bullets），不新增挂架、不动 sum_weapons；矩阵 / 展开视图显示真实备弹数（含套娃 totalBullets 连乘 ×19 / ×361 / ×6859），多层套娃名字 / 参数卡正确。</li>
        <li><b>两栖 / 水上调参（fix353）</b>：动力页新增「两栖 / 水上推进」：每具 waterJet.thrust / reverseMult、floats 浮箱体积列表、推力快捷倍率、加浮箱；照 ZLT11B 手册把 ZTL11 调到 thrust 510000×2 + 4 个浮箱。</li>
        <li><b>P2</b>：check_arch 21 → 13（tank.py 用 PROGRAM_DIR、core 环消除、登记 5 条同层边）；文档版本对齐；i18n 全过（4353 键）。</li>
      </ul>
  `},
  {v:'v3.9.7', body:`
    <h4>v3.9.7 · 2026-12-15</h4>
    <p>本版重点：<b>备弹改多少、装填就能打多少</b>（弹药架自动同步）、<b>3D 弹药架可点选编辑</b>、<b>一键套娃重做</b>、<b>自制核弹三阶段 + QA 核弹实挂</b>、<b>制导转换收尾</b>。</p>
    <ul>
      <li><b>备弹 / 弹药架同步（fix297）</b>：游戏装填只认 <code>ammoStowages</code> 各格容量——<code>bullets</code> 只决定图标/属性卡显示与开场填弹目标，装不下的直接丢弃。以前只改「总弹量」会出现「图标显示 90、打完就装填不了」。现在改「总弹量」会<b>自动把弹药架 shells/charges 各格重分配</b>（合计=新总弹量，保留格数/首发弹架标记；M1A2/虎王 H 这类多块弹药架合并计算；改装件 <code>effects</code> 覆写一并同步）；「待发弹药」栏多块修复。旧存档（鼠式 680 vs 68、虎王 H 7000 vs 268）改一次总弹量、或在 3D 里点「按总弹量同步本车弹药架」即可对齐。</li>
      <li><b>3D 弹药架可编辑</b>：3D 装甲视图勾「X 光内部模块」→ 点一格弹药架 → 左侧面板显示「弹药架」区：本格 <code>count</code> 可改、本组合计 / 总弹量、容量不足★/有余标记，以及「按总弹量同步本车弹药架」一键重分配。</li>
      <li><b>一键套娃（fix296）</b>：id 改用编组名派生；重名自动加 <code>_(2)</code>/<code>_(3)</code> 后缀，不再报「id 已存在」；空挂点（如 F-15EX slot 9）自动跳过；失败自动回滚；对话框新增「清理旧套娃残留」；回收站同秒多条不再互相覆盖。</li>
      <li><b>自制核弹（fix293/294）</b>：火箭/导弹也能核弹化（全弹种母体）；真实核爆模板（核爆特效 / 当量 / 压力伤害 / 云团）；TNT 当量 1～10000 kt 可调；QA 核弹已挂载：A-6E TRAM 整机预设 <code>qa_nuke_bomb30</code>（30kt 炸弹）、A-26B 整机预设 <code>qa_nuke_rocket50</code>（50kt 火箭）。</li>
      <li><b>制导转换（fix295）</b>：<code>air-weapon-seekers.json</code> 随改装自动刷新（硫磺石转红外后游戏才认）；红外供体拆「对地红外（AGM-65D）/ 对空红外（AIM-9L）」，按弹种域只显示匹配供体 + 旧版坏弹迁移提示。</li>
      <li><b>修复</b>：<code>fix_aces_acl.ps1</code> 语法错误（ACL 修复脚本）；文档口径更正（弹药架 <code>count</code> = 容量，不是「首发弹架」）。</li>
    </ul>
`},
  {v:'v3.9.6.3.dev', body:`
    <h4>v3.9.6.3.dev · 2026-12-13</h4>
    <p>本版重点：<b>本地 MOD 载具支持</b>、<b>经济栏</b>、<b>历史权重重做</b>。</p>
    <ul>
      <li><b>本地 MOD 载具（P1/P2）</b>：自动扫描 <code>client/content/pkg_local</code> 明文 blk，科技树新增「MOD 载具」栏（平铺卡片/徽标/只读详情→可编辑）；编辑直接写回 pkg_local（Blk 文本序列化 + 自动备份 <code>work/_mod_backups</code> + 原子写），无需安装基础包。</li>
      <li><b>经济栏</b>：载具视图新增「经济」页 —— 银币/研发收益倍率、修理费、经济等级、购买价（wpcost 类需安装，catalog 类直接生效）。</li>
      <li><b>历史史实权重重做</b>：二战 1.0-6.0 / 冷战 7.3-12.7 / 现代 13.0-15.0，BR 网格 x.0/x.3/x.7，三模式同值，海战远洋/近岸独立分段；异步后台执行 + 居中进度条 + catalog 与 wpcost 双写 + 备份回滚。</li>
      <li><b>全类型携弹量</b>：坦克/军舰/SPAA（commonWeapons+effects）、飞机机炮（挂载预设层）、飞机挂架炸弹/导弹（<code>pylon_bullets</code>）全覆盖。</li>
      <li><b>修复</b>：炮射烟雾弹 effects 同步、机炮备弹预设层、青-6 年份修正、虎王预产型年份、资料卡服役年份显示、装甲页缓存（1.5s→8~25ms）+ 分页、MOD 3D 模型查找（pkg_local/res）。</li>
      <li>载具详情页新增「资源」卡：AVIF/SVG/DDSx 元数据 + 活动/独占文字（只读）。</li>
    </ul>
`},
  {v:'v3.9.3', body:`
    <h4>v3.9.3 · 2026-12-13</h4>
    <p>本版重点：<b>挂载可抛修复</b>。</p>
    <ul>
      <li><b>挂载抛不掉修复</b>：工具生成的挂载（复合挂架/容器分支）之前漏了 <code>separate/external</code> 标记，导致「抛弃副武器」抛不掉机腹武器。现在生成时统一强制可抛，并新增「修复本机可抛标记」一键补齐存量 + 「强制可抛」勾选。</li>
    </ul>`},
  {v:'v3.9.2', body:`
    <h4>v3.9.2 · 2026-12-13</h4>
    <p>本版重点：<b>弹药术语统一</b>、<b>安装进度弹窗</b>、跨国复制事务化、自制武器去重。</p>
    <ul>
      <li><b>弹药术语统一</b>：弹巢容量→弹链装填数、备弹夹数→弹匣容量、补给→补给配置（明确标注不影响携弹）、补给旁数字→补给库存上限，全部加 tooltip，六语。</li>
      <li><b>安装进度弹窗</b>：7 段进度（保存→校验→重打包→备份→双写→清单→完整性），spinner + 任务文字 + 第 N/7 步。</li>
      <li><b>跨国复制事务化</b>：预检 + 失败回滚，不再留"半复制"（有车体没目录）。</li>
      <li><b>自制武器去重</b>：/api/ammo-catalog 全局去重 + newId 唯一校验，不再重复显示/重复生成。</li>
    </ul>`},
  {v:'v3.9.1', body:`
    <h4>v3.9.1 · 2026-12-12</h4>
    <p>本版重点：<b>改装件 effects 覆写层</b>（"改了没生效/只改表层"的总根因）修复 + 全代码体系审计。</p>
    <ul>
      <li><b>改装件 effects 覆写层</b>：游戏在载具 blk 顶层之上还有一层改装件 <code>effects</code> 快照（烟雾弹等 66/129 台坦克都有），工具以前只改顶层 → 被盖回。现在新增通用 <code>write_with_effects</code>，改字段时同步 effects，并显示「生效值 · 被 XX 覆盖」。</li>
      <li><b>装填时间修复</b>：原来只写炮文件 shotFreq，改为写载具 blk 的 <code>Weapon/shotFreq</code>（游戏真读）+ 炮文件 + effects 三写。</li>
      <li><b>雷达"被覆盖"修复</b>：激光测距仪 effects 会换 sensors，且曾残留猎豹雷达；新增「恢复原车 sensors」按钮 + 按 sensor 条目合并（不再吞另一部雷达）。</li>
      <li><b>炮塔转速/射界生效</b>：<code>speedYaw/speedPitch/limits/limitsTable</code> 同步 effects；空写/字段不匹配报错（不再静默成功）。</li>
      <li><b>联动补全</b>：<code>CHANGE_GROUPS</code> 补全炮塔/射界/装填/经济/航电等，改一处相关窗口同步刷新。</li>
      <li><b>完整代码体系审计</b>：20KB 审计报告 + 知识库新增「改装件 effects 覆写层」章节。</li>
    </ul>`},
  {v:'v3.9.0', body:`
    <h4>v3.9.0 · 2026-12-12</h4>
    <p>本版重点：<b>繁體中文（臺灣）语种</b>、乘员经验溢出修复。</p>
    <ul>
      <li><b>繁體中文（臺灣）</b>：新增第六语种 zh-TW，繁体字 + 台湾军事术语（飞弹/战车/潜舰/雷射/火砲/車組/掛載/彈鏈…），载具名一并繁体化，台湾常用字体（微軟正黑體/新細明體）。</li>
      <li><b>乘员经验溢出修复</b>：乘员研发经验累计超 1000 万导致结算报错，新增「修复乘员经验溢出」按钮 + 后端补丁根治。</li>
    </ul>`},
  {v:'v3.8.9', body:`
    <h4>v3.8.9 · 2026-12-12</h4>
    <p>本版重点：<b>系统联动</b>（改一处、相关面板同步刷新）、<b>APS 弹速可调</b>、<b>飞机雷达换型</b>。</p>
    <ul>
      <li><b>系统联动</b>：新增字段联动机制（后端 FIELD_LINKS + save 返回 touched + 前端 afterSave 重渲染 + data-link 镜像），改弹药/干扰弹/装甲/雷达/气动/动力后，其它页面/本页联动数据自动刷新。</li>
      <li><b>APS 可调拦截弹速</b>：主动防御系统加"拦截目标弹速范围 + 垂直/水平视场角"；并修了 APS 参数面板之前"改了不提交"的 bug。</li>
      <li><b>飞机雷达换型</b>：雷达页支持换不同型号雷达（本机 sensor 引用），带来源校验 + 全局共享提示。</li>
      <li><b>跨国复制无炮弹/动力装载修复</b>：改用 base=母体+country，改装件/弹药/动力从母体克隆，不再和宿主车错配。</li>
    </ul>`},
  {v:'v3.8.8', body:`
    <h4>v3.8.8 · 2026-12-12</h4>
    <p>本版重点：<b>飞机 3D 内部结构件</b>、<b>气动/雷达「简易模式」</b>、以及一批 P0/P1 修复。</p>
    <ul>
      <li><b>飞机 3D 内部结构件（游戏同款内构）</b>：翼梁/操纵钢索/发动机/装甲板/油箱的真实几何其实在 <code>&lt;model&gt;_collision</code>（<code>aircrafts/*_aircraft_logic.grp</code>），之前一直找错地方。现在 3D 显示真实内构 + 平滑视觉模型主体，hover/点选才实体高亮，可联动「内部件」列表改 hp/强度。</li>
      <li><b>气动「简易●详细」模式</b>：机动性 / 稳定性 / 极速 / 机体强度 4 个滑块，一键联动几十个底层气动字段（机体强度联动部件 HP），带实时预览 + 预设，不用懂专业术语。</li>
      <li><b>雷达「原版●倍率」模式</b>：搜索距离 / 扫描周期 / 扇区宽度 / 显示量程 / 可跟踪目标数 5 个倍率，一键缩放雷达参数。</li>
      <li><b>坦歼稳定器修复</b>：稳定器注入补 turret 驱动引用（verDriveDm/horDriveDm/shootingDmPart），坦克歼击车也能装双稳。</li>
      <li><b>俯仰角单边修改</b>：只改俯角下限或上限之一即可，留空那边自动用原值。</li>
      <li><b>纯删除不写盘修复</b>：删除自制武器/预设/子弹药变体后点「保存并安装」，现在会真把文件从容器剔除（之前"删了又回来"）。</li>
      <li><b>一键套娃</b>：修弹药库为空（遍历漏递归顶层 groups）；挂架下拉显示中文名。</li>
    </ul>`},
  {v:'v3.8.7', body:`
    <h4>v3.8.7 · 2026-12-11</h4>
    <p>本版为 <b>P0 稳定版</b>：重点修登录服务崩溃、改装件装不上/不生效、自制弹药误判原版等。</p>
    <ul>
      <li><b>登录服务崩溃修复</b>：导入新载具后 catalog 缺 <code>fullModsIncluded</code> 字段，导致后端登录时 KeyError、报「本地登录服务响应失败」。现在工具启动自检自动补齐 catalog 必需字段，并有 <code>catalog-repair</code> 一键修复接口。</li>
      <li><b>改装件装不上/不生效修复</b>：游戏存档权威是 <code>profile.sqlite3</code>（不是 <code>profile.json</code>），工具加改装件时现在会自动同步 sqlite3 的 owned/enabled/research + catalog；并修了「旧版抄母体车专用 id（如 T-90A 的激光测距 id 抄给虎王）导致装了没效果」的问题（别名迁移到真实 id）。新增「一键同步改装件账本」（顶栏按钮，全量修复）。</li>
      <li><b>自制弹药误判原版修复</b>：<code>_user67</code>/<code>_user2</code> 这类命名以前被错判成原版弹，现在正确识别为「自制」，且不再依赖旧工具目录的自制清单。</li>
      <li><b>强制删除</b>：自制弹药删不掉时可加 <code>force</code> 强制删除（后端已支持）。</li>
      <li><b>弹药链诊断</b>：新增 <code>/api/ammo-chain</code>，逐环诊断弹药为什么局内不显示。</li>
      <li><b>炮塔俯角不生效修复</b>：部分载具主炮不在第 0 门（如 cn_hq_17 主炮在第 1 门），旧代码只改第 0 门。</li>
      <li><b>一键套娃</b>：修复对话框「弹药库无弹药」（遍历没递归 items）。</li>
      <li><b>启动 ACL 兜底</b>：资源包被系统权限锁住时不再抛 Python 堆栈崩溃，改为自动 UAC 提权修复 + 友好提示。</li>
    </ul>`},
  {v:'v3.8.6', body:`
        <ul>
          <li>修复：装机误拒「序列化往返校验失败」（Float2 -0.0 数值等价误判）。</li>
          <li>载具一键还原改走干净基线（每车原始快照 + 原版备份跨版本合并），不再写回坏值。</li>
          <li>弹链：新增「删弹链」；只有默认弹链的炮前端提前禁用。</li>
          <li>机枪弹匣改不动（写错字段）：容量由 <code>bulletsCartridge</code> 决定。</li>
          <li>坦克极速/倒车真正可改：目标极速反算传动比 + 补齐传动机构字段。</li>
          <li>雷达：字段中文标签 + 分组 + 数据链接战数。</li>
          <li>螺旋桨机弹道计算机不再默认误勾选。</li>
          <li>报错可诊断 + 负索引修复 + BR 上限 20→100 + 慢炮射速显示「秒/发」+ i18n 五语补全。</li>
        </ul>
    <h4>v3.8.2 · 2026-12-09</h4>
        <ul>
          <li>挂载：点预设编组行首展开明细（最末一行展开会自动滚进视野），按钮改事件委托，重渲染后不再失效。</li>
          <li>挂载：<b>加挂架 / 添加</b> 成功后自动写进当前预设编组（<code>Weapon{slot,preset}</code>），综合图格子立刻出现预览，游戏里也能选到。</li>
          <li>挂载：新增「<b>改挂架</b>」独立入口（挂载页 + 玩家自制武器页）：选复合挂架 → 换它引用的弹药，不校验兼容性。</li>
          <li>挂载：换挂架弹时会按新弹药重算容器的 <code>blk</code> / <code>trigger</code> / <code>iconType</code>（外观 <code>mesh</code> 保留），支持同时设发数（<code>bullets</code>，如全部 ×8）。</li>
          <li>弹药目录：自制挂架（<code>weapons/containers/*_user.blk</code>）也收进「玩家自制武器」，不再找不到。</li>
          <li>3D 预览：六视图（前/后/顶/底/左/右）+ 物理原点（坦克方向机 / 飞机气动中心 / 舰船水线）。</li>
          <li>3D 预览：多层爆反（<code>ex_armor_*</code>）默认实体渲染 + 逐块描边。</li>
          <li>修复：状态轮询双链自我繁殖导致请求堆积（上万条 pending → <code>ERR_INSUFFICIENT_RESOURCES</code>、页面卡死点不动），改为单链 + 防重入。</li>
        </ul>
        <h4>v3.8.1 · 2026-12-09</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>挂载页与自制武器补丁：修好矩阵 +/− 与展开视图「删除」缺参数（点了报「缺少 slot」）；自由挂载给空空导弹选 emitter 不再落到火箭巢/副油箱；修掉「玩家自定义挂载」免费行带 <code>validIfBought</code> 导致无法出击的根因；新增「删除自制武器」功能。</p>
    </div>
    <h5>修复</h5>
    <ul>
      <li><b>挂载矩阵「＋/－」报错</b>：点加减只传了预设名和弹药，没传 <code>slot</code>(挂点 index) 与 <code>preset</code>(WeaponPreset 名) → 后端报「缺少 slot」，加减不生效；已补齐 <code>data-slot</code>/<code>data-preset</code>。</li>
      <li><b>展开视图「删除」报错</b>：同一类漏参，展开明细里的「删除」也没带 <code>data-slot</code>/<code>data-preset</code>，已补齐。</li>
      <li><b>自由挂载 AAM 落到火箭巢/副油箱</b>：挂点里没有 trigger 匹配的预设时，兜底照抄「第一个预设」的 emitter（火箭巢或副油箱），导致弹药显示错、也打不了；现在按武器类别挑 emitter —— 导弹/炸弹走 pylon/rail/launcher/rack，火箭走 pod，副油箱走 drop_tank，并优先「trigger 一致且 emitter 合适」的模板。</li>
      <li><b>玩家自定义挂载无法出击</b>：新建预设编组从默认编组 deepcopy 时 <code>maxCount</code> 被剥掉、但 <code>validIfBought</code> 没剥，免费行带着它会按「0 发弹药」判并拒绝出击；已把 <code>validIfBought</code> 加进 <code>_PRESET_STRIP</code>。开机修复也会顺手清掉旧版本造出的这类坏行。</li>
    </ul>
    <h5>新增</h5>
    <ul>
      <li><b>删除自制武器</b>：「自制」页每张武器卡片新增「✕ 删除」按钮，后端配套新增 <code>custom_weapon_remove</code> 命令：清掉 <code>_custom_weapons.json</code> 配方 + aces 容器文件；若它仍挂在挂点上，会提示先到挂载页卸掉再安装。</li>
      <li><b><code>hardpoint_set_emitter</code> 命令</b>：可直接修改「某挂点 / 某预设」的 <code>Weapon.emitter</code>，用于修已经挂错节点的弹药。</li>
    </ul>`},
  {v:'v3.8.0', body:`
    <h4>v3.8.0 · 2026-12-09</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>挂载页重做：<b>15 列挂点矩阵</b>（行=预设编组、列=挂点，按 tier 对称落位、灰/绿/亮三态）+ 悬停参数卡 + 逐挂点展开视图；<b>预设编组可新建/删除</b>，往里加弹药自动算 weaponmask。顺带修了弹药中文名、示意图方向、重复提示框。</p>
    </div>
    <h5>新增（2026-12-09）</h5>
    <ul>
      <li><b>挂载综合图</b>：固定 15 列网格，列 = 挂点位置（按 <code>tier</code> 偏移 +7~−7 换算，左翼尖→中线→右翼尖），行 = 预设编组。三种格子：亮色=已挂、绿色=空可挂（点「＋」加）、深灰=该机型没这个挂点。首列和表头冻结，纵向滚动。</li>
      <li><b>悬停参数卡</b>：鼠标放在图标上显示弹药详情（类别、质量、长度/口径、装药、速度、射程、过载、发动机、blk 路径），数值用官方中文名。</li>
      <li><b>展开视图</b>：点预设名展开，逐个挂点列出该编组的挂载（按物理顺序，<b>空挂点也列出来</b>），可直接「添加」。 </li>
      <li><b>预设编组可新建/删除</b>：「＋预设编组」真的新建一个全空编组（同时写 <code>unit blk</code> 的 <code>weapon_presets</code>、<code>weaponPresets/&lt;名&gt;.blk</code>、wpcost 的 <code>weapons/&lt;名&gt;</code>）；编组可删除（默认编组保护）；往格子加/减弹药会自动重算 <code>weaponmask</code>。</li>
      <li><b>示意图</b>：新增「正面（机鼻向后看）」视图，俯视图坐标轴修正（之前整机躺倒 90°），并剔除尾焰/燃烧特效节点（<code>jet_flame</code>、<code>fire1_*</code>）避免轮廓长出一截火焰。</li>
    </ul>
    <h5>修复（2026-12-09）</h5>
    <ul>
      <li><b>弹药中文名</b>：挂载条目的中文名以前只对「挂架（container）」生成，普通炸弹/导弹缺失（A-10A 121 个条目里 70 个显示内部 ID）；现在全部用官方武器名表查，452/452 命中。</li>
      <li><b>重复提示框</b>：挂载格子同时挂了原生 <code>title</code> 和自定义参数卡，鼠标移上去弹两个框；已去掉原生 title。</li>
      <li><b>装甲说明串页</b>：飞机各页共用的标题函数里硬编码了「装甲是材质类」的说明，导致挂载/弹药/动力页顶部都挂着一块装甲说明；现在只留在装甲页。</li>
      <li><b>格子尺寸</b>：挂载格子放大一档（109×64），图标 54×39，观看更清楚。</li>
    </ul>`},
  {v:'v3.7.1', body:`
    <h4>v3.7.1 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>修「改权重后游戏卡片显示不变」：权重保存现在同时写分房逻辑和卡片显示两份数据。</p>
    </div>
    <h5>修复（2026-12-08）</h5>
    <ul>
      <li><b>权重显示不同步</b>：分房权重在客户端有两份数据——<code>data/unit-catalog.json</code> 管分房逻辑、<code>char.vromfs.bin</code> 的 <code>economicRank*</code> 管载具卡片/科技树显示。以前只写了前者，导致「右上角分房已变、卡片仍是旧值」。现在保存时同步反算写入 <code>economicRank*</code>（含飞机陆历 <code>economicRankTankHistorical</code> / <code>economicRankTankSimulation</code>、海战 <code>economicRankShip*</code>）。</li>
      <li><b>battleRating 与 arcade 联动</b>：实测 3490 台载具这两个值恒等，以前分开写会写出自相矛盾的数据；现在写任一，两处同步（都填且冲突时以 battleRating 为准并提示）。</li>
      <li><b>大小写不敏感匹配</b>：<code>wpcost.blk</code> 的 unit 键大小写与目录不一致时（如 <code>Tiger</code> vs <code>tiger</code>）也能正确定位。</li>
      <li><b>同步失败可见</b>：找不到 wpcost 条目或该模式字段时不再静默——返回 note 并在保存时提示「只写了逻辑、卡片未同步」。</li>
    </ul>`},
  {v:'v3.7.0', body:`
    <h4>v3.7.0 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>飞机的「陆历权重」可独立修改；更新日志支持英/日/韩/俄四语言；40 台安装器补上模型描述符合并。</p>
    </div>
    <h5>新增 / 修复（2026-12-08）</h5>
    <ul>
      <li><b>陆历权重独立修改</b>：权重页新增「陆地 / 舰队权重（battleRatingsByMode）」独立输入（陆历 army.realistic / 陆战全真 army.simulator / 海战街机·历史 fleet.*），不再被空战权重强制同步。</li>
      <li><b>更新日志四语言</b>：更新日志全部 14 页翻译成英/日/韩/俄，切语言时跟着切，缺页自动回退中文。</li>
      <li><b>40 台安装器补全模型描述符</b>：install_worker 新增 dynModelDesc 合并（只补缺失不覆盖），修 vn_20 等模型加载崩溃。</li>
    </ul>`},
  {v:'v3.6.9', body:`
    <h4>v3.6.9 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>界面字体可切换（宋体/仿宋/楷体/等线…），修弹药编辑 3 个 BUG，新增「还原备弹」与设备改装件无前置修复。</p>
    </div>
    <h5>新增 / 修复（2026-12-08）</h5>
    <ul>
      <li><b>界面字体切换</b>：「⚙ 更多 → 字体」七选一（默认按语言 / 宋体 / 仿宋 / 楷体 / 等线 / 华文宋体 / 微软雅黑），选择持久保存。</li>
      <li><b>弹药编辑修复</b>：改备弹不再误删别的弹种（按 modKey 精确写入）；改回数字能正常保存（data-orig 刷新不再依赖 changed 类）；「还原」入口理顺（↺ 还原=载具本体，弹药用「还原此武器原值」）。</li>
      <li><b>新增「还原备弹」</b>：弹药页备弹旁一键把 ammoCount/maxCount 还原为原版，只动这两个数、不碰别的弹种。</li>
      <li><b>设备改装件无前置</b>：激光测距/夜视等设备改装件漏删 reqModification 导致锁灰装不上，已修。</li>
      <li><b>绿水（近海）科技树空树修复</b>：水域映射把「绿水」误判成「远洋」导致近海树空白，已修正为「绿水/近海→boats」。</li>
    </ul>`},
  {v:'v3.6.8', body:`
    <h4>v3.6.8 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>载具参数页新增<b>一键还原</b>，把载具本体改过的参数还原回原版。</p>
    </div>
    <h5>新增（2026-12-08）</h5>
    <ul>
      <li><b>载具一键还原</b>：改参数界面每个载具加「↺ 还原」按钮，一键把该载具本体（单位 blk）改过的字段还原回原版；mod 新增载具（底包里没有）按钮置灰并提示「无原版可还原」。</li>
      <li>还原走「待改动」同一条链路：点还原生成待改动，再点「保存并安装」落地；逐字段 diff 计数与「改几个字段算几项」口径一致。</li>
    </ul>`},
  {v:'v3.6.7', body:`
    <h4>v3.6.7 · 2026-12-07</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>本次补齐<b>英/俄/韩/日四语本地化</b>，并修复一系列本地化与稳定性 BUG。</p>
    </div>
    <h5>新增 / 修复（2026-12-07）</h5>
    <ul>
      <li><b>服务端四语日志</b>：状态栏日志由服务端按语言直接发好（ja/en/ru/ko），前端不再翻译，消除「中日抽风」和词表漏翻。</li>
      <li><b>日语双表记修复</b>：「伝統用語表記 / 現代用語表記」切换不刷新的 BUG 已修，副翼/升降舵/方向舵/襟翼可正确切换 補助翼/昇降舵/方向舵/襟翼 与 エルロン/エレベーター/ラダー/フラップ。</li>
      <li><b>英/俄/韩三语词表</b>：新增 data-wordmap-en/ru/ko.js，表名（弹种/装药、科技树布局、载具分类…）四语全覆盖。</li>
      <li><b>官方表归一化</b>：去掉游戏 lang/units.csv 里的零宽空格、旗标符号、引号，载具名/武器名查表命中率大幅提升（如 豹式坦克D型→Panther D、虎式坦克E型→Tiger E、30 毫米 阿登 Mk 4 机炮→30 mm ADEN Mk.4 cannon）。</li>
      <li>修复状态栏/底栏「先中文再翻」的抽风问题（写完立即同步翻译）。</li>
      <li>修复「已改 N 项」徽标点击预览面板卡死（MutationObserver 重入死循环）。</li>
      <li>修复服务器连接被浏览器掐断时刷屏 traceback 的日志噪音。</li>
    </ul>`},
  {v:'v3.6.6', body:`
    <h4>v3.6.6 · 2026-12-07</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>修复<b>40 台新载具安装包</b>两个致命问题，并支持游戏目录迁移。</p>
    </div>
    <h5>问题修复（2026-12-07）</h5>
    <ul>
      <li>修复新载具安装包 grpcache 截断：装 40 台包后启动游戏 FATAL「Corrupt file aces.grpcache.bin」，正确 cache 长度改为 dataStart + max(off2相对) + 8（非 u32@0x08）。</li>
      <li>修复新载具安装包 54 个依赖 blk 仍是 2.62 格式（未重编码）导致注入 2.61 乱码；已全部重编码为自包含 FAT（0x01）。</li>
      <li>游戏目录迁移：config.json 支持指向新解压位置（含多层嵌套），自动探测兜底。</li>
    </ul>`},
  {v:'v3.6.5', body:`
    <h4>v3.6.5 · 2026-12-06</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>本次为<b>稳定性修复版本</b>：双发飞机引擎数量识别、部分载具飞行模型文件指向。</p>
    </div>
    <h5>问题修复（2026-12-06）</h5>
    <ul>
      <li>修复部分双发飞机引擎数量识别错误（F-15EX / J-15 / Su-35S 等双发机型此前被识别为单发，导致动力页数据不全）。</li>
      <li>修复 17 台载具飞行模型文件指向错误（含 F-35A 全系、J-35、J-15、Su-35S 等新载具，此前动力/气动页读不到数据）。</li>
      <li>上一版（v3.6.4）新增日文界面与真实军事/航空术语本地化，本次为稳定性修复。</li>
    </ul>`},
  {v:'v3.6.4', body:`
    <h4>v3.6.4 · 2026-12-06</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>新增<b>日文界面</b>（完整本地化，术语对齐日本官方本地化与真实军事术语）。</p>
    </div>
    <h5>日文界面</h5>
    <ul>
      <li>右上角可切换 <b>中文 / 日本語</b>，或访问 <code>?lang=ja</code>。</li>
      <li>日文模式使用日文字体渲染，汉字字形符合日文规范。</li>
      <li>术语按日本官方 WT 本地化（35,637 条对照）与日本军事文献校准。</li>
      <li>中文界面完全不变。</li>
    </ul>`},
  {v:'v3.6.3', body:`
    <h4>v3.6.3 · 2026-12-06</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>本次为<b>问题修复版本</b>：修正陆战载具、舰船、设备注入与界面状态相关问题；同时保留此前的界面与操作改版内容（见下）。</p>
    </div>
    <h5>问题修复（2026-12-06）</h5>
    <h5 class="cld-sub">1. 陆战载具</h5>
    <ul>
      <li>修复部分坦克装甲材质与结构强度显示为空的问题（涉及约 2.4 万处）。</li>
      <li>修复部分坦克烟雾弹被误判为「无抛射烟雾弹」的问题（21 台）。</li>
      <li>修复附加装甲部件未显示的问题（843 台，约 4500 处）。</li>
      <li>修正「极速」字段含义，避免误以为调高即可提速。</li>
    </ul>
    <h5 class="cld-sub">2. 舰船</h5>
    <ul>
      <li><b>补齐舰船鱼雷、水雷、深水炸弹、迫击炮与反潜火箭的显示</b>（此前整类缺失）：这些武器在 <code>units/ships/weaponPresets/*.blk</code> 的 Weapon 条目里，按 triggerGroup 归入「鱼雷 / 水雷 / 深弹 / 迫击炮 / 火箭」，多个预设变体自动去重。</li>
      <li>从载具列表中移除残骸与装饰物等非载具条目（此前点开报 404）。</li>
    </ul>
    <h5 class="cld-sub">3. 设备注入</h5>
    <ul>
      <li>修复设备取消勾选后残留、误删原厂设备的问题；原厂设备标记为「原厂」并可一键恢复。</li>
    </ul>
    <h5 class="cld-sub">4. 界面状态</h5>
    <ul>
      <li>修复保存失败时未保存的修改被丢弃的问题。</li>
      <li>修复快速切换载具时显示与修改目标不一致的问题。</li>
      <li>修复快速连点载具时缓存串数据的问题。</li>
      <li>修复修改计数重复累计、装机后界面缓存未刷新、部分读取失败无提示等问题。</li>
    </ul>
    <h5>体验优化（2026-12-06）</h5>
    <ul>
      <li><b>弹道对比器</b>：「距离 / 入射角」改为顶部常驻、两项同一行，并支持直接输入任意值（不必受滑块上限限制）；所有曲线 / 3D 曲面都支持鼠标悬停读出该点数值（距离 / 角度 / 穿深、A/B 对比）；「穿深随距离 / 入射角」不再用 cos 近似，改为按游戏 <b>slope_effect</b> 表算斜穿（目标装甲厚度可调）；图表与曲面标出当前距离 / 角度位置；选中 2 发及以上时额外提供「叠加对比」3D 图（两列宽，4 发对比排版整齐）；「柱状对比」下方新增 A − B 差值曲线，穿深随距离 / 入射角 / 弹道示意也可各自勾选差值曲线（纵轴按最大差值放大）；3D 图支持「放大」按钮开独立大窗口、↺/↻ 旋转视角、柱状图模式（柱宽可调）与格栅密度调整；读数固定在右上角不挡图；叠加图的当前值/悬停读数会同时列出所有选中弹药在该坐标下的穿深；新增「转正 / 斜穿」表：目标装甲厚度自调，按每发弹的 slopeEffectPreset 查表显示 x / M / θ_eff / Δθ / k / 斜穿后穿深，所有角度曲线、柱状对比与 3D/柱状图统一改用这张表。</li>
    </ul>
    <h5 class="notice-red">一、重要提示：后续更新以 0.9.5+ 为主</h5>
    <ul class="notice-red">
      <li>后续版本的适配与新功能以 <b>0.9.5+（WOP 0.9.5+ / 引擎 2.61.0.11）</b>为主要适配目标。</li>
      <li><b>对 0.9.5 的兼容性不再作保证</b>——不是不能用，而是新功能 / 修复可能依赖 0.9.5+ 的字段规范，个别功能在 0.9.5 上可能失效。</li>
      <li>0.9.5 用户：可继续使用 <b>v2.9.0</b>（功能完整）；升级后若发现某功能异常，回退 v2.9.0 即可。</li>
      <li>升级后首次启动会重建缓存，期间显示「正在同步数据中…」，完成后恢复正常。</li>
    </ul>
    <h5>二、界面：入口去重，层级重排</h5>
    <ul>
      <li><b>移除 4 处重复入口</b>：国家选择（筛选行与空选择状态各一套 → 只留筛选行）、视图切换（顶栏与图标栏各一套 → 只留顶栏）、设置（顶栏与图标栏各一套 → 归位图标栏底部）、右上提示行（纯文字 → 删除）。</li>
      <li><b>配色与层级</b>：深浅两套主题统一到语义色；标题 / 正文 / 次要文字三级区分；卡片改用圆角 + 轻阴影 + 细描边。</li>
      <li><b>主次操作</b>：「保存并安装到游戏」= 实心主按钮，「停止」= 危险色描边，一眼可辨。</li>
      <li><b>空态引导</b>：未选国家时给引导文字，不再是大片空白。</li>
    </ul>
    <h5>三、操作逻辑：3D 视图重做</h5>
    <ul>
      <li><b>筛选只保留一个维度</b>：「部位」6 项（车体 / 炮塔 / 炮盾 / 附加装甲 / 内部件 / 其它），每项显示层数。</li>
      <li><b>「层」退出筛选</b>，只作渲染图例；交叉筛选收进默认折叠的高级选项。</li>
      <li><b>筛选与高亮彻底分离</b>：单击高亮、再点同块或空白取消、双击高亮并缩放。</li>
      <li><b>实时计数 + 一键重置筛选</b>：随时看到「显示 N/M · 已筛掉 K」。</li>
      <li><b>复杂装甲下钻</b>：按部位聚合，超过 8 层默认折叠；展开后显示每层厚度、质量、材质。</li>
      <li>操作步数：只看某部位装甲 <b>4 步 → 1 步</b>；取消高亮从「无入口」→ <b>1 步</b>；全部筛选复位 <b>最多 11 步 → 1 步</b>。</li>
    </ul>
    <h5>四、操作逻辑：待改动可预览、可撤销</h5>
    <ul>
      <li>顶栏「已改 N 项」改为可点入口：逐条显示「字段路径 · 原值 → 新值 · 所属载具」。</li>
      <li>支持 <b>单条撤销</b> / <b>全部撤销</b>；只操作内存，不写游戏文件。</li>
    </ul>
    <h5>五、操作逻辑：部件说明与可见性</h5>
    <ul>
      <li>装甲页新增「位置」「3D」两列：<b>中文名称 + 车上位置</b>；标注 <code>3D 可见</code> / <code>3D 可见*</code>（名称族匹配）/ <b>无独立模型</b>（游戏数据本身没有几何）。</li>
      <li>支持「只看 3D 看不到的」筛选。实测 AH-64E 21/42 可见、21/42 无模型；M1A2 SEP 356 可见 / 254 无模型。</li>
    </ul>
    <h5>六、响应速度</h5>
    <ul>
      <li><b>优化了数据加载速度</b>：冷启动、装机后重建、二次启动均明显加快；数据解析改为并行，并新增本地缓存，归档更新后自动重建。</li>
      <li>具体耗时因机器配置与游戏数据规模而异，不在通告中标注固定数值（完整实测见「详情」）。</li>
      <li>新增「正在同步数据中… N%」进度提示，长任务不再无反馈。</li>
    </ul>
    <h5>七、其他改动（简）</h5>
    <ul>
      <li>新增待改动预览；弹药分类细分（铁炸弹 371 / 制导炸弹 93 / 干扰弹 20 等）。</li>
      <li>飞机新增「动力」页，含发动机、质量与 <b>推重比自动联动</b>。</li>
      <li>跨国 / 自定义载具可在科技树顶部统一管理与移除。</li>
      <li>挂架库 899/905、弹药 2265 条图标补齐。</li>
      <li>修复玩家反馈的 8 项问题（详见「详情」）。</li>
    </ul>
    <h5>八、获取</h5>
    <ul>
      <li>完全免费，任何收费售卖均为诈骗；提供一键安装程序，选择目录后自动部署并启动。</li>
      <li>作者：爱发电-无名氏　|　支持：<a href="https://ifdian.net/a/WarThunder_free_mod" target="_blank" rel="noopener">ifdian.net/a/WarThunder_free_mod</a></li>
      <li>仅限本地离线环境使用，请勿用于联机对战。</li>
    </ul>
    <p class="sign">发布：爱发电-无名氏 · 2026-12-06</p>
  `, detail:`
    <h5>v3.6.3 问题修复（2026-12-06）</h5>
    <h5 class="cld-sub">陆战载具</h5>
    <ul>
      <li>修复部分坦克装甲材质与结构强度显示为空（约 2.4 万处）。</li>
      <li>修复部分坦克烟雾弹被误判为「无抛射烟雾弹」（21 台）。</li>
      <li>修复附加装甲部件未显示（843 台，约 4500 处）。</li>
      <li>修正「极速」字段含义。</li>
    </ul>
    <h5 class="cld-sub">舰船</h5>
    <ul>
      <li>补齐鱼雷、水雷、深水炸弹、迫击炮与反潜火箭的显示：解析 <code>units/ships/weaponPresets/*.blk</code> 的 <code>Weapon</code> 条目，按 <code>triggerGroup</code> 归入「鱼雷 / 水雷 / 深弹 / 迫击炮 / 火箭」；同一物理发射器在多个预设变体里只计一次。</li>
      <li>从载具列表移除残骸与装饰物（debris / fishboat / buoy / giftbox）等非载具条目，修复点开报错。</li>
    </ul>
    <h5 class="cld-sub">新建弹药</h5>
    <ul>
      <li>修复安装修改 lang 后完整性误报 <code>client\lang.vromfs.bin</code> 不符：安装清单同步 <code>langSHA256</code> / <code>langSize</code>。</li>
      <li>修复「新建弹链」默认拿 <code>&lt;default&gt;</code> 当源导致失败：默认改用第一条具名 section，服务端也回退到 section。</li>
      <li>修复单发弹注册只有 <code>additiveBulletMod</code>、炮文件没有同名 section，游戏报 <code>not found bullets</code>：注册时自动创建同名 section（内容为刚复制的新弹）。</li>
      <li><code>bulletCount</code> 默认留空、沿用源弹；<code>isBulletBelt</code> 默认跟随原炮状态；修正「并入弹链」文案。</li>
    </ul>
    <h5 class="cld-sub">设备注入 / 界面状态</h5>
    <ul>
      <li>修复取消勾选设备后残留、误删原厂设备；原厂设备可一键恢复。</li>
      <li>修复保存失败时修改被丢弃、快速切车显示不一致、连点缓存串数据、修改计数重复累计、装机后缓存未刷新等状态问题。</li>
    </ul>
    <h5 class="cld-sub">弹道对比器（体验优化）</h5>
    <ul>
      <li>距离 / 入射角常驻顶部同一行，可直接输入任意值；3D 穿深曲面鼠标悬停读点值，曲面距离 / 角度轴范围可自由调整。</li>
    </ul>
    <h5>一、新增功能（此前版本）</h5>
    <h5 class="cld-sub">1. 待改动预览与逐条撤销</h5>
    <ul>
      <li>顶栏「已改 N 项」改为可点击入口，打开本次所有待写入改动的明细：逐条显示「字段路径 · 原值 → 新值 · 所属载具」。</li>
      <li>支持<b>单条撤销</b>（撤销后该字段回原值、从待写入列表消失）与<b>全部撤销</b>；只操作内存，不写游戏文件。</li>
    </ul>
    <h5 class="cld-sub">2. 弹药分类细分</h5>
    <p>全局弹药库与挂载对话框分类重排：</p>
    <table>
      <thead><tr><th>类别</th><th>数量</th></tr></thead>
      <tbody>
        <tr><td>铁炸弹（自由落体）</td><td>371</td></tr>
        <tr><td>制导炸弹</td><td>93</td></tr>
        <tr><td>集束弹</td><td>7</td></tr>
        <tr><td>火箭助推炸弹</td><td>16</td></tr>
        <tr><td>核弹</td><td>5</td></tr>
        <tr><td>深水炸弹（反潜）</td><td>41</td></tr>
        <tr><td>干扰弹 / 反制</td><td>20</td></tr>
      </tbody>
    </table>
    <p>制导炸弹可再按红外 / 电视 / 激光 / GPS 细分筛选。</p>
    <h5 class="cld-sub">3. 飞机动力与推重比联动</h5>
    <ul>
      <li>飞机与直升机新增「动力」页签：发动机功率与推力、空重 / 起飞重量 / 满油重量 / 滑油重量、出击油量。</li>
      <li><b>推重比（T/W）实时计算</b>，支持「仅调发动机 / 仅调质量 / 两者各半」三种自动匹配联动模式；原「气动」页只保留气动系数。</li>
    </ul>
    <h5 class="cld-sub">4. 跨国与自定义载具管理</h5>
    <ul>
      <li>这些副本由游戏 mod_loader 启动时临时生成，不在原版 shop.blk 内，硬塞进科技树会与其他载具重叠串线；因此改为在科技树顶部提供独立的「自定义 / 跨国载具」栏。</li>
      <li>每张卡带类别角标、国家、类型、等级、BR、母体侧视图；支持<b>单条移除</b>与<b>全部移除</b>（带二次确认）。</li>
      <li>移除时同步清理：载具列表条目（按 mod_loader 版本重写，含 0.9.5 回退副本）、不再被引用的原生 blk、以及残留的经济与商店行。</li>
    </ul>
    <h5 class="cld-sub">5. 装甲部件说明与 3D 可见性</h5>
    <ul>
      <li>装甲页新增「位置」与「3D」两列：每个部件显示<b>中文名称</b>与<b>车上位置</b>。</li>
      <li>标注三种状态：<code>3D 可见</code> / <code>3D 可见*</code>（名称族匹配）/ <b>无独立模型</b>（伤害模型有记录但 3D 无几何）；支持「只看 3D 看不到的」筛选。</li>
      <li>实测：AH-64E 21/42 可见、21/42 无模型；M1A2 SEP 356 可见 / 254 无模型。</li>
    </ul>
    <h5 class="cld-sub">6. 图标补全</h5>
    <ul>
      <li>挂架库 <b>899 / 905</b> 使用真实图标（含「挂架里装挂架」双层容器向下取真实弹药图标）。</li>
      <li>弹药目录 <b>2265 条</b>全部具备图标；缺失统一使用占位图，不再出现空白格。</li>
    </ul>
    <h5 class="cld-sub">7. 坦克主动防御系统（APS）</h5>
    <ul>
      <li>支持从 Arena / Trophy 母体<b>整套复制</b>主动防御系统，并逐项编辑反应时间、装填、重装、拦截弹数、各模块探测与引爆距离等参数。</li>
      <li>说明：拦截弹的发射位置/视觉受目标车 3D 骨架骨骼限制（工具只改数据、不动模型）。</li>
    </ul>
    <h5 class="cld-sub">8. 飞机电子对抗（ECM / IRCM）</h5>
    <ul>
      <li>为任意飞机/直升机注入 ECM（雷达电子干扰）或 IRCM（红外对抗），支持 kit 选择与<b>kit 内部参数逐项编辑</b>（干扰角度/距离/频段/覆盖扇区等）。</li>
      <li>说明：kit 为全局共享文件，改一处影响所有使用该 kit 的载具。</li>
    </ul>
    <h5 class="cld-sub">9. 投弹限速调整</h5>
    <ul>
      <li>制导/火箭助推炸弹的投弹马赫数、速度上限可调；常规铁炸弹本身不限速，无需调整。</li>
    </ul>
    <h5>二、优化与改进</h5>
    <h5 class="cld-sub">1. 加载性能</h5>
    <p>以下为本机实测数据，仅供参照；实际耗时因机器配置与游戏数据规模而异。</p>
    <table>
      <thead><tr><th>接口</th><th>优化前</th><th>优化后</th></tr></thead>
      <tbody>
        <tr><td>弹药库（冷启动）</td><td>30.2 s</td><td><b>8.2 s</b></td></tr>
        <tr><td>弹药库（装机后）</td><td>30.2 s</td><td><b>0.29 s</b></td></tr>
        <tr><td>弹药库（二次启动）</td><td>30.2 s</td><td><b>0.012 s</b></td></tr>
        <tr><td>字段选项</td><td>36.7 s</td><td>8.6 s</td></tr>
        <tr><td>挂架库</td><td>6.5 s</td><td>缓存命中 &lt; 0.02 s</td></tr>
        <tr><td>弹药目录</td><td>4.9 s</td><td>缓存命中 &lt; 0.03 s</td></tr>
        <tr><td>科技树 / 材质 / 武器名</td><td>—</td><td>全部 &lt; 1 s</td></tr>
      </tbody>
    </table>
    <p>实现要点：</p>
    <ul>
      <li>瓶颈定位为<b>纯 Python 的 blk 解析</b>（占 30.2 s 中 29.0 s），非 I/O。</li>
      <li>冷启动改用<b>多进程解析</b>（8 进程，解析 29.0 s → 7.4 s）；线程池实测反而更慢，已弃用。</li>
      <li>新增磁盘缓存层，按归档与代码指纹自动失效重建，无需手动清缓存。</li>
      <li>新增<b>成员级缓存</b>：装机重打包后容器变化但炮 blk 字节未变，不再整段重解析。</li>
      <li>后台分类线程在缓存重建时主动让路，避免抢锁；图标响应改为 ETag + 缓存，减少重复下载。</li>
      <li>长任务显示「正在同步数据中… N%」进度，&gt; 400 ms 才出现（命中缓存不闪）。</li>
    </ul>
    <h5 class="cld-sub">2. 3D 视图交互重设计</h5>
    <ul>
      <li>筛选从「层 + 部位」两排并列，简化为<b>单一「部位」维度</b>（车体 / 炮塔 / 炮盾 / 附加装甲 / 内部件 / 其它）。</li>
      <li>「层」退出筛选，仅作渲染图例（半透明 / 实心 / 压暗）；交叉筛选收进默认折叠的高级选项。</li>
      <li><b>筛选与高亮彻底分离</b>：单击高亮、再点同块或空白取消、双击高亮并缩放。</li>
      <li>新增实时计数「显示 N/M · 已筛掉 K」与<b>一键重置筛选</b>。</li>
      <li><b>复杂装甲按部位聚合下钻</b>：标题显示层数，超过 8 层默认折叠；展开后缩进显示每层厚度、质量、材质；简单车自动呈现为「部位 = 一层」。</li>
      <li>操作步数：只看某部位装甲 4 步 → <b>1 步</b>；取消高亮「无入口」→ <b>1 步</b>；全部筛选复位 最多 11 步 → <b>1 步</b>。</li>
    </ul>
    <h5 class="cld-sub">3. 界面整理</h5>
    <ul>
      <li>配色与层级统一到语义色，深浅两套主题同步调整；主操作（实心主按钮）与次操作（描边）视觉权重区分。</li>
      <li><b>移除 4 处重复入口</b>：国家选择、视图切换、设置、右上提示行；设置入口归位左侧图标栏底部（全站唯一入口）。</li>
      <li>科技树空态改为引导文字，不再留大片空白。</li>
    </ul>
    <h5>三、问题修复</h5>
    <h5 class="cld-sub">玩家反馈（5 项）</h5>
    <table>
      <thead><tr><th>问题</th><th>修复</th></tr></thead>
      <tbody>
        <tr><td>每次安装提示「完整性校验未全绿」</td><td>校验脚本缺席或执行异常时，自动改用内置 SHA-256 校验（8 项，含语言包）；失败提示附关键行</td></tr>
        <tr><td>517 架飞机无编辑界面</td><td>修复飞行模型路径解析（真实原因为单位 ID 与模型文件名不一致）；<b>1546 架全部可打开</b></td></tr>
        <tr><td>首次启动提示「找不到游戏目录」并卡住</td><td>配置路径无效时继续自动探测；无交互环境不再阻塞等待输入</td></tr>
        <tr><td>服务已启动但浏览器未打开页面</td><td>按 Chrome → Edge → Firefox 顺序直接调用，失败时打印地址并保留窗口</td></tr>
        <tr><td>列表中出现两个同名载具</td><td>同名条目附加单位 ID 区分</td></tr>
      </tbody>
    </table>
    <h5 class="cld-sub">其他修复</h5>
    <table>
      <thead><tr><th>问题</th><th>修复</th></tr></thead>
      <tbody>
        <tr><td>弹药编辑器改多个字段，「已改 N 项」只增加 1</td><td>计数改为按字段统计</td></tr>
        <tr><td>部分弹药字段界面不可编辑</td><td>补齐舵面过载、二级动力段等字段，界面与后端白名单一致（21 项）</td></tr>
        <tr><td>安装按钮灰色无原因</td><td>区分「无待写入改动 / 服务端忙 / 页面自检失败」三种状态</td></tr>
        <tr><td>页面自检失败后按钮仍可被点亮</td><td>改为硬性锁定</td></tr>
        <tr><td>挂载对话框把吊舱、鱼雷、干扰弹归入「炸弹」</td><td>分类逻辑重写，新增独立类别</td></tr>
        <tr><td>干扰弹、部分空地导弹、反潜深弹归类错误</td><td>逐类纠正</td></tr>
        <tr><td>3D 视图左上角按钮显示不完整</td><td>移出画布覆盖层，改为画布上方独立工具条</td></tr>
        <tr><td>直升机引擎参数位于「气动」页</td><td>归入「动力」页</td></tr>
      </tbody>
    </table>
    <h5>四、升级说明</h5>
    <ul>
      <li><b>0.9.5+ 用户</b>：直接覆盖安装包，首次启动后按提示重新执行一次「安装」即可。</li>
      <li><b>0.9.5 用户</b>：可继续使用 v2.9.0；升级后如遇功能异常，回退 v2.9.0。</li>
      <li>升级后首次启动会重建缓存，期间显示「正在同步数据中…」。</li>
    </ul>
    <p class="sign">作者：爱发电-无名氏 · 支持：ifdian.net/a/WarThunder_free_mod</p>
  `},
  {v:'v2.9.0', body:`
    <h4>v2.9.0</h4>
    <ul>
      <li>导航：左侧新增一级图标栏（载具/弹药/自制/跨国/备份/设置），顶部面包屑显示完整层级路径（单位修改 › 陆军 › 国家 › 载具 › 页签）。</li>
      <li>页签按「动力 / 装甲 / 火力 / 其它」大块归组，点大块只显示该组页签。</li>
      <li>说明折叠：超长说明统一收成蓝色小问号，悬停显示；原生浏览器提示不再重复弹。</li>
      <li>安全：全局数值校验（NaN / 超大值直接拒绝，防改崩游戏）；未保存改动关页提醒 + 30 秒自动落内存；多版本回退沿用备份系统。</li>
      <li>适配：侧栏/弹药网格随屏幕自适应，支持 1080P / 2K / 4K 与 16:9 / 16:10 / 4:3。</li>
      <li>修复：直升机 3D（模型在 heliaircrafts.grp）、3D 异步解码期间切页报错、水印与底部遮罩撞 id。</li>
      <li>移除独立的「改国籍」按钮（统一走跨国复制）。</li>
      <li>作者：爱发电-无名氏。</li>
    </ul>`},
  {v:'v2.8.0', body:`
    <h4>v2.8.0</h4>
    <ul>
      <li>新增：火炮俯角/水平射界编辑（坦克 + 防空等有炮塔车通用）。</li>
      <li>新增：跨国复制——载具复制到他国高级栏（改国籍/金币）。</li>
      <li>新增：载具数据缓存（连改多辆秒开不丢）、安装进度条+步骤反馈。</li>
      <li>修复：vromfs 大小写 bug（flightmodels 撞车导致崩溃，根治）；俯仰角序列化丢失。</li>
      <li>修复：292 钢针漏弹、me_264 引擎数量、换页竞态、安装 .dict 间歇失败、工具锁文件、乱码、aces 权限。</li>
      <li>说明：无炮塔固定炮车（犟埃米尔等）俯角受首上装甲模型限制，UI 已标注。</li>
    </ul>`},
  {v:'v2.5.2', body:`
    <h4>v2.5.2</h4>
    <ul>
      <li>新增：自制武器（母体四列抽屉分类+搜索、装药抽屉、常规/原子弹模式、自动折叠、id 提示）。</li>
      <li>新增：自制武器本地配方持久化，重启工具不丢；玩家自制武器分类在挂点「+弹药」常显。</li>
      <li>修复：弹药库/弹药目录缓存未随改动失效；_user 副本归类；母体按钮文字为空；四列归属判断。</li>
    </ul>`},
  {v:'v2.2.0', body:`
    <h4>v2.2.0</h4>
    <ul>
      <li>新增：新建弹链（按弹种+数量从现有弹链复制重建，可设为弹链供弹）。</li>
      <li>新增：弹夹长度（bulletsCluster）、飞机发动机与质量、按功率自动匹配联动。</li>
      <li>修复：挂载不生效根因——新成员路径大写导致引擎读不到，已强制小写入档。</li>
      <li>修复：wpcost 账本、替换/换挂架同步、删除清理、F-4 读取、弹药库整类缺失、载具弹容量统一。</li>
      <li>优化：取消开机预热 + 弹药库磁盘缓存，界面不再卡顿。</li>
    </ul>`},
  {v:'v2.0.4', body:`
    <h4>v2.0.4</h4>
    <ul>
      <li>修复：挂载改动不生效（新增弹药未打包、挂点账本键名错误、替换未同步、删除残留）。</li>
      <li>修复：F-4 系列挂载页打不开。</li>
      <li>新增：挂点尺寸上限提示、挂载预设图标行。</li>
      <li>优化：火控计算机区分 CCIP／CCRP／EEGS（对空机炮前置量）。</li>
      <li>新增：挂载预设的吊舱依赖（需同时挂某吊舱）在界面上标注，新增预设自动继承该依赖。</li>
      <li>新增：总备弹分配——按门设携弹量或填总数均分（不能整除自动上调并提示）。</li>
      <li>优化：携弹量/射速输入加上独立标签与说明，射速按发/分显示。</li>
    </ul>`},
  {v:'v2.0.1', body:`
    <h4>v2.0.1</h4>
    <ul>
      <li>新增：科技树界面。</li>
      <li>新增：科技树／列表视图切换。</li>
      <li>新增：烟雾系统面板（抛射烟雾弹、炮射烟雾弹、引擎烟）。</li>
      <li>新增：载具分组显示名本地化。</li>
      <li>优化：科技树自适应布局。</li>
      <li>优化：高级载具以金色底色标识。</li>
      <li>优化：等级带间增加分隔线。</li>
      <li>修复：挂载预设（旧格式）解析错误。</li>
    </ul>`},
  {v:'v1.1.2', body:`
    <h4>v1.1.2</h4>
    <ul>
      <li>新增：电子设备注入。</li>
      <li>新增：自由挂载。</li>
      <li>新增：挂点冲突检测。</li>
      <li>优化：挂架名称中文化。</li>
      <li>优化：挂载删除与清空。</li>
      <li>优化：刷新保留当前状态。</li>
      <li>优化：安装耗时。</li>
      <li>修复：挂载修改无法生效。</li>
      <li>修复：电子设备注入后不生效。</li>
      <li>修复：激光测距仪无法勾选。</li>
      <li>修复：挂载显示为空、复合挂架误显示为并列项。</li>
      <li>修复：激光测距后炮管不自动修正。</li>
    </ul>`},
];

let CL_PAGE=0;

/* 详情二级弹窗：盖在更新日志弹窗之上（#clDlg 层级 71 > #dlg 51），关闭后回到原版本页 */
let CL_DETAIL_RETURN=null;


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.clLang = clLang;
window.clI18nArr = clI18nArr;
window.clI18nText = clI18nText;
window.clPageBody = clPageBody;
window.clPageDetail = clPageDetail;
window.clDetailOpen = clDetailOpen;
window.clDetailClose = clDetailClose;
window.clDetailOpen_ = clDetailOpen_;
window.showChangelog = showChangelog;
window.renderChangelog = renderChangelog;
window.clGoPage = clGoPage;
