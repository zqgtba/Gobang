"use strict";

const SIZE = 15;
const COLS = "ABCDEFGHJKLMNOP";
const THINKING_DELAY = 620;
const el = (id) => document.getElementById(id);
const form = el("config");
const board = el("board");
const ruleNames = {freestyle: "自由五子棋", exact5: "恰好五连", black_forbidden: "黑方禁手", unknown: "原规则未知"};
const levelNames = {easy: "入门", medium: "标准", hard: "进阶"};
const reasonNames = {five: "连五获胜", draw: "满盘和棋", overline: "黑方长连禁手",
  double_four: "黑方四四禁手", double_three: "黑方三三禁手", no_legal_move: "黑方无合法落点",
  legacy_result: "旧档原始结果", legacy_unfinished: "旧档记录未结束"};
const cells = [];
const libraryView = setupLibrary();
let state = {
  view: "opening", game: tabStorage.read(), cursor: 0, reviewing: false, busy: false,
  offline: false, conflict: false, message: "", error: false, hint: null, timer: null, focus: 112,
  computerTimer: null, computerPaused: false, replying: false, placement: null, lastComputer: null, pending: null,
};

const coordinate = ([row, col]) => COLS[col] + (row + 1);
const pointIndex = ([row, col]) => row * SIZE + col;
const colorName = (color) => color === 1 ? "黑方" : "白方";

function canAct() {
  return Boolean(state.game && !state.busy && !state.offline && !state.conflict);
}

function cpuTurn() {
  const game = state.game;
  return game && game.turn && game.options.mode === "cpu" && game.turn !== game.options.human;
}

function computerCanReply() {
  return canAct() && state.view === "game" && !state.reviewing && cpuTurn()
    && !bailianSettings.open && !el("help-dialog").open;
}

function stopComputerTimer() {
  clearTimeout(state.computerTimer);
  state.computerTimer = null;
}

function refresh() {
  if (!computerCanReply()) {
    stopComputerTimer();
  } else if (state.computerTimer === null && !state.computerPaused) {
    const {id, revision} = state.game;
    state.computerTimer = setTimeout(() => {
      state.computerTimer = null;
      if (computerCanReply() && state.game.id === id && state.game.revision === revision) {
        perform("reply");
      } else {
        render();
      }
    }, THINKING_DELAY + Math.floor(Math.random() * 180));
  }
  render();
}

function feedback(message = "", error = false) {
  state.message = message;
  state.error = error;
}

function setView(view, focus = true) {
  state.pending = null;
  if (view !== "game") stopPlayback();
  if (!state.busy && !state.offline && !state.conflict) feedback();
  state.view = view;
  if (view === "opening") void showRecent();
  refresh();
  if (focus) el(view + "-heading").focus();
}

function renderStatus() {
  el("feedback").hidden = !state.message && !state.offline && !state.conflict;
  el("notice").textContent = state.message;
  el("notice").classList.toggle("error", state.error);
  el("retry").hidden = !state.offline;
  const canRefreshReply = state.computerPaused && !state.offline && state.view === "game";
  el("load-latest").hidden = !state.conflict && !canRefreshReply;
  el("save-copy").hidden = !state.conflict;
  for (const id of ["retry", "load-latest", "save-copy", "start-game", "open-file", "migrate",
    "configure-bailian", "configure-opening", "resume"]) {
    el(id).disabled = state.busy;
  }
}

function render() {
  for (const view of ["opening", "game", "library"]) {
    el(view + "-view").hidden = state.view !== view;
    const anchor = el("show-" + view);
    if (state.view === view) anchor.setAttribute("aria-current", "page");
    else anchor.removeAttribute("aria-current");
    anchor.disabled = state.busy || (view === "game" && !state.game);
  }
  el("migrate").hidden = !tabStorage.previous();
  renderStatus();
  if (state.view === "game" && state.game) renderGame();
}

function gameResult(game) {
  const result = reasonNames[game.reason];
  if (result && game.winner) return colorName(game.winner) + "胜 · " + result;
  return result || "进行中";
}

function renderGame() {
  const {game, cursor, reviewing, busy, offline, conflict} = state;
  const {mode, human, level, rule, engine} = game.options;
  const waitingForComputer = Boolean(cpuTurn());
  const thinking = !reviewing && (state.computerTimer !== null || state.replying);
  const opponent = engine === "bailian" ? "百炼 · " + bailianSettings.model : "人机 · " + levelNames[level];
  const active = reviewing ? (cursor ? (cursor - 1) % 2 + 1 : null) : game.winner || game.turn;
  for (const [index, id] of ["black-seat", "white-seat"].entries()) {
    const seat = el(id);
    const player = index + 1;
    seat.querySelector("span").textContent = mode === "local" || game.archived ? colorName(player)
      : human === player ? "我方" : engine === "bailian" ? "百炼" : "电脑";
    seat.classList.toggle("active", player === active);
  }
  el("rematch-panel").hidden = !game.reason || reviewing || game.archived;
  el("swap").hidden = mode === "local";
  el("rematch").disabled = el("swap").disabled = !canAct();
  el("game-heading").textContent = game.title;
  el("game-settings").textContent = [mode === "local" ? "本地双人" : opponent + " · 执" + colorName(human),
    ruleNames[rule], reviewing && game.reason ? gameResult(game) : null].filter(Boolean).join(" · ");
  const status = state.pending ? "再点 " + coordinate(state.pending) + " 确认"
    : reviewing ? "复盘 · 第 " + cursor + " 手"
    : thinking ? "电脑思考中"
      : game.reason ? gameResult(game)
        : busy ? "正在处理" : waitingForComputer ? "等待电脑落子" : colorName(game.turn) + "落子";
  el("game-status").textContent = status;
  el("thinking-dots").hidden = !thinking;
  el("turn-state").dataset.phase = thinking ? "thinking" : !reviewing && game.reason ? "finished" : "";
  el("board-frame").classList.toggle("game-ended", Boolean(game.reason && cursor === game.moves.length && !game.archived));
  const color = active;
  el("turn-dot").className = "turn-stone " + (color === 1 ? "black" : color === 2 ? "white" : "");
  el("save-status").textContent = offline ? "本窗口缓存 · 等待连接"
    : conflict ? "发现更新 · 等待处理" : busy && !state.replying ? "处理中…" : "已保存到本机 · 修订 " + game.revision;
  el("undo").disabled = !canAct() || reviewing || game.archived ||
    (mode === "cpu" ? game.moves.length < human : game.moves.length === 0);
  el("hint").disabled = !canAct() || game.archived || (reviewing
    ? cursor === game.moves.length && !game.turn : !game.turn || waitingForComputer);
  el("hint-label").textContent = reviewing ? "分析此局面" : "落子提示";
  el("coach").hidden = !state.hint;
  el("reply").hidden = reviewing || !waitingForComputer || thinking;
  el("reply").disabled = !canAct();
  const {lastComputer} = state;
  const attribution = !reviewing && lastComputer && (lastComputer.note ||
    (lastComputer.engine === "bailian" ? "刚才一手由百炼 " + lastComputer.model + " 选择" : ""));
  el("computer-result").hidden = !attribution;
  el("computer-result").textContent = attribution || "";
  el("toggle-sound").textContent = playEffects.enabled ? "音效开" : "音效关";
  el("toggle-sound").setAttribute("aria-pressed", String(playEffects.enabled));
  for (const id of ["first", "previous"]) el(id).disabled = busy || cursor === 0;
  for (const id of ["next", "last"]) el(id).disabled = busy || cursor === game.moves.length;
  el("autoplay").disabled = busy || !game.moves.length;
  el("timeline").max = game.moves.length;
  el("timeline").value = cursor;
  el("timeline").setAttribute("aria-valuetext", "第 " + cursor + " 手，共 " + game.moves.length + " 手");
  el("timeline").disabled = busy || !game.moves.length;
  el("autoplay").textContent = state.timer ? "暂停播放" : "播放棋谱";
  el("autoplay").setAttribute("aria-pressed", String(Boolean(state.timer)));
  el("return-live").disabled = busy;
  el("return-live").hidden = !reviewing || game.archived;
  const forkForm = el("fork-form");
  forkForm.hidden = !reviewing && !game.archived;
  forkForm.elements.rule.required = game.archived;
  el("fork-rule-field").hidden = !game.archived;
  el("fork").disabled = !canAct();
  renderBoard();
  renderHistory();
}

function renderBoard() {
  const {game, cursor, hint, reviewing, placement} = state;
  state.placement = null;
  const occupied = new Map(game.moves.slice(0, cursor).map((point, step) => [pointIndex(point), step]));
  const latest = cursor ? pointIndex(game.moves[cursor - 1]) : -1;
  const winners = new Map(cursor === game.moves.length
    ? game.winLine.map((point, order) => [pointIndex(point), order]) : []);
  const locked = !canAct() || reviewing || !game.turn || cpuTurn();
  board.dataset.preview = locked ? "" : game.turn === 1 ? "black" : "white";
  board.setAttribute("aria-busy", String(state.busy));
  const showNumbers = el("show-numbers").checked;
  cells.forEach((cell, index) => {
    const step = occupied.get(index);
    const point = [Math.floor(index / SIZE), index % SIZE];
    const black = step % 2 === 0;
    const label = coordinate(point) + (step === undefined
      ? "，空位" : "，" + (black ? "黑棋" : "白棋") + "，第 " + (step + 1) + " 手");
    const disabled = String(Boolean(locked || step !== undefined));
    if (cell.getAttribute("aria-label") !== label) cell.setAttribute("aria-label", label);
    if (cell.getAttribute("aria-disabled") !== disabled) cell.setAttribute("aria-disabled", disabled);
    cell.classList.toggle("hint", Boolean(hint && pointIndex(hint) === index));
    cell.classList.toggle("pending", Boolean(state.pending && pointIndex(state.pending) === index));
    let stone = cell.firstElementChild;
    if (step === undefined) {
      if (stone) stone.remove();
      return;
    }
    if (!stone || Number(stone.dataset.step) !== step) {
      stone = document.createElement("span");
      stone.dataset.step = step;
      stone.classList.add("stone", black ? "black" : "white");
      cell.replaceChildren(stone);
    }
    stone.classList.toggle("latest", index === latest);
    stone.classList.toggle("winner", winners.has(index));
    const number = showNumbers ? String(step + 1) : "";
    if (stone.textContent !== number) stone.textContent = number;
    if (placement && !reducedMotion.matches) {
      if (placement.index === index) {
        stone.classList.add("landing", placement.actor);
        stone.addEventListener("animationend", function settled(event) {
          if (event.animationName !== "stone-land") return;
          stone.classList.remove("landing", placement.actor);
          stone.removeEventListener("animationend", settled);
        });
      }
      if (winners.has(index) && cell.animate) {
        cell.animate([
          {backgroundColor: "transparent"},
          {backgroundColor: "#fff1ae99", offset: 0.35},
          {backgroundColor: "transparent"},
        ], {duration: 660, delay: 230 + winners.get(index) * 45});
      }
    }
  });
  if (placement) {
    reveal(placement.index);
    playEffects.stone(placement.color, placement.actor);
    if (!reviewing && game.reason) playEffects.finish(game);
  }
}

function reveal(index) {
  if (!el("zoom-board").checked) return;
  const view = document.querySelector(".board-scroll");
  const rect = view.getBoundingClientRect();
  const cell = cells[index].getBoundingClientRect();
  if (cell.left < rect.left || cell.right > rect.right) {
    view.scrollLeft += cell.left - rect.left + (cell.width - rect.width) / 2;
  }
}

let listedGame;
function renderHistory() {
  const {game, cursor, busy} = state;
  const list = el("move-list");
  if (listedGame !== game) {
    listedGame = game;
    list.replaceChildren(...game.moves.map((point, index) => {
      const row = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.step = index + 1;
      for (const value of [String(index + 1), colorName(index % 2 + 1), coordinate(point)]) {
        const label = document.createElement("span");
        label.textContent = value;
        button.append(label);
      }
      row.append(button);
      return row;
    }));
  }
  list.inert = busy;
  list.querySelector("[aria-current]")?.removeAttribute("aria-current");
  list.children[cursor - 1]?.firstChild.setAttribute("aria-current", "step");
  const current = list.querySelector("[aria-current]");
  if (current) {
    const box = list.parentElement;
    const row = current.getBoundingClientRect();
    const visible = box.getBoundingClientRect();
    if (row.bottom > visible.bottom) box.scrollTop += row.bottom - visible.bottom + 4;
    if (row.top < visible.top) box.scrollTop -= visible.top - row.top + 4;
  }
  el("history-empty").hidden = game.moves.length > 0;
  el("move-count").textContent = game.moves.length + " 手";
  el("replay-position").textContent = cursor + " / " + game.moves.length;
}

function accept(game, actor = null, computer = null) {
  const previous = state.game;
  if (previous?.id !== game.id) {
    cells[state.focus].tabIndex = -1;
    state.focus = 112;
    cells[state.focus].tabIndex = 0;
  }
  const count = game.moves.length;
  state.placement = actor && previous?.id === game.id && previous.moves.length + 1 === count
    ? {index: pointIndex(game.moves[count - 1]), color: count % 2 ? 1 : 2, actor} : null;
  state.lastComputer = computer;
  state.game = game;
  state.cursor = game.moves.length;
  state.reviewing = game.archived;
  state.hint = null;
  state.conflict = false;
  state.computerPaused = false;
  el("fork-form").reset();
  if (!tabStorage.write(game)) feedback("棋谱已保存，本窗口的恢复缓存不可用。");
}

async function transact(work, {reply = false} = {}) {
  if (state.busy) return;
  state.pending = null;
  state.busy = true;
  state.replying = reply;
  feedback();
  refresh();
  try {
    await work();
    state.offline = false;
  } catch (error) {
    if (reply) state.computerPaused = true;
    if (error.status === 409) state.conflict = true;
    if (error.status === 404 && state.game) {
      state.offline = true;
      feedback("棋谱库中找不到该对局。可以导出当前窗口的缓存，再导入为新棋局。", true);
    } else if (!(error instanceof ApiError) || error.status === 503) {
      state.offline = true;
      feedback("服务暂不可用，已保留当前棋局。重新连接后可继续。", true);
    } else {
      feedback(error.message, true);
    }
  } finally {
    state.busy = false;
    state.replying = false;
    refresh();
  }
}

function gameRequest(action, fields = {}) {
  return {action, id: state.game.id, revision: state.game.revision, ...fields};
}

function perform(action, fields) {
  const isReply = action === "reply";
  if (!(isReply ? computerCanReply() : canAct())) return;
  stopPlayback();
  void transact(async () => {
    let request = gameRequest(action, fields);
    if (action === "move") request.deferReply = true;
    if (isReply && state.game.options.engine === "bailian") request.bailian = bailianSettings.credentials();
    const result = await api(request);
    if (action === "hint") {
      state.hint = result.hint;
      if (state.hint) {
        reveal(pointIndex(state.hint));
        const line = result.variation.length > 1
          ? "。参考顺序 " + result.variation.map(coordinate).join(" → ") : "";
        el("coach").textContent = colorName(state.cursor % 2 + 1) + "建议 " +
          coordinate(state.hint) + " · " + result.explanation + line;
      }
    } else {
      const {computer, ...game} = result;
      accept(game, isReply ? "computer" : action === "move" ? "player" : null, computer);
    }
  }, {reply: isReply});
}

function stopPlayback() {
  clearInterval(state.timer);
  state.timer = null;
}

function review(step) {
  stopPlayback();
  state.pending = null;
  state.reviewing = true;
  state.cursor = Math.max(0, Math.min(state.game.moves.length, step));
  state.hint = null;
  refresh();
  if (state.cursor) reveal(pointIndex(state.game.moves[state.cursor - 1]));
}

function autoplay() {
  if (state.timer) stopPlayback();
  else {
    review(state.cursor === state.game.moves.length ? 0 : state.cursor);
    state.timer = setInterval(() => {
      state.cursor++;
      state.placement = {index: pointIndex(state.game.moves[state.cursor - 1]),
        color: state.cursor % 2 ? 1 : 2, actor: "replay"};
      if (state.cursor === state.game.moves.length) stopPlayback();
      render();
    }, 550 / Number(el("speed").value));
  }
  render();
}

function loadGame(payload) {
  stopPlayback();
  return transact(async () => {
    accept(await api(payload));
    setView("game", state.view !== "game");
  });
}

async function showRecent() {
  el("resume").hidden = true;
  try {
    const {game} = await api({action: "recent"});
    if (!game || state.view !== "opening") return;
    el("recent-title").textContent = game.title;
    el("recent-count").textContent = game.count + " 手";
    el("resume").onclick = () => loadGame({action: "open", id: game.id});
    el("resume").hidden = false;
  } catch {
    // The optional shortcut must never block starting or restoring a game.
  }
}

function openLibrary() {
  setView("library");
  void transact(libraryView.load);
}

function updateOptions() {
  const local = form.elements.mode.value === "local";
  const cloud = !local && form.elements.engine.value === "bailian";
  el("human-field").hidden = local;
  el("level-field").hidden = local;
  el("level-label").textContent = cloud ? "本地搜索难度" : "电脑难度";
  el("engine-field").hidden = local;
  form.elements.engine.disabled = local;
  el("cloud-opening").hidden = !cloud;
  el("engine-help").textContent = "";
  if (cloud) {
    el("engine-help").textContent = bailianSettings.credentials()
      ? "当前模型 " + bailianSettings.model + "，异常时由本地引擎接续。"
      : "填写 API Key 后启用百炼。未配置时由本地引擎落子。";
  }
  el("rule-help").textContent = {
    freestyle: "任一方向连成五子或更多即获胜。",
    exact5: "任一方向恰好五连获胜，长连可以落子。",
    black_forbidden: "黑方长连先判负；恰好五连优先于三三和四四。白方五连或长连获胜。",
  }[form.elements.rule.value];
}

function buildBoard() {
  for (let index = 0; index < SIZE; index++) {
    const x = document.createElement("span");
    const y = document.createElement("span");
    x.textContent = COLS[index];
    y.textContent = index + 1;
    document.querySelector(".horizontal-axis").append(x);
    document.querySelector(".vertical-axis").append(y);
  }
  for (let index = 0; index < SIZE * SIZE; index++) {
    const cell = document.createElement("button");
    cell.type = "button";
    cell.className = "cell";
    cell.dataset.index = index;
    cell.tabIndex = index === state.focus ? 0 : -1;
    const row = Math.floor(index / SIZE);
    const col = index % SIZE;
    cell.classList.toggle("star", (row === 7 && col === 7) || ([3, 11].includes(row) && [3, 11].includes(col)));
    cells.push(cell);
    board.append(cell);
  }
}

board.addEventListener("focusin", (event) => {
  if (!event.target.matches(".cell")) return;
  cells[state.focus].tabIndex = -1;
  state.focus = Number(event.target.dataset.index);
  cells[state.focus].tabIndex = 0;
});
board.addEventListener("keydown", (event) => {
  const delta = {ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1]}[event.key];
  if (!delta) return;
  event.preventDefault();
  const bound = (value) => Math.max(0, Math.min(SIZE - 1, value));
  const row = bound(Math.floor(state.focus / SIZE) + delta[0]);
  const col = bound(state.focus % SIZE + delta[1]);
  cells[row * SIZE + col].focus();
});
board.addEventListener("click", (event) => {
  const cell = event.target.closest(".cell");
  if (!cell || cell.getAttribute("aria-disabled") !== "false") return;
  const index = Number(cell.dataset.index);
  const point = [Math.floor(index / SIZE), index % SIZE];
  if (el("confirm-move").checked && (!state.pending || pointIndex(state.pending) !== index)) {
    state.pending = point;
    state.hint = null;
    renderGame();
    return;
  }
  perform("move", {point});
});

el("show-opening").addEventListener("click", () => setView("opening"));
el("show-game").addEventListener("click", () => setView("game"));
el("show-library").addEventListener("click", openLibrary);
for (const id of ["configure-bailian", "configure-opening"]) {
  el(id).addEventListener("click", () => {
    stopPlayback();
    bailianSettings.show();
    refresh();
  });
}
el("bailian-dialog").addEventListener("close", () => {
  updateOptions();
  refresh();
});
el("toggle-sound").addEventListener("click", () => {
  playEffects.toggle();
  render();
});
el("retry").addEventListener("click", () => {
  if (state.view === "game" && state.game) void loadGame(gameRequest("open"));
  else void transact(state.view === "library" ? libraryView.load : () => api());
});
el("load-latest").addEventListener("click", () => loadGame(gameRequest("open")));
el("save-copy").addEventListener("click", () => loadGame(gameRequest("fork", {record: state.game})));
el("undo").addEventListener("click", () => perform("undo"));
el("hint").addEventListener("click", () => perform("hint", {step: state.cursor}));
el("reply").addEventListener("click", () => perform("reply"));
el("first").addEventListener("click", () => review(0));
el("previous").addEventListener("click", () => review(state.cursor - 1));
el("next").addEventListener("click", () => review(state.cursor + 1));
el("last").addEventListener("click", () => review(state.game.moves.length));
el("autoplay").addEventListener("click", autoplay);
el("timeline").addEventListener("input", (event) => review(Number(event.target.value)));
el("speed").addEventListener("change", (event) => {
  preferences.write("speed", event.target.value);
  if (state.timer) {
    stopPlayback();
    autoplay();
  }
});
el("return-live").addEventListener("click", () => {
  stopPlayback();
  state.hint = null;
  state.reviewing = false;
  state.cursor = state.game.moves.length;
  refresh();
  if (state.cursor) reveal(pointIndex(state.game.moves[state.cursor - 1]));
  cells[state.focus].focus({preventScroll: true});
});
el("move-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-step]");
  if (button) review(Number(button.dataset.step));
});
el("show-numbers").addEventListener("change", (event) => {
  preferences.write("numbers", event.target.checked);
  renderBoard();
});
el("confirm-move").addEventListener("change", (event) => {
  preferences.write("confirm", event.target.checked);
  state.pending = null;
  renderGame();
});
el("zoom-board").addEventListener("change", (event) => {
  document.querySelector(".board-frame").classList.toggle("zoomed", event.target.checked);
  const view = document.querySelector(".board-scroll");
  view.scrollLeft = (view.scrollWidth - view.clientWidth) / 2;
});
function rematch(swap) {
  const options = {...state.game.options};
  if (swap) options.human = 3 - options.human;
  void loadGame({action: "create", options, deferReply: true});
}
el("rematch").addEventListener("click", () => rematch(false));
el("swap").addEventListener("click", () => rematch(true));
form.addEventListener("change", updateOptions);
form.addEventListener("submit", (event) => {
  event.preventDefault();
  const options = Object.fromEntries(new FormData(form));
  options.human = Number(options.human);
  const {title, ...settings} = options;
  preferences.write("opening", settings);
  void loadGame({action: "create", options: settings, title, deferReply: true});
});
el("fork-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const fields = {step: state.cursor};
  if (state.game.archived) fields.options = {...state.game.options, rule: event.target.elements.rule.value};
  void loadGame(gameRequest("fork", fields));
});
el("open-file").addEventListener("click", () => el("record-file").click());
el("record-file").addEventListener("change", (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file || state.busy) return;
  void transact(async () => {
    if (file.size > 24 * 1024) throw new ApiError("文件太大，棋谱上限为 24 KB。", 422);
    const text = (await file.text()).trim();
    const payload = {action: "import", title: file.name.replace(/\.(txt|json)$/i, "")};
    if (file.name.toLowerCase().endsWith(".txt")) payload.text = text;
    else {
      try {
        payload.record = JSON.parse(text);
      } catch {
        throw new ApiError("文件不是有效的 JSON 棋谱。", 422);
      }
      if (!Array.isArray(payload.record?.moves)) throw new ApiError("棋谱缺少落子记录。", 422);
      if (typeof payload.record.title === "string") payload.title = payload.record.title;
    }
    accept(await api(payload));
    setView("game");
  });
});
el("migrate").addEventListener("click", () => {
  const record = tabStorage.previous();
  if (!record) return;
  void transact(async () => {
    accept(await api({action: "migrate", record, title: "2.0 浏览器存档"}));
    tabStorage.markMigrated();
    setView("game");
  });
});
el("save-file").addEventListener("click", () => {
  const {version, options, moves, source, title, id, reason, winner, favorite} = state.game;
  const data = new Blob([JSON.stringify({version, options, moves, source, title, id, reason, winner, favorite}, null, 2)],
    {type: "application/json"});
  const link = document.createElement("a");
  const url = URL.createObjectURL(data);
  link.href = url;
  link.download = "gobang-" + id.slice(0, 8) + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

function setTheme(dark) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  el("theme").setAttribute("aria-pressed", String(dark));
  el("theme").querySelector("use").setAttribute("href", dark ? "#sun" : "#moon");
  document.querySelector('meta[name="theme-color"]').content = dark ? "#14201f" : "#f6f4ed";
}
el("theme").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme !== "dark";
  preferences.write("dark", dark);
  setTheme(dark);
});
el("help-button").addEventListener("click", () => {
  stopPlayback();
  el("help-dialog").showModal();
  refresh();
});
el("help-dialog").addEventListener("close", refresh);
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || document.querySelector("dialog[open]") || state.view !== "game" || state.busy) return;
  if (state.pending) {
    state.pending = null;
    renderGame();
  } else if (state.reviewing && !state.game.archived) el("return-live").click();
});

setTheme(preferences.read("dark", false) === true);
el("confirm-move").checked = preferences.read("confirm", false) === true;
el("show-numbers").checked = preferences.read("numbers", false) === true;
el("speed").value = preferences.read("speed", "1");
if (!el("speed").value) el("speed").value = "1";
const savedOptions = preferences.read("opening", {});
for (const name of ["mode", "level", "human", "engine", "rule"]) {
  const field = form.elements[name];
  const value = String(savedOptions[name]);
  const choices = field.options || field;
  if ([...choices].some((item) => item.value === value)) field.value = value;
}
buildBoard();
updateOptions();
if (state.game) {
  state.cursor = state.game.moves.length;
  state.reviewing = state.game.archived;
  setView("game", false);
  void loadGame(gameRequest("open"));
} else {
  void showRecent();
  render();
}
