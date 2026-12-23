// Enlarge figures in a native <dialog>. Without JavaScript the links open the full image.
(function () {
  var box = document.getElementById("lightbox");
  if (!box || typeof box.showModal !== "function") return;
  var img = box.querySelector("img");
  var cap = box.querySelector(".lb-cap");
  document.querySelectorAll("a.zoom").forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault();
      var fig = a.closest("figure");
      var thumb = a.querySelector("img");
      img.src = a.getAttribute("href");
      img.alt = thumb ? thumb.alt : "";
      cap.innerHTML = fig && fig.querySelector("figcaption") ? fig.querySelector("figcaption").innerHTML : "";
      box.showModal();
    });
  });
  box.addEventListener("click", function (e) {
    if (e.target === box) box.close();   // click on the backdrop
  });
})();
