"use strict";

// Thumbnails are drawn from saved moves. Rendering one never opens a game or starts a CPU turn.
function drawPreview(canvas, moves) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.fillStyle = "#ecc58c";
  ctx.fillRect(0, 0, 168, 168);
  ctx.strokeStyle = "#956a38";
  ctx.beginPath();
  for (let i = 14; i <= 154; i += 10) {
    ctx.moveTo(14, i);
    ctx.lineTo(154, i);
    ctx.moveTo(i, 14);
    ctx.lineTo(i, 154);
  }
  ctx.stroke();
  moves.forEach(([row, col], index) => {
    ctx.beginPath();
    ctx.arc(14 + col * 10, 14 + row * 10, 4.8, 0, Math.PI * 2);
    ctx.fillStyle = index % 2 ? "#fffdf7" : "#17231f";
    ctx.fill();
  });
}

function setupLibrary() {
  const list = el("library-list");
  const search = el("query");
  const filter = el("filter");
  const favorites = el("favorites");
  const dialog = el("rename-dialog");
  const rename = el("rename-form");
  const batch = 24;
  let limit = batch;
  let records = [];
  let editing;

  function describe({options: {mode, engine, level, rule}}) {
    const players = mode === "local" ? "本地双人"
      : engine === "bailian" ? "阿里云百炼" : "人机 · " + levelNames[level];
    return players + " · " + ruleNames[rule];
  }

  function edit(record, changes, focus) {
    if (state.busy) return;
    void transact(async () => {
      try {
        const {id, revision, title, favorite} = record;
        const updated = await api({action: "edit", id, revision, title, favorite, ...changes});
        Object.assign(record, {title: updated.title, revision: updated.revision, favorite: updated.favorite});
        if (state.game?.id === id && state.game.revision === revision) {
          state.game = updated;
          tabStorage.write(updated);
        }
        renderRows();
        (list.querySelector('[data-row="' + CSS.escape(id) + '"] .' + focus) || search).focus({preventScroll: true});
      } catch (error) {
        if (![404, 409].includes(error.status)) throw error;
        await load();
        feedback("另一窗口已更新棋谱，列表已刷新。请核对后重试。", true);
      }
    });
  }

  function createRow(record) {
    const item = el("record-row").content.firstElementChild.cloneNode(true);
    item.dataset.row = record.id;
    drawPreview(item.querySelector("canvas"), record.moves);
    const open = item.querySelector(".open-record");
    open.setAttribute("aria-label", record.title);
    open.querySelector("strong").textContent = record.title;
    open.querySelector(".record-detail").textContent = describe(record) + " · " + record.count + " 手";
    open.querySelector(".record-state").textContent = gameResult(record) + " · " +
      new Date(record.updated).toLocaleString("zh-CN", {dateStyle: "short", timeStyle: "short"});
    open.addEventListener("click", () => loadGame({action: "open", id: record.id}));
    const star = item.querySelector(".favorite");
    star.setAttribute("aria-pressed", String(record.favorite));
    star.title = record.favorite ? "取消收藏" : "收藏";
    star.setAttribute("aria-label", star.title + " " + record.title);
    star.addEventListener("click", () => edit(record, {favorite: !record.favorite}, "favorite"));
    const button = item.querySelector(".rename");
    button.setAttribute("aria-label", "重命名 " + record.title);
    button.addEventListener("click", () => {
      if (state.busy) return;
      editing = record;
      rename.elements.title.value = record.title;
      dialog.showModal();
      rename.elements.title.select();
    });
    return item;
  }

  function renderRows() {
    const query = search.value.trim().toLowerCase();
    const starred = favorites.getAttribute("aria-pressed") === "true";
    const visible = records.filter((record) => {
      const status = record.archived ? "archived" : record.reason ? "done" : "live";
      return (!starred || record.favorite) && (filter.value === "all" || filter.value === status)
        && [record.title, describe(record), gameResult(record)].join(" ").toLowerCase().includes(query);
    });
    el("library-count").textContent = "匹配 " + visible.length + " 局 · 共 " + records.length + " 局";
    el("library-empty").hidden = visible.length > 0;
    el("library-empty").textContent = records.length ? "没有匹配的棋谱，请更换关键词或筛选条件。" : "还没有棋谱。可以开一局，也可以导入 JSON 或旧版 TXT。";
    el("export-all").hidden = !records.length;
    list.replaceChildren(...visible.slice(0, limit).map(createRow));
    el("more").hidden = visible.length <= limit;
  }

  async function load() {
    const {games} = await api();
    records = games;
    renderRows();
  }

  function resetPage() {
    limit = batch;
    renderRows();
  }
  search.addEventListener("input", resetPage);
  filter.addEventListener("change", resetPage);
  favorites.addEventListener("click", () => {
    favorites.setAttribute("aria-pressed", String(favorites.getAttribute("aria-pressed") !== "true"));
    resetPage();
  });
  el("more").addEventListener("click", () => {
    const start = limit;
    limit += batch;
    renderRows();
    list.children[start]?.querySelector(".open-record").focus();
  });
  el("cancel-rename").addEventListener("click", () => dialog.close());
  rename.addEventListener("submit", (event) => {
    event.preventDefault();
    dialog.close();
    edit(editing, {title: rename.elements.title.value.trim()}, "rename");
  });
  return {load};
}
