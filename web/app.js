const state = {
  items: [],
  query: "",
  tags: [],
  limit: 10,
  tagQuery: "",
  sort: "score",
  searchResults: [],
  searchStatus: "idle",
  searchError: "",
};

let searchTimer = null;
let searchController = null;
let lastSearch = "";
let toastTimer = null;

const els = {
  generated: document.getElementById("generated"),
  count: document.getElementById("count"),
  search: document.getElementById("search"),
  limit: document.getElementById("limit"),
  tagSearch: document.getElementById("tag-search"),
  sort: document.getElementById("sort"),
  refresh: document.getElementById("refresh"),
  message: document.getElementById("message"),
  ranking: document.getElementById("ranking"),
  topics: document.getElementById("topics"),
  topicFilter: document.querySelector(".topic-filter"),
  toast: document.getElementById("toast"),
};

function formatStars(value) {
  const number = Number(value || 0);
  if (!Number.isFinite(number)) return "0";
  return new Intl.NumberFormat("en", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(number);
}

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function httpUrl(value) {
  if (!value) return null;
  try {
    const url = new URL(value, window.location.origin);
    return url.protocol === "http:" || url.protocol === "https:"
      ? url.href
      : null;
  } catch (error) {
    return null;
  }
}

function setMessage(text, error = false) {
  els.message.textContent = text;
  els.message.classList.toggle("error", error);
}

function toast(text) {
  els.toast.textContent = text;
  els.toast.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    els.toast.classList.remove("visible");
  }, 1600);
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch (error) {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.className = "copy-helper";
    document.body.append(textarea);
    textarea.select();
    document.execCommand("copy");
    textarea.remove();
  }
  toast("已复制 GitHub 链接");
}

function isSearchMode() {
  return state.query.trim().length >= 2;
}

function tag(text, variant = "") {
  const span = document.createElement("span");
  span.className = variant ? `tag ${variant}` : "tag";
  span.textContent = text;
  return span;
}

function topicFrequency() {
  const counts = new Map();
  for (const item of state.items) {
    for (const topic of Array.isArray(item.topics) ? item.topics : []) {
      counts.set(topic, (counts.get(topic) || 0) + 1);
    }
  }
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, 30);
}

function saveSettings() {
  try {
    localStorage.setItem(
      "repodigest.settings",
      JSON.stringify({ tags: state.tags, limit: state.limit }),
    );
  } catch (error) {
    // localStorage may be unavailable in private contexts.
  }
}

function loadSettings() {
  try {
    const raw = localStorage.getItem("repodigest.settings");
    if (!raw) return;
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed.tags)) {
      state.tags = parsed.tags.filter((tag) => typeof tag === "string");
    }
    if (Number.isFinite(parsed.limit)) {
      state.limit = Math.max(1, Math.min(50, Number(parsed.limit)));
    }
  } catch (error) {
    // Ignore malformed local settings.
  }
}

function toggleTag(topic) {
  state.tags = state.tags.includes(topic)
    ? state.tags.filter((tag) => tag !== topic)
    : [...state.tags, topic];
  saveSettings();
  populateTopics();
  render();
}

function populateTopics() {
  const query = state.tagQuery.trim().toLowerCase();
  const allTopics = topicFrequency();
  const topics = allTopics.filter(([topic]) => !query || topic.includes(query));
  state.tags = state.tags.filter((tag) => allTopics.some(([topic]) => topic === tag));

  els.topics.replaceChildren();

  const all = document.createElement("button");
  all.type = "button";
  all.className = state.tags.length ? "topic-chip" : "topic-chip active";
  all.textContent = "全部";
  all.addEventListener("click", () => {
    state.tags = [];
    saveSettings();
    populateTopics();
    render();
  });
  els.topics.append(all);

  for (const [topic] of topics) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = state.tags.includes(topic)
      ? "topic-chip active"
      : "topic-chip";
    button.textContent = `#${topic}`;
    button.addEventListener("click", () => toggleTag(topic));
    els.topics.append(button);
  }

  if (!topics.length) {
    const empty = document.createElement("span");
    empty.className = "topic-empty";
    empty.textContent = "没有匹配的 GitHub 标签";
    els.topics.append(empty);
  }
}

function curatedItems() {
  return state.items
    .filter((item) => {
      if (!state.tags.length) return true;
      const topics = Array.isArray(item.topics) ? item.topics : [];
      return state.tags.some((tag) => topics.includes(tag));
    })
    .sort((a, b) => {
      if (state.sort === "stars") {
        return Number(b.stars || 0) - Number(a.stars || 0);
      }
      if (state.sort === "name") {
        return String(a.full_name || "").localeCompare(String(b.full_name || ""));
      }
      return Number(b.score || 0) - Number(a.score || 0);
    })
    .slice(0, state.limit);
}

function searchItems() {
  return [...state.searchResults].sort((a, b) => {
    if (state.sort === "name") {
      return String(a.full_name || "").localeCompare(String(b.full_name || ""));
    }
    return Number(b.stars || 0) - Number(a.stars || 0);
  });
}

function makeLink(text, href, className = "") {
  const link = document.createElement("a");
  link.href = httpUrl(href) || "#";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = text;
  if (className) link.className = className;
  return link;
}

function metaTags(item) {
  const wrap = document.createElement("div");
  wrap.className = "row-tags";
  wrap.append(
    tag(`★ ${formatStars(item.stars)}`),
    tag(`Fork ${formatStars(item.forks)}`),
  );
  if (item.language) wrap.append(tag(item.language));
  if (item.license_spdx) wrap.append(tag(item.license_spdx));
  if (item.ai_status === "ok") {
    wrap.append(tag("AI", "ai"));
  } else if (item.ai_status === "fallback") {
    wrap.append(tag("规则回退", "muted"));
  }
  return wrap;
}

function projectTopics(item) {
  const wrap = document.createElement("div");
  wrap.className = "row-topics";
  for (const topic of (Array.isArray(item.topics) ? item.topics : []).slice(0, 8)) {
    wrap.append(tag(`#${topic}`, "topic"));
  }
  return wrap;
}

function row(item, rank) {
  const tr = document.createElement("tr");
  tr.title = "双击复制该项目的 GitHub 链接";
  tr.addEventListener("dblclick", (event) => {
    event.preventDefault();
    copyText(item.html_url || item.id || "");
  });

  const rankCell = document.createElement("td");
  rankCell.className = "rank-cell";
  rankCell.textContent = `#${rank}`;

  const nameCell = document.createElement("td");
  nameCell.className = "name-cell";
  const name = makeLink(
    item.full_name || item.id || "unknown",
    item.display_url || item.html_url,
    "repo",
  );
  name.addEventListener("click", (event) => {
    if (event.detail > 1) event.preventDefault();
  });
  nameCell.append(name, metaTags(item));

  const introCell = document.createElement("td");
  introCell.className = "intro-cell";
  const description = document.createElement("p");
  description.className = "project-description";
  description.textContent = item.description || item.summary_original || "暂无简介";
  introCell.append(description);

  if (
    item.summary_original
    && item.description
    && item.summary_original.trim() !== item.description.trim()
  ) {
    const summary = document.createElement("p");
    summary.className = "project-summary";
    summary.textContent = item.summary_original;
    introCell.append(summary);
  }

  introCell.append(projectTopics(item));

  const footer = document.createElement("div");
  footer.className = "row-foot";
  if (item.pushed_at) {
    const pushed = document.createElement("span");
    pushed.textContent = `pushed ${formatDate(item.pushed_at)}`;
    footer.append(pushed);
  }
  const homepageUrl = httpUrl(item.homepage);
  if (homepageUrl) {
    const homepage = document.createElement("a");
    homepage.href = homepageUrl;
    homepage.target = "_blank";
    homepage.rel = "noopener noreferrer";
    homepage.textContent = "项目主页";
    footer.append(homepage);
  }
  introCell.append(footer);

  tr.append(rankCell, nameCell, introCell);
  return tr;
}

function rankingTable(items) {
  const table = document.createElement("table");
  table.className = "ranking-table";

  const thead = document.createElement("thead");
  const headRow = document.createElement("tr");
  for (const label of ["排名", "项目名称", "项目简介与功能"]) {
    const th = document.createElement("th");
    th.textContent = label;
    headRow.append(th);
  }
  thead.append(headRow);

  const tbody = document.createElement("tbody");
  items.forEach((item, index) => {
    tbody.append(row(item, index + 1));
  });

  table.append(thead, tbody);
  return table;
}

function render() {
  const searching = isSearchMode();
  els.limit.disabled = searching;
  els.tagSearch.disabled = searching;
  els.topicFilter.hidden = searching;

  const items = searching ? searchItems() : curatedItems();
  els.ranking.replaceChildren();

  if (searching) {
    els.count.textContent = state.searchStatus === "ok"
      ? `GitHub 搜索 · ${state.searchResults.length} 个结果`
      : "GitHub 全站搜索";
    if (state.searchStatus === "loading") {
      setMessage("正在搜索 GitHub 全站…");
      return;
    }
    if (state.searchStatus === "error") {
      setMessage(`搜索失败：${state.searchError}`, true);
      return;
    }
    setMessage(`搜索范围：GitHub 全站 · 关键词 “${state.query.trim()}”`);
  } else {
    els.count.textContent = `${items.length} / ${state.items.length} 个精选`;
    if (!state.items.length) {
      setMessage("还没有快照。先运行一次 digest。");
      return;
    }
    setMessage(
      state.tags.length
        ? `按 GitHub 标签筛选：${state.tags.map((tag) => `#${tag}`).join(" ")}`
        : "最近一次抓取的精选快照",
    );
  }

  if (!items.length) {
    setMessage(searching ? "GitHub 没有返回匹配项目。" : "没有符合筛选条件的项目。");
    return;
  }
  els.ranking.append(rankingTable(items));
}

async function runSearch() {
  const query = state.query.trim();
  if (query.length < 2) {
    searchController?.abort();
    state.searchResults = [];
    state.searchStatus = "idle";
    state.searchError = "";
    lastSearch = "";
    render();
    return;
  }

  if (query === lastSearch && state.searchStatus === "ok") {
    render();
    return;
  }

  searchController?.abort();
  searchController = new AbortController();
  state.searchStatus = "loading";
  state.searchError = "";
  render();

  try {
    const response = await fetch(
      `/api/search?q=${encodeURIComponent(query)}&limit=12`,
      { cache: "no-store", signal: searchController.signal },
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    state.searchResults = Array.isArray(data.items) ? data.items : [];
    state.searchStatus = "ok";
    lastSearch = query;
  } catch (error) {
    if (error.name === "AbortError") return;
    state.searchStatus = "error";
    state.searchError = error.message;
    state.searchResults = [];
  }
  render();
}

async function load() {
  setMessage("加载中…");
  try {
    const response = await fetch("/api/projects", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    state.items = Array.isArray(data.items) ? data.items : [];
    loadSettings();
    state.limit = Math.max(1, Math.min(state.limit, state.items.length || 1));
    els.limit.max = String(Math.max(1, state.items.length));
    els.limit.value = String(state.limit);
    els.generated.textContent = data.generated_at
      ? `生成于 ${formatDate(data.generated_at)}`
      : "暂无快照";
    populateTopics();
    if (isSearchMode()) {
      await runSearch();
    } else {
      render();
    }
  } catch (error) {
    setMessage(`加载失败：${error.message}`, true);
  }
}

els.search.addEventListener("input", () => {
  state.query = els.search.value;
  clearTimeout(searchTimer);
  if (!isSearchMode()) {
    searchController?.abort();
    state.searchResults = [];
    state.searchStatus = "idle";
    state.searchError = "";
    lastSearch = "";
    render();
    return;
  }
  searchTimer = setTimeout(runSearch, 450);
});

els.limit.addEventListener("input", () => {
  const max = Math.max(1, state.items.length || 1);
  state.limit = Math.max(1, Math.min(max, Number(els.limit.value) || 10));
  saveSettings();
  render();
});

els.tagSearch.addEventListener("input", () => {
  state.tagQuery = els.tagSearch.value;
  populateTopics();
});

els.tagSearch.addEventListener("keydown", (event) => {
  if (event.key !== "Enter") return;
  event.preventDefault();
  const query = state.tagQuery.trim().toLowerCase();
  const match = topicFrequency().find(([topic]) => topic.includes(query));
  if (query && match) {
    state.tagQuery = "";
    els.tagSearch.value = "";
    toggleTag(match[0]);
  }
});

els.sort.addEventListener("change", () => {
  state.sort = els.sort.value;
  render();
});

els.refresh.addEventListener("click", load);
load();
