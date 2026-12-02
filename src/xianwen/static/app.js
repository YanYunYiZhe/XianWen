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
      const prompt = form.querySelector(".prompt");
      if (prompt) {
        prompt.textContent = "正在推演……";
      }
    });
  });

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
