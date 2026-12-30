/* Aplicativos Municipalidad — mejoras progresivas de interfaz.
   Todo el flujo funciona sin JS: esto solo agrega nombre de archivo,
   arrastrar y soltar, copiar al portapapeles y cierre de avisos. */
(function () {
  "use strict";

  // Año en el pie
  var year = document.getElementById("year");
  if (year) year.textContent = String(new Date().getFullYear());

  // Avisos: cierre manual y desaparición automática
  function dismissToast(toast) {
    if (!toast || !toast.isConnected) return;
    toast.classList.add("fade-out");
    window.setTimeout(function () {
      if (toast.isConnected) toast.remove();
    }, 220);
  }

  document.querySelectorAll("[data-autodismiss]").forEach(function (toast) {
    var close = toast.querySelector("[data-dismiss]");
    if (close) {
      close.addEventListener("click", function () {
        dismissToast(toast);
      });
    }
    window.setTimeout(function () {
      dismissToast(toast);
    }, 6000);
  });

  // Zonas de carga: nombre del archivo + arrastrar y soltar
  function humanSize(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }

  document.querySelectorAll("[data-upload]").forEach(function (zone) {
    var input = zone.querySelector('input[type="file"]');
    var label = zone.querySelector("[data-upload-file]");
    var cta = zone.querySelector("[data-upload-cta]");
    if (!input) return;
    var ctaDefault = cta ? cta.textContent : "";

    function showFile() {
      var file = input.files && input.files[0];
      if (file) {
        zone.classList.add("has-file");
        if (cta) cta.textContent = "Hacé clic para cambiar el archivo";
        if (label) {
          label.textContent = file.name + " · " + humanSize(file.size);
          label.hidden = false;
        }
      } else {
        zone.classList.remove("has-file");
        if (cta) cta.textContent = ctaDefault;
        if (label) {
          label.hidden = true;
          label.textContent = "";
        }
      }
    }

    input.addEventListener("change", showFile);

    ["dragenter", "dragover"].forEach(function (name) {
      zone.addEventListener(name, function (event) {
        event.preventDefault();
        zone.classList.add("is-dragging");
      });
    });
    ["dragleave", "dragend", "drop"].forEach(function (name) {
      zone.addEventListener(name, function () {
        zone.classList.remove("is-dragging");
      });
    });
    zone.addEventListener("drop", function (event) {
      event.preventDefault();
      var files = event.dataTransfer && event.dataTransfer.files;
      if (!files || !files.length) return;
      try {
        var dt = new DataTransfer();
        dt.items.add(files[0]);
        input.files = dt.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
      } catch (error) {
        // Si el navegador no permite asignar archivos, el input nativo sigue funcionando.
      }
    });

    showFile();
  });

  // Copiar el contenido de un panel (crudo o PEE)
  document.querySelectorAll("[data-copy]").forEach(function (button) {
    var source = document.getElementById(button.getAttribute("data-copy"));
    if (!source) return;

    button.addEventListener("click", function () {
      var text = source.textContent || "";
      var original = button.textContent;
      var resetTimer;

      function feedback(message, ok) {
        button.textContent = message;
        button.classList.toggle("is-copied", Boolean(ok));
        window.clearTimeout(resetTimer);
        resetTimer = window.setTimeout(function () {
          button.textContent = original;
          button.classList.remove("is-copied");
        }, 2000);
      }

      function fallbackCopy() {
        var area = document.createElement("textarea");
        area.value = text;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.top = "0";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        var ok = false;
        try {
          ok = document.execCommand("copy");
        } catch (error) {
          ok = false;
        }
        area.remove();
        feedback(ok ? "Copiado" : "No se pudo copiar", ok);
      }

      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(
          function () { feedback("Copiado", true); },
          fallbackCopy
        );
      } else {
        fallbackCopy();
      }
    });
  });
})();
