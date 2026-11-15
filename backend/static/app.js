const appRoot = document.querySelector("#app");

async function apiRequest(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  if (response.status === 204) return null;
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "The operation could not be completed.");
  return body;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function showMessage(parent, message) {
  const output = element("p", message, "message");
  output.setAttribute("role", "alert");
  parent.append(output);
}

function showLoginScreen(errorMessage) {
  renderAccountScreen("login", errorMessage);
}

function showSignupScreen(errorMessage) {
  renderAccountScreen("signup", errorMessage);
}

function renderAccountScreen(mode, errorMessage) {
  const signingUp = mode === "signup";
  const panel = element("section", undefined, "panel");
  panel.append(element("p", "Personal Assistant Platform", "eyebrow"));
  panel.append(element("h1", signingUp ? "Create your account" : "Sign in"));
  const form = document.createElement("form");
  form.noValidate = true;

  const emailLabel = element("label", "Email");
  const email = document.createElement("input");
  email.type = "email";
  email.name = "email";
  email.autocomplete = "email";
  email.required = true;
  emailLabel.append(email);
  form.append(emailLabel);

  const passwordLabel = element("label", "Password");
  const password = document.createElement("input");
  password.type = "password";
  password.name = "password";
  password.autocomplete = signingUp ? "new-password" : "current-password";
  password.required = true;
  if (signingUp) password.minLength = 12;
  passwordLabel.append(password);
  form.append(passwordLabel);

  if (errorMessage) showMessage(form, errorMessage);
  const submit = element("button", signingUp ? "Create account" : "Sign in");
  submit.type = "submit";
  form.append(submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (signingUp) submitSignup(form, submit);
    else submitLogin(form, submit);
  });
  panel.append(form);

  const switchButton = element(
    "button",
    signingUp ? "Already have an account? Sign in" : "New here? Create an account",
    "link-button",
  );
  switchButton.type = "button";
  switchButton.addEventListener("click", () => {
    if (signingUp) showLoginScreen();
    else showSignupScreen();
  });
  panel.append(switchButton);
  appRoot.replaceChildren(panel);
  email.focus();
}

async function submitSignup(form, submitButton) {
  await submitCredentials(form, submitButton, "/api/auth/signup", showSignupScreen);
}

async function submitLogin(form, submitButton) {
  await submitCredentials(form, submitButton, "/api/auth/login", showLoginScreen);
}

async function submitCredentials(form, submitButton, path, renderError) {
  const values = new FormData(form);
  submitButton.disabled = true;
  const priorMessage = form.querySelector(".message");
  priorMessage?.remove();
  try {
    const result = await apiRequest(path, {
      method: "POST",
      body: JSON.stringify({
        email: values.get("email"),
        password: values.get("password"),
      }),
    });
    showAuthenticatedHome(result.user);
  } catch (error) {
    renderError(error.message);
  }
}

function showAuthenticatedHome(user) {
  showAgentList(user);
}

async function showAgentList(user) {
  const panel = element("section", undefined, "panel");
  panel.append(element("p", user.email, "eyebrow"));
  panel.append(element("h1", "Your agents"));
  try {
    const result = await apiRequest("/api/agents");
    if (result.agents.length === 0) {
      panel.append(element("p", "Create an agent and test its model to get started."));
    } else {
      const list = element("ul", undefined, "agent-list");
      for (const agent of result.agents) {
        const item = document.createElement("li");
        const description = element("div");
        description.append(element("strong", agent.name));
        description.append(element("span", `${agent.model} · ${agent.container_state}`));
        item.append(description);
        const openChat = element("button", "Open chat", "small-button");
        openChat.addEventListener("click", () => showChat(agent.id, user));
        item.append(openChat);
        const workspace = element("button", "Files", "small-button");
        workspace.onclick = () => showWorkspace(agent.id, user);
        item.append(workspace);
        const jobs = element("button", "Jobs", "small-button");
        jobs.onclick = () => showJobs(agent.id, user);
        item.append(jobs);
        list.append(item);
      }
      panel.append(list);
    }
  } catch (error) {
    showMessage(panel, error.message);
  }
  const createButton = element("button", "Create an agent");
  createButton.addEventListener("click", () => showOnboardingScreen(user));
  panel.append(createButton);
  const logoutButton = element("button", "Log out", "secondary");
  logoutButton.addEventListener("click", async () => {
    try {
      await apiRequest("/api/auth/logout", { method: "POST" });
      showLoginScreen();
    } catch (error) {
      showMessage(panel, error.message);
    }
  });
  panel.append(logoutButton);
  appRoot.replaceChildren(panel);
}

function showOnboardingScreen(user, errorMessage) {
  const panel = element("section", undefined, "panel");
  panel.append(element("p", user.email, "eyebrow"));
  panel.append(element("h1", "Create an agent"));
  panel.append(element("p", "We’ll test the selected model before saving the agent."));
  const form = document.createElement("form");
  const nameLabel = element("label", "Agent name");
  const name = document.createElement("input");
  name.name = "name";
  name.required = true;
  name.maxLength = 100;
  nameLabel.append(name);
  form.append(nameLabel);

  const modelLabel = element("label", "Model");
  const model = document.createElement("select");
  model.name = "model";
  for (const [value, label] of [["gpt-6.1-sol", "GPT-6.1 Sol"], ["gpt-6-luna", "GPT-6 Luna"]]) {
    const option = element("option", label);
    option.value = value;
    model.append(option);
  }
  modelLabel.append(model);
  form.append(modelLabel);
  if (errorMessage) showMessage(form, errorMessage);
  const submit = element("button", "Test model and create agent");
  submit.type = "submit";
  form.append(submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submitOnboarding(user, form, submit);
  });
  panel.append(form);
  const back = element("button", "Back to agents", "link-button");
  back.type = "button";
  back.addEventListener("click", () => showAgentList(user));
  panel.append(back);
  appRoot.replaceChildren(panel);
  name.focus();
}

async function submitOnboarding(user, form, submitButton) {
  const values = new FormData(form);
  submitButton.disabled = true;
  submitButton.textContent = "Testing model…";
  try {
    await apiRequest("/api/agents", {
      method: "POST",
      body: JSON.stringify({ name: values.get("name"), model: values.get("model") }),
    });
    showAgentList(user);
  } catch (error) {
    showOnboardingScreen(user, error.message);
  }
}

async function showChat(agentId, user) {
  const panel = element("section", undefined, "panel chat-panel");
  panel.append(element("p", user.email, "eyebrow"));
  panel.append(element("h1", "Chat"));
  const status = element("p", "Loading conversation (starting agent if needed)…", "chat-status");
  const activity = element("pre", "", "chat-activity");
  const transcript = element("div", undefined, "transcript");
  transcript.agentId = agentId;
  transcript.chatUser = user;
  transcript.fileActivityReplies = new Set();
  transcript.tabIndex = 0;
  transcript.setAttribute("aria-label", "Conversation");
  const activityPanel = element("details", undefined, "chat-activity-panel");
  activityPanel.hidden = true;
  activityPanel.append(element("summary", "Live activity"), activity);
  transcript.chatActivity = activityPanel;
  enableChatFollowing(transcript);
  panel.append(status, transcript);
  const stopButton = element("button", "Stop", "stop-button");
  stopButton.hidden = true;
  panel.append(stopButton);
  const form = document.createElement("form");
  const label = element("label", "Message");
  const input = document.createElement("textarea");
  input.name = "message";
  input.rows = 3;
  input.maxLength = 32768;
  input.required = true;
  label.append(input);
  const attachments = addChatAttachments(agentId, form, label);
  const send = element("button", "Send");
  send.type = "submit";
  form.append(send);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    sendChatMessage(agentId, user, form, send, transcript, status, activity, stopButton, attachments);
  });
  panel.append(form);
  const back = element("button", "Back to agents", "link-button");
  back.type = "button";
  back.addEventListener("click", () => showAgentList(user));
  panel.append(back);
  appRoot.replaceChildren(panel);
  watchChatScreen(panel, stopButton);

  try {
    const chat = await apiRequest(`/api/agents/${agentId}/chat`);
    renderMessages(transcript, chat.messages);
    status.textContent = chat.container_state === "starting" ? "Starting agent…" : "Ready";
    const turnId = chat.active_turn_id || chat.queued_turn_ids[0];
    if (turnId) connectToTurn(agentId, user, turnId, transcript, status, activity, stopButton);
  } catch (error) {
    status.textContent = error.message;
  }
  input.focus();
}

function enableChatFollowing(transcript) {
  let following = true;
  transcript.addEventListener("scroll", () => {
    following = transcript.scrollHeight - transcript.clientHeight - transcript.scrollTop <= 32;
  });
  // Pause immediately on upward intent, before the browser dispatches scroll.
  transcript.addEventListener("wheel", (event) => {
    if (event.deltaY < 0) following = false;
  }, { passive: true });
  transcript.chatScroll = {
    isFollowing: () => following,
    update: () => { if (following) transcript.scrollTop = transcript.scrollHeight; },
  };
}

function renderMessages(transcript, messages) {
  const previousTop = transcript.scrollTop;
  transcript.replaceChildren();
  let lastReply = null;
  transcript.lastFinishedReplyIndex = -1;
  const directories = new Map();
  for (const [index, message] of messages.entries()) {
    const bubble = element("article", undefined, `message-bubble ${message.role}`);
    bubble.append(element("span", message.role === "user" ? "You" : "Agent", "message-role"));
    bubble.append(element("p", message.text));
    transcript.append(bubble);
    if (message.role === "assistant") {
      lastReply = bubble;
      if (message.finished && transcript.agentId) {
        transcript.lastFinishedReplyIndex = index;
        addReplyDownloads(transcript, bubble, message, directories);
        if (message.changed_files?.length || transcript.fileActivityReplies?.has(index)) {
          addOpenFilesNotice(transcript, bubble);
        }
      }
    }
  }
  const activity = transcript.chatActivity;
  if (activity) {
    // Keep earlier messages above the current turn's activity and its saved reply below it.
    if (transcript.chatActivityComplete && lastReply) lastReply.before(activity);
    else transcript.append(activity);
  }
  if (transcript.chatScroll?.isFollowing()) transcript.chatScroll.update();
  else transcript.scrollTop = previousTop;
}

function addOpenFilesNotice(transcript, bubble) {
  const notice = element("div", undefined, "reply-files-notice");
  notice.append(element("span", "Files may have changed."));
  const open = element("button", "Open Files", "small-button secondary");
  open.type = "button";
  open.onclick = () => showWorkspace(transcript.agentId, transcript.chatUser);
  notice.append(open);
  bubble.append(notice);
}

function workspaceDownloadPath(path) {
  if (typeof path !== "string") return null;
  const relative = path.startsWith("/workspace/") ? path.slice(11) : path;
  if (!relative || relative.startsWith("/") || /[\\\x00]/.test(relative) || relative.split("/").some((part) => !part || part === "..")) return null;
  return relative.split("/").filter((part) => part !== ".").join("/") || null;
}

function mentionedWorkspaceFiles(text) {
  const paths = new Set();
  // Consume quoted/linked paths first so spaces do not also produce truncated names.
  const patterns = [/`(\/workspace\/[^`\n]+)`/g, /"(\/workspace\/[^"\n]+)"/g, /'(\/workspace\/[^'\n]+)'/g, /\((\/workspace\/[^)\n]+)\)/g, /(\/workspace\/[^\s`'"<>()[\]{}]+)/g];
  let remaining = text;
  for (const [index, pattern] of patterns.entries()) {
    remaining = remaining.replace(pattern, (match, value) => {
      const candidates = index === patterns.length - 1 ? [value, value.replace(/[.,;:!?]+$/, "")] : [value];
      for (const candidate of candidates) {
        let decoded = candidate;
        try { decoded = decodeURIComponent(candidate); } catch { /* Keep literal percent names. */ }
        for (const variant of [candidate, decoded]) {
          const path = workspaceDownloadPath(variant);
          if (path) paths.add(path);
        }
      }
      return " ";
    });
  }
  return [...paths];
}

async function downloadReplyFile(agentId, path, button, errorMessage) {
  button.disabled = true;
  errorMessage.textContent = "";
  try {
    const response = await apiFileRequest(`/api/agents/${agentId}/workspace/download?path=${encodeURIComponent(path)}`);
    const url = URL.createObjectURL(await response.blob());
    const link = element("a");
    link.href = url;
    link.download = path.split("/").at(-1);
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (error) {
    errorMessage.textContent = error.message === "Not found." ? "This file no longer exists." : error.message;
  } finally {
    button.disabled = false;
  }
}

async function addReplyDownloads(transcript, bubble, message, directories) {
  const agentId = transcript.agentId;
  const known = new Set((message.changed_files || []).map(workspaceDownloadPath).filter(Boolean));
  const chips = element("div", undefined, "reply-downloads");
  chips.setAttribute("aria-label", "Files from this reply");
  const errorMessage = element("p", "", "download-error");
  errorMessage.setAttribute("role", "alert");
  bubble.append(chips, errorMessage);
  const addChip = (path) => {
    const button = element("button", `Download ${path}`, "download-chip small-button");
    button.type = "button";
    button.title = `/workspace/${path}`;
    button.onclick = () => downloadReplyFile(agentId, path, button, errorMessage);
    chips.append(button);
    transcript.chatScroll?.update();
  };
  for (const path of known) addChip(path);
  try {
    for (const path of mentionedWorkspaceFiles(message.text)) {
      if (known.has(path)) continue;
      const slash = path.lastIndexOf("/");
      const parent = slash < 0 ? "." : path.slice(0, slash);
      const name = path.slice(slash + 1);
      if (!directories.has(parent)) {
        directories.set(parent, apiRequest(`/api/agents/${agentId}/workspace?path=${encodeURIComponent(parent)}`)
          .catch((error) => { if (error.message === "Not found.") return {entries: []}; throw error; }));
      }
      const listing = await directories.get(parent);
      if (!bubble.isConnected) return;
      if (listing.entries.some((entry) => entry.name === name && entry.kind === "file")) {
        known.add(path);
        addChip(path);
      }
    }
  } catch (error) {
    if (bubble.isConnected) errorMessage.textContent = `Could not check reply files: ${error.message}`;
  }
}

function addChatAttachments(agentId, form, messageLabel) {
  const composer = element("div", undefined, "chat-composer");
  const attach = element("button", "📎", "attach-button");
  attach.type = "button";
  attach.title = "Attach files (up to 10 MiB each)";
  attach.setAttribute("aria-label", "Attach files");
  const picker = document.createElement("input");
  picker.type = "file";
  picker.multiple = true;
  picker.hidden = true;
  const list = element("ul", undefined, "chat-attachments");
  list.setAttribute("aria-label", "Message attachments");
  list.setAttribute("aria-live", "polite");
  composer.append(messageLabel, attach, picker);
  form.append(composer, list);
  attach.onclick = () => picker.click();
  let queue = Promise.resolve();
  const state = { items: [], render };

  function render() {
    list.replaceChildren();
    for (const item of state.items) {
      const row = element("li");
      row.append(element("span", `${item.name} — ${item.error || (item.path ? "Attached" : "Uploading…")}`));
      const remove = element("button", "Remove", "small-button secondary");
      remove.type = "button";
      remove.setAttribute("aria-label", `Remove attachment ${item.name}`);
      remove.onclick = () => { state.items = state.items.filter((entry) => entry !== item); render(); };
      row.append(remove);
      list.append(row);
    }
  }

  async function upload(item, file) {
    try {
      if (file.size > 10 * 1024 * 1024) throw new Error("File exceeds the 10 MiB upload limit.");
      if (!file.name || /[\/\\\x00]/.test(file.name) || [".", ".."].includes(file.name)) throw new Error("Invalid file name.");
      // Share the collision check/write lock across this origin's chat tabs.
      const transfer = async () => {
        const base = `/api/agents/${agentId}/workspace`;
        const directory = await apiRequest(`${base}?path=uploads`);
        const names = new Set(directory.entries.map((entry) => entry.name));
        const dot = file.name.lastIndexOf(".");
        const stem = dot > 0 ? file.name.slice(0, dot) : file.name;
        const extension = dot > 0 ? file.name.slice(dot) : "";
        let name = file.name;
        for (let counter = 1; names.has(name); counter++) name = `${stem} (${counter})${extension}`;
        const path = `uploads/${name}`;
        await apiFileRequest(`${base}/file?path=${encodeURIComponent(path)}`, { method: "PUT", body: file });
        item.name = name;
        item.path = path;
      };
      if (navigator.locks) await navigator.locks.request(`chat-uploads:${agentId}`, transfer);
      else await transfer();
    } catch (error) { item.error = error.message; }
    render();
  }

  picker.onchange = () => {
    for (const file of picker.files) {
      const item = { name: file.name, path: null, error: null, ready: null };
      state.items.push(item);
      item.ready = queue.then(() => upload(item, file));
      queue = item.ready;
    }
    picker.value = "";
    render();
  };
  return state;
}

async function sendChatMessage(agentId, user, form, sendButton, transcript, status, activity, stopButton, attachments) {
  const text = form.elements.message.value;
  if (!text.trim()) return;
  // Freeze this submission; files picked while it sends belong to the next message.
  const selected = attachments.items.slice();
  sendButton.disabled = true;
  try {
    if (selected.length) status.textContent = "Waiting for attachments…";
    await Promise.all(selected.map((item) => item.ready));
    if (selected.some((item) => !item.path)) throw new Error("Remove failed attachments before sending.");
    const paths = selected.map((item) => JSON.stringify(`/workspace/${item.path}`));
    const message = text + (paths.length ? `\n\nAttached files: ${paths.join(", ")}` : "");
    if (new TextEncoder().encode(message).length > 32768) throw new Error("Message and attachment paths exceed the 32 KiB message limit.");
    const result = await apiRequest(`/api/agents/${agentId}/chat/turns`, {
      method: "POST",
      body: JSON.stringify({ message }),
    });
    const bubble = element("article", undefined, "message-bubble user");
    bubble.append(element("span", "You", "message-role"));
    bubble.append(element("p", message));
    transcript.append(bubble);
    if (transcript.chatActivity) transcript.append(transcript.chatActivity);
    transcript.chatScroll?.update();
    if (form.elements.message.value === text) form.elements.message.value = "";
    attachments.items = attachments.items.filter((item) => !selected.includes(item));
    attachments.render();
    status.textContent = result.status === "queued" ? "Queued" : "Starting agent…";
    connectToTurn(agentId, user, result.turn_id, transcript, status, activity, stopButton);
  } catch (error) {
    status.textContent = error.message;
  } finally {
    sendButton.disabled = false;
  }
}

function watchChatScreen(panel, stopButton) {
  const observer = new MutationObserver(() => {
    if (panel.isConnected) return;
    stopButton.chatDisposed = true;
    stopButton.chatStream?.close();
    stopButton.chatStream = null;
    observer.disconnect();
  });
  observer.observe(appRoot, { childList: true });
}

function connectToTurn(agentId, user, turnId, transcript, status, activity, stopButton) {
  // Keep watching the executing turn when another message is queued behind it.
  if (!stopButton.isConnected || stopButton.chatDisposed || stopButton.chatStream) return;
  stopButton.chatRanCommand = false;
  stopButton.chatPreviousReplyIndex = transcript.lastFinishedReplyIndex ?? -1;
  activity.textContent = "";
  transcript.chatActivityComplete = false;
  if (transcript.chatActivity) {
    transcript.chatActivity.hidden = false;
    transcript.chatActivity.open = true;
    transcript.chatActivity.querySelector("summary").textContent = "Live activity";
    transcript.append(transcript.chatActivity);
  }
  transcript.chatScroll?.update();
  stopButton.hidden = false;
  stopButton.onclick = () => stopChatTurn(agentId, turnId, status);
  const cursorKey = `chat-cursor:${user.id}:${agentId}:${turnId}`;
  const cursor = sessionStorage.getItem(cursorKey);
  const after = cursor === null ? "" : `?after=${encodeURIComponent(cursor)}`;
  const stream = new EventSource(
    `/api/agents/${agentId}/chat/turns/${turnId}/events${after}`,
    { withCredentials: true },
  );
  stopButton.chatStream = stream;
  const applyEvent = (event) => {
    if (!stopButton.isConnected || stopButton.chatStream !== stream) return;
    handleTurnEvent(agentId, user, event, transcript, status, activity, cursorKey, stream, stopButton);
  };
  for (const name of ["snapshot", "activity", "status", "final"]) {
    stream.addEventListener(name, applyEvent);
  }
  stream.onerror = () => {
    if (!stopButton.isConnected || stopButton.chatStream !== stream) return;
    status.textContent = "Reconnecting to live activity…";
  };
}

function handleTurnEvent(agentId, user, event, transcript, status, activity, cursorKey, stream, stopButton) {
  if (event.lastEventId) sessionStorage.setItem(cursorKey, event.lastEventId);
  const data = JSON.parse(event.data);
  if (event.type === "snapshot") {
    renderMessages(transcript, data.messages || []);
    status.textContent = data.active_turn_id ? "Turn in progress" : "Conversation restored";
  } else if (event.type === "activity") {
    if (data.mode === "command") stopButton.chatRanCommand = true;
    status.textContent = data.status || "Working…";
    if (data.mode === "delta") activity.textContent += data.text || "";
    else activity.textContent += `${activity.textContent ? "\n" : ""}${data.text || ""}\n`;
    transcript.chatScroll?.update();
  } else if (event.type === "status") {
    status.textContent = data.status === "queued" ? "Queued" : "Agent is working…";
  } else if (event.type === "final") {
    stream.close();
    stopButton.chatStream = null;
    stopButton.hidden = true;
    status.textContent = data.status === "completed" ? "Reply complete." : data.summary_message || data.status;
    transcript.chatActivityComplete = true;
    if (transcript.chatActivity) {
      if (transcript.chatScroll?.isFollowing()) transcript.chatActivity.open = false;
      transcript.chatActivity.querySelector("summary").textContent = `Activity · ${data.status}`;
    }
    transcript.chatScroll?.update();
    const ranCommand = stopButton.chatRanCommand;
    const previousReplyIndex = stopButton.chatPreviousReplyIndex;
    apiRequest(`/api/agents/${agentId}/chat`).then((chat) => {
      if (!stopButton.isConnected || stopButton.chatDisposed) return;
      // Command items are only exposed by live events; keep the notice for this screen.
      // Durable changed_files metadata independently restores notices on history reload.
      if (ranCommand) {
        const index = chat.messages.findLastIndex((message) => message.role === "assistant" && message.finished);
        if (index > previousReplyIndex) (transcript.fileActivityReplies ||= new Set()).add(index);
      }
      renderMessages(transcript, chat.messages);
      const next = chat.active_turn_id || chat.queued_turn_ids[0];
      if (next) connectToTurn(agentId, user, next, transcript, status, activity, stopButton);
    }).catch((error) => { status.textContent = error.message; });
  }
}

async function stopChatTurn(agentId, turnId, status) {
  try {
    const result = await apiRequest(`/api/agents/${agentId}/chat/turns/${turnId}/stop`, { method: "POST" });
    status.textContent = result.status === "completed" ? "Reply complete." : result.summary_message || result.status;
  } catch (error) {
    status.textContent = error.message;
  }
}

async function restoreSession() {
  try {
    const result = await apiRequest("/api/session");
    showAuthenticatedHome(result.user);
  } catch {
    showLoginScreen();
  }
}

restoreSession();

async function apiFileRequest(path, options = {}) {
  const response = await fetch(path, { credentials: "same-origin", ...options });
  if (!response.ok) {
    const body = await response.json();
    throw new Error(body.error || "The file operation could not be completed.");
  }
  return response;
}

function showWorkspace(agentId, user) {
  const panel = element("section", undefined, "panel workspace-panel");
  panel.append(element("h1", "Workspace"));
  const status = element("p", "Starting the container and loading files…", "chat-status");
  status.setAttribute("role", "status");
  const location = element("p", ".", "workspace-path");
  const entries = element("ul", undefined, "workspace-list");
  const preview = element("pre", "Select a file to open it.", "file-preview");
  const up = element("button", "Parent directory", "secondary");
  const refresh = element("button", "Refresh", "secondary");
  const pickerLabel = element("label", "Upload into this directory (up to 10 MiB; replaces a file with the same name)");
  const picker = document.createElement("input");
  picker.type = "file";
  pickerLabel.append(picker);
  const back = element("button", "Back to agents", "link-button");
  back.onclick = () => showAgentList(user);
  panel.append(status, location, up, refresh, pickerLabel, entries, preview, back);
  appRoot.replaceChildren(panel);
  let directory = ".";
  let generation = 0;
  const endpoint = (suffix, path) => `/api/agents/${agentId}/workspace${suffix}?path=${encodeURIComponent(path)}`;
  const childPath = (name) => directory === "." ? name : `${directory}/${name}`;

  async function loadDirectory(path) {
    const ticket = ++generation;
    status.textContent = "Loading files (starting agent if needed)…";
    try {
      const result = await apiRequest(endpoint("", path));
      if (ticket !== generation) return;
      directory = result.path;
      location.textContent = directory;
      entries.replaceChildren();
      up.disabled = directory === ".";
      for (const entry of result.entries) {
        const row = element("li");
        const name = element("button", entry.name, "file-name");
        const path = childPath(entry.name);
        name.disabled = !["file", "directory"].includes(entry.kind);
        name.onclick = () => entry.kind === "directory" ? loadDirectory(path) : openFile(path);
        row.append(name, element("span", `${entry.kind} · ${entry.size} bytes`));
        if (entry.kind === "file") {
          const download = element("button", "Download", "small-button");
          download.onclick = () => downloadFile(path);
          row.append(download);
        }
        entries.append(row);
      }
      status.textContent = result.entries.length ? "Files loaded." : "This directory is empty.";
    } catch (error) {
      if (ticket === generation) status.textContent = error.message;
    }
  }

  async function openFile(path) {
    status.textContent = "Opening file (starting agent if needed)…";
    try {
      const response = await apiFileRequest(endpoint("/file", path));
      if (!response.headers.get("Content-Type").startsWith("text/plain")) {
        await response.body.cancel();
        preview.textContent = "Binary file. Use Download to save it.";
      } else {
        preview.textContent = await response.text();
      }
      status.textContent = path;
    } catch (error) { status.textContent = error.message; }
  }

  async function uploadFile(path, file) {
    picker.disabled = true;
    status.textContent = "Uploading (starting agent if needed)…";
    try {
      if (file.size > 10 * 1024 * 1024) throw new Error("File exceeds the 10 MiB upload limit.");
      await apiFileRequest(endpoint("/file", path), { method: "PUT", body: file });
      await loadDirectory(directory);
    } catch (error) { status.textContent = error.message; }
    finally { picker.disabled = false; picker.value = ""; }
  }

  async function downloadFile(path) {
    status.textContent = "Downloading (starting agent if needed)…";
    try {
      const response = await apiFileRequest(endpoint("/download", path));
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = path.split("/").pop();
      panel.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      status.textContent = "Download ready.";
    } catch (error) { status.textContent = error.message; }
  }

  picker.onchange = () => {
    const file = picker.files[0];
    if (file) uploadFile(childPath(file.name), file);
  };
  up.onclick = () => loadDirectory(directory.split("/").slice(0, -1).join("/") || ".");
  refresh.onclick = () => loadDirectory(directory);
  loadDirectory(".");
}

function localDateTimeValue(date) {
  const pad = (value) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function localJobTimestamp(value) {
  const date = new Date(value);
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value) || !Number.isFinite(date.getTime()) || localDateTimeValue(date) !== value) {
    throw new Error("Choose a valid local date and time. This time may not exist because of daylight saving.");
  }
  return date.toISOString();
}

function recurringJobCron(kind, time, weekday, now = new Date()) {
  const offset = now.getTimezoneOffset();
  const modulo = (value, base) => ((value % base) + base) % base;
  if (kind === "hourly") return `${modulo(offset, 60)} * * * *`;
  if (!["daily", "weekly"].includes(kind) || !/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) {
    throw new Error("Choose a valid recurring time.");
  }
  const [hour, minute] = time.split(":").map(Number);
  // Freeze today's offset; the existing backend evaluates cron exclusively in UTC.
  const utcMinutes = hour * 60 + minute + offset;
  const dayShift = Math.floor(utcMinutes / 1440);
  const clock = modulo(utcMinutes, 1440);
  if (kind === "weekly" && !/^[0-6]$/.test(String(weekday))) throw new Error("Choose a weekday.");
  const day = kind === "weekly" ? modulo(Number(weekday) + dayShift, 7) : "*";
  return `${clock % 60} ${Math.floor(clock / 60)} * * ${day}`;
}

function localJobTime(value, empty = "none") {
  if (!value) return empty;
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric", month: "short", day: "numeric", hour: "numeric",
    minute: "2-digit", second: "2-digit", timeZoneName: "short",
  }).format(new Date(value));
}

function localJobSchedule(schedule, now = new Date()) {
  if (schedule.type === "once") return `Once: ${localJobTime(schedule.run_at)}`;
  const fields = schedule.expression.trim().split(/\s+/);
  const [minute, hour, monthDay, month, weekday] = fields;
  const zone = new Intl.DateTimeFormat(undefined, {timeZoneName: "short"})
    .formatToParts(now).find((part) => part.type === "timeZoneName").value;
  if (fields.length !== 5 || monthDay !== "*" || month !== "*" || !/^\d+$/.test(minute)) return "Custom recurring schedule";
  const modulo = (value, base) => ((value % base) + base) % base;
  if (hour === "*" && weekday === "*") {
    const localMinute = modulo(Number(minute) - now.getTimezoneOffset(), 60);
    return `Every hour at :${String(localMinute).padStart(2, "0")} ${zone}`;
  }
  if (!/^\d+$/.test(hour) || !(weekday === "*" || /^[0-7]$/.test(weekday))) return "Custom recurring schedule";
  const localMinutes = Number(hour) * 60 + Number(minute) - now.getTimezoneOffset();
  const localDay = modulo(Number(weekday) + Math.floor(localMinutes / 1440), 7);
  const clock = modulo(localMinutes, 1440);
  // Format the wall clock independently of today's possible DST gap or overlap.
  const sample = new Date(Date.UTC(2000, 0, 1, Math.floor(clock / 60), clock % 60));
  const time = new Intl.DateTimeFormat(undefined, {hour: "numeric", minute: "2-digit", timeZone: "UTC"}).format(sample);
  const days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  return weekday === "*" ? `Every day at ${time} ${zone}` : `Every week on ${days[localDay]} at ${time} ${zone}`;
}

function showJobs(agentId, user) {
  // Build the screen here: an already-open page can predate the HTML jobs template.
  const panel = element("section", undefined, "panel jobs-panel");
  panel.dataset.agentId = agentId;
  panel.innerHTML = `
    <h1>Scheduled jobs</h1>
    <p class="jobs-status" role="status"></p>
    <form class="job-form">
      <label>Standalone prompt<textarea name="prompt" rows="3" required></textarea></label>
      <label>Schedule<select name="kind" aria-label="Schedule"><option value="once">Once</option><option value="hourly">Every hour</option><option value="daily">Every day</option><option value="weekly">Every week</option></select></label>
      <label>Date and time<input name="run_at" type="datetime-local" required></label>
      <label hidden>Day<select name="weekday" aria-label="Day"><option value="0">Sunday</option><option value="1">Monday</option><option value="2">Tuesday</option><option value="3">Wednesday</option><option value="4">Thursday</option><option value="5">Friday</option><option value="6">Saturday</option></select></label>
      <label hidden>Time<input name="time" type="time" value="09:00"></label>
      <button type="submit">Create job</button>
    </form>
    <p class="jobs-time-note">Times are shown in your local time zone. Recurring times follow the current UTC offset and can shift an hour when daylight saving changes.</p>
    <button class="refresh-jobs secondary" type="button">Refresh jobs</button>
    <ul class="jobs-list"></ul>
    <section class="job-history" aria-label="Selected job run history"></section>
    <section class="run-conversation" aria-label="Selected run conversation"></section>
    <button class="back-agents link-button" type="button">Back to agents</button>`;
  const status = panel.querySelector(".jobs-status");
  const form = panel.querySelector("form");
  const jobList = panel.querySelector(".jobs-list");
  const history = panel.querySelector(".job-history");
  const conversation = panel.querySelector(".run-conversation");
  let selectedJob = null;
  form.elements.run_at.value = localDateTimeValue(new Date(Date.now() + 120000));
  form.elements.weekday.value = String(new Date().getDay());
  form.elements.kind.onchange = () => {
    const once = form.elements.kind.value === "once";
    form.elements.run_at.parentElement.hidden = !once;
    form.elements.run_at.required = once;
    const timed = ["daily", "weekly"].includes(form.elements.kind.value);
    form.elements.time.parentElement.hidden = !timed;
    form.elements.time.required = timed;
    form.elements.weekday.parentElement.hidden = form.elements.kind.value !== "weekly";
  };
  const base = `/api/agents/${agentId}/jobs`;

  async function loadJobs() {
    try {
      const response = await apiRequest(base);
      jobList.replaceChildren();
      for (const job of response.jobs) {
        const row = element("li");
        const schedule = localJobSchedule(job.schedule);
        row.append(element("strong", `${job.creator} · ${job.status}`), element("p", job.prompt),
          element("p", schedule), element("p", `Next run: ${localJobTime(job.next_run_at)}`));
        const runs = element("button", "Run history", "small-button");
        runs.onclick = () => { selectedJob = job.id; conversation.replaceChildren(); loadJobRuns(job.id); };
        row.append(runs);
        const cancel = element("button", job.cancellation_pending ? "Retry cancellation" : "Cancel job", "small-button secondary");
        cancel.disabled = job.status !== "active" && !job.cancellation_pending;
        cancel.onclick = () => cancelJob(job.id, cancel);
        row.append(cancel);
        jobList.append(row);
      }
      if (selectedJob) await loadJobRuns(selectedJob);
      status.textContent = response.jobs.length ? "Jobs loaded." : "No jobs yet.";
    } catch (error) { status.textContent = error.message; }
  }

  async function submitJob() {
    const button = form.querySelector("button");
    button.disabled = true;
    status.textContent = "Saving job…";
    try {
      const kind = form.elements.kind.value;
      const schedule = kind === "once"
        ? { type: "once", run_at: localJobTimestamp(form.elements.run_at.value) }
        : { type: "cron", expression: recurringJobCron(kind, form.elements.time.value, form.elements.weekday.value) };
      const response = await apiRequest(base, { method: "POST", body: JSON.stringify({ prompt: form.elements.prompt.value, schedule }) });
      selectedJob = response.job.id;
      await loadJobs();
    } catch (error) { status.textContent = error.message; }
    finally { button.disabled = false; }
  }

  async function loadJobRuns(jobId) {
    const response = await apiRequest(`${base}/${jobId}/runs`);
    if (selectedJob !== jobId) return;
    history.replaceChildren(element("h2", "Run history"));
    if (!response.runs.length) history.append(element("p", "No runs recorded yet."));
    for (const run of response.runs) {
      const row = element("article", undefined, "job-run");
      row.append(element("strong", run.status), element("p", `Due: ${localJobTime(run.due_at)}`),
        element("p", `Started: ${localJobTime(run.started_at, "not started")} · Finished: ${localJobTime(run.finished_at, "pending")}`),
        element("p", run.summary_message));
      if (run.late) row.append(element("p", "Late run"));
      if (run.catch_up) row.append(element("p", `Catch-up run (${run.coalesced_count} occurrences)`));
      row.append(element("p", `Observed changed files: ${run.changed_files.join(", ") || "none observed"}`));
      if (run.changed_files_incomplete) row.append(element("p", "Changed-file list may be incomplete."));
      if (run.thread_id) {
        const open = element("button", "Open run conversation", "small-button");
        open.onclick = () => openJobRun(jobId, run.id);
        row.append(open);
      }
      history.append(row);
    }
  }

  async function openJobRun(jobId, runId) {
    try {
      const response = await apiRequest(`${base}/${jobId}/runs/${runId}/thread`);
      conversation.replaceChildren(element("h2", "Run conversation"));
      for (const message of response.messages) {
        conversation.append(element("strong", message.role), element("pre", message.text, "file-preview"));
      }
    } catch (error) { status.textContent = error.message; }
  }

  async function cancelJob(jobId, button) {
    button.disabled = true;
    try {
      await apiRequest(`${base}/${jobId}/cancel`, { method: "POST" });
      await loadJobs();
    } catch (error) { status.textContent = error.message; button.disabled = false; }
  }

  form.onsubmit = (event) => { event.preventDefault(); submitJob(); };
  panel.querySelector(".refresh-jobs").onclick = loadJobs;
  panel.querySelector(".back-agents").onclick = () => showAgentList(user);
  appRoot.replaceChildren(panel);
  // Only this read-only refresh repeats; writes always require a user action.
  async function refreshWhileVisible() {
    if (!panel.isConnected) return;
    await loadJobs();
    if (panel.isConnected) setTimeout(refreshWhileVisible, 5000);
  }
  refreshWhileVisible();
}
