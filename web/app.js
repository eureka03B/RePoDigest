const state = {
  items: [],
  query: "",
  category: "",
  minStars: 0,
  sort: "score",
};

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

function setMessage(text, error = false) {
  els.message.textContent = text;
  els.message.classList.toggle("error", error);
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

function visibleItems() {
  const query = state.query.trim().toLowerCase();
  return state.items
    .filter((item) => {
      if (state.category && item.category !== state.category) return false;
      if (Number(item.stars || 0) < state.minStars) return false;
      if (!query) return true;
      const haystack = [
        item.full_name,
        item.description,
        item.summary_original,
        item.summary_zh,
        ...(Array.isArray(item.topics) ? item.topics : []),
      ].join(" ").toLowerCase();
      return haystack.includes(query);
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

function card(item) {
  const article = document.createElement("article");
  article.className = "card";

  const head = document.createElement("div");
  head.className = "card-head";

  const link = document.createElement("a");
  link.className = "repo";
  link.href = item.display_url || item.html_url || "#";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = item.full_name || item.id || "unknown";

  const score = document.createElement("span");
  score.className = "score";
  score.textContent = Number(item.score || 0).toFixed(3);
  head.append(link, score);

  const summary = document.createElement("p");
  summary.className = "summary";
  summary.textContent = item.summary_zh
    || item.summary_original
    || item.description
    || "暂无摘要";

  const tags = document.createElement("div");
  tags.className = "tags";
  tags.append(
    tag(item.category || "uncategorized"),
    tag(`★ ${formatStars(item.stars)}`),
    tag(item.language || "unknown"),
  );
  if (item.translated) tags.append(tag("中文", "accent"));
  if (item.ai_status === "ok") {
    tags.append(tag("AI", "ai"));
  } else if (item.ai_status === "fallback") {
    tags.append(tag("规则回退", "muted"));
  }

  const foot = document.createElement("div");
  foot.className = "card-foot";
  foot.textContent = item.pushed_at ? `pushed ${formatDate(item.pushed_at)}` : "";

  article.append(head, summary, tags, foot);
  return article;
}

function render() {
  const items = visibleItems();
  els.grid.replaceChildren();

  if (!items.length) {
    setMessage(
      state.items.length
        ? "没有符合筛选条件的项目。"
        : "还没有快照。先运行一次 digest。",
    );
    return;
  }

  setMessage("");
  for (const item of items) {
    els.grid.append(card(item));
  }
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
    els.count.textContent = `${state.items.length} 个项目`;
    populateCategories();
    render();
  } catch (error) {
    setMessage(`加载失败：${error.message}`, true);
  }
}

els.search.addEventListener("input", () => {
  state.query = els.search.value;
  render();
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
