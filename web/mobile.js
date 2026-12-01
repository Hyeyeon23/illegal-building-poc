"use strict";

// mobile.html 전용: 상세 화면에서 이전/다음 의심 지점으로 이동한다. 나머지 동작은 app.js를 쓴다.
(() => {
  const detail = document.querySelector("#detail");
  const buttons = { prev: document.querySelector("#prev"), next: document.querySelector("#next") };

  // 현재 목록(필터 적용)의 순서를 기준으로 한다.
  function current() {
    const rows = [...document.querySelectorAll(".row")];
    const index = rows.findIndex((row) => row.getAttribute("aria-current") === "true");
    return { rows, index };
  }

  function update() {
    const { rows, index } = current();
    buttons.prev.disabled = index <= 0;
    buttons.next.disabled = index < 0 || index >= rows.length - 1;
    document.querySelector("#position").textContent = index < 0 ? "" : `${index + 1} / ${rows.length}`;
  }

  function move(step) {
    const { rows, index } = current();
    rows[index + step]?.click();
  }

  buttons.prev.addEventListener("click", () => move(-1));
  buttons.next.addEventListener("click", () => move(1));
  new MutationObserver(update).observe(detail, { childList: true });
})();
