const SAVE_KEY = "xianwen.save";
const CLIENT_KEY = "xianwen.client_id";
const SAVE_SCHEMA_VERSION = 3;

function readSave() {
  try {
    const raw = localStorage.getItem(SAVE_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw);
    if (!parsed || parsed.schema_version !== SAVE_SCHEMA_VERSION) {
      return null;
    }
    return raw;
  } catch (error) {
    return null;
  }
}

function writeSave(value) {
  try {
    localStorage.setItem(SAVE_KEY, value);
  } catch (error) {
    // 浏览器禁用存储时不影响本回合继续游玩。
  }
}

function clearSave() {
  try {
    localStorage.removeItem(SAVE_KEY);
  } catch (error) {
    // 同上。
  }
}

function saveVersion(raw) {
  try {
    const doc = JSON.parse(raw);
    const version =
      doc &&
      doc.game &&
      doc.game.fields &&
      doc.game.fields.world &&
      doc.game.fields.world.fields &&
      doc.game.fields.world.fields.core &&
      doc.game.fields.world.fields.core.fields &&
      doc.game.fields.world.fields.core.fields.state_version;
    return typeof version === "number" ? version : null;
  } catch (error) {
    return null;
  }
}

function isUuid(value) {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
}

function newClientId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  const bytes = new Uint8Array(16);
  if (typeof crypto !== "undefined" && crypto.getRandomValues) {
    crypto.getRandomValues(bytes);
  } else {
    for (let index = 0; index < bytes.length; index += 1) {
      bytes[index] = Math.floor(Math.random() * 256);
    }
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return (
    hex.slice(0, 8) +
    "-" +
    hex.slice(8, 12) +
    "-" +
    hex.slice(12, 16) +
    "-" +
    hex.slice(16, 20) +
    "-" +
    hex.slice(20)
  );
}

function ensureClientId() {
  try {
    const stored = localStorage.getItem(CLIENT_KEY);
    if (stored && isUuid(stored)) {
      return stored;
    }
  } catch (error) {
    // 浏览器禁用存储时仍使用本次会话内生成的标识。
  }
  const generated = newClientId();
  try {
    localStorage.setItem(CLIENT_KEY, generated);
  } catch (error) {
    // 同上。
  }
  return generated;
}

function injectClientId() {
  const clientId = ensureClientId();
  document.querySelectorAll("form").forEach((form) => {
    if ((form.method || "").toLowerCase() !== "post") {
      return;
    }
    if (form.querySelector('input[name="client_id"]')) {
      return;
    }
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = "client_id";
    input.value = clientId;
    form.appendChild(input);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  injectClientId();

  const holder = document.getElementById("save-data");
  if (holder) {
    // 旧页面（如刷新前的面板）可能带着更早的存档，不能覆盖浏览器里的新进度；
    // 开新局是例外：必须用新存档替换旧档。
    const stored = readSave();
    const incoming = saveVersion(holder.value);
    const current = stored ? saveVersion(stored) : null;
    if (
      holder.dataset.forceWrite === "1" ||
      current === null ||
      (incoming !== null && incoming >= current)
    ) {
      writeSave(holder.value);
    }
  }

  const resumeInput = document.getElementById("resume-save");
  const resumeButton = document.getElementById("resume-button");
  if (resumeInput && resumeButton) {
    const save = readSave();
    if (save) {
      resumeInput.value = save;
      resumeButton.hidden = false;
    }
  }

  if (document.body.dataset.clearSave === "1") {
    clearSave();
  }

  // 防止连续点击造成重复提交；不直接禁用按钮，否则按钮携带的 choice_id 会丢失。
  document.querySelectorAll("form").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (form.dataset.submitting === "1") {
        event.preventDefault();
        return;
      }
      form.dataset.submitting = "1";
      form.classList.add("is-submitting");
      form.setAttribute("aria-busy", "true");
      if (["/game/next", "/game/start", "/game/resume"].includes(new URL(form.action).pathname)) {
        const button = event.submitter || form.querySelector('button[type="submit"]');
        if (button) {
          button.textContent = "正在铺展下一段经历，请稍候……";
          button.setAttribute("aria-disabled", "true");
        }
      }
      const prompt = form.querySelector(".prompt");
      if (prompt) {
        prompt.textContent = "正在推演……";
      }
    });
  });

  // 页面上有多个 .panel，只有人物面板带 data-plugin 属性。
  const panel = document.querySelector(".panel[data-plugin]");
  if (panel) {
    panel.addEventListener("click", (event) => {
      const button = event.target.closest("button.panel-action");
      if (!button || button.disabled) {
        return;
      }
      submitPanelAction(panel, button);
    });
  }

  const chronicleDialog = document.getElementById("chronicle-dialog");
  const chronicleOpen = document.getElementById("chronicle-open");
  const chronicleClose = document.getElementById("chronicle-close");
  const chronicleYear = document.getElementById("chronicle-year");

  if (chronicleDialog && chronicleOpen) {
    chronicleOpen.addEventListener("click", () => chronicleDialog.showModal());
    if (chronicleClose) {
      chronicleClose.addEventListener("click", () => chronicleDialog.close());
    }
    chronicleDialog.addEventListener("click", (event) => {
      if (event.target === chronicleDialog) {
        chronicleDialog.close();
      }
    });
    if (chronicleYear) {
      chronicleYear.addEventListener("change", () => {
        const year = chronicleYear.value;
        chronicleDialog.querySelectorAll(".entry").forEach((entry) => {
          entry.hidden = year !== "" && entry.dataset.year !== year;
        });
      });
    }
  }

  const modelDialog = document.getElementById("model-settings-dialog");
  const modelOpen = document.getElementById("model-settings-open");
  const modelClose = document.getElementById("model-settings-close");
  const modelRefresh = document.getElementById("model-status-refresh");
  if (modelDialog && modelOpen) {
    modelOpen.addEventListener("click", () => {
      modelDialog.showModal();
      loadModelStatus();
    });
    if (modelClose) {
      modelClose.addEventListener("click", () => modelDialog.close());
    }
    modelDialog.addEventListener("click", (event) => {
      if (event.target === modelDialog) {
        modelDialog.close();
      }
    });
    if (modelRefresh) {
      modelRefresh.addEventListener("click", loadModelStatus);
    }
    const keySave = document.getElementById("model-key-save");
    if (keySave) {
      keySave.addEventListener("click", submitModelKey);
    }
    const keyInput = document.getElementById("model-api-key");
    if (keyInput) {
      keyInput.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          submitModelKey();
        }
      });
    }
  }
});

async function loadModelStatus() {
  const holder = document.getElementById("save-data");
  const summary = document.getElementById("model-status-summary");
  if (summary) {
    summary.textContent = "正在读取模型状态……";
    summary.classList.remove("is-error");
  }
  try {
    const body = new URLSearchParams({
      save: holder ? holder.value : "",
      client_id: ensureClientId(),
    });
    const response = await fetch("/game/model/status", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
    });
    const data = await response.json();
    if (!data || data.ok !== true) {
      showModelStatusError((data && data.message) || "模型状态读取失败。");
      return;
    }
    renderModelStatus(data.status);
  } catch (error) {
    showModelStatusError("网络异常，未能读取模型状态。");
  }
}

function renderModelStatus(status) {
  if (!status) {
    showModelStatusError("模型状态为空。");
    return;
  }
  const sessionLabels = { active: "可用", expired: "已失效", absent: "未建立" };
  const keyLabels = {
    input: "玩家输入",
    session: "玩家输入",
    env: "服务端环境变量",
    none: "未配置",
  };
  setModelText("model-connected", status.connected ? "可用" : "无");
  setModelText("model-session-state", sessionLabels[status.session_state] || status.session_state);
  setModelText("model-key-source", keyLabels[status.key_source] || status.key_source);
  setModelText("model-calls", status.calls + " / " + status.call_limit);
  setModelText(
    "model-tokens",
    status.tokens + " / " + status.token_limit + (status.warning ? "（接近预算）" : "")
  );
  setModelText("model-budget", status.exhausted ? "已耗尽" : "正常");
  const summary = document.getElementById("model-status-summary");
  if (summary) {
    summary.textContent = status.notice || (status.connected ? "本局模型会话可用。" : "当前使用后备文本。");
    summary.classList.toggle("is-error", Boolean(status.exhausted));
  }
  const error = document.getElementById("model-last-error");
  if (error) {
    error.textContent = status.last_error ? "最近错误：" + status.last_error : "";
    error.hidden = !status.last_error;
  }
}

async function submitModelKey() {
  const holder = document.getElementById("save-data");
  const input = document.getElementById("model-api-key");
  const message = document.getElementById("model-key-message");
  const key = input ? input.value.trim() : "";
  if (!key) {
    if (message) {
      message.textContent = "请先填写 API Key。";
    }
    return;
  }
  if (message) {
    message.textContent = "正在保存 Key……";
  }
  try {
    const body = new URLSearchParams({
      save: holder ? holder.value : "",
      client_id: ensureClientId(),
      api_key: key,
    });
    const response = await fetch("/game/model/key", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
    });
    const data = await response.json();
    if (!data || data.ok !== true) {
      if (message) {
        message.textContent = (data && data.message) || "Key 保存失败。";
      }
      return;
    }
    if (input) {
      input.value = "";
    }
    renderModelStatus(data.status);
    if (message) {
      message.textContent = "Key 已保存到本进程内存。";
    }
  } catch (error) {
    if (message) {
      message.textContent = "网络异常，Key 未保存。";
    }
  }
}

function showModelStatusError(message) {
  const summary = document.getElementById("model-status-summary");
  if (summary) {
    summary.textContent = message;
    summary.classList.add("is-error");
  }
}

function setModelText(id, text) {
  const node = document.getElementById(id);
  if (node) {
    node.textContent = text;
  }
}

async function submitPanelAction(panel, button) {
  const saveHolder = document.getElementById("save-data");
  const payload = {
    save: saveHolder ? saveHolder.value : "",
    request: {
      plugin_id: panel.dataset.plugin,
      panel_id: panel.dataset.panel,
      action_id: button.dataset.action,
      target_id: button.dataset.target,
      expected_version: Number(panel.dataset.expected || "0"),
    },
  };

  button.disabled = true;
  try {
    const response = await fetch("/game/plugins/actions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!data || data.ok !== true) {
      showPanelMessage(panel, (data && data.message) || "行动失败，请稍后再试。", true);
      button.disabled = false;
      return;
    }
    applyPanelView(panel, data.view);
    applySummary(data.summary);
    showPanelMessage(panel, data.message || "", false);
    persistSave(data.save);
  } catch (error) {
    showPanelMessage(panel, "网络异常，行动未提交。", true);
    button.disabled = false;
  }
}

function applyPanelView(panel, view) {
  if (!view) {
    return;
  }
  panel.dataset.expected = String(view.state_version);
  const version = panel.querySelector(".panel-version");
  if (version) {
    version.textContent = "第 " + view.state_version + " 版";
  }

  if (view.data_source === "map") {
    const blocked = view.blocked_reason || "";
    const blockedNode = panel.querySelector(".map-blocked");
    if (blockedNode) {
      blockedNode.textContent = blocked;
      blockedNode.hidden = blocked === "";
    }
    const current = (view.locations || []).find((place) => place.is_current);
    const currentNode = panel.querySelector("[data-map-current]");
    if (currentNode) {
      currentNode.textContent = current ? current.name : "未知地点";
    }
    (view.locations || []).forEach((place) => {
      const row = panel.querySelector('[data-location="' + place.id + '"]');
      if (!row) {
        return;
      }
      row.classList.toggle("is-current", Boolean(place.is_current));
      const status = row.querySelector("[data-place-status]");
      if (status) {
        const text = place.is_current ? "你在这里。" : place.reason || "";
        status.textContent = text;
        status.hidden = text === "";
      }
      const button = row.querySelector("button.panel-action");
      if (!button) {
        return;
      }
      const label = (view.move && view.move.label) || "前往";
      const reason = place.reason || blocked;
      button.disabled = !place.can_move_to || blocked !== "";
      button.title = reason;
      button.textContent = reason ? label + "（" + reason + "）" : label;
    });
    return;
  }

  (view.items || []).forEach((item) => {
    const node = panel.querySelector('[data-id="' + item.id + '"]');
    if (!node) {
      return;
    }
    (item.values || []).forEach((value) => {
      const metric = node.querySelector('.metric[data-key="' + value.key + '"]');
      if (!metric) {
        return;
      }
      const text = metric.querySelector(".metric-text");
      if (value.kind === "meter") {
        const fill = metric.querySelector(".metric-fill");
        const bar = metric.querySelector(".metric-bar");
        if (fill) {
          fill.style.width = value.percent + "%";
        }
        if (bar) {
          bar.setAttribute("aria-valuenow", String(value.value));
        }
        if (text) {
          text.textContent = value.value + " / " + value.maximum;
        }
      } else if (text) {
        text.textContent = value.text;
      }
    });
    (item.buttons || []).forEach((button) => {
      const node2 = node.querySelector('button[data-action="' + button.id + '"]');
      if (!node2) {
        return;
      }
      node2.disabled = !button.enabled;
      node2.title = button.reason || "";
      node2.textContent = button.enabled
        ? button.label
        : button.label + "（" + button.reason + "）";
    });
  });
}

function applySummary(summary) {
  if (!summary) {
    return;
  }
  const values = {
    cultivation: summary.cultivation,
    realm: summary.realm,
    location: summary.location_name,
    year: "第 " + summary.year + " 年",
  };
  document.querySelectorAll("[data-stat]").forEach((node) => {
    const value = values[node.dataset.stat];
    if (value !== undefined) {
      node.textContent = value;
    }
  });
}

function showPanelMessage(panel, message, isError) {
  const holder = panel.querySelector(".panel-message");
  if (!holder) {
    return;
  }
  holder.textContent = message;
  holder.hidden = message === "";
  holder.classList.toggle("is-error", isError);
}

function persistSave(value) {
  if (typeof value !== "string" || value === "") {
    return;
  }
  const holder = document.getElementById("save-data");
  if (holder) {
    holder.value = value;
  }
  document.querySelectorAll('input[name="save"]').forEach((input) => {
    input.value = value;
  });
  writeSave(value);
}
