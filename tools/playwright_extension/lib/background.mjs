/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
// Chrome starts a stopped service worker for each event that has a listener, so the listeners are on only while a client needs them.
class ChromeListeners {
    _listeners = [];
    _enabled = false;
    add(event, listener) {
        this._listeners.push({ event, listener });
        if (this._enabled)
            event.addListener(listener);
    }
    setEnabled(enabled) {
        if (this._enabled === enabled)
            return;
        this._enabled = enabled;
        for (const { event, listener } of this._listeners) {
            if (enabled)
                event.addListener(listener);
            else
                event.removeListener(listener);
        }
    }
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
const OPEN_TIMEOUT_MS = 5000;
class Channel {
    _ws;
    _closed = false;
    onMessage;
    onClose;
    static async open(url) {
        const ws = new WebSocket(url);
        let timer;
        try {
            await new Promise((resolve, reject) => {
                ws.onopen = () => resolve();
                ws.onerror = () => reject(new Error('WebSocket error'));
                timer = setTimeout(() => reject(new Error('Connection timeout')), OPEN_TIMEOUT_MS);
            });
        }
        catch (error) {
            ws.close();
            throw new Error(`Failed to connect to MCP relay: ${error.message}`);
        }
        finally {
            clearTimeout(timer);
        }
        return new Channel(ws);
    }
    constructor(ws) {
        this._ws = ws;
        this._ws.onmessage = event => this._onMessage(event.data);
        this._ws.onclose = () => this._didClose();
    }
    get closed() {
        return this._closed;
    }
    send(message) {
        if (this._ws.readyState === WebSocket.OPEN)
            this._ws.send(JSON.stringify(message));
    }
    close(reason) {
        this._ws.close(1000, reason);
        // onclose fires asynchronously.
        this._didClose();
    }
    _onMessage(data) {
        let message;
        try {
            message = JSON.parse(data);
        }
        catch (error) {
            // An error response needs the id of the command, which is not known.
            this.close(`Error parsing message: ${error.message}`);
            return;
        }
        this.onMessage?.(message);
    }
    _didClose() {
        if (this._closed)
            return;
        this._closed = true;
        this.onClose?.();
    }
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
const BROWSER_STATE_METHODS = new Set([
    'Storage.setCookies',
    'Storage.clearCookies',
    'Network.clearBrowserCookies',
    'Network.clearBrowserCache',
    'Browser.grantPermissions',
    'Browser.resetPermissions',
    'Browser.setPermission',
    'Target.attachToTarget',
    'Target.activateTarget',
]);
function checkCdpMethod(method) {
    if (BROWSER_STATE_METHODS.has(method))
        throw new Error(`${method} is not allowed: it changes the state of the browser, not of the tab`);
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
// One connected client. The client sends CDP commands and gets CDP events, as if it is connected to a browser
// that has only the tabs of this client. Each attached tab is a target with a session.
// This class is the only one that sends the commands of a client to Chrome, for all protocol versions.
class ClientSession {
    options;
    _channel;
    _registry;
    _attachableTabIds = new Set();
    _targets = new Map();
    _autoAttach = false;
    _lastSessionId = 0;
    _didInitialize;
    // The client gets no response before its first tabs are known.
    _initialized = new Promise(resolve => this._didInitialize = resolve);
    // True when the tabs of the session close with it.
    closesTabs = false;
    onClose;
    constructor(channel, registry, options) {
        this.options = options;
        this._channel = channel;
        this._registry = registry;
        this._channel.onMessage = message => void this._handleMessage(message);
        this._channel.onClose = () => this.onClose?.();
    }
    close(reason) {
        this._channel.close(reason);
    }
    didInitialize() {
        this._didInitialize();
    }
    tabClaimed(tab) {
        this._attachableTabIds.add(tab.id);
        if (this._autoAttach)
            void this._attach(tab.id).catch(() => { });
    }
    // The client lost the tab, the tab closed, or Chrome detached the debugger.
    tabDetached(tabId) {
        this._attachableTabIds.delete(tabId);
        const target = this._targets.get(tabId);
        if (!target)
            return;
        this._targets.delete(tabId);
        this._channel.send({
            method: 'Target.detachedFromTarget',
            params: { sessionId: target.sessionId, targetId: target.targetInfo.targetId },
        });
    }
    cdpEvent(source, method, params) {
        const target = this._targets.get(source.tabId);
        if (!target)
            return;
        if (method === 'Target.attachedToTarget')
            target.childSessionIds.add(params.sessionId);
        else if (method === 'Target.detachedFromTarget')
            target.childSessionIds.delete(params.sessionId);
        this._channel.send({ sessionId: source.sessionId ?? target.sessionId, method, params });
    }
    async _handleMessage({ id, method, params, sessionId }) {
        try {
            await this._initialized;
            const result = await this._handleCommand(method, params, sessionId);
            this._channel.send({ id, sessionId, result: result ?? {} });
        }
        catch (error) {
            this._channel.send({ id, sessionId, error: cdpError(error) });
        }
    }
    async _handleCommand(method, params, sessionId) {
        switch (method) {
            case 'Browser.getVersion':
                return { protocolVersion: '1.3', product: 'Chrome/Extension-Bridge', userAgent: 'CDP-Bridge-Server/1.0.0' };
            case 'Browser.setDownloadBehavior':
                return {};
            case 'Target.setAutoAttach':
                if (sessionId)
                    break;
                this._autoAttach = true;
                await Promise.all([...this._attachableTabIds].map(tabId => this._attach(tabId).catch(() => { })));
                return {};
            case 'Target.getTargetInfo':
                // Playwright sends this command after Target.setAutoAttach, when the client can have no attached tab.
                if (sessionId)
                    break;
                return {};
            case 'Target.createTarget':
                return await this._createTarget(params?.url, params?.background);
            case 'Target.closeTarget':
                return await this._closeTarget(params?.targetId);
            case 'Page.bringToFront':
            case 'Target.activateTarget':
                if (this.options.background)
                    return {};
                break;
        }
        checkCdpMethod(method);
        const target = this._targetForSession(method, sessionId);
        return await target.tab.sendCommand(target.sessionId === sessionId ? undefined : sessionId, method, params);
    }
    async _createTarget(url, background) {
        const tab = await chrome.tabs.create({ url, active: !this.options.background && !background });
        if (this._channel.closed)
            throw new Error('Client disconnected');
        // The response announces the tab to the client.
        this._registry.claim(tab, this, { announce: false });
        this._attachableTabIds.add(tab.id);
        const target = await this._attach(tab.id);
        return { targetId: target.targetInfo.targetId };
    }
    async _closeTarget(targetId) {
        const target = this._findTarget(target => target.targetInfo.targetId === targetId);
        if (!target)
            return { success: false };
        await chrome.tabs.remove(target.tab.tabId);
        return { success: true };
    }
    // A command with no session is for the browser. Chrome needs a tab for each command, and the result does not depend on the tab.
    _targetForSession(method, sessionId) {
        if (!sessionId) {
            const [target] = this._targets.values();
            if (!target)
                throw new Error(`No attached tab to forward browser-level command: ${method}`);
            return target;
        }
        const target = this._findTarget(target => target.sessionId === sessionId || target.childSessionIds.has(sessionId));
        if (!target)
            throw new Error(`No tab found for sessionId: ${sessionId}`);
        return target;
    }
    async _attach(tabId) {
        const existing = this._targets.get(tabId);
        if (existing)
            return existing;
        const tab = this._registry.ownedTab(tabId);
        if (tab?.session !== this)
            throw new Error(`Tab ${tabId} is not owned by this client`);
        await tab.attach('1.3');
        const { targetInfo } = await tab.sendCommand(undefined, 'Target.getTargetInfo');
        // The client can lose the tab during the attach. It then gets no target, because no detach event follows.
        if (this._registry.ownedTab(tabId) !== tab)
            throw new Error(`Tab ${tabId} is not owned by this client`);
        const target = { tab, sessionId: `pw-tab-${++this._lastSessionId}`, targetInfo, childSessionIds: new Set() };
        this._targets.set(tabId, target);
        this._channel.send({
            method: 'Target.attachedToTarget',
            // `tabId` is not in CDP. It is the id of the tab in the chrome.tabs API.
            params: { sessionId: target.sessionId, targetInfo: { ...targetInfo, attached: true, tabId }, waitingForDebugger: false },
        });
        return target;
    }
    _findTarget(predicate) {
        return [...this._targets.values()].find(predicate);
    }
}
// chrome.debugger gives the CDP error as JSON in the message.
function cdpError(error) {
    try {
        const { code, message } = JSON.parse(error.message);
        if (typeof message === 'string')
            return { code, message };
    }
    catch {
    }
    return { message: error.message };
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
// Protocol version 2, for the clients that were released before version 3. Such a client sends chrome.* commands
// and gets chrome.* events. This layer changes them into CDP and back, so the session sees a CDP client.
// It calls no Chrome API and makes no decision about owners: the session refuses what the client cannot do.
class ProtocolV2Channel {
    onMessage;
    onClose;
    _channel;
    _tabs = new Map();
    // The sessions of a tab, its workers and its frames.
    _tabIdBySessionId = new Map();
    _callbacks = new Map();
    _lastId = 0;
    _pendingCreates = 0;
    _unannouncedTabs = [];
    constructor(channel) {
        this._channel = channel;
        channel.onMessage = message => void this._handleCommand(message);
        channel.onClose = () => this.onClose?.();
        // The session takes this channel after the constructor.
        queueMicrotask(() => void this._announceFirstTabs());
    }
    get closed() {
        return this._channel.closed;
    }
    close(reason) {
        this._channel.close(reason);
    }
    // A CDP response or a CDP event from the session.
    send(message) {
        if (message.id === undefined) {
            this._handleCdpEvent(message.method, message.params, message.sessionId);
            return;
        }
        const callback = this._callbacks.get(message.id);
        this._callbacks.delete(message.id);
        if (message.error)
            callback.reject(message.error);
        else
            callback.resolve(message.result);
    }
    async _announceFirstTabs() {
        await this._sendCdp('Target.setAutoAttach', { autoAttach: true, waitForDebuggerOnStart: false, flatten: true }).catch(() => { });
        this._sendEvent('extension.initialized', []);
    }
    async _handleCommand(message) {
        try {
            const result = await this._runCommand(message.method, message.params ?? []);
            this._channel.send({ id: message.id, result: result ?? {} });
        }
        catch (error) {
            // chrome.debugger gives the CDP error as JSON in the message.
            this._channel.send({ id: message.id, error: error.code === undefined ? error.message : JSON.stringify({ code: error.code, message: error.message }) });
        }
    }
    async _runCommand(method, params) {
        switch (method) {
            case 'chrome.debugger.attach': {
                // The session attaches the debugger to each tab of the client.
                this._tab(params[0]);
                return;
            }
            case 'chrome.debugger.sendCommand': {
                const [target, cdpMethod, cdpParams] = params;
                const tab = this._tab(target);
                return await this._sendCdp(cdpMethod, cdpParams, target.sessionId ?? tab.sessionId);
            }
            case 'chrome.tabs.create': {
                // The response announces the tab to the client, so the event is not sent.
                this._pendingCreates++;
                try {
                    const { targetId } = await this._sendCdp('Target.createTarget', { url: params[0].url });
                    const tab = this._unannouncedTabs.find(tab => tab.targetId === targetId);
                    this._unannouncedTabs = this._unannouncedTabs.filter(other => other !== tab);
                    return chromeTab(tab);
                }
                finally {
                    this._pendingCreates--;
                    this._announceTabs();
                }
            }
            case 'chrome.tabs.remove': {
                const tabs = [params[0]].flat().map(tabId => this._tab({ tabId }));
                await Promise.all(tabs.map(tab => this._sendCdp('Target.closeTarget', { targetId: tab.targetId })));
                return;
            }
        }
        throw new Error(`Unknown method: ${method}`);
    }
    _handleCdpEvent(method, params, sessionId) {
        if (sessionId) {
            const tabId = this._tabIdBySessionId.get(sessionId);
            if (tabId === undefined)
                return;
            if (method === 'Target.attachedToTarget')
                this._tabIdBySessionId.set(params.sessionId, tabId);
            else if (method === 'Target.detachedFromTarget')
                this._tabIdBySessionId.delete(params.sessionId);
            const source = sessionId === this._tabs.get(tabId).sessionId ? { tabId } : { tabId, sessionId };
            this._sendEvent('chrome.debugger.onEvent', [source, method, params]);
            return;
        }
        if (method === 'Target.attachedToTarget') {
            const { tabId, targetId, url, title } = params.targetInfo;
            const tab = { id: tabId, sessionId: params.sessionId, targetId, url, title };
            this._tabs.set(tabId, tab);
            this._tabIdBySessionId.set(tab.sessionId, tabId);
            this._unannouncedTabs.push(tab);
            this._announceTabs();
            return;
        }
        if (method === 'Target.detachedFromTarget') {
            const tabId = this._tabIdBySessionId.get(params.sessionId);
            if (tabId === undefined)
                return;
            this._tabs.delete(tabId);
            for (const [sessionId, otherTabId] of this._tabIdBySessionId) {
                if (otherTabId === tabId)
                    this._tabIdBySessionId.delete(sessionId);
            }
            this._unannouncedTabs = this._unannouncedTabs.filter(tab => tab.id !== tabId);
            this._sendEvent('chrome.debugger.onDetach', [{ tabId }, 'target_closed']);
        }
    }
    // The client attaches to each tab that it gets in chrome.tabs.onCreated.
    _announceTabs() {
        if (this._pendingCreates)
            return;
        for (const tab of this._unannouncedTabs)
            this._sendEvent('chrome.tabs.onCreated', [chromeTab(tab)]);
        this._unannouncedTabs = [];
    }
    _tab(target) {
        const onlyTabId = target?.tabId !== undefined && target.targetId === undefined && target.extensionId === undefined;
        const tab = onlyTabId ? this._tabs.get(target.tabId) : undefined;
        if (!tab)
            throw new Error(`Tab ${target?.tabId} is not owned by this client`);
        return tab;
    }
    _sendEvent(method, params) {
        this._channel.send({ method, params });
    }
    _sendCdp(method, params, sessionId) {
        const id = ++this._lastId;
        return new Promise((resolve, reject) => {
            this._callbacks.set(id, { resolve, reject });
            this.onMessage({ id, method, params, sessionId });
        });
    }
}
function chromeTab(tab) {
    return { id: tab.id, url: tab.url, title: tab.title };
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
const KEEPALIVE_INTERVAL_MS = 20_000;
class ConnectionBroker {
    _registry;
    _groups;
    _picker;
    _listeners;
    _relayUrls = new Map();
    _sessions = new Map();
    _lastSessionId = 0;
    _keepaliveTimer;
    constructor(registry, groups, picker, listeners) {
        this._registry = registry;
        this._groups = groups;
        this._picker = picker;
        this._listeners = listeners;
        listeners.add(chrome.tabs.onRemoved, tabId => {
            const relayUrl = this._relayUrls.get(tabId);
            this._relayUrls.delete(tabId);
            this._didChangeActivity();
            if (relayUrl)
                void this._reject(relayUrl, 'User closed the connect page');
        });
    }
    // The relay waits for the extension, and a connection that closes at once tells it to stop.
    async _reject(relayUrl, reason) {
        const channel = await Channel.open(relayUrl).catch(() => undefined);
        channel?.close(reason);
    }
    async request(connectTabId, relayUrl) {
        this._relayUrls.set(connectTabId, relayUrl);
        this._didChangeActivity();
        // Chrome can open the connect page inside the group of a client.
        await this._registry.reserve(connectTabId);
        await this._groups.ungroup(connectTabId);
    }
    async connect(connectTabId, options, selection) {
        const relayUrl = this._relayUrls.get(connectTabId);
        if (!relayUrl)
            throw new Error('Pending client connection closed');
        this._relayUrls.delete(connectTabId);
        this._registry.unreserve(connectTabId);
        const channel = await Channel.open(relayUrl).catch(error => {
            this._didChangeActivity();
            throw error;
        });
        // A version 3 client speaks CDP. For a version 2 client, a layer changes its chrome.* protocol into CDP.
        const session = new ClientSession(options.protocolVersion === 2 ? new ProtocolV2Channel(channel) : channel, this._registry, options);
        const sessionId = ++this._lastSessionId;
        this._sessions.set(sessionId, session);
        this._didChangeActivity();
        session.onClose = () => {
            this._sessions.delete(sessionId);
            this._didChangeActivity();
            const tabIds = session.closesTabs ? this._registry.tabIdsOf(session) : [];
            void this._registry.releaseAll(session);
            void this._groups.orphan(session);
            for (const tabId of tabIds)
                void chrome.tabs.remove(tabId).catch(() => { });
        };
        try {
            this._groups.register(session);
            const tabs = await this._picker.apply(selection, session, connectTabId);
            // The client can disconnect before it gets its tabs. The close handler then found no tabs to release.
            if (channel.closed) {
                await this._registry.releaseAll(session);
                throw new Error('Client disconnected');
            }
            session.didInitialize();
            // A connection that fails leaves the tabs that the user picked.
            session.closesTabs = options.closeTabsOnDisconnect;
            await this._show(tabs, connectTabId, options.background);
        }
        catch (error) {
            session.close(error.message);
            throw error;
        }
    }
    disconnect(sessionId) {
        const session = this._sessions.get(sessionId);
        if (!session)
            return;
        // The user ends the session, so the tabs stay.
        session.closesTabs = false;
        session.close('User disconnected');
    }
    status() {
        return [...this._sessions].map(([id, session]) => ({
            id,
            clientName: session.options.clientName,
            tabIds: this._registry.tabIdsOf(session),
        }));
    }
    _didChangeActivity() {
        this._listeners.setEnabled(this._sessions.size > 0 || this._relayUrls.size > 0);
        // Chrome stops an idle service worker, and the sessions with it. A call of an extension API resets the idle timer.
        if (this._sessions.size && !this._keepaliveTimer) {
            this._keepaliveTimer = setInterval(() => void chrome.runtime.getPlatformInfo(), KEEPALIVE_INTERVAL_MS);
        }
        else if (!this._sessions.size) {
            clearInterval(this._keepaliveTimer);
            this._keepaliveTimer = undefined;
        }
    }
    async _show(tabs, connectTabId, background) {
        const [firstTab] = tabs;
        if (firstTab && !background) {
            await Promise.all([
                chrome.tabs.update(firstTab.id, { active: true }),
                chrome.windows.update(firstTab.windowId, { focused: true }),
            ]).catch(() => { });
        }
        if (!tabs.some(tab => tab.id === connectTabId))
            await chrome.tabs.remove(connectTabId).catch(() => { });
    }
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
// Green first, so a lone client keeps the familiar look. Grey marks a group that its client left.
const CLIENT_COLORS = ['green', 'blue', 'purple', 'orange', 'pink', 'cyan', 'yellow', 'red'];
const ORPHAN_COLOR = 'grey';
const STORAGE_KEY = 'clientGroups';
class ClientTabGroup {
    color;
    groupId;
    _title;
    _defaultTitle;
    constructor(title, defaultTitle, color) {
        this._title = title;
        this._defaultTitle = defaultTitle;
        this.color = color;
    }
    async add(tabId) {
        const isNewGroup = await changeGroups(async () => {
            const isNewGroup = this.groupId === undefined;
            const options = isNewGroup
                ? { tabIds: [tabId], createProperties: { windowId: (await chrome.tabs.get(tabId)).windowId } }
                : { groupId: this.groupId, tabIds: [tabId] };
            this.groupId = await chrome.tabs.group(options);
            return isNewGroup;
        });
        if (isNewGroup)
            await this._applyStyle(this._title ?? this._defaultTitle);
    }
    async adopt(groupId) {
        this.groupId = groupId;
        await this._applyStyle(this._title);
    }
    async _applyStyle(title) {
        const style = title === undefined ? { color: this.color } : { color: this.color, title };
        await changeGroups(() => chrome.tabGroups.update(this.groupId, style));
    }
}
class TabGroupManager {
    ready;
    _registry;
    _groups = new Map();
    constructor(registry, listeners) {
        this._registry = registry;
        this.ready = this._orphanGroupsOfPreviousServiceWorker();
        this._registry.onTabClaimed = (tab, session) => void this._moveIntoGroup(tab, session);
        listeners.add(chrome.tabs.onUpdated, (tabId, changeInfo, tab) => {
            if (changeInfo.groupId !== undefined)
                void this._onTabChangedGroup(tab);
        });
        listeners.add(chrome.tabGroups.onRemoved, removed => {
            const session = this._sessionOfGroup(removed.id);
            if (!session)
                return;
            this._groups.get(session).groupId = undefined;
            void this._recordClientGroups();
        });
    }
    register(session) {
        const options = session.options.tabGroup;
        if (!options)
            return;
        const color = (options.color ?? this._firstFreeColor());
        if (!CLIENT_COLORS.includes(color))
            throw new Error(`Unsupported tab group color "${color}". Use one of: ${CLIENT_COLORS.join(', ')}.`);
        this._groups.set(session, new ClientTabGroup(options.title, `Playwright · ${session.options.clientName}`, color));
    }
    async adopt(groupId, session) {
        const group = this._groups.get(session);
        if (!group)
            return;
        await group.adopt(groupId);
        await this._recordClientGroups();
    }
    async orphan(session) {
        const groupId = this._groups.get(session)?.groupId;
        this._groups.delete(session);
        if (groupId === undefined)
            return;
        await markOrphan(groupId);
        await this._recordClientGroups();
    }
    async unclaimedGroups() {
        const groups = await chrome.tabGroups.query({});
        return groups.filter(group => !this._sessionOfGroup(group.id));
    }
    async ungroup(tabId) {
        // The tab can be closed already.
        await changeGroups(() => chrome.tabs.ungroup(tabId)).catch(() => { });
    }
    // The registry changed an owner: bring the group in line with it.
    async _moveIntoGroup(tab, session) {
        const group = this._groups.get(session);
        if (!group || tab.groupId === group.groupId)
            return;
        const isNewGroup = group.groupId === undefined;
        // Chrome does not put the tab of a popup window into a group.
        await group.add(tab.id).catch(() => { });
        if (isNewGroup)
            await this._recordClientGroups();
    }
    // The user changed a group: bring the owner in line with it.
    async _onTabChangedGroup(tab) {
        const tabId = tab.id;
        // A change that the manager made itself gives the same owner for the tab and for its group.
        await pendingGroupChanges;
        const groupOwner = this._sessionOfGroup(tab.groupId);
        const owner = this._registry.ownerOf(tabId);
        if (groupOwner === owner)
            return;
        if (groupOwner && this._registry.isReserved(tabId))
            await this.ungroup(tabId);
        else if (groupOwner)
            await this._registry.transfer(tab, groupOwner);
        else if (this._groups.has(owner))
            await this._registry.release(tabId);
    }
    _sessionOfGroup(groupId) {
        for (const [session, group] of this._groups) {
            if (group.groupId === groupId)
                return session;
        }
    }
    _firstFreeColor() {
        const used = new Set([...this._groups.values()].map(group => group.color));
        return CLIENT_COLORS.find(color => !used.has(color)) ?? CLIENT_COLORS[0];
    }
    async _recordClientGroups() {
        const groups = [];
        for (const [session, group] of this._groups) {
            if (group.groupId !== undefined)
                groups.push({ groupId: group.groupId, closeTabs: session.options.closeTabsOnDisconnect });
        }
        await chrome.storage.session.set({ [STORAGE_KEY]: groups });
    }
    // A new service worker has no sessions, so the client groups it finds have no client.
    async _orphanGroupsOfPreviousServiceWorker() {
        const { [STORAGE_KEY]: groups = [] } = await chrome.storage.session.get(STORAGE_KEY);
        await Promise.all(groups.map(group => group.closeTabs ? closeTabsOfGroup(group.groupId) : markOrphan(group.groupId)));
        await chrome.storage.session.remove(STORAGE_KEY);
    }
}
async function markOrphan(groupId) {
    // The group can be gone already.
    await changeGroups(() => chrome.tabGroups.update(groupId, { color: ORPHAN_COLOR })).catch(() => { });
}
async function closeTabsOfGroup(groupId) {
    const tabs = await chrome.tabs.query({ groupId });
    await Promise.all(tabs.map(tab => chrome.tabs.remove(tab.id).catch(() => { })));
}
let pendingGroupChanges = Promise.resolve();
// Group changes run one at a time, so that two first tabs of a client do not make two groups.
function changeGroups(change) {
    const result = pendingGroupChanges.then(() => retryOnDrag(change));
    pendingGroupChanges = result.catch(() => { });
    return result;
}
// Chrome refuses group changes while the user drags a tab.
async function retryOnDrag(action) {
    for (const delay of [100, 200, 400, 800]) {
        try {
            return await action();
        }
        catch (error) {
            if (!error?.message?.includes('user may be dragging a tab'))
                throw error;
            await new Promise(resolve => setTimeout(resolve, delay));
        }
    }
    return await action();
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
const NON_DEBUGGABLE_SCHEMES = ['chrome:', 'edge:', 'devtools:'];
const REANNOUNCE_DELAY_MS = 150;
const REANNOUNCE_COOLDOWN_MS = 3000;
function isDebuggableUrl(url) {
    return !NON_DEBUGGABLE_SCHEMES.some(scheme => url?.startsWith(scheme));
}
class OwnedTab {
    tabId;
    session;
    _announced;
    _attached = false;
    _disposed = false;
    _lastReannounceTime = 0;
    constructor(tab, session, announce) {
        this.tabId = tab.id;
        this.session = session;
        this._announced = !announce;
    }
    async attach(requiredVersion) {
        await chrome.debugger.attach({ tabId: this.tabId }, requiredVersion);
        if (this._disposed) {
            await this._detachDebugger();
            throw new Error(`Tab ${this.tabId} is not owned by this client`);
        }
        this._setAttached(true);
    }
    async sendCommand(cdpSessionId, method, params) {
        const target = cdpSessionId ? { tabId: this.tabId, sessionId: cdpSessionId } : { tabId: this.tabId };
        return await chrome.debugger.sendCommand(target, method, params);
    }
    async dispose() {
        this._disposed = true;
        if (!this._attached)
            return;
        this._setAttached(false);
        await this._detachDebugger();
    }
    didNavigate(tab) {
        // Chrome resets the badge of a tab on navigation.
        if (this._attached)
            showBadge(this.tabId, true);
        this.announce(tab);
    }
    didReceiveDebuggerEvent(source, method, params) {
        if (this._attached)
            this.session.cdpEvent(source, method, params);
    }
    didDetachDebugger(reason) {
        this._setAttached(false);
        this.session.tabDetached(this.tabId);
        // Chrome reports target_closed for a tab that stays open, for example when a subframe goes to an unknown scheme.
        if (reason === 'target_closed')
            this._reannounceLater();
    }
    _reannounceLater() {
        const now = Date.now();
        if (now - this._lastReannounceTime < REANNOUNCE_COOLDOWN_MS)
            return;
        this._lastReannounceTime = now;
        setTimeout(async () => {
            const tab = await chrome.tabs.get(this.tabId).catch(() => undefined);
            if (tab && !this._disposed)
                this.announce(tab);
        }, REANNOUNCE_DELAY_MS);
    }
    // The debugger is attached to each tab that is announced to the client.
    announce(tab) {
        if (this._announced || !isDebuggableUrl(tab.url))
            return;
        this._announced = true;
        this.session.tabClaimed(tab);
    }
    _setAttached(attached) {
        this._attached = attached;
        // A detached tab is announced again when the client can attach to it.
        if (!attached)
            this._announced = false;
        showBadge(this.tabId, attached);
    }
    async _detachDebugger() {
        await chrome.debugger.detach({ tabId: this.tabId }).catch(() => { });
    }
}
// A new service worker has no clients, so the debuggers that the previous one left attached have no owner.
async function detachDebuggersOfPreviousServiceWorker() {
    const targets = await chrome.debugger.getTargets();
    await Promise.all(targets.map(async ({ tabId, attached }) => {
        if (tabId === undefined || !attached)
            return;
        // The detach fails for the debugger of another tool, which stays attached.
        await chrome.debugger.detach({ tabId }).then(() => showBadge(tabId, false), () => { });
    }));
}
function showBadge(tabId, attached) {
    const updates = attached ? [
        chrome.action.setBadgeText({ tabId, text: '✓' }),
        chrome.action.setBadgeBackgroundColor({ tabId, color: '#4CAF50' }),
        chrome.action.setTitle({ tabId, title: 'Connected to Playwright client' }),
    ] : [
        chrome.action.setBadgeText({ tabId, text: '' }),
        chrome.action.setTitle({ tabId, title: '' }),
    ];
    // The tab can be closed already.
    void Promise.all(updates).catch(() => { });
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
const BLANK_URL = 'about:blank';
class TabPicker {
    _registry;
    _groups;
    constructor(registry, groups) {
        this._registry = registry;
        this._groups = groups;
    }
    async candidates() {
        const [allTabs, groups] = await Promise.all([chrome.tabs.query({}), this._groups.unclaimedGroups()]);
        const isFree = (tab) => this._registry.isFree(tab.id);
        return {
            // A group is taken as a whole, so all its tabs must be free.
            groups: groups.map(group => ({
                id: group.id,
                title: group.title ?? '',
                color: group.color,
                tabs: allTabs.filter(tab => tab.groupId === group.id),
            })).filter(group => group.tabs.every(isFree)),
            tabs: allTabs.filter(tab => isFree(tab) && isDebuggableUrl(tab.url)),
        };
    }
    async apply(selection, session, connectTabId) {
        const tabs = await this._selectedTabs(selection, session, connectTabId);
        for (const tab of tabs)
            this._registry.claim(tab, session);
        return tabs;
    }
    async _selectedTabs(selection, session, connectTabId) {
        if (selection.groupId !== undefined) {
            const { groups } = await this.candidates();
            const group = groups.find(group => group.id === selection.groupId);
            if (!group)
                throw new Error('This tab group is already connected to another client');
            await this._groups.adopt(group.id, session);
            return group.tabs;
        }
        if (selection.tabIds?.length)
            return await Promise.all(selection.tabIds.map(tabId => chrome.tabs.get(tabId)));
        return [await navigateToBlankPage(connectTabId)];
    }
}
// Gives the tab when the navigation is complete, so the client never gets a tab that shows the connect page.
async function navigateToBlankPage(tabId) {
    const listeners = new ChromeListeners();
    const navigated = new Promise((resolve, reject) => {
        listeners.add(chrome.tabs.onUpdated, (updatedTabId, changeInfo, tab) => {
            if (updatedTabId === tabId && tab.url === BLANK_URL && tab.status === 'complete')
                resolve(tab);
        });
        listeners.add(chrome.tabs.onRemoved, removedTabId => {
            if (removedTabId === tabId)
                reject(new Error('User closed the connect page'));
        });
    });
    // When the update fails, nothing waits for the navigation.
    navigated.catch(() => { });
    listeners.setEnabled(true);
    try {
        await chrome.tabs.update(tabId, { url: BLANK_URL });
        return await navigated;
    }
    finally {
        listeners.setEnabled(false);
    }
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
class TabRegistry {
    ready = detachDebuggersOfPreviousServiceWorker();
    _tabs = new Map();
    _reservedTabIds = new Set();
    onTabClaimed;
    constructor(listeners) {
        listeners.add(chrome.tabs.onCreated, tab => this._onTabCreated(tab));
        listeners.add(chrome.tabs.onRemoved, tabId => this._onTabRemoved(tabId));
        listeners.add(chrome.tabs.onUpdated, (tabId, changeInfo, tab) => {
            if (changeInfo.url !== undefined)
                this._tabs.get(tabId)?.didNavigate(tab);
        });
        listeners.add(chrome.debugger.onEvent, (source, method, params) => {
            this._tabs.get(source.tabId)?.didReceiveDebuggerEvent(source, method, params);
        });
        listeners.add(chrome.debugger.onDetach, (source, reason) => {
            this._tabs.get(source.tabId)?.didDetachDebugger(reason);
        });
    }
    // A reserved tab has no owner, and no client can claim it.
    async reserve(tabId) {
        this._reservedTabIds.add(tabId);
        await this.release(tabId);
    }
    unreserve(tabId) {
        this._reservedTabIds.delete(tabId);
    }
    isReserved(tabId) {
        return this._reservedTabIds.has(tabId);
    }
    isFree(tabId) {
        return !this._tabs.has(tabId) && !this._reservedTabIds.has(tabId);
    }
    ownedTab(tabId) {
        return this._tabs.get(tabId);
    }
    ownerOf(tabId) {
        return this._tabs.get(tabId)?.session;
    }
    tabIdsOf(session) {
        return [...this._tabs.values()].filter(tab => tab.session === session).map(tab => tab.tabId);
    }
    claim(tab, session, options = { announce: true }) {
        const tabId = tab.id;
        const owner = this.ownerOf(tabId);
        if (owner === session)
            return;
        if (owner)
            throw new Error('This tab is already connected to another client');
        if (this._reservedTabIds.has(tabId))
            throw new Error('This tab is a connect page');
        const ownedTab = new OwnedTab(tab, session, options.announce);
        this._tabs.set(tabId, ownedTab);
        ownedTab.announce(tab);
        this.onTabClaimed?.(tab, session);
    }
    async release(tabId) {
        const tab = this._tabs.get(tabId);
        if (!tab)
            return;
        this._tabs.delete(tabId);
        tab.session.tabDetached(tabId);
        await tab.dispose();
    }
    async transfer(tab, to) {
        await this.release(tab.id);
        this.claim(tab, to);
    }
    async releaseAll(session) {
        await Promise.all(this.tabIdsOf(session).map(tabId => this.release(tabId)));
    }
    _onTabCreated(tab) {
        const opener = tab.openerTabId === undefined ? undefined : this.ownerOf(tab.openerTabId);
        if (opener)
            this.claim(tab, opener);
    }
    _onTabRemoved(tabId) {
        this._reservedTabIds.delete(tabId);
        const tab = this._tabs.get(tabId);
        if (!tab)
            return;
        this._tabs.delete(tabId);
        tab.session.tabDetached(tabId);
        void tab.dispose();
    }
}

/**
 * Copyright (c) Microsoft Corporation.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
class Extension {
    _broker;
    _picker;
    _ready;
    constructor() {
        const listeners = new ChromeListeners();
        const registry = new TabRegistry(listeners);
        const groups = new TabGroupManager(registry, listeners);
        this._ready = Promise.all([registry.ready, groups.ready]);
        this._picker = new TabPicker(registry, groups);
        this._broker = new ConnectionBroker(registry, groups, this._picker, listeners);
        chrome.runtime.onMessage.addListener(this._onMessage.bind(this));
        chrome.action.onClicked.addListener(() => void this._showManagePage());
    }
    async _showManagePage() {
        const url = chrome.runtime.getURL('manage.html');
        const [tab] = await chrome.tabs.query({ url });
        if (!tab) {
            await chrome.tabs.create({ url });
            return;
        }
        await chrome.tabs.update(tab.id, { active: true });
        await chrome.windows.update(tab.windowId, { focused: true });
    }
    // Chrome does not support promise-based message handlers: https://issues.chromium.org/issues/40753031
    _onMessage(message, sender, sendResponse) {
        this._handleMessage(message, sender.tab?.id).then(result => sendResponse({ success: true, ...result }), error => sendResponse({ success: false, error: error.message }));
        return true;
    }
    async _handleMessage(message, senderTabId) {
        await this._ready;
        switch (message.type) {
            case 'connectionRequested':
                return await this._broker.request(senderTabId, message.mcpRelayUrl);
            case 'getCandidates':
                return await this._picker.candidates();
            case 'connect':
                return await this._broker.connect(senderTabId, message.options, message.selection);
            case 'getStatus':
                return { sessions: this._broker.status() };
            case 'disconnect':
                return this._broker.disconnect(message.sessionId);
            case 'keepalive':
                // The message itself resets the idle timer of the service worker.
                return;
        }
    }
}
new Extension();
