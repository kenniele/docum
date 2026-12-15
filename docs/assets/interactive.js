const demo = document.querySelector("[data-demo]");
if (demo) {
  const cases = [
    ["Новая форма", "true/snapshot/7", "Версия 7 ещё действует. Связи с сервисом нет."],
    ["Обычная форма", "false/default/0", "Срок снимка истёк. Микросервис применяет резерв."],
    ["Обычная форма", "false/snapshot/8", "Связь восстановлена. В версии 8 оператор выключил флаг."]
  ];
  const buttons = demo.querySelectorAll("button");
  buttons.forEach((button, index) => button.addEventListener("click", () => {
    buttons.forEach(b => b.setAttribute("aria-pressed", String(b === button)));
    demo.querySelectorAll(".decision > *").forEach((el, i) => el.textContent = cases[index][i]);
  }));
  document.querySelectorAll(".directory a").forEach(a => {
    const summary = document.createElement("span");
    summary.textContent = a.lastChild.textContent;
    a.lastChild.replaceWith(summary);
  });
}
document.querySelectorAll("article img[src$='.svg']").forEach(img => {
  const open = document.createElement("button");
  open.className = "diagram";
  open.setAttribute("aria-label", "Увеличить. " + img.alt);
  img.replaceWith(open);
  open.append(img);
  const dialog = document.createElement("dialog");
  dialog.setAttribute("aria-label", img.alt);
  const close = document.createElement("button");
  close.textContent = "Вернуться к разделу";
  const zoom = document.createElement("div");
  zoom.className = "zoom";
  zoom.append(img.cloneNode());
  dialog.append(close, zoom);
  document.body.append(dialog);
  open.onclick = () => dialog.showModal();
  close.onclick = () => dialog.close();
  dialog.onclose = () => open.focus({preventScroll: true});
});
