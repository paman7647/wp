
CORE_SCRIPT = r"""
window.Astra = window.Astra || {};
(function() {
    if (window.Astra.bridge_initialized) return;
    window.Astra.ensureSidebar = async (label, open = true) => {
        const btn = document.querySelector(`button[aria-label="${label}"]`);
        const drawer = document.querySelector('#app > div > span:nth-child(4) > div'); 
        const isCurrentlyOpen = drawer && drawer.innerText.includes(label);
        
        if (open && !isCurrentlyOpen && btn) {
            btn.click();
            await new Promise(r => setTimeout(r, 800));
        } else if (!open && isCurrentlyOpen) {
            const closeBtn = document.querySelector('button[aria-label="Back"]') || document.querySelector('button[aria-label="Close"]');
            if (closeBtn) closeBtn.click();
            await new Promise(r => setTimeout(r, 500));
        }
    };

    window.Astra.runDOMAction = async (steps) => {
        for (const step of steps) {
            if (step.wait) await new Promise(r => setTimeout(r, step.wait));
            if (step.selector || step.element) {
                const el = step.element || document.querySelector(step.selector);
                if (!el) {
                    console.warn(`[Astra] Element not found for step: ${step.selector || 'manual element'}`);
                    continue;
                }
                
                if (step.action === 'click') {
                    el.click();
                } else if (step.action === 'type') {
                    el.focus();
                    
                    // 1. Select all text (aggressive)
                    try {
                        const selection = window.getSelection();
                        const range = document.createRange();
                        range.selectNodeContents(el);
                        selection.removeAllRanges();
                        selection.addRange(range);
                        
                        // Fallback select all
                        if (selection.toString().length === 0) {
                            document.execCommand('selectAll', false, null);
                        }
                        
                        // 2. Clear content explicitly
                        document.execCommand('delete', false, null);
                        
                        // 3. Fallback: If not empty, try direct clear and Backspace
                        if (el.innerText.length > 0) {
                            el.innerText = '';
                            el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Backspace', code: 'Backspace', bubbles: true }));
                        }

                        // 4. Insert text
                        document.execCommand('insertText', false, step.value);
                    } catch (e) {
                         console.warn('[Astra] Select/Delete/Insert failed:', e.message);
                         el.innerText = step.value;
                    }
                    
                    // 3. Final validation + direct set if needed
                    if (el.innerText !== step.value && el.textContent !== step.value) {
                        el.innerText = step.value;
                    }
                    
                    // 4. Dispatch events for Lexical/React compatibility
                    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: step.value }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                    el.blur();
                    el.focus();
                }
            }
        }
    };

    window.Astra.bridge_initialized = true;

    // Redirect console to Python
    const consoleLevels = ['log', 'error', 'warn', 'debug'];
    consoleLevels.forEach(level => {
        const originalLog = console[level];
        console[level] = function(...args) {
            originalLog.apply(console, args);
            // Bridge logging to Python via astra_uplink
            if (window.astra_uplink) {
                try {
                    // Send to Python as 'log' event
                    window.astra_uplink('log', { level, msg: args.map(a => String(a)).join(' ') });
                } catch(e) {}
            }
        };
    });

    const engineRaid = function () {
        let webpackRequire = window.__w || window.require;
        const chunkName = 'webpackChunkwhatsapp_web_client';
        const chunk = window[chunkName] || window['webpackChunk_whatsapp_web_client'] || [];
        
        const capture = (e) => {
            if (!webpackRequire && e) {
                webpackRequire = e;
                if (!window.__w) window.__w = e;
                console.log('[Astra] Engine captured via raid.');
            }
        };

        // 1. Try to capture via push
        try {
            chunk.push([["astra_raid"], {}, capture]);
        } catch (e) {}

        // 2. Fallback: Hook future pushes
        if (chunk && !chunk._astra_hooked) {
            const originalPush = chunk.push;
            chunk.push = function(...args) {
                const res = originalPush.apply(chunk, args);
                if (args[0] && args[0][2] && !webpackRequire) {
                    try { args[0][2](capture); } catch(e) {}
                }
                return res;
            };
            chunk._astra_hooked = true;
        }

        return {
            findModule: (filter) => {
                const m = webpackRequire && (webpackRequire.m || webpackRequire.c);
                if (m) {
                    for (let id in m) {
                        try {
                            const mod = webpackRequire(id);
                            if (mod) {
                                if (filter(mod)) return mod;
                                if (mod.default && filter(mod.default)) return mod.default;
                                if (mod.exports && filter(mod.exports)) return mod.exports;
                                if (mod.__esModule && mod.default && filter(mod.default)) return mod.default;
                            }
                        } catch (e) {}
                    }
                }
                return null;
            },
            webpackRequire
        };
    }();

    window.Astra.getChat = async (wid) => {
        const Store = window.Astra.initializeEngine();
        const chatWid = typeof wid === 'string' ? Store.WidFactory.createWid(wid) : wid;
        
        let chat = Store.Chat ? Store.Chat.get(chatWid) : null;
        if (!chat && Store.ChatRepo) chat = Store.ChatRepo.get(chatWid);
        
        if (!chat && Store.FindOrCreateChat && Store.FindOrCreateChat.findOrCreateLatestChat) {
            try { chat = (await Store.FindOrCreateChat.findOrCreateLatestChat(chatWid))?.chat; } catch(e) {}
        }
        
        if (!chat && Store.Chat && Store.Chat.find) {
            try { chat = await Store.Chat.find(chatWid); } catch(e) {}
        }
        
        return chat;
    };

    window.Astra.createWid = (input) => {
        const Store = window.Astra.initializeEngine();
        if (!input) return null;
        if (typeof input === 'object' && input._serialized) return input;
        if (typeof input === 'object' && input.user && input.server) return input; // Partial Wid object
        try {
            const serialized = typeof input === 'string' ? input : (input._serialized || (input.toString ? input.toString() : String(input)));
            return Store.WidFactory.createWid(serialized);
        } catch (e) {
            console.error('[Astra] createWid failed for:', input, e.message);
            return null;
        }
    };

    window.Astra.mR = engineRaid;
    if (engineRaid.webpackRequire && !window.require) {
        window.require = engineRaid.webpackRequire;
    }

    window.Astra.initializeEngine = function() {
        if (window.Store && window.Store.Chat && window.Store.Msg && window.Store.SendMessage) return window.Store;
        
        window.Store = window.Store || {};
        window.AuthStore = window.AuthStore || {};

        const moduleMap = {
            AppState: 'WAWebSocketModel',
            Conn: 'WAWebConnModel',
            Cmd: 'WAWebCmd',
            DownloadManager: 'WAWebDownloadManager',
            GroupQueryAndUpdate: 'WAWebGroupQueryJob',
            MediaPrep: 'WAWebPrepRawMedia',
            MediaObject: 'WAWebMediaStorage',
            MediaTypes: 'WAWebMmsMediaTypes',
            MediaUpload: 'WAWebMediaMmsV4Upload',
            MediaUpdate: 'WAWebMediaUpdateMsg',
            MsgKey: 'WAWebMsgKey',
            OpaqueData: 'WAWebMediaOpaqueData',
            SendMessage: 'WAWebSendMsgChatAction',
            EditMessage: 'WAWebSendMessageEditAction',
            MediaDataUtils: 'WAWebMediaDataUtils',
            BlobCache: 'WAWebMediaInMemoryBlobCache',
            SendSeen: 'WAWebUpdateUnreadChatAction',
            User: 'WAWebUserPrefsMeUser',
            WidFactory: 'WAWebWidFactory',
            ProfilePic: 'WAWebContactProfilePicThumbBridge',
            PresenceUtils: 'WAWebPresenceChatAction',
            ChatState: 'WAWebChatStateBridge',
            ConversationMsgs: 'WAWebChatLoadMessages',
            sendReactionToMsg: 'WAWebSendReactionMsgAction',
            createOrUpdateReactionsModule: 'WAWebDBCreateOrUpdateReactions',
            EphemeralFields: 'WAWebGetEphemeralFieldsMsgActionsUtils',
            MsgActionChecks: 'WAWebMsgActionCapability',
            QuotedMsg: 'WAWebQuotedMsgModelUtils',
            WidToJid: 'WAWebWidToJid',
            JidToWid: 'WAWebJidToWid',
            QueryExist: 'WAWebQueryExistsJob',
            ReplyUtils: 'WAWebMsgReply',
            WAWebStreamModel: 'WAWebStreamModel',
            FindOrCreateChat: 'WAWebFindChatAction',
            GroupCreate: 'WAWebGroupCreateJob',
            GroupUtils: 'WAWebGroupUtils',
            GroupParticipants: 'WAWebModifyParticipantsGroupAction',
            GroupInvite: 'WAWebGroupInviteJob',
            Polls: 'WAWebSendCreatePollMsgAction',
            PollsSendVote: 'WAWebPollsSendVoteMsgAction',
            PinnedMsgUtils: 'WAWebSendPinMessageAction',
            MembershipRequestUtils: 'WAWebApiMembershipApprovalRequestStore',
            HistorySync: 'WAWebSendNonMessageDataRequest',
            PrivacySettings: 'WAWebPrivacySettingsAction'
        };

        const requireFunc = window.require || window.__w;
        if (requireFunc) {
            const safeRequire = (name) => {
                try {
                    return requireFunc(name);
                } catch (e) {
                    return null;
                }
            };

            // 1. Initial Collections Load (WAWebCollections is the foundation)
            const collections = safeRequire('WAWebCollections');
            if (collections) {
                Object.assign(window.Store, collections);
            }

            // 2. Map other modules with exact property matching
            for (let alias in moduleMap) {
                const mod = safeRequire(moduleMap[alias]);
                if (mod) {
                    // Critical matching logic from Store.js
                    if (alias === 'Conn') window.Store.Conn = mod.Conn;
                    else if (alias === 'Cmd') window.Store.Cmd = mod.Cmd;
                    else if (alias === 'AppState') window.Store.AppState = mod.Socket;
                    else if (alias === 'DownloadManager') window.Store.DownloadManager = mod.downloadManager || mod.DownloadManager || mod;
                    else if (alias === 'GroupQueryAndUpdate') window.Store.GroupQueryAndUpdate = mod.queryAndUpdateGroupMetadataById;
                    else if (alias === 'GroupUtils') {
                        window.Store.GroupUtils = {
                            ...mod,
                            ...safeRequire('WAWebGroupModifyInfoJob'),
                            ...safeRequire('WAWebExitGroupAction')
                        };
                    }
                    else if (alias === 'QueryExist') window.Store.QueryExist = mod.queryWidExists || mod.queryExist;
                    else if (alias === 'SendMessage') window.Store.SendMessage = mod;
                    else if (alias === 'User') window.Store.User = mod;
                    else if (alias === 'WAWebStreamModel') window.Store.WAWebStreamModel = mod;
                    else window.Store[alias] = mod.default || mod[alias] || mod;
                }
            }
            
            // Aliases for compatibility with Astra scripts
            window.Store.AddressFactory = window.Store.WidFactory;
            window.Store.UserCredentials = window.Store.User;
            window.Store.ChatRepo = window.Store.Chat;
            window.Store.MsgRepo = window.Store.Msg;
            window.Store.ContactRepo = window.Store.Contact;
            window.Store.ChatMeta = window.Store.ChatGetters || window.Store.Chat;
            
            // 3. AuthStore initialization
            window.AuthStore.Conn = window.Store.Conn;
            window.AuthStore.AppState = window.Store.AppState;
            window.AuthStore.Base64Tools = safeRequire('WABase64');
            window.AuthStore.RegistrationUtils = {
                ...safeRequire('WAWebCompanionRegClientUtils'),
                ...safeRequire('WAWebAdvSignatureApi'),
                ...safeRequire('WAWebUserPrefsInfoStore'),
                ...safeRequire('WAWebSignalStoreApi'),
            };
        }

        // Heuristics for missing modules (Expanded)
        const engineHeuristics = {
            Chat: (m) => m && m.get && m.models && m.add && typeof m.on === 'function' && (m.getModelsArray || (m.models && m.models.getModelsArray)),
            Msg: (m) => m && m.get && m.models && m.add && typeof m.on === 'function' && (m.getModelsArray || (m.models && m.models.getModelsArray)),
            Contact: (m) => m && m.get && m.models && m.add && typeof m.on === 'function' && (m.getModelsArray || (m.models && m.models.getModelsArray)),
            SendMessage: (m) => m.addAndSendMsgToChat && m.resendMsgToChat,
            MsgKey: (m) => m.prototype && m.prototype.fromString && m.prototype.obj,
            Conn: (m) => m.Conn && (m.Conn.wid || m.Conn.me),
            User: (m) => m.getMaybeMeLidUser || m.getMaybeMePnUser || m.getMePnUserOrThrow,
            WidFactory: (m) => m.createWid && m.asUserWidOrThrow,
            GroupCreate: (m) => m.createGroup && m.WAWebGroupCreateJob,
            Status: (m) => (m.setMyStatus || m.updateStatus || m.postStatus || (typeof m === 'object' && Object.values(m).some(v => v && v.postStatus))) && (m.getStatusViewers || m.viewStatus || (typeof m === 'object' && Object.values(m).some(v => v && v.getStatusViewers))),
            Settings: (m) => m.setPushname,
            StatusV3Action: (m) => m.postStatusV3 || m.sendStatusV3 || m.postStatus || (typeof m === 'object' && Object.values(m).some(v => v && (v.postStatusV3 || v.postStatus))),
            PrivacySettings: (m) => m.setPrivacyLastSeen || m.getPrivacyLastSeen || m.getPrivacyAbout || (typeof m === 'object' && Object.values(m).some(v => v && v.setPrivacyLastSeen))
        };

        for (let alias in engineHeuristics) {
            if (!window.Store[alias]) {
                const found = engineRaid.findModule(engineHeuristics[alias]);
                if (found.length > 0) {
                    window.Store[alias] = found[0];
                    console.log(`[Astra] Found heuristic match for: ${alias}`);
                    if (alias === 'Conn') window.AuthStore.Conn = window.Store.Conn;
                    if (alias === 'AppState') window.AuthStore.AppState = window.Store.AppState;
                } else {
                    console.warn(`[Astra] Failed to find heuristic match for: ${alias}`);
                }
            } else {
                console.log(`[Astra] ${alias} already present in Store.`);
            }
        }

        // Additional heuristics for media/upload utilities
        try {
            if (!window.Store.AssetUploader) {
                const found = engineRaid.findModule(m => m && (m.uploadMedia || m.upload));
                if (found.length > 0) {
                    window.Store.AssetUploader = found[0];
                    console.warn('[Astra] Heuristic: mapped AssetUploader');
                }
            }
            if (!window.Store.MediaBuffer) {
                const found = engineRaid.findModule(m => m && (m.createFromData || m.fromData));
                if (found.length > 0) {
                    window.Store.MediaBuffer = found[0];
                    console.warn('[Astra] Heuristic: mapped MediaBuffer/OpaqueData');
                }
            }
            if (!window.Store.UploadUtils) {
                const found = engineRaid.findModule(m => m && (m.encryptAndUpload || m.encryptAndUploadWithQpl));
                if (found.length > 0) {
                    window.Store.UploadUtils = found[0];
                    console.warn('[Astra] Heuristic: mapped UploadUtils');
                }
            }
            if (!window.Store.MediaUpload) {
                const found = engineRaid.findModule(m => m && (m.startMediaUploadQpl || m.uploadMedia || m.startUpload));
                if (found.length > 0) {
                    window.Store.MediaUpload = found[0];
                    console.warn('[Astra] Heuristic: mapped MediaUpload');
                }
            }
        } catch (e) {
            console.warn('[Astra] Media heuristics failed:', e.message);
        }

        // --- QR Capture Stabilization (Full Reconstruction) ---
        if (window.AuthStore.Conn) {
            const getQRString = async (ref) => {
                try {
                    if (!ref) return null;
                    if (ref.includes(',')) return ref; // Already full
                    
                    console.log('[Astra] Attempting QR reconstruction for ref:', ref.substring(0, 10) + '...');
                    
                    const regUtils = window.AuthStore.RegistrationUtils;
                    const b64 = window.AuthStore.Base64Tools;
                    
                    if (!regUtils || !regUtils.waSignalStore || !b64) {
                        console.error('[Astra] QR reconstruction delayed: RegistrationUtils or Base64Tools not fully loaded.');
                        return ref;
                    }

                    const registrationInfo = await regUtils.waSignalStore.getRegistrationInfo();
                    const noiseKeyPair = await regUtils.waNoiseInfo.get();
                    
                    if (!registrationInfo || !noiseKeyPair) {
                        console.error('[Astra] QR reconstruction failed: RegistrationInfo or NoiseKeyPair missing.');
                        return ref;
                    }

                    const staticKeyB64 = b64.encodeB64(noiseKeyPair.staticKeyPair.pubKey);
                    const identityKeyB64 = b64.encodeB64(registrationInfo.identityKeyPair.pubKey);
                    const advSecretKey = await regUtils.getADVSecretKey();
                    const platform = regUtils.DEVICE_PLATFORM;
                    
                    const fullQR = ref + ',' + staticKeyB64 + ',' + identityKeyB64 + ',' + advSecretKey + ',' + platform;
                    console.log('[Astra] QR SUCCESS! Constructed full string (Length: ' + fullQR.length + ')');
                    return fullQR;
                } catch (e) {
                    console.error('[Astra] QR reconstruction error:', e.message);
                    return ref;
                }
            };

            if (!window.Astra._qrListenerAttached) {
                const runCapture = async () => {
                    // Force refresh ONLY if we are at login screen and stuck
                    const isAtLogin = !!(document.querySelector('canvas') || document.querySelector('[data-testid="qrcode"]'));
                    if (isAtLogin && !window.AuthStore.Conn.ref) {
                        try {
                            // Ultra-safe call with optional chaining
                            window.Store.Cmd?.refreshQR?.();
                        } catch (e) {
                            console.warn('[Astra] Optional refreshQR failed:', e.message);
                        }
                    }

                    const updateQR = async (ref) => {
                        const qr = await getQRString(ref);
                        if (qr) {
                            window.Astra.lastQR = qr;
                        }
                    };

                    const initialRef = window.AuthStore.Conn.ref;
                    if (initialRef) await updateQR(initialRef);

                    window.AuthStore.Conn.on('change:ref', async (_, ref) => {
                        console.log('[Astra] Conn:change:ref triggered.');
                        await updateQR(ref);
                    });
                    
                    // Periodic poll as safety fallback
                    setInterval(async () => {
                        const currentRef = window.AuthStore.Conn.ref;
                        if (currentRef && (!window.Astra.lastQR || !window.Astra.lastQR.includes(','))) {
                            await updateQR(currentRef);
                        }
                    }, 5000);
                };
                
                runCapture().catch(e => console.error('[Astra] runCapture failed:', e));
                window.Astra._qrListenerAttached = true;
            }
        }

        // WA compatibility shim: normalize remote/participant
        if (window.Store.MsgKey && typeof window.Store.MsgKey.from === 'function' &&
            window.Store.WidFactory && typeof window.Store.WidFactory.createWid === 'function' &&
            !window.Store.MsgKey.__astra_from_patched) {
            const originalFrom = window.Store.MsgKey.from.bind(window.Store.MsgKey);
            const toWid = (value) => {
                if (!value) return value;
                if (typeof value.isBot === 'function') return value;
                try {
                    const serialized = typeof value === 'string'
                        ? value
                        : (value._serialized || (value.toString ? value.toString() : null));
                    if (!serialized) return value;
                    return window.Store.WidFactory.createWid(serialized);
                } catch (e) {
                    return value;
                }
            };

            window.Store.MsgKey.from = function(value) {
                const key = originalFrom(value);
                if (key) {
                    key.remote = toWid(key.remote);
                    if (key.participant) key.participant = toWid(key.participant);
                }
                return key;
            };
            window.Store.MsgKey.__astra_from_patched = true;
        }

        // Legacy compatibility for internal use
        window.InternalStore = window.Store;
        
        // --- Immediate Event Hooking (Elite V24) ---
        if (window.Store.Msg && typeof window.Store.Msg.on === 'function') {
            if (!window.Astra._msgListenerAttached) {
                const handleNewMsg = (msg) => {
                    try {
                        const serialized = window.Astra.serializeMsg(msg);
                        if (!serialized) return;
                        
                        // wwaa logic: only process new messages for automation
                        // or handle ciphertext resolution
                        if (msg.type === 'ciphertext') {
                            msg.once('change:type', (_msg) => handleNewMsg(_msg));
                            return;
                        }

                        console.log(`[Astra] Capture: ${serialized.id} (New: ${msg.isNewMsg})`);
                        
                        if (window.Astra.emit) {
                            console.log(`[Astra] Emitting 'msg' to Python for ${serialized.id}`);
                            window.Astra.emit('msg', serialized);
                        } else if (window.py_onMessage) {
                            console.log(`[Astra] Fallback: py_onMessage for ${serialized.id}`);
                            window.py_onMessage(serialized);
                        }
                    } catch (e) {
                        console.error('[Astra] Error capturing message:', e);
                    }
                };

                window.Store.Msg.on('add', handleNewMsg);
                window.Store.Msg.on('change:body', (msg) => {
                    const s = window.Astra.serializeMsg(msg);
                    if (window.Astra.emit) window.Astra.emit('msg_edit', s);
                });

                window.Astra._msgListenerAttached = true;
                console.log('[Astra] Message pipeline hooked (Elite V24).');
            }
        }

        // Hook Reactions (Special V24/MEX handling)
        if (window.Store.AddonReactionTable) {
            const module = window.Store.AddonReactionTable;
            if (!module._astra_hooked) {
                const ogBulkUpsert = module.bulkUpsert;
                module.bulkUpsert = ((...args) => {
                    if (args[0] && Array.isArray(args[0])) {
                        args[0].forEach(reaction => {
                            if (window.Astra.emit) {
                                window.Astra.emit('reaction', {
                                    id: reaction.id._serialized || reaction.id,
                                    msgId: reaction.reactionParentKey._serialized || reaction.reactionParentKey,
                                    sender: (reaction.author || reaction.from)?._serialized,
                                    emoji: reaction.reactionText,
                                    timestamp: reaction.reactionTimestamp
                                });
                            }
                        });
                    }
                    return ogBulkUpsert.apply(module, args);
                }).bind(module);
                module._astra_hooked = true;
                console.log('[Astra] Reaction pipeline hooked via bulkUpsert.');
            }
        }

        return window.Store;
    };

    // "Fetch Everything" - Deep metadata sync for all entities
    window.Astra.deepSync = async function() {
        const Store = window.Astra.initializeEngine();
        console.log("[Astra] Starting deepSync (Fetch Everything)...");
        
        const tasks = [];
        // 1. Sync Contacts
        const contacts = (Store.ContactRepo && Store.ContactRepo.models) || (Store.Contact && Store.Contact.models) || [];
        contacts.forEach(c => {
            if (c.fetchValue) tasks.push(c.fetchValue().catch(() => {}));
            else if (c.queryContact) tasks.push(c.queryContact().catch(() => {}));
        });
        
        // 2. Sync Group Metadata
        const chats = (Store.ChatRepo && Store.ChatRepo.models) || (Store.Chat && Store.Chat.models) || [];
        chats.forEach(chat => {
            if (chat.isGroup && chat.groupMetadata && chat.groupMetadata.query) {
                tasks.push(chat.groupMetadata.query().catch(() => {}));
            }
        });
        
        await Promise.allSettled(tasks);
        console.log("[Astra] deepSync complete.");
        return true;
    };

    window.Astra.deepScanModules = function(query = '') {
        const results = [];
        const mR = window.Astra.mR;
        const wr = mR && mR.webpackRequire;
        const m = wr && (wr.m || wr.c);
        const regex = new RegExp(query, 'i');
        
        const scan = (mod, id) => {
            if (!mod) return;
            const exports = mod.default || mod;
            const props = Object.keys(exports);
            const idMatch = id.toString().match(regex);
            const propMatch = props.some(p => p.match(regex));
            
            if (!query || idMatch || propMatch) {
                results.push({ id: id.toString(), props: props.filter(p => !p.startsWith('_')) });
            }
        };

        if (m) {
            for (let id in m) {
                if (results.length > 500) break;
                try { scan(wr(id), id); } catch(e) {}
            }
        } else {
            const chunkName = 'webpackChunkwhatsapp_web_client';
            const chunk = window[chunkName] || [];
            for (let c of chunk) {
                if (results.length > 500) break;
                if (c && c[1]) {
                    for (let id in c[1]) {
                        if (results.length > 500) break;
                        try { scan(window.require(id), id); } catch(e) {}
                    }
                }
            }
        }
        return results;
    };

    window.Astra.serializeMsg = (msg) => {
        if (!msg) return null;
        
        const serializeWid = (wid) => {
            if (!wid) return null;
            if (typeof wid === 'string') return wid;
            if (wid._serialized) return wid._serialized;
            if (wid.serialized) return wid.serialized;
            if (wid.id && typeof wid.id === 'string') return wid.id;
            if (wid.id && wid.id._serialized) return wid.id._serialized;
            if (wid.id) return wid.id;
            return String(wid);
        };

        let s = {};
        try {
            if (msg.serialize && typeof msg.serialize === 'function') s = msg.serialize();
            else if (msg.toJSON && typeof msg.toJSON === 'function') s = msg.toJSON();
            else s = {...msg}; 
        } catch (e) { s = {...msg}; }
        
        // Ensure accurate identities
        s.id = serializeWid(msg.id) || s.id;
        if (typeof s.id === 'object' && s.id._serialized) s.id = s.id._serialized;
        
        s.from = serializeWid(msg.from) || s.from;
        s.to = serializeWid(msg.to) || s.to;
        s.author = serializeWid(msg.author) || s.author;
        s.body = msg.caption || msg.body || msg.text || s.body || s.text || "";
        
        // Sanity Check: If body is massive base64 or thumbnail trash, clear it to prevent parsing errors
        if (s.body && s.body.length > 200 && (s.body.includes(';base64,') || s.body.startsWith('9j/'))) {
            console.log(`[Astra] Suppressed massive body content (Length: ${s.body.length})`);
            s.body = "";
        }

        s.type = msg.type || s.type || 'chat';
        s.fromMe = !!(msg.fromMe || (msg.id && msg.id.fromMe) || s.fromMe);
        s.chat_id = serializeWid(msg.id ? msg.id.remote : (msg.from || msg.to)) || s.chat_id;
        s.chatId = s.chat_id; 
        s.timestamp = msg.t || msg.timestamp || s.t || s.timestamp || Math.floor(Date.now() / 1000);
        
        // Aggressive Quoted Identification (Industry Standard Pattern)
        let qid = null;
        try {
            if (msg.quotedMsgId) qid = serializeWid(msg.quotedMsgId);
            else if (msg.quotedMsg && msg.quotedMsg.id) qid = serializeWid(msg.quotedMsg.id);
            else if (msg.contextInfo && msg.contextInfo.stanzaId) {
                // If we only have a stanzaId, we try to reconstruct or find the full ID
                const remote = s.from || s.to;
                const fromMe = false; // Usually true/false depending on context, but stanzaId is often enough if we find it in Store
                qid = msg.contextInfo.stanzaId;
                
                // Search Store for actual msg object to get full serialized ID
                if (window.Store && window.Store.Msg) {
                    const found = window.Store.Msg.getModelsArray().find(m => m.id.id === qid || m.id.stanzaId === qid);
                    if (found) qid = found.id._serialized;
                }
            }
            else if (msg.quotedStanzaID) qid = msg.quotedStanzaID;
            else if (window.Store && window.Store.QuotedMsg) {
                const qObj = window.Store.QuotedMsg.getQuotedMsgObj(msg);
                if (qObj && qObj.id) qid = serializeWid(qObj.id);
            }
        } catch (err) { console.warn('[Astra] Quoted ID extraction error:', err); }

        s.quotedMsgId = qid;
        s.hasQuotedMsg = !!qid;
        s.ack = msg.ack !== undefined ? msg.ack : s.ack;
        s.isNewMsg = !!(msg.isNewMsg || s.isNewMsg);
        s.hasMedia = !!(s.hasMedia || ['image', 'video', 'audio', 'document', 'sticker', 'ptt'].includes(s.type));
        
        // Enrichment: Capture quoted context if available for logic checks
        if (s.hasQuotedMsg && !s.quotedParticipant) {
            try {
                s.quotedParticipant = serializeWid(msg.quotedParticipant || (msg.quotedMsg ? msg.quotedMsg.author : null) || (msg.contextInfo ? msg.contextInfo.participant : null));
                if (!s.quotedParticipant && window.Store && window.Store.QuotedMsg) {
                    const qObj = window.Store.QuotedMsg.getQuotedMsgObj(msg);
                    if (qObj) s.quotedParticipant = serializeWid(qObj.author || qObj.from);
                }
            } catch (err) { }
        }

        if (s.hasQuotedMsg) {
            console.log(`[Astra] serializeMsg: Detected Quoted ID=${s.quotedMsgId} Participant=${s.quotedParticipant}`);
        }

        return s;
    };

    window.Astra.serializeChat = (chat) => {
        if (!chat) return null;
        return {
            id: chat.id._serialized || chat.id,
            name: chat.name || chat.formattedTitle || chat.pushname || (chat.id ? chat.id.user : 'Unknown'),
            isGroup: typeof chat.isGroup === 'function' ? chat.isGroup() : !!chat.isGroup,
            unreadCount: chat.unreadCount || 0,
            timestamp: chat.t || 0,
            archive: !!chat.archive,
            pin: !!chat.pin,
            isReadOnly: !!chat.isReadOnly
        };
    };

    // Auto-init
    setTimeout(() => {
        window.Astra.initializeEngine();
    }, 2000); // Delay slightly to ensure webpack is ready
})();
"""
