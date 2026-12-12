const state = {
  items: [],
  query: "",
  category: "",
  minStars: 0,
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
  category: document.getElementById("category"),
  minStars: document.getElementById("min-stars"),
  sort: document.getElementById("sort"),
  refresh: document.getElementById("refresh"),
  message: document.getElementById("message"),
  grid: document.getElementById("grid"),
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

function populateCategories() {
  const selected = els.category.value;
  const categories = [...new Set(
    state.items.map((item) => item.category).filter(Boolean),
  )].sort((a, b) => a.localeCompare(b));

  els.category.replaceChildren(new Option("全部", ""));
  for (const category of categories) {
    els.category.add(new Option(category, category));
  }
  if (categories.includes(selected)) {
    els.category.value = selected;
  }
}

function curatedItems() {
  return state.items
    .filter((item) => {
      if (state.category && item.category !== state.category) return false;
      if (Number(item.stars || 0) < state.minStars) return false;
      return true;
    })
    .sort((a, b) => {
      if (state.sort === "stars") {
        return Number(b.stars || 0) - Number(a.stars || 0);
      }
      if (state.sort === "name") {
        return String(a.full_name || "").localeCompare(String(b.full_name || ""));
      }
      return Number(b.score || 0) - Number(a.score || 0);
    });
}

function searchItems() {
  return [...state.searchResults].sort((a, b) => {
    if (state.sort === "name") {
      return String(a.full_name || "").localeCompare(String(b.full_name || ""));
    }
    return Number(b.stars || 0) - Number(a.stars || 0);
  });
}

function card(item) {
  const article = document.createElement("article");
  article.className = "card";
  article.title = "双击复制该项目的 GitHub 链接";
  article.addEventListener("dblclick", (event) => {
    event.preventDefault();
    copyText(item.html_url || item.id || "");
  });

  const head = document.createElement("div");
  head.className = "card-head";

  const link = document.createElement("a");
  link.className = "repo";
  link.href = httpUrl(item.display_url || item.html_url) || "#";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = item.full_name || item.id || "unknown";
  link.addEventListener("click", (event) => {
    if (event.detail > 1) event.preventDefault();
  });

  const score = document.createElement("span");
  score.className = "score";
  if (typeof item.score === "number") {
    score.textContent = item.score.toFixed(3);
  } else {
    score.textContent = "GitHub";
  }
  head.append(link, score);

  const descriptionText = (item.description || "").trim();
  const summaryText = (item.summary_zh || item.summary_original || "").trim();
  if (descriptionText) {
    const description = document.createElement("p");
    description.className = "description";
    description.textContent = descriptionText;
    article.append(head, description);
    if (summaryText && summaryText !== descriptionText) {
      const summary = document.createElement("p");
      summary.className = "summary";
      summary.textContent = summaryText;
      article.append(summary);
    }
  } else {
    const summary = document.createElement("p");
    summary.className = "summary";
    summary.textContent = summaryText || "暂无摘要";
    article.append(head, summary);
  }

  const tags = document.createElement("div");
  tags.className = "tags";
  if (item.category === "github-search") {
    tags.append(tag("GitHub 全站搜索", "search"));
  } else if (item.category) {
    tags.append(tag(item.category));
  }
  tags.append(
    tag(`★ ${formatStars(item.stars)}`),
    tag(`Fork ${formatStars(item.forks)}`),
  );
  if (item.language) tags.append(tag(item.language));
  if (item.license_spdx) tags.append(tag(item.license_spdx));
  if (Array.isArray(item.topics)) {
    for (const topic of item.topics.slice(0, 6)) {
      tags.append(tag(`#${topic}`, "topic"));
    }
  }
  if (item.translated) tags.append(tag("中文", "accent"));
  if (item.ai_status === "ok") {
    tags.append(tag("AI", "ai"));
  } else if (item.ai_status === "fallback") {
    tags.append(tag("规则回退", "muted"));
  }

  const foot = document.createElement("div");
  foot.className = "card-foot";
  const pushed = document.createElement("span");
  pushed.textContent = item.pushed_at ? `pushed ${formatDate(item.pushed_at)}` : "";
  foot.append(pushed);

  const homepageUrl = httpUrl(item.homepage);
  if (homepageUrl) {
    const homepage = document.createElement("a");
    homepage.href = homepageUrl;
    homepage.target = "_blank";
    homepage.rel = "noopener noreferrer";
    homepage.textContent = "项目主页";
    homepage.className = "homepage";
    foot.append(homepage);
  }

  article.append(tags, foot);
  return article;
}

function render() {
  const searching = isSearchMode();
  els.category.disabled = searching;
  els.minStars.disabled = searching;

  const items = searching ? searchItems() : curatedItems();
  els.grid.replaceChildren();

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
    els.count.textContent = `${state.items.length} 个精选`;
    if (!state.items.length) {
      setMessage("还没有快照。先运行一次 digest。");
      return;
    }
    setMessage(
      state.category || state.minStars
        ? "按当前类别 / Stars 过滤精选快照"
        : "最近一次抓取的精选快照",
    );
  }

  if (!items.length) {
    setMessage(searching ? "GitHub 没有返回匹配项目。" : "没有符合筛选条件的项目。");
    return;
  }
  for (const item of items) {
    els.grid.append(card(item));
  }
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
    els.generated.textContent = data.generated_at
      ? `生成于 ${formatDate(data.generated_at)}`
      : "暂无快照";
    populateCategories();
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

els.category.addEventListener("change", () => {
  state.category = els.category.value;
  render();
});

els.minStars.addEventListener("input", () => {
  state.minStars = Math.max(0, Number(els.minStars.value) || 0);
  render();
});

els.sort.addEventListener("change", () => {
  state.sort = els.sort.value;
  render();
});

els.refresh.addEventListener("click", load);
load();
