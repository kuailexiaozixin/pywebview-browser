"""PyWebView Browser — 基于 pywebview 的极简多标签浏览器。

模块分层（高内聚低耦合）：
  url.py       URL 规范化与搜索引擎回退（纯函数，无依赖）
  store.py     JSON 持久化（设置/书签/历史/会话），原子写
  tabs.py      标签页模型与 TabManager（纯状态机）
  ui.py        注入式浏览器界面（HTML/CSS/JS 模板字符串）
  controller.py js_api 控制器（JS 桥接面）
  app.py       窗口创建与事件装配（pywebview 依赖仅在此层）
"""
__version__ = "0.2.0"
