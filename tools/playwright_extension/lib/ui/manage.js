import { c as clientExports, j as jsxRuntimeExports, r as reactExports, P as PageHeader, B as Button, T as TabItem, A as AuthTokenSection } from './authToken.js';

const ManageApp = () => {
    const [connections, setConnections] = reactExports.useState([]);
    const loadStatus = async () => {
        const response = await chrome.runtime.sendMessage({ type: 'getStatus' });
        const sessions = response.sessions;
        const loaded = await Promise.all(sessions.map(async ({ id, clientName, tabIds }) => {
            const tabs = await Promise.all(tabIds.map(tabId => chrome.tabs.get(tabId).catch(() => undefined)));
            return { id, clientName, tabs: tabs.filter(tab => !!tab) };
        }));
        setConnections(loaded);
    };
    reactExports.useEffect(() => {
        void loadStatus();
        // Each change of a client or of its tabs is also a change of a tab.
        const reload = () => void loadStatus();
        const events = [chrome.tabs.onCreated, chrome.tabs.onUpdated, chrome.tabs.onRemoved];
        for (const event of events)
            event.addListener(reload);
        return () => {
            for (const event of events)
                event.removeListener(reload);
        };
    }, []);
    const openTab = async (tab) => {
        await chrome.tabs.update(tab.id, { active: true });
        await chrome.windows.update(tab.windowId, { focused: true });
    };
    const disconnect = async (sessionId) => {
        await chrome.runtime.sendMessage({ type: 'disconnect', sessionId });
        await loadStatus();
    };
    return (jsxRuntimeExports.jsxs("div", { className: 'page', children: [jsxRuntimeExports.jsx(PageHeader, {}), jsxRuntimeExports.jsx("h2", { className: 'section-title', children: "Connected clients" }), connections.map(connection => (jsxRuntimeExports.jsxs("div", { className: 'card connection', children: [jsxRuntimeExports.jsxs("div", { className: 'card-header', children: [jsxRuntimeExports.jsxs("div", { children: [jsxRuntimeExports.jsx("h2", { className: 'card-title', children: connection.clientName }), jsxRuntimeExports.jsx("div", { className: 'muted', children: connection.tabs.length === 1 ? '1 tab' : `${connection.tabs.length} tabs` })] }), jsxRuntimeExports.jsx(Button, { variant: 'default', onClick: () => disconnect(connection.id), children: "Disconnect" })] }), connection.tabs.length > 0 && (jsxRuntimeExports.jsx("div", { className: 'list', children: connection.tabs.map(tab => jsxRuntimeExports.jsx(TabItem, { tab: tab, onClick: () => openTab(tab) }, tab.id)) }))] }, connection.id))), !connections.length && (jsxRuntimeExports.jsx("div", { className: 'card', children: jsxRuntimeExports.jsx("div", { className: 'status-banner empty', children: "No clients are connected. To connect a client, start the Playwright CLI or the Playwright MCP server with the --extension flag." }) })), jsxRuntimeExports.jsx(AuthTokenSection, {})] }));
};
// Initialize the React app
const container = document.getElementById('root');
if (container) {
    const root = clientExports.createRoot(container);
    root.render(jsxRuntimeExports.jsx(ManageApp, {}));
}
