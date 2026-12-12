/* 安装进度弹窗驱动（7 阶段）
 * 由 legacy/03-app-main.js 的 /api/status 轮询调用 window.__installProgress(status)。
 * 数据：status.install = {stage 0..7, total:7, label, detail, busy, steps}
 * 只做展示；不参与安装流程，不阻塞 POST /api/save。
 */
const LABELS = ['保存改动', '校验资源', '重打包', '备份', '双写', '清单', '完整性'];
let openedAt = 0;
let closeTimer = null;

function $id(id) { return document.getElementById(id); }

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

export function update(status) {
  try {
    const panel = $id('installPanel');
    if (!panel) return;
    const info = (status && status.install) || {};
    const stage = Number(info.stage || 0);
    const busy = !!(status && status.busy) || !!info.busy;
    if (busy) {
      if (closeTimer) { clearTimeout(closeTimer); closeTimer = null; }
      if (!panel.open) { panel.showModal(); openedAt = Date.now(); }
      paint(stage, info.label || (stage ? LABELS[stage - 1] : ''), info.detail || '');
      return;
    }
    // 安装结束：若弹窗开着，补满 7 段并在短暂停留后关闭
    if (panel.open) {
      paint(7, info.label || '完整性', info.detail || '安装完成');
      if (!closeTimer) {
        closeTimer = setTimeout(() => {
          try { panel.close(); } catch (_) {}
          closeTimer = null;
        }, 700);
      }
    }
  } catch (_) { /* 展示失败不影响安装 */ }
}

export function open() {
  const panel = $id('installPanel');
  if (panel && !panel.open) { try { panel.showModal(); } catch (_) {} }
}

export function close() {
  const panel = $id('installPanel');
  if (panel && panel.open) { try { panel.close(); } catch (_) {} }
}

/* 兼容旧代码（legacy 03）直接调用 */
if (typeof window !== 'undefined') {
  window.__installProgress = update;
  window.__installProgressOpen = open;
  window.__installProgressClose = close;
}
