// 示例用户脚本：每次页面加载（document_end）全局执行。
// 放到 data/user_scripts/（打包后为 EXE 同级 data/user_scripts/）。
// 注意：运行于页面上下文，属于不可信代码，仅用于自用增强。
(function () {
  console.log('[pwbrowser] user script example loaded on', location.href);
  // 例：给当前页注入一个右上角的“返回顶部”浮标
  const btn = document.createElement('button');
  btn.textContent = '↑ top';
  btn.style.cssText =
    'position:fixed;right:12px;bottom:12px;z-index:2147483645;padding:6px 10px;' +
    'border:1px solid #888;border-radius:16px;cursor:pointer;opacity:.8';
  btn.onclick = () => window.scrollTo({ top: 0, behavior: 'smooth' });
  document.addEventListener('DOMContentLoaded', () => document.body && document.body.appendChild(btn));
})();
