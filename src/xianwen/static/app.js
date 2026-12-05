const SAVE_KEY = "xianwen.save";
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

document.addEventListener("DOMContentLoaded", () => {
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
});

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
