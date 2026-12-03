// Pie: año actual
document.getElementById('year').textContent = new Date().getFullYear();

// Toasts: autodismiss
document.querySelectorAll('[data-autodismiss]').forEach(function (toast) {
  setTimeout(function () {
    toast.classList.add('fade-out');
    setTimeout(function () { toast.remove(); }, 320);
  }, 5000);
});
