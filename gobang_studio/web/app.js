"use strict";

const SIZE = 15;
const COLS = "ABCDEFGHJKLMNOP";
const KEY = "gobang-studio-v1";
const el = (id) => document.getElementById(id);
const form = el("config");
const board = el("board");
const controls = el("restart-dialog");
const names = {
  mode: { cpu: "人机对战", local: "本地双人" },
  level: { easy: "入门", medium: "标准", hard: "进阶" },
  rule: { freestyle: "自由五子棋", exact5: "恰好五连" },
};

let game = {version: 1, options: {mode: "cpu", level: "medium", rule: "freestyle"},
  moves: [], turn: 1, winner: null, draw: false, winLine: []};
let cursor = 0;
let busy = false;
let hint = null;
let newOptions = null;
let playbackTimer = null;
let focusIndex = 112;
const cells = [];

function coordinate([row, col]) {
  return COLS[col] + (row + 1);
}

function pointIndex([row, col]) {
  return row * SIZE + col;
}

function notify(message = "", error = false) {
  el("notice").textContent = message;
  el("notice").classList.toggle("error", error);
}

function syncSettings() {
  for (const [name, value] of Object.entries(game.options)) {
    form.elements.namedItem(name).value = value;
  }
  showRuleDetails();
}

function showRuleDetails() {
  form.elements.level.disabled = form.elements.mode.value === "local";
  el("rule-help").textContent = form.elements.rule.value === "exact5"
    ? "恰好连成五子才获胜，六连及以上可以落子。"
    : "任一方向连成五子或更多即获胜。";
}

function inReplay() {
  return cursor < game.moves.length;
}

function waitingForComputer() {
  return game.options.mode === "cpu" && game.turn === 2;
}

function renderBoard() {
  const latest = cursor === 0 ? -1 : pointIndex(game.moves[cursor - 1]);
  const highlighted = new Set(inReplay() ? [] : game.winLine.map(pointIndex));
  const occupied = new Map();
  const showNumbers = el("show-numbers").checked;
  const blocked = busy || inReplay() || !game.turn || waitingForComputer();
  for (let index = 0; index < cursor; index++) {
    occupied.set(pointIndex(game.moves[index]), index);
  }
  cells.forEach((cell, index) => {
    const step = occupied.get(index);
    const isOccupied = step !== undefined;
    const isBlack = step % 2 === 0;
    const point = [Math.floor(index / SIZE), index % SIZE];
    const label = coordinate(point) + (isOccupied ? "，" + (isBlack ? "黑棋" : "白棋") + "，第 " + (step + 1) + " 手" : "，空位");
    cell.setAttribute("aria-label", label);
    cell.setAttribute("aria-disabled", String(Boolean(blocked || isOccupied)));
    cell.classList.toggle("hint", Boolean(hint && pointIndex(hint) === index));
    cell.replaceChildren();
    if (!isOccupied) return;
    const stone = document.createElement("span");
    stone.classList.add("stone", isBlack ? "black" : "white");
    stone.classList.toggle("latest", index === latest);
    stone.classList.toggle("winner", highlighted.has(index));
    if (showNumbers) stone.textContent = step + 1;
    cell.append(stone);
  });
}

function renderHistory() {
  const list = el("move-list");
  const active = list.contains(document.activeElement)
    ? Number(document.activeElement.dataset.step) : null;
  list.replaceChildren();
  game.moves.forEach((point, index) => {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.step = index + 1;
    const values = [String(index + 1).padStart(2, "0"), index % 2 === 0 ? "黑方" : "白方", coordinate(point)];
    values.forEach((value, column) => {
      const label = document.createElement("span");
      label.className = ["move-index", "", "coord"][column];
      label.textContent = value;
      button.append(label);
    });
    if (cursor === index + 1) button.setAttribute("aria-current", "step");
    button.disabled = busy;
    row.append(button);
    list.append(row);
  });
  if (active) list.querySelector('[data-step="' + active + '"]')?.focus();
  const current = list.querySelector("[aria-current]");
  if (current) {
    const box = el("move-list").parentElement;
    const row = current.getBoundingClientRect();
    const visible = box.getBoundingClientRect();
    if (row.bottom > visible.bottom) box.scrollTop += row.bottom - visible.bottom + 4;
    if (row.top < visible.top) box.scrollTop -= visible.top - row.top + 4;
  }
  el("history-empty").hidden = game.moves.length > 0;
  el("move-count").textContent = game.moves.length + " 手";
  el("replay-position").textContent = cursor + " / " + game.moves.length;
}

function render() {
  renderBoard();
  renderHistory();
  const color = game.winner || game.turn;
  const colorName = color === 1 ? "黑方" : "白方";
  let status = colorName + "落子";
  if (game.winner) status = colorName + "获胜";
  if (game.draw) status = "和棋";
  if (waitingForComputer()) status = "等待电脑落子";
  if (busy) status = "正在处理";
  if (inReplay()) status = "复盘 · 第 " + cursor + " 手";
  el("game-status").textContent = status;
  el("turn-dot").className = "turn-stone " + (color === 1 ? "black" : color === 2 ? "white" : "");
  const {mode, level, rule} = game.options;
  el("game-settings").textContent = [names.mode[mode], mode === "cpu" ? names.level[level] + "难度" : null, names.rule[rule]]
    .filter(Boolean).join(" · ");
  el("undo").disabled = Boolean(busy || inReplay() || !game.moves.length);
  el("hint").disabled = Boolean(busy || inReplay() || !game.turn || waitingForComputer());
  el("reply").hidden = !waitingForComputer() || inReplay();
  el("reply").disabled = busy;
  for (const id of ["first", "previous"]) el(id).disabled = busy || cursor === 0;
  for (const id of ["next", "last"]) el(id).disabled = busy || cursor === game.moves.length;
  el("autoplay").disabled = busy || game.moves.length === 0;
  el("autoplay").textContent = playbackTimer ? "暂停播放" : "播放棋谱";
  el("autoplay").setAttribute("aria-pressed", String(Boolean(playbackTimer)));
  for (const id of ["new-game", "open-file", "save-file"]) el(id).disabled = busy;
  form.querySelector('[type="submit"]').disabled = busy;
}

async function request(action, fields = {}) {
  const response = await fetch("/api/game", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({action, record: game, ...fields}),
    signal: AbortSignal.timeout(5000),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "请求失败。");
  return result;
}

function commit(snapshot, updateSettings = false) {
  game = snapshot;
  cursor = game.moves.length;
  hint = null;
  if (updateSettings) syncSettings();
  try {
    localStorage.setItem(KEY, JSON.stringify(game));
  } catch {
    notify("浏览器无法自动保存。你仍可导出棋谱。", true);
  }
}

async function perform(action, fields, updateSettings = false) {
  if (busy) return;
  stopPlayback();
  busy = true;
  notify();
  render();
  try {
    const result = await request(action, fields);
    if (action === "hint") {
      hint = result.hint;
      if (hint) notify("建议落在 " + coordinate(hint) + "。");
    } else {
      commit(result, updateSettings);
    }
  } catch (error) {
    notify(error instanceof TypeError ? "无法连接服务，请重试。" : error.message, true);
  } finally {
    busy = false;
    render();
  }
}

function stopPlayback() {
  clearInterval(playbackTimer);
  playbackTimer = null;
}

function replay(position) {
  if (busy) return;
  stopPlayback();
  cursor = Math.max(0, Math.min(game.moves.length, position));
  hint = null;
  notify();
  render();
}

function togglePlayback() {
  if (playbackTimer) {
    stopPlayback();
  } else {
    if (cursor === game.moves.length) cursor = 0;
    hint = null;
    notify();
    playbackTimer = setInterval(() => {
      cursor += 1;
      if (cursor === game.moves.length) stopPlayback();
      render();
    }, 550);
  }
  render();
}

function askNewGame(options) {
  if (busy) return;
  const record = {version: 1, options, moves: []};
  if (!game.moves.length) {
    void perform("inspect", {record}, true);
    return;
  }
  newOptions = record;
  controls.returnValue = "cancel";
  controls.showModal();
}

function buildBoard() {
  const horizontal = document.querySelector(".horizontal-axis");
  horizontal.replaceChildren();
  const vertical = document.querySelector(".vertical-axis");
  for (let col = 0; col < SIZE; col++) {
    const x = document.createElement("span");
    x.textContent = COLS[col];
    horizontal.append(x);
    const y = document.createElement("span");
    y.textContent = col + 1;
    vertical.append(y);
  }
  for (let index = 0; index < SIZE * SIZE; index++) {
    const cell = document.createElement("button");
    cell.type = "button";
    cell.className = "cell";
    cell.dataset.index = index;
    cell.tabIndex = index === focusIndex ? 0 : -1;
    const row = Math.floor(index / SIZE);
    const col = index % SIZE;
    cell.classList.toggle("star", (row === 7 && col === 7) || ([3, 11].includes(row) && [3, 11].includes(col)));
    cells.push(cell);
    board.append(cell);
  }
}

board.addEventListener("focusin", (event) => {
  if (!event.target.matches(".cell")) return;
  cells[focusIndex].tabIndex = -1;
  focusIndex = Number(event.target.dataset.index);
  cells[focusIndex].tabIndex = 0;
});
board.addEventListener("keydown", (event) => {
  const delta = {ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1]}[event.key];
  if (!delta) return;
  event.preventDefault();
  const bound = (value) => Math.max(0, Math.min(SIZE - 1, value));
  const row = bound(Math.floor(focusIndex / SIZE) + delta[0]);
  const col = bound(focusIndex % SIZE + delta[1]);
  cells[row * SIZE + col].focus();
});
board.addEventListener("click", (event) => {
  const cell = event.target.closest(".cell");
  if (!cell || cell.getAttribute("aria-disabled") === "true") return;
  const index = Number(cell.dataset.index);
  void perform("move", {point: [Math.floor(index / SIZE), index % SIZE]});
});

el("undo").addEventListener("click", () => perform("undo"));
el("hint").addEventListener("click", () => perform("hint"));
el("reply").addEventListener("click", () => perform("reply"));
el("first").addEventListener("click", () => replay(0));
el("previous").addEventListener("click", () => replay(cursor - 1));
el("next").addEventListener("click", () => replay(cursor + 1));
el("last").addEventListener("click", () => replay(game.moves.length));
el("autoplay").addEventListener("click", togglePlayback);
el("move-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-step]");
  if (button) replay(Number(button.dataset.step));
});
el("show-numbers").addEventListener("change", renderBoard);
el("new-game").addEventListener("click", () => askNewGame(game.options));
form.addEventListener("change", showRuleDetails);
form.addEventListener("submit", (event) => {
  event.preventDefault();
  askNewGame({mode: form.elements.mode.value, level: form.elements.level.value,
    rule: form.elements.rule.value});
});
controls.addEventListener("close", () => {
  if (controls.returnValue === "restart") void perform("inspect", {record: newOptions}, true);
  newOptions = null;
});
el("open-file").addEventListener("click", () => el("record-file").click());
el("record-file").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file || busy) return;
  try {
    if (file.size > 24 * 1024) throw new Error("文件太大，棋谱上限为 24 KB。");
    const text = (await file.text()).trim();
    if (game.moves.length && !window.confirm("导入棋谱会替换当前对局。继续导入？")) return;
    if (file.name.toLowerCase().endsWith(".txt")) {
      await perform("legacy", {text}, true);
    } else {
      const record = JSON.parse(text);
      if (!record || !Array.isArray(record.moves)) throw new Error("棋谱缺少落子记录。");
      await perform("inspect", {record}, true);
    }
  } catch (error) {
    notify(error instanceof SyntaxError ? "文件不是有效的 JSON 棋谱。" : error.message, true);
  }
});
el("save-file").addEventListener("click", () => {
  const {version, options, moves} = game;
  const data = new Blob([JSON.stringify({version, options, moves}, null, 2)], {type: "application/json"});
  const link = document.createElement("a");
  const url = URL.createObjectURL(data);
  link.href = url;
  link.download = "gobang-" + new Date().toISOString().slice(0, 10) + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

buildBoard();
syncSettings();
render();
try {
  const stored = localStorage.getItem(KEY);
  if (stored) void perform("inspect", {record: JSON.parse(stored)}, true);
} catch {
  notify("无法恢复上一次棋局。", true);
}
