"use strict";

const TYPES = {
  new_building: { label: "신축 의심", status: "status-error" },
  expansion: { label: "증축 의심", status: "status-warning" },
};

const COLORS = { detected: "#f87171", ledger: "#60a5fa" };

const state = { suspects: [], ledger: new Map(), filter: "all", query: "", selectedId: null };
const layers = { ledger: new Map(), suspects: new Map() };
let map;

const $ = (selector) => document.querySelector(selector);

// 데이터 값은 textContent로만 넣는다.
function el(tag, props = {}, children = []) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

const formatArea = (value) =>
  value == null ? "-" : `${value.toLocaleString("ko-KR", { maximumFractionDigits: 1 })}㎡`;

function typeChip(type) {
  const info = TYPES[type];
  return el("span", { className: `status ${info.status}`, textContent: info.label });
}

async function loadGeoJSON(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
}

function ledgerStyle(selected) {
  return {
    color: COLORS.ledger,
    weight: selected ? 4 : 2,
    dashArray: "6 6",
    fillOpacity: selected ? 0.1 : 0.15,
  };
}

function suspectStyle(selected) {
  return { color: COLORS.detected, weight: selected ? 4 : 2, fillOpacity: selected ? 0.25 : 0.2 };
}

function initMap(ledgerData) {
  map = L.map("map");
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);

  // 대장 윤곽은 추출 윤곽 위에 그리되, 클릭은 아래로 통과시킨다.
  map.createPane("ledger").style.zIndex = 450;
  map.getPane("ledger").style.pointerEvents = "none";

  for (const f of ledgerData.features) {
    const layer = L.geoJSON(f, { pane: "ledger", interactive: false, style: ledgerStyle(false) });
    layers.ledger.set(f.properties.id, layer.addTo(map));
  }

  for (const f of state.suspects) {
    const layer = L.geoJSON(f, { style: suspectStyle(false) });
    layer.on("click", () => select(f.properties.id));
    layers.suspects.set(f.properties.id, layer);
  }

  const legend = L.control({ position: "bottomleft" });
  legend.onAdd = () =>
    el("div", { className: "legend" }, [
      el("div", {}, [el("span", { className: "swatch" }), "추출 윤곽"]),
      el("div", {}, [el("span", { className: "swatch swatch-ledger" }), "대장 윤곽"]),
    ]);
  legend.addTo(map);

  const all = L.featureGroup([...layers.ledger.values(), ...layers.suspects.values()]);
  map.fitBounds(all.getBounds(), { padding: [24, 24] });
}

// 검색 대상: ID, 유형, 대장 ID, 주소, 용도. 띄어 쓴 단어는 모두 들어 있어야 한다.
function matchesQuery(feature) {
  const p = feature.properties;
  const ledger = state.ledger.get(p.ledger_id);
  const text = [p.id, p.id.replace("-", ""), TYPES[p.type].label, p.ledger_id, ledger?.address, ledger?.use]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return state.query.toLowerCase().split(/\s+/).every((word) => text.includes(word));
}

const ofType = (type) => (f) => type === "all" || f.properties.type === type;

const visibleSuspects = () => state.suspects.filter((f) => ofType(state.filter)(f) && matchesQuery(f));

function scoreMeter(score) {
  const fill = el("span", { className: "meter-fill" });
  fill.style.width = `${score * 100}%`;
  const meter = el("span", { className: "meter" }, [fill]);
  meter.setAttribute("aria-hidden", "true");
  return meter;
}

function renderList() {
  const items = visibleSuspects();
  $("#count").textContent = `${items.length}건`;
  const found = state.suspects.filter(matchesQuery);
  for (const button of document.querySelectorAll("[data-filter]")) {
    button.querySelector(".chip-count").textContent = found.filter(ofType(button.dataset.filter)).length;
  }
  $("#message").hidden = items.length > 0;
  $("#message").textContent = "해당하는 의심 지점이 없어요.";

  $("#list").replaceChildren(
    ...items.map((f) => {
      const p = f.properties;
      const row = el("button", { type: "button", className: "row" }, [
        el("span", { className: "row-id", textContent: p.id }),
        typeChip(p.type),
        scoreMeter(p.score),
        el("span", { className: "row-score", textContent: p.score.toFixed(2), title: "점수" }),
      ]);
      row.dataset.id = p.id;
      row.setAttribute("aria-current", String(p.id === state.selectedId));
      row.addEventListener("click", () => select(p.id));
      return el("li", {}, [row]);
    })
  );

  const visible = new Set(items.map((f) => f.properties.id));
  for (const [id, layer] of layers.suspects) {
    if (visible.has(id)) layer.addTo(map);
    else layer.remove();
  }
}

function facts(entries) {
  return el(
    "dl",
    { className: "facts" },
    entries.flatMap(([term, value]) => [
      el("dt", { textContent: term }),
      el("dd", { textContent: value }),
    ])
  );
}

function areaBar(label, value, max, className) {
  const bar = el("div", { className: `bar ${className}` });
  bar.style.width = `${((value ?? 0) / max) * 100}%`;
  return el("div", { className: "bar-row" }, [
    el("div", { className: "bar-label" }, [
      el("span", { textContent: label }),
      el("span", { textContent: value == null ? "대장 없음" : formatArea(value) }),
    ]),
    el("div", { className: "bar-track" }, value == null ? [] : [bar]),
  ]);
}

function renderDetail(feature) {
  const detail = $("#detail");
  detail.hidden = !feature;
  if (!feature) return detail.replaceChildren();

  const p = feature.properties;
  const ledger = p.ledger_id ? state.ledger.get(p.ledger_id) : null;
  const max = Math.max(p.detected_area, p.ledger_area ?? 0);

  const close = el("button", { type: "button", className: "button-ghost", textContent: "닫기" });
  close.addEventListener("click", () => select(null));

  const comparison = [["점수", p.score.toFixed(2)]];
  if (p.area_ratio != null) {
    comparison.push(
      ["면적 비율", `${p.area_ratio.toFixed(2)}배`],
      ["면적 차이", `+${formatArea(p.detected_area - p.ledger_area)}`]
    );
  }

  detail.replaceChildren(
    el("div", { className: "detail-head" }, [el("h3", { textContent: p.id }), close]),
    typeChip(p.type),
    facts(comparison),
    el("h4", { textContent: "면적 비교" }),
    areaBar("추출 면적", p.detected_area, max, "bar-detected"),
    areaBar("대장 면적", p.ledger_area, max, "bar-ledger"),
    el("h4", { textContent: "대장 정보" }),
    ledger
      ? facts([
          ["대장 ID", ledger.id],
          ["주소", ledger.address ?? "-"],
          ["용도", ledger.use ?? "-"],
          ["연면적", formatArea(ledger.gross_floor_area)],
          ["사용승인일", ledger.approval_date ?? "-"],
        ])
      : el("p", { className: "note", textContent: "겹치는 대장 건물이 없어요." })
  );
  detail.scrollTop = 0;
}

function focusMap(feature) {
  const p = feature.properties;
  const group = [layers.suspects.get(p.id), layers.ledger.get(p.ledger_id)].filter(Boolean);
  const bounds = L.featureGroup(group).getBounds();
  // 넓은 화면에서는 상세 카드가 가리는 오른쪽 영역을 비워 둔다.
  const detail = $("#detail");
  const overlaid = getComputedStyle(detail).position === "absolute";
  map.fitBounds(bounds, {
    paddingTopLeft: [48, 48],
    paddingBottomRight: [overlaid ? detail.offsetWidth + 64 : 48, 48],
    maxZoom: 19,
  });
}

function select(id) {
  state.selectedId = id;
  const feature = state.suspects.find((f) => f.properties.id === id);

  for (const row of document.querySelectorAll(".row")) {
    const current = row.dataset.id === id;
    row.setAttribute("aria-current", String(current));
    if (current) row.scrollIntoView({ block: "nearest" });
  }
  for (const [key, layer] of layers.suspects) layer.setStyle(suspectStyle(key === id));
  for (const [key, layer] of layers.ledger) {
    layer.setStyle(ledgerStyle(key === feature?.properties.ledger_id));
  }

  renderDetail(feature);
  if (!feature) return;
  if (window.matchMedia("(max-width: 860px)").matches) {
    $(".map-wrap").scrollIntoView({ block: "start" });
  }
  focusMap(feature);
}

function bindFilters() {
  const buttons = document.querySelectorAll("[data-filter]");
  for (const button of buttons) {
    button.append(el("span", { className: "chip-count" }));
    button.addEventListener("click", () => {
      state.filter = button.dataset.filter;
      for (const b of buttons) b.setAttribute("aria-pressed", String(b === button));
      applyFilters();
    });
  }
}

// 목록을 다시 그리고, 선택한 항목이 목록에서 빠지면 상세를 닫는다.
function applyFilters() {
  renderList();
  const stillVisible = visibleSuspects().some((f) => f.properties.id === state.selectedId);
  if (!stillVisible) select(null);
}

function bindSearch() {
  const input = $("#search");
  input.addEventListener("input", () => {
    state.query = input.value.trim();
    applyFilters();
  });
  // Enter를 누르면 첫 번째 결과를 연다.
  input.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.isComposing) return;
    const first = visibleSuspects()[0];
    if (!state.query || !first) return;
    input.blur();
    select(first.properties.id);
  });
  // 새로고침 뒤 브라우저가 입력값을 되살린 경우
  state.query = input.value.trim();
}

async function main() {
  try {
    if (!window.L) throw new Error("Leaflet을 불러오지 못했습니다.");
    const [ledgerData, suspectData] = await Promise.all([
      loadGeoJSON("data/ledger_buildings.geojson"),
      loadGeoJSON("data/suspects.geojson"),
    ]);
    state.suspects = suspectData.features.sort((a, b) => b.properties.score - a.properties.score);
    for (const f of ledgerData.features) state.ledger.set(f.properties.id, f.properties);
    $("#mock-badge").hidden = !suspectData.mock;

    initMap(ledgerData);
    bindFilters();
    bindSearch();
    renderList();
  } catch (error) {
    console.error(error);
    const message = $("#message");
    message.hidden = false;
    message.classList.add("is-error");
    message.textContent =
      "데이터를 불러오지 못했어요. README의 실행 방법대로 로컬 서버에서 열었는지 확인해 주세요.";
  }
}

main();
