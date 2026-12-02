const SAVE_KEY = "xianwen.save";
const SAVE_SCHEMA_VERSION = 2;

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

document.addEventListener("DOMContentLoaded", () => {
  const holder = document.getElementById("save-data");
  if (holder) {
    writeSave(holder.value);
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
});
