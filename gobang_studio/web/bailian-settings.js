"use strict";

const bailianSettings = (() => {
  const dialog = document.getElementById("bailian-dialog");
  const form = document.getElementById("bailian-form");
  const status = document.getElementById("bailian-status");
  const testButton = document.getElementById("check-bailian");
  const saveButton = document.getElementById("save-bailian");
  const defaults = {model: "qwen-flash", region: "cn-beijing", workspace: ""};
  const saved = preferences.read("bailian", {});
  let config = Object.fromEntries(
    Object.entries(defaults).map(([name, fallback]) => [
      name, typeof saved?.[name] === "string" ? saved[name] : fallback,
    ]),
  );
  let key = "";
  let checkGeneration = 0;

  function message(text = "", error = false) {
    status.textContent = text;
    status.classList.toggle("error", error);
  }

  function values() {
    const data = Object.fromEntries(new FormData(form));
    for (const name of ["model", "workspace", "key"]) data[name] = data[name].trim();
    if (!/^[A-Za-z0-9][A-Za-z0-9_./:-]{0,119}$/.test(data.model)) {
      message("请填写有效的模型名称。", true);
      form.elements.model.focus();
      return null;
    }
    if (data.workspace && !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(data.workspace)) {
      message("请填写百炼控制台中的工作空间 ID。", true);
      form.elements.workspace.focus();
      return null;
    }
    return data;
  }

  form.addEventListener("input", () => {
    // A connection check only describes the settings that were submitted.
    checkGeneration++;
    testButton.disabled = false;
    saveButton.disabled = false;
    message();
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const data = values();
    if (!data) return;
    ({key, ...config} = data);
    preferences.write("bailian", config);
    dialog.close();
  });
  document.getElementById("close-bailian").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => {
    checkGeneration++;
    form.elements.key.value = "";
  });
  testButton.addEventListener("click", async () => {
    const data = values();
    if (!data) return;
    if (!data.key) {
      message("请先输入 API Key。", true);
      form.elements.key.focus();
      return;
    }
    const generation = ++checkGeneration;
    testButton.disabled = true;
    saveButton.disabled = true;
    message("正在请求一次测试落子…");
    try {
      const result = await api({action: "bailian_check", bailian: data});
      if (generation === checkGeneration) message(result.model + " 已返回有效落点。");
    } catch (error) {
      if (generation === checkGeneration) {
        message(error instanceof ApiError ? error.message : "测试请求中断，请重试。", true);
      }
    } finally {
      if (generation === checkGeneration) {
        testButton.disabled = false;
        saveButton.disabled = false;
      }
    }
  });

  return {
    get model() { return config.model; },
    get open() { return dialog.open; },
    credentials() { return key ? {...config, key} : null; },
    show() {
      for (const [name, value] of Object.entries(config)) form.elements[name].value = value;
      if (!form.elements.region.value) form.elements.region.value = defaults.region;
      form.elements.key.value = key;
      testButton.disabled = false;
      saveButton.disabled = false;
      message();
      dialog.showModal();
      form.elements.key.focus();
    },
  };
})();
