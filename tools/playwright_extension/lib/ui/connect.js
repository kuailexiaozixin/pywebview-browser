import { c as clientExports, j as jsxRuntimeExports, r as reactExports, P as PageHeader, a as alert, T as TabItem, B as Button, g as getOrCreateAuthToken, b as check, d as cross, L as ListItem } from './authToken.js';

// Version 2 clients send chrome.* commands. Version 3 clients send CDP.
const SUPPORTED_PROTOCOL_VERSIONS = [2, 3];
const params = new URLSearchParams(window.location.search);
const options = sessionOptions();
function sessionOptions() {
    let clientName = 'unknown';
    try {
        clientName = JSON.parse(params.get('client') || '{}').name || clientName;
    }
    catch {
    }
    const tabGroup = params.get('tabGroup') === 'false' ? undefined : {
        title: params.get('tabGroupTitle') ?? undefined,
        color: params.get('tabGroupColor') ?? undefined,
    };
    return {
        protocolVersion: requestedProtocolVersion(),
        clientName,
        tabGroup,
        background: params.get('background') === 'true',
        closeTabsOnDisconnect: params.get('closeTabsOnDisconnect') === 'true',
    };
}
function relayUrlError(relayUrl) {
    if (!relayUrl)
        return 'Missing mcpRelayUrl parameter in URL.';
    try {
        const host = new URL(relayUrl).hostname;
        if (host !== '127.0.0.1' && host !== '[::1]')
            return `Playwright extension only allows loopback connections (127.0.0.1 or [::1]). Received host: ${host}`;
    }
    catch (e) {
        return `Invalid mcpRelayUrl parameter in URL: ${relayUrl}. ${e}`;
    }
}
function requestedProtocolVersion() {
    const version = parseInt(params.get('protocolVersion') ?? '', 10);
    return isNaN(version) ? 1 : version;
}
function protocolVersionError() {
    if (options.protocolVersion > Math.max(...SUPPORTED_PROTOCOL_VERSIONS))
        return { type: 'error', versionMismatch: { extensionVersion: chrome.runtime.getManifest().version } };
    if (options.protocolVersion < Math.min(...SUPPORTED_PROTOCOL_VERSIONS))
        return { type: 'error', message: 'The client uses an unsupported protocol version. Update Playwright MCP or CLI to the latest version.' };
}
const ConnectApp = () => {
    const [status, setStatus] = reactExports.useState(null);
    const [candidates, setCandidates] = reactExports.useState(null);
    const [selection, setSelection] = reactExports.useState({});
    const connect = reactExports.useCallback(async (selection) => {
        setCandidates(null);
        const response = await chrome.runtime.sendMessage({ type: 'connect', options, selection }).catch(e => ({ error: String(e) }));
        if (response?.success)
            setStatus({ type: 'connected', message: `"${options.clientName}" connected.` });
        else
            setStatus({ type: 'error', message: response?.error || `"${options.clientName}" failed to connect.` });
    }, []);
    reactExports.useEffect(() => {
        const start = async () => {
            const relayUrl = params.get('mcpRelayUrl');
            const urlError = relayUrlError(relayUrl);
            if (urlError) {
                setStatus({ type: 'error', message: urlError });
                return;
            }
            const versionError = protocolVersionError();
            if (versionError) {
                setStatus(versionError);
                return;
            }
            setStatus({ type: 'connecting', message: `"${options.clientName}" is trying to connect to the Playwright Extension.` });
            await chrome.runtime.sendMessage({ type: 'connectionRequested', mcpRelayUrl: relayUrl });
            const token = params.get('token');
            if (!token) {
                setCandidates(await chrome.runtime.sendMessage({ type: 'getCandidates' }));
                return;
            }
            // This page can become the blank tab of the client; keep the token out of its history.
            const url = new URL(window.location.href);
            url.searchParams.delete('token');
            window.history.replaceState(null, '', url);
            if (token !== getOrCreateAuthToken()) {
                setStatus({ type: 'error', message: 'Invalid token provided.' });
                return;
            }
            let selection = {};
            const title = options.tabGroup?.title;
            if (params.get('resumeSession') === 'true' && title) {
                const { groups } = await chrome.runtime.sendMessage({ type: 'getCandidates' });
                const matches = groups.filter(group => group.color === 'grey' && group.title === title);
                if (matches.length === 1)
                    selection = { groupId: matches[0].id };
            }
            await connect(selection);
        };
        void start();
        // The service worker holds the pending request and stops after 30s without messages.
        const keepalive = setInterval(() => void chrome.runtime.sendMessage({ type: 'keepalive' }).catch(() => { }), 20_000);
        return () => clearInterval(keepalive);
    }, [connect]);
    const toggleGroup = (groupId) => setSelection(selection.groupId === groupId ? {} : { groupId });
    const toggleTab = (tabId) => {
        const tabIds = selection.tabIds ?? [];
        setSelection({ tabIds: tabIds.includes(tabId) ? tabIds.filter(id => id !== tabId) : [...tabIds, tabId] });
    };
    return (jsxRuntimeExports.jsxs("div", { className: 'page', children: [jsxRuntimeExports.jsx(PageHeader, { children: jsxRuntimeExports.jsx("a", { className: 'page-header-link', href: 'manage.html', target: '_blank', rel: 'noreferrer', children: "Manage clients" }) }), jsxRuntimeExports.jsxs("div", { className: 'card', children: [status && jsxRuntimeExports.jsx(StatusBanner, { status: status }), status?.type === 'connecting' && (jsxRuntimeExports.jsxs("div", { className: 'card-body', children: [jsxRuntimeExports.jsxs("div", { className: 'warning-banner', children: [alert(), jsxRuntimeExports.jsxs("div", { children: ["Allowing this connection exposes the entire browser to the client, including any signed-in sessions, cookies, and content in other tabs and windows. Once approved, the client may also be able to reconnect later without showing this dialog again, unless you rotate the token on the ", jsxRuntimeExports.jsx("a", { href: 'manage.html', target: '_blank', rel: 'noreferrer', children: "Manage clients" }), " page and then restart the browser."] })] }), candidates && jsxRuntimeExports.jsxs(jsxRuntimeExports.Fragment, { children: [jsxRuntimeExports.jsxs("div", { className: 'muted', children: ["Select one tab group or some tabs for the client.", options.tabGroup && jsxRuntimeExports.jsx(jsxRuntimeExports.Fragment, { children: " You can drag more tabs into the tab group of the client later." })] }), candidates.groups.length > 0 && (jsxRuntimeExports.jsxs("div", { children: [jsxRuntimeExports.jsx("h2", { className: 'list-title', children: "Tab groups" }), jsxRuntimeExports.jsx("div", { className: 'list', children: candidates.groups.map(group => (jsxRuntimeExports.jsx(GroupItem, { group: group, checked: selection.groupId === group.id, onClick: () => toggleGroup(group.id) }, group.id))) })] })), candidates.tabs.length > 0 && (jsxRuntimeExports.jsxs("div", { children: [jsxRuntimeExports.jsx("h2", { className: 'list-title', children: "Tabs" }), jsxRuntimeExports.jsx("div", { className: 'list', children: candidates.tabs.map(tab => (jsxRuntimeExports.jsx(TabItem, { tab: tab, checked: !!selection.tabIds?.includes(tab.id), onClick: () => toggleTab(tab.id) }, tab.id))) })] }))] })] })), candidates && (jsxRuntimeExports.jsxs("div", { className: 'card-footer', children: [jsxRuntimeExports.jsx("div", { className: 'muted', children: selectionSummary(selection) }), jsxRuntimeExports.jsx(Button, { variant: 'primary', onClick: () => connect(selection), children: "Allow" })] }))] })] }));
};
function selectionSummary(selection) {
    if (selection.groupId !== undefined)
        return '1 tab group selected.';
    const count = selection.tabIds?.length ?? 0;
    if (count)
        return count === 1 ? '1 tab selected.' : `${count} tabs selected.`;
    return 'Nothing selected. The client gets a new blank tab.';
}
// The colors that Chrome uses for tab groups.
const GROUP_COLORS = {
    grey: '#5f6368',
    blue: '#1a73e8',
    red: '#d93025',
    yellow: '#f9ab00',
    green: '#188038',
    pink: '#d01884',
    purple: '#a142f4',
    cyan: '#007b83',
    orange: '#fa903e',
};
const GroupItem = ({ group, checked, onClick }) => {
    return (jsxRuntimeExports.jsx(ListItem, { icon: jsxRuntimeExports.jsx("span", { className: 'tab-favicon group-dot', style: { backgroundColor: GROUP_COLORS[group.color] } }), title: group.title || 'Unnamed group', subtitle: `Tab group, ${group.tabs.length === 1 ? '1 tab' : `${group.tabs.length} tabs`}`, checked: checked, onClick: onClick }));
};
const VersionMismatchError = ({ extensionVersion }) => {
    const readmeUrl = 'https://github.com/microsoft/playwright/blob/main/packages/extension/README.md';
    const chromeWebStoreUrl = 'https://chromewebstore.google.com/detail/playwright-extension/mmlmfjhmonkocbjadbfplnigmagldckm';
    return (jsxRuntimeExports.jsxs("div", { children: ["Playwright client trying to connect requires newer extension version (current version: ", extensionVersion, ").", ' ', "Update ", jsxRuntimeExports.jsx("a", { href: chromeWebStoreUrl, target: '_blank', rel: 'noopener noreferrer', children: "Playwright Extension" }), " from the Chrome Web Store to the latest version.", ' ', "See ", jsxRuntimeExports.jsx("a", { href: readmeUrl, target: '_blank', rel: 'noopener noreferrer', children: "installation instructions" }), " for more details."] }));
};
const StatusBanner = ({ status }) => {
    return (jsxRuntimeExports.jsxs("div", { className: `status-banner ${status.type}`, children: [status.type === 'connected' && check(), status.type === 'error' && cross(), 'versionMismatch' in status ? (jsxRuntimeExports.jsx(VersionMismatchError, { extensionVersion: status.versionMismatch.extensionVersion })) : (jsxRuntimeExports.jsx("div", { children: status.message }))] }));
};
const container = document.getElementById('root');
if (container)
    clientExports.createRoot(container).render(jsxRuntimeExports.jsx(ConnectApp, {}));
