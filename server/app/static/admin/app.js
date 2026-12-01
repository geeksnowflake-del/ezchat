// EzChat 管理员后台前端逻辑（原生 ES6，零依赖零构建）
const TOKEN_KEY = "ezchat_admin_token";
const USER_KEY = "ezchat_admin_user";

const $ = (id) => document.getElementById(id);

function showToast(msg, isError = false) {
  const el = $("toast");
  el.textContent = msg;
  el.style.background = isError ? "#dc2626" : "#111827";
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 3200);
}

async function api(path, options = {}) {
  const token = localStorage.getItem(TOKEN_KEY);
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;

  const resp = await fetch(path, { ...options, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    if (resp.status === 401 || resp.status === 403) {
      logout();
    }
    throw new Error(data.detail || `请求失败 (${resp.status})`);
  }
  return data;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function logout() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  $("app-view").classList.add("hidden");
  $("login-view").classList.remove("hidden");
}

function enterApp(username) {
  $("admin-badge").textContent = `管理员：${username}`;
  $("login-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");
  refreshAll();
}

// === 登录 ===
$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("login-error").classList.add("hidden");
  try {
    const res = await api("/api/v1/admin/login", {
      method: "POST",
      body: JSON.stringify({
        username: $("login-username").value.trim(),
        password: $("login-password").value,
      }),
    });
    localStorage.setItem(TOKEN_KEY, res.access_token);
    localStorage.setItem(USER_KEY, res.user.username);
    enterApp(res.user.username);
  } catch (err) {
    $("login-error").textContent = err.message;
    $("login-error").classList.remove("hidden");
  }
});

$("btn-logout").addEventListener("click", logout);
$("btn-refresh-all").addEventListener("click", () => {
  refreshAll();
  showToast("已刷新全部数据");
});

// === 标签切换 ===
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
    btn.classList.add("active");
    $(`tab-${btn.dataset.tab}`).classList.remove("hidden");
  });
});

// === Tab 1: AI 配置与测试 ===
async function loadAiConfig() {
  const cfg = await api("/api/v1/admin/ai-config");
  $("cfg-base-url").value = cfg.openai_base_url;
  $("cfg-api-key").value = "";
  $("cfg-key-hint").textContent = cfg.has_api_key
    ? `(已配置: ${cfg.openai_api_key_masked})`
    : "(尚未配置)";
  $("cfg-model").value = cfg.openai_model;
  $("cfg-reasoning").value = cfg.openai_reasoning_effort;
  $("cfg-fallback").value = cfg.ai_fallback_level;
  $("cfg-timeout").value = cfg.ai_timeout_seconds;
  $("cfg-debounce").value = cfg.ai_debounce_seconds;
  $("cfg-debounce-max").value = cfg.ai_debounce_max_seconds;
  $("cfg-context-count").value = cfg.ai_context_count;
  $("cfg-system-prompt").value = cfg.ai_system_prompt;
  $("cfg-auto-reply-prompt").value = cfg.ai_auto_reply_prompt;
}

$("ai-config-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const payload = {
      openai_base_url: $("cfg-base-url").value.trim(),
      openai_model: $("cfg-model").value.trim(),
      openai_reasoning_effort: $("cfg-reasoning").value,
      ai_fallback_level: $("cfg-fallback").value,
      ai_timeout_seconds: Number($("cfg-timeout").value),
      ai_debounce_seconds: Number($("cfg-debounce").value),
      ai_debounce_max_seconds: Number($("cfg-debounce-max").value),
      ai_context_count: Number($("cfg-context-count").value),
      ai_system_prompt: $("cfg-system-prompt").value,
      ai_auto_reply_prompt: $("cfg-auto-reply-prompt").value,
    };
    const newKey = $("cfg-api-key").value.trim();
    if (newKey) payload.openai_api_key = newKey;
    await api("/api/v1/admin/ai-config", { method: "PUT", body: JSON.stringify(payload) });
    await loadAiConfig();
    showToast("AI 配置已保存并立即生效");
  } catch (err) {
    showToast(err.message, true);
  }
});

$("btn-reset-prompts").addEventListener("click", async () => {
  if (!confirm("确定要恢复默认的 AI 判断与自动回复提示词吗？")) return;
  try {
    await api("/api/v1/admin/ai-config/reset-prompts", { method: "POST" });
    await loadAiConfig();
    showToast("已恢复默认提示词");
  } catch (err) {
    showToast(err.message, true);
  }
});

$("btn-fetch-models").addEventListener("click", async () => {
  const btn = $("btn-fetch-models");
  btn.disabled = true;
  btn.textContent = "拉取中...";
  try {
    const res = await api("/api/v1/admin/ai-config/models", {
      method: "POST",
      body: JSON.stringify({
        openai_base_url: $("cfg-base-url").value.trim() || null,
        openai_api_key: $("cfg-api-key").value.trim() || null,
      }),
    });
    const listHtml = res.models.map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`).join("");
    $("model-datalist").innerHTML = listHtml;
    $("cfg-model-select").innerHTML = `<option value="">-- 请选择模型（共 ${res.count} 个）--</option>` + listHtml;
    $("model-select-wrap").classList.remove("hidden");
    showToast(`成功拉取 ${res.count} 个可用模型`);
  } catch (err) {
    showToast(err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "拉取模型列表";
  }
});

$("cfg-model-select").addEventListener("change", (e) => {
  if (e.target.value) $("cfg-model").value = e.target.value;
});

$("ai-test-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = $("btn-run-test");
  btn.disabled = true;
  btn.textContent = "AI 思考中...";
  try {
    const ctxLines = $("test-context").value.split("\n").map((s) => s.trim()).filter(Boolean);
    const newLines = $("test-new-msgs").value.split("\n").map((s) => s.trim()).filter(Boolean);
    const res = await api("/api/v1/admin/ai-config/test", {
      method: "POST",
      body: JSON.stringify({
        context_messages: ctxLines,
        new_messages: newLines,
        enable_auto_reply: $("test-enable-reply").checked,
        auto_reply_persona: $("test-persona").value.trim(),
      }),
    });
    const levelLabel = { normal: "普通（不打扰）", important: "重要（标准通知）", urgent: "紧急（全屏强提醒）" }[res.level] || res.level;
    $("test-result").innerHTML = `
      <div><strong>判定等级：</strong><span class="badge ${escapeHtml(res.level)}">${levelLabel}</span>
        ${res.is_fallback ? '<span class="badge urgent">兜底降级</span>' : ""}
      </div>
      <div style="margin-top:6px"><strong>判定理由：</strong>${escapeHtml(res.reason)}</div>
      <div style="margin-top:6px"><strong>模拟自动回复：</strong>${res.auto_reply ? escapeHtml(res.auto_reply) : '<span class="muted-inline">（不触发自动回复）</span>'}</div>
      <div style="margin-top:6px" class="muted">模型：${escapeHtml(res.model_used)} ｜ 推理：${escapeHtml(res.reasoning_effort)} ｜ 耗时：${res.latency_ms}ms</div>
      ${res.error_message ? `<div class="alert error">${escapeHtml(res.error_message)}</div>` : ""}
    `;
    $("test-result").classList.remove("hidden");
  } catch (err) {
    showToast(err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "立即测试 AI 评估";
  }
});

// === Tab 2: 用户与 AI 审批 ===
const STATUS_TEXT = {
  none: "未申请",
  pending: "待审批",
  approved: "已授权",
  rejected: "已拒绝",
  revoked: "已撤销",
};

async function loadUsers() {
  const users = await api("/api/v1/admin/users");
  $("users-tbody").innerHTML = users
    .map((u) => {
      const badgeCls = u.ai_approval_status === "none" ? "normal" : u.ai_approval_status;
      return `
        <tr>
          <td>${u.id}</td>
          <td><strong>${escapeHtml(u.username)}</strong> <span class="muted-inline">(${escapeHtml(u.nickname)})</span>${u.role === "admin" ? ' <span class="badge info">管理员</span>' : ""}</td>
          <td>${escapeHtml(u.invite_code_used)}</td>
          <td><span class="badge ${badgeCls}">${STATUS_TEXT[u.ai_approval_status] || u.ai_approval_status}</span></td>
          <td>${u.ai_client_enabled ? "已开启" : "已关闭"}</td>
          <td>
            <div class="op-group">
              ${u.ai_approval_status !== "approved" ? `<button class="btn primary sm" onclick="reviewAi(${u.id}, 'approve')">同意 AI</button>` : ""}
              ${u.ai_approval_status === "pending" ? `<button class="btn danger-outline sm" onclick="reviewAi(${u.id}, 'reject')">拒绝</button>` : ""}
              ${u.ai_approval_status === "approved" && u.role !== "admin" ? `<button class="btn danger-outline sm" onclick="reviewAi(${u.id}, 'revoke')">撤销权限</button>` : ""}
              ${u.role !== "admin" ? `<button class="btn ghost sm" onclick="resetPwd(${u.id}, '${escapeHtml(u.username)}')">重置密码</button>` : ""}
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

window.reviewAi = async (userId, action) => {
  try {
    let reason = "";
    if (action === "reject" || action === "revoke") {
      reason = prompt("可填写拒绝/撤销说明（留空使用默认文案）：") ?? "";
    }
    await api(`/api/v1/admin/ai-permissions/${userId}/${action}`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    });
    await loadUsers();
    showToast("AI 权限状态已更新");
  } catch (err) {
    showToast(err.message, true);
  }
};

window.resetPwd = async (userId, username) => {
  if (!confirm(`确定要重置账号「${username}」的密码吗？重置后对方旧设备会立刻下线。`)) return;
  try {
    const res = await api(`/api/v1/admin/users/${userId}/reset-password`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    const banner = $("reset-pwd-banner");
    banner.innerHTML = `已重置 <strong>${escapeHtml(res.username)}</strong> 的临时密码为：<code>${escapeHtml(res.temporary_password)}</code>（请发给对方并提醒登录后自行修改）`;
    banner.classList.remove("hidden");
    showToast("密码重置成功");
  } catch (err) {
    showToast(err.message, true);
  }
};

// === Tab 3: 邀请码管理 ===
async function loadInvites() {
  const list = await api("/api/v1/admin/invite-codes");
  $("invites-tbody").innerHTML = list
    .map(
      (c) => `
      <tr>
        <td><code>${escapeHtml(c.code)}</code></td>
        <td>${escapeHtml(c.note || "-")}</td>
        <td>${c.used_count} 次</td>
        <td><span class="badge ${c.is_active ? "approved" : "revoked"}">${c.is_active ? "启用中" : "已停用"}</span></td>
        <td>
          <div class="op-group">
            <button class="btn ghost sm" onclick="toggleInvite(${c.id}, ${!c.is_active})">${c.is_active ? "停用" : "启用"}</button>
            <button class="btn danger-outline sm" onclick="deleteInvite(${c.id})">删除</button>
          </div>
        </td>
      </tr>
    `
    )
    .join("");
}

$("invite-create-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/v1/admin/invite-codes", {
      method: "POST",
      body: JSON.stringify({
        code: $("invite-code-input").value.trim(),
        note: $("invite-note-input").value.trim(),
      }),
    });
    $("invite-code-input").value = "";
    $("invite-note-input").value = "";
    await loadInvites();
    showToast("邀请码已创建");
  } catch (err) {
    showToast(err.message, true);
  }
});

window.toggleInvite = async (id, nextActive) => {
  try {
    await api(`/api/v1/admin/invite-codes/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active: nextActive }),
    });
    await loadInvites();
    showToast(nextActive ? "已启用邀请码" : "已停用邀请码");
  } catch (err) {
    showToast(err.message, true);
  }
};

window.deleteInvite = async (id) => {
  if (!confirm("删除后无法使用该邀请码注册（不影响已注册老用户），确定删除吗？")) return;
  try {
    await api(`/api/v1/admin/invite-codes/${id}`, { method: "DELETE" });
    await loadInvites();
    showToast("已删除邀请码");
  } catch (err) {
    showToast(err.message, true);
  }
};

// === Tab 4: AI 日志 ===
async function loadLogs() {
  const logs = await api("/api/v1/admin/ai-logs?limit=50");
  if (!logs.length) {
    $("logs-tbody").innerHTML = '<tr><td colspan="6" class="muted">暂无评估记录</td></tr>';
    return;
  }
  $("logs-tbody").innerHTML = logs
    .map(
      (item) => `
      <tr>
        <td>${new Date(item.created_at).toLocaleString()}</td>
        <td>#${item.target_user_id}</td>
        <td>${escapeHtml(item.model_used)}<br><span class="muted-inline">${escapeHtml(item.reasoning_effort)}</span></td>
        <td><span class="badge ${escapeHtml(item.level)}">${escapeHtml(item.level)}</span>${item.is_fallback ? ' <span class="badge urgent">兜底</span>' : ""}</td>
        <td>
          <div>${escapeHtml(item.reason)}</div>
          ${item.auto_reply_text ? `<div class="muted-inline">自动回复：${escapeHtml(item.auto_reply_text)}</div>` : ""}
          ${item.error_message ? `<div style="color:#dc2626;font-size:12px">${escapeHtml(item.error_message)}</div>` : ""}
        </td>
        <td>${item.latency_ms}ms</td>
      </tr>
    `
    )
    .join("");
}

async function refreshAll() {
  await Promise.all([loadAiConfig(), loadUsers(), loadInvites(), loadLogs()]);
}

// 启动初始化：若已有管理员 Token 则自动进入
const savedToken = localStorage.getItem(TOKEN_KEY);
if (savedToken) {
  enterApp(localStorage.getItem(USER_KEY) || "admin");
}
