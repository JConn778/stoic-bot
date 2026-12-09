// Tapping a citation number opens its passage in a dialog, with the quoted
// words highlighted. Without JavaScript the number is a plain link to the
// same passage in the source list under the reply, so nothing is lost.
(function () {
  var dialog = document.getElementById("passage");
  if (!dialog || typeof dialog.showModal !== "function") return;
  var ref = dialog.querySelector("#passage-ref");
  var meta = dialog.querySelector(".dlg-meta");
  var body = dialog.querySelector(".dlg-body");
  var foot = dialog.querySelector(".dlg-foot");
  var opener = null;

  function open(source, trigger) {
    ref.textContent = source.getAttribute("data-ref");
    meta.textContent = source.getAttribute("data-meta");
    var text = source.querySelector(".ptext");
    body.innerHTML = text ? text.innerHTML : "";
    var quoted = source.classList.contains("quoted");
    foot.innerHTML = "";
    var note = document.createElement("span");
    note.textContent = quoted
      ? "Highlighted: the words quoted in the answer, found here verbatim. "
      : "Cited, not quoted: the answer paraphrases this passage. ";
    var link = document.createElement("a");
    link.href = source.getAttribute("data-url");
    link.rel = "noopener";
    link.textContent = "Open the source edition";
    foot.appendChild(note);
    foot.appendChild(link);
    opener = trigger;
    dialog.showModal();
    body.scrollTop = 0;
    var first = body.querySelector("mark");
    if (first && first.scrollIntoView) first.scrollIntoView({ block: "center" });
  }

  document.addEventListener("click", function (event) {
    var a = event.target.closest && event.target.closest("a.cite");
    if (!a) return;
    var source = document.getElementById(a.getAttribute("data-cite"));
    if (!source) return;
    event.preventDefault();
    open(source, a);
  });
  dialog.querySelector(".dlg-close").addEventListener("click", function () { dialog.close(); });
  dialog.addEventListener("click", function (event) {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", function () {
    if (opener) opener.focus();
  });
})();
