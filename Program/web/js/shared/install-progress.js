/* 安装进度弹窗驱动（7 阶段）+ fix339（2.1）异步 job 轮询 / 取消 / 关闭
 * 旧同步路径：由 legacy/03-app-main.js 的 /api/status 轮询调用 window.__installProgress(status)。
 *  数据：status.install = {stage 0..7, total:7, label, detail, busy, steps}
 * 新异步路径：legacy 安装按钮拿 202 jobId → window.__installRunJob(jobId) 轮询
 *  GET /api/jobs/<id>（state/stage/percent/message/steps/error/backup/result）
 *  取消 POST /api/jobs/<id>/cancel；关闭弹窗不停止后台轮询；终态返回 job 给 legacy 做 toast/刷新。
 */
const LABELS = ['保存改动', '校验资源', '重打包', '备份', '双写', '清单', '完整性'];
let openedAt = 0;
let closeTimer = null;
let lastStage = -1;      // 本轮安装已到阶段（只增不减：自动重试 stage 从 0 重来也不回跳）
let lastBusy = false;
let jobActive = false;
let jobId = null;
let jobCancelWanted = false;

function $id(id) { return document.getElementById(id); }

function L(key, zh, params) {
  try {
    if (window.I18N && window.I18N.t) {
      const v = window.I18N.t(key, params);
      if (v && v !== key) return v;
    }
  } catch (_) {}
  let s = String(zh == null ? '' : zh);
  if (params) Object.keys(params).forEach(k => { s = s.split('{' + k + '}').join(String(params[k])); });
  return s;
}

function paint(stage, label, detail) {
  const panel = $id('installPanel');
  if (!panel) return;
  const track = $id('installTrack');
  if (track) {
    [...track.children].forEach((el, i) => {
      el.className = i + 1 < stage ? 'done' : (i + 1 === stage ? 'active' : '');
    });
  }
  const task = $id('installTask');
  if (task) task.textContent = detail || label || '安装中…';
  const st = $id('installStage');
  if (st) st.textContent = `第 ${Math.max(0, Math.min(7, stage))}/7 步`;
  const pct = $id('installPct');
  if (pct) pct.textContent = label || '—';
}

/* fix339：给弹窗加「取消安装」「关闭」按钮（不在 index.html 里写 inline onclick，避免全局名） */
function ensureJobButtons() {
  const panel = $id('installPanel');
  if (!panel) return;
  let box = $id('installJobActions');
  if (!box) {
    box = document.createElement('div');
    box.id = 'installJobActions';
    box.style.cssText = 'display:flex;gap:8px;justify-content:flex-end;margin-top:12px;flex-wrap:wrap';
    box.innerHTML = '<button type="button" id="installCancel" class="ghost sm"></button>'
      + '<button type="button" id="installClose" class="ghost sm"></button>';
    panel.appendChild(box);
    const cb = $id('installCancel');
    if (cb) cb.onclick = async () => {
      if (!jobId || jobCancelWanted) return;
      jobCancelWanted = true;
      cb.disabled = true;
      cb.textContent = L('ui.text.11163', '正在取消…（等待安全点回滚）');
      try {
        const r = await fetch('/api/jobs/' + encodeURIComponent(jobId) + '/cancel', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}'
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || j.ok === false) {
          jobCancelWanted = false;
          const t = $id('installTask');
          if (t) t.textContent = L('ui.text.11174', '取消安装失败：{t1}', { t1: (j && j.error) || ('HTTP ' + r.status) });
        }
      } catch (e) {
        jobCancelWanted = false;
        const t = $id('installTask');
        if (t) t.textContent = L('ui.text.11174', '取消安装失败：{t1}', { t1: (e && e.message) || e });
      }
    };
    const xb = $id('installClose');
    if (xb) {
      xb.textContent = L('ui.text.11162', '关闭');
      xb.title = L('ui.text.11167', '在后台继续（关闭弹窗不会停止安装）');
      xb.onclick = () => {
        const p = $id('installPanel');
        if (p && p.open) { try { p.close(); } catch (_) {} }
        if (jobActive) {
          try {
            if (window.toast) window.toast(L('ui.text.11175', '后台安装仍在进行；完成后会自动提示。'), 9000);
          } catch (_) {}
        }
      };
    }
  }
}

function setJobButtons(job) {
  const state = String((job && job.state) || 'queued');
  const running = (state === 'queued' || state === 'running');
  const cb = $id('installCancel');
  const xb = $id('installClose');
  if (cb) {
    cb.hidden = !running;
    cb.disabled = !!jobCancelWanted || !!(job && job.cancelRequested);
    cb.textContent = (jobCancelWanted || (job && job.cancelRequested))
      ? L('ui.text.11163', '正在取消…（等待安全点回滚）')
      : L('ui.text.11160', '取消安装');
  }
  if (xb) {
    xb.hidden = false;
    xb.textContent = L('ui.text.11162', '关闭');
    xb.title = L('ui.text.11167', '在后台继续（关闭弹窗不会停止安装）');
  }
}

function paintJob(job) {
  const panel = $id('installPanel');
  if (!panel) return;
  ensureJobButtons();
  const state = String((job && job.state) || 'queued');
  const pct = Math.max(0, Math.min(100, Math.round(Number(job && job.percent) || 0)));
  const stage = Math.max(0, Math.min(7, Math.round(Number(job && job.stage) || 0)));
  const track = $id('installTrack');
  if (track) {
    [...track.children].forEach((el, i) => {
      el.className = (state === 'done') ? 'done' : (i + 1 < stage ? 'done' : (i + 1 === stage && (state === 'running' || state === 'queued') ? 'active' : ''));
    });
  }
  const task = $id('installTask');
  const st = $id('installStage');
  const pctEl = $id('installPct');
  let msg = '';
  if (state === 'done') {
    msg = L('ui.text.11164', '安装完成');
  } else if (state === 'cancelled') {
    msg = L('ui.text.11165', '已取消安装：{t1}', { t1: (job && (job.message || job.error)) || '' });
  } else if (state === 'failed') {
    msg = L('ui.text.11166', '安装失败：{t1}', { t1: (job && (job.error || job.message)) || '未知错误' });
  } else {
    msg = L('ui.text.11161', '安装中 {t1}%（阶段 {t2}/7 · {t3}）', {
      t1: pct, t2: stage, t3: (job && job.message) || L('ui.text.11168', '正在提交安装任务…')
    });
  }
  if (task) task.textContent = msg;
  if (st) st.textContent = `阶段 ${stage}/7`;
  if (pctEl) pctEl.textContent = `${pct}%`;
  setJobButtons(job);
}

export function update(status) {
  try {
    if (jobActive) return;      // 异步 job 由 runJob 驱动，旧 status.install 轮询不要覆盖
    const panel = $id('installPanel');
    if (!panel) return;
    const info = (status && status.install) || {};
    const rawStage = Number(info.stage || 0);
    const busy = !!(status && status.busy) || !!info.busy;
    if (busy) {
      if (closeTimer) { clearTimeout(closeTimer); closeTimer = null; }
      if (!panel.open) {
        panel.showModal(); openedAt = Date.now();
        lastStage = -1;                 // 新一次安装：从头显示
      }
      // 同一轮安装内 stage 只增不减；自动重试（服务端 stage 从 0 重来）保持已到阶段，不回跳
      const stage = Math.max(lastStage, Math.min(7, Math.max(0, rawStage)));
      lastStage = stage;
      paint(stage, info.label || (stage ? LABELS[stage - 1] : ''), info.detail || '');
      // 刷新页面后重新挂上当前 job（status.job）：恢复「取消安装 / 关闭」按钮（进度仍由 status 轮询驱动）
      try {
        const aj = (status && status.job) || null;
        if (aj && (aj.state === 'queued' || aj.state === 'running')) {
          if (!jobActive && aj.id) jobId = aj.id;
          ensureJobButtons();
          setJobButtons(aj);
        }
      } catch (_) {}
      lastBusy = true;
      return;
    }
    // 安装结束：若弹窗开着，补满 7 段并在短暂停留后自动关闭
    if (panel.open && !jobActive) {
      lastStage = Math.max(lastStage, 7);
      paint(7, info.label || '完整性', info.detail || '安装完成');
      lastBusy = false;
      jobId = null; jobCancelWanted = false;
      if (!closeTimer) {
        closeTimer = setTimeout(() => {
          try { panel.close(); } catch (_) {}
          closeTimer = null;
          lastStage = -1;
        }, 700);
      }
    }
  } catch (_) { /* 展示失败不影响安装 */ }
}

/* fix339：轮询异步安装 job 直到终态；期间驱动进度弹窗（可关窗继续浏览 / 取消）。
 * 返回终态 job 对象；网络抖动重试（约 20 次），仍失败返回 state=failed 的兜底对象。 */
export async function runJob(jobIdArg) {
  const jid = String(jobIdArg || '');
  if (!jid) throw new Error('missing jobId');
  jobActive = true; jobId = jid; jobCancelWanted = false;
  const panel = $id('installPanel');
  if (panel) {
    ensureJobButtons();
    if (!panel.open) { try { panel.showModal(); } catch (_) {} }
    openedAt = Date.now(); lastStage = -1;
  }
  paintJob({ state: 'queued', percent: 0, stage: 0, message: '' });
  let netErr = 0;
  let last = null;
  while (true) {
    let job = null;
    try {
      const r = await fetch('/api/jobs/' + encodeURIComponent(jid), { cache: 'no-store' });
      job = await r.json().catch(() => ({}));
      if (!r.ok) {
        const _em = String((job && job.error) || '');
        // fix367：装机收尾「重开归档」期间 STORE.ready=false → /api/jobs 可能回 503「服务未就绪」
        // （服务端已放行 /api/jobs；这是旧服务/双保险）→ 当瞬时错误重试，别把还在跑的 job 判成 failed。
        if (r.status === 503 && (_em.indexOf('未就绪') >= 0 || _em.indexOf('not ready') >= 0)) {
          netErr += 1;
          if (netErr < 60) { await new Promise(r2 => setTimeout(r2, 700)); continue; }
        }
        job = { id: jid, state: 'failed', stage: 0, percent: 0, message: '', error: (job && job.error) || ('HTTP ' + r.status), steps: [] };
        netErr = 0;
      } else {
        netErr = 0;
      }
    } catch (e) {
      netErr += 1;
      if (netErr >= 20) {
        job = { id: jid, state: 'failed', stage: 0, percent: 0, message: '', error: L('ui.text.11173', '安装任务状态查询失败：{t1}', { t1: (e && e.message) || e }), steps: [] };
      } else {
        await new Promise(r => setTimeout(r, 700));
        continue;
      }
    }
    last = job;
    paintJob(job);
    if (job && (job.state === 'done' || job.state === 'failed' || job.state === 'cancelled')) break;
    await new Promise(r => setTimeout(r, 550));
  }
  jobActive = false; jobCancelWanted = false;
  paintJob(last || { state: 'failed', error: '无响应' });
  return last;
}

/* fix339：失败弹窗（错误文本可全选/一键复制；用页面现有 modal 外壳） */
export function showJobError(job) {
  try {
    const errText = String((job && (job.error || job.message)) || '未知错误');
    const jid = job && job.id ? String(job.id) : '';
    const dlg = $id('dlg'); const mask = $id('mask');
    if (!dlg) return;
    dlg.innerHTML = '<h3>' + _escHtml(L('ui.text.11169', '安装失败')) + '</h3>'
      + (jid ? '<div class="alert">' + _escHtml(L('ui.text.11172', '任务 ID：{t1}', { t1: jid })) + '</div>' : '')
      + '<textarea id="installErrText" readonly style="width:100%;box-sizing:border-box;min-height:150px;font:12px/1.5 ui-monospace,Consolas,monospace;white-space:pre-wrap;background:#111820;color:#e6edf5;border:1px solid var(--viz-slate);border-radius:6px;padding:var(--sp-4)"></textarea>'
      + '<div class="foot"><button type="button" id="installErrCopy" class="primary sm">' + _escHtml(L('ui.text.11170', '复制错误')) + '</button>'
      + '<button type="button" data-close class="ghost sm">' + _escHtml(L('ui.text.11162', '关闭')) + '</button></div>';
    const ta = $id('installErrText'); if (ta) ta.value = errText;
    dlg.classList.add('open'); if (mask) mask.classList.add('open');
    const copy = $id('installErrCopy');
    if (copy) copy.onclick = async () => {
      let ok = false;
      try { await navigator.clipboard.writeText(errText); ok = true; } catch (_) {
        try { ta.focus(); ta.select(); ok = document.execCommand('copy'); } catch (e2) {}
      }
      copy.textContent = ok ? L('ui.text.11171', '已复制') : L('ui.text.11170', '复制错误');
      if (ok) setTimeout(() => { try { copy.textContent = L('ui.text.11170', '复制错误'); } catch (_) {} }, 2500);
    };
    dlg.querySelectorAll('[data-close]').forEach(b => {
      b.onclick = () => {
        try {
          if (typeof window.closeDlg === 'function') window.closeDlg();
          else { dlg.classList.remove('open'); if (mask) mask.classList.remove('open'); }
        } catch (_) {}
      };
    });
  } catch (_) {}
}

function _escHtml(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

export function open() {
  const panel = $id('installPanel');
  if (panel && !panel.open) { try { panel.showModal(); } catch (_) {} }
}

export function close() {
  const panel = $id('installPanel');
  if (panel && panel.open) { try { panel.close(); } catch (_) {} }
  lastStage = -1;
}

/* 兼容旧代码（legacy 03）直接调用 */
if (typeof window !== 'undefined') {
  window.__installProgress = update;
  window.__installProgressOpen = open;
  window.__installProgressClose = close;
  window.__installRunJob = runJob;
  window.__installShowError = showJobError;
}
