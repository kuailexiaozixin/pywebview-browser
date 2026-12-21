(function () {
  document.documentElement.setAttribute('data-pwb-ext', '1');
  if (window.top !== window) return;
  function add() {
    if (document.getElementById('pwb-demo-ext')) return;
    var b = document.createElement('div');
    b.id = 'pwb-demo-ext';
    b.textContent = 'Demo Ext active';
    b.style.cssText = 'position:fixed;right:14px;bottom:14px;z-index:2147483645;padding:6px 12px;' +
      'border-radius:16px;background:#2f6fd0;color:#fff;font:12px system-ui;box-shadow:0 4px 12px rgba(0,0,0,.2)';
    (document.body || document.documentElement).appendChild(b);
  }
  if (document.body) add(); else document.addEventListener('DOMContentLoaded', add);
})();
