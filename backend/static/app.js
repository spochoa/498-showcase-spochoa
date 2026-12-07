"use strict";

const app = document.querySelector("#app");
const navigation = document.querySelector("#navigation");
let user;
let screenRequest = 0;

function showScreen(request, ...content) {
  if (request !== screenRequest) return false;
  app.replaceChildren(...content);
  const heading = content[0]?.textContent;
  for (const control of navigation.querySelectorAll("button")) {
    const page = control.textContent === "Board" ? "Event board" : control.textContent;
    if (page === heading) control.setAttribute("aria-current", "page");
    else control.removeAttribute("aria-current");
  }
  formDirty = false;
  draftDirty = false;
  return true;
}

function node(tag, text, attrs = {}) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
  return element;
}

function button(label, action) {
  const element = node("button", label, {type: "button"});
  element.addEventListener("click", async () => {
    element.disabled = true;
    try { await action(); }
    catch (error) { if (element.isConnected) showError(error); }
    finally { element.disabled = false; }
  });
  return element;
}

function showError(error, region = app) {
  let message = region.querySelector(".error");
  if (!message) {
    message = node("p", "", {class: "error", role: "alert"});
    region.prepend(message);
  }
  message.textContent = error.message;
}

function field(label, name, type = "text") {
  const wrapper = node("label", label);
  wrapper.append(node("input", undefined, {name, type, required: ""}));
  return wrapper;
}

async function apiRequest(path, method = "GET", data) {
  const options = {method};
  if (data !== undefined) {
    options.headers = {"Content-Type": "application/json"};
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  if (response.status === 204) return null;
  const body = await response.json();
  if (!response.ok) throw Object.assign(new Error(body.error || "Request failed."), {status: response.status, ...body});
  return body;
}

async function loadSession() {
  try { user = (await apiRequest("/api/session")).user; }
  catch (error) { if (error.status !== 401) throw error; }
  await renderApp();
}

function bindForm(form, submit) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (form.dataset.saving) return;
    const controls = [...form.elements].filter(control => !control.disabled);
    const password = form.querySelector("[name=password]");
    const data = Object.fromEntries(new FormData(form));
    form.dataset.saving = "true";
    controls.forEach(control => { control.disabled = true; });
    try { await submit(data); }
    catch (error) { showError(error, form); }
    finally {
      delete form.dataset.saving;
      controls.forEach(control => { control.disabled = false; });
      if (password) password.value = "";
    }
  });
}

async function submitSignup(data) {
  user = (await apiRequest("/api/auth/signup", "POST", data)).user;
  await renderApp();
}

async function submitLogin(data) {
  user = (await apiRequest("/api/auth/login", "POST", data)).user;
  await renderApp();
}

async function submitLogout() {
  ++screenRequest;
  await apiRequest("/api/auth/logout", "POST");
  user = null;
  await renderApp();
}

function renderAuth(signup = false) {
  const form = node("form", undefined, {class: "auth"});
  const title = signup ? "Create account" : "Sign in";
  form.append(node("h1", title));
  if (signup) form.append(field("Display name", "display_name"));
  form.append(field("Email", "email", "email"), field("Password", "password", "password"));
  if (signup) form.append(field("Club join code", "join_code", "password"));
  form.append(node("button", title, {type: "submit"}), " ",
    button(signup ? "Back to sign in" : "Create account", () => renderAuth(!signup)));
  bindForm(form, signup ? submitSignup : submitLogin);
  showScreen(++screenRequest, form);
}

async function submitJoinCodeChange(data) {
  const request = screenRequest;
  await apiRequest("/api/club/join-code", "PUT", data);
  if (request === screenRequest) await renderAccountSettings("Join code changed.");
}

async function submitPromotion(id) {
  const request = screenRequest;
  await apiRequest(`/api/accounts/${id}/promote`, "POST");
  if (request === screenRequest) await renderAccountSettings("Account promoted.");
}

async function submitAccountRemoval(id) {
  const request = screenRequest;
  if (!confirm("Remove this account and revoke its sessions?")) return;
  await apiRequest(`/api/accounts/${id}`, "DELETE");
  if (id === user.id) {
    user = null;
    await renderApp();
  } else if (request === screenRequest) {
    await renderAccountSettings("Account removed.");
  }
}

async function renderAccountSettings(message) {
  const request = ++screenRequest;
  const {accounts} = await apiRequest("/api/accounts");
  if (!showScreen(request, node("h1", "Accounts"))) return;
  if (message) app.append(node("p", message, {role: "status"}));
  if (user.role === "core") {
    const form = node("form");
    form.append(field("New join code", "join_code", "password"),
      node("button", "Change join code", {type: "submit"}));
    bindForm(form, submitJoinCodeChange);
    app.append(form);
  }
  for (const account of accounts) {
    const row = node("article", undefined, {class: "card"});
    row.append(node("strong", account.display_name),
      node("p", `${account.email} · ${account.role === "core" ? "Core board" : "E-board"}`));
    if (user.role === "core") {
      if (account.role === "eboard") row.append(button("Promote to core board", () => submitPromotion(account.id)), " ");
      row.append(button("Remove account", () => submitAccountRemoval(account.id)));
    }
    app.append(row);
  }
}

async function renderApp() {
  navigation.replaceChildren();
  if (!user) return renderAuth();
  navigation.append(
    button("Calendar", () => leaveForm(renderCalendar)),
    button("Meetings", () => leaveForm(renderMeetings)),
    button("Board", () => leaveForm(renderBoard)),
    button("My Tasks", () => leaveForm(renderMyTasks)),
    button("Accounts", () => leaveForm(renderAccountSettings)),
    button("Sign out", () => leaveForm(submitLogout)),
  );
  await renderBoard();
}


const eventFields = {
  name: ["Event name", "text"],
  event_date: ["Event date", "date"],
  event_time: ["Time", "time"],
  event_type: ["Event type", "text"],
  location: ["Location or Zoom link", "text"],
  description: ["Description (3–5 sentences)", "textarea"],
  director_id: ["Director in charge", "account"],
  marketing_id: ["Marketing member", "account"],
  food_id: ["Food", "food"],
  attendance_url: ["Attendance Google Form link", "url"],
  speaker: ["Speaker", "text"],
  speaker_na: ["Speaker not applicable", "checkbox"],
  agenda_url: ["Agenda link", "url"],
  agenda_na: ["Agenda not applicable", "checkbox"],
  flyer_links: ["Extra flyer links (one per line)", "textarea"],
};
const checklistLabels = {
  flyer: "Flyer", instagram_post: "Instagram post",
  story_before: "Instagram story, day before", story_day: "Instagram story, event day",
};
let month;
let formDirty = false;
let draftDirty = false;

window.addEventListener("beforeunload", event => {
  if (formDirty || draftDirty) event.preventDefault();
});

function leaveForm(action) {
  if ((formDirty || draftDirty) && !confirm("Leave this page and discard unsaved changes?")) return;
  return action();
}

function isoLocalDate(date) {
  return [String(date.getFullYear()).padStart(4, "0"), date.getMonth() + 1, date.getDate()]
    .map(value => String(value).padStart(2, "0")).join("-");
}

async function loadCalendarMonth(first) {
  const end = new Date(first.getFullYear(), first.getMonth() + 1, 0);
  const range = `start=${isoLocalDate(first)}&end=${isoLocalDate(end)}`;
  let offset = 0;
  const events = [];
  do {
    const page = await apiRequest(`/api/events?${range}&offset=${offset}`);
    events.push(...page.events);
    offset = page.next_offset;
  } while (offset !== null);
  return {events, lastDay: end.getDate()};
}

async function renderCalendar() {
  return renderMonth(false);
}

async function renderBoard() {
  return renderMonth(true);
}

async function renderMonth(boardView) {
  const request = ++screenRequest;
  if (!month) {
    const window = await apiRequest("/api/events?start=2000-01-01&end=2000-01-01");
    if (request !== screenRequest) return;
    month = new Date(window.club_today + "T12:00:00");
  }
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  const {events, lastDay} = await loadCalendarMonth(first);
  const heading = node("div", undefined, {class: "actions month-controls"});
  function shift(delta) {
    month = new Date(first.getFullYear(), first.getMonth() + delta, 1);
    return renderMonth(boardView);
  }
  const newEvent = button("New event", () => renderEventForm());
  newEvent.classList.add("primary-action");
  heading.append(button("Previous month", () => shift(-1)),
    node("h2", first.toLocaleDateString(undefined, {month: "long", year: "numeric"})),
    button("Next month", () => shift(1)), newEvent);
  const needsInfo = events.filter(event => !event.cancelled_at && event.missing_fields.length).length;
  const summary = node("p", needsInfo ? `${needsInfo} event${needsInfo === 1 ? "" : "s"} need${needsInfo === 1 ? "s" : ""} details this month.`
    : events.some(event => !event.cancelled_at) ? "Every active event this month has the details it needs."
      : "Nothing on the active calendar yet. Add an event whenever you’re ready.");
  if (boardView) {
    showScreen(request, node("h1", "Event board"), heading, summary, buildBoard(events));
    return;
  }
  const last = isoLocalDate(new Date(first.getFullYear(), first.getMonth(), lastDay));
  const meetingView = await loadMeetings(isoLocalDate(first), last);
  if (request !== screenRequest) return;
  const grid = node("div", undefined, {class: "calendar"});
  for (const day of ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]) grid.append(node("strong", day));
  for (let space = 0; space < first.getDay(); space++) grid.append(node("div"));
  for (let day = 1; day <= lastDay; day++) {
    const cell = node("div", undefined, {class: "calendar-day"});
    const date = isoLocalDate(new Date(first.getFullYear(), first.getMonth(), day));
    cell.append(node("span", String(day)));
    for (const event of events.filter(record => record.event_date === date)) {
      const entry = node("div", undefined, {class: eventStyle(event, "calendar-event")});
      entry.append(button(eventTitle(event), () => openEvent(event.id)), node("small", event.cancelled_at ? "Cancelled" : event.board_stage), renderProgress(event));
      cell.append(entry);
    }
    for (const meeting of meetingView.meetings.filter(item => item.date === date)) {
      cell.append(meetingCard(meeting, meetingView.can_manage, renderCalendar, true));
    }
    grid.append(cell);
  }
  const agenda = node("div", undefined, {class: "mobile-agenda"});
  const entries = [
    ...events.map(event => [event.event_date, () => eventCard(event)]),
    ...meetingView.meetings.map(meeting => [meeting.date, () => meetingCard(meeting, meetingView.can_manage, renderCalendar)]),
  ];
  entries.sort(([firstDate], [secondDate]) => firstDate.localeCompare(secondDate));
  for (const [, render] of entries) agenda.append(render());
  showScreen(request, node("h1", "Calendar"), heading, summary, grid, agenda);
}

function loadMeetings(start, end) {
  return apiRequest(`/api/meetings?start=${start}&end=${end}`);
}

function meetingCard(meeting, canManage, refresh, compact = false) {
  const base = compact ? "meeting-card meeting-compact" : "card meeting-card";
  const card = node("article", undefined, {class: meeting.cancelled ? base + " cancelled" : base});
  card.append(button(`💬 ${meeting.title}`, () => openMeeting(meeting, canManage, refresh)));
  card.append(node("small", compact ? meeting.time : `${meeting.date} · ${meeting.time}`));
  if (meeting.rescheduled) card.append(node("strong", "Rescheduled", {class: "meeting-badge"}));
  if (meeting.cancelled) card.append(node("strong", "Cancelled", {class: "meeting-badge"}));
  if (!compact && meeting.rescheduled) {
    card.append(node("p", `Originally ${meeting.original_date} at ${meeting.original_time}`));
  }
  return card;
}

function meetingDialog(title) {
  const dialog = node("dialog", undefined, {"aria-label": title});
  const panel = node("section", undefined, {class: "meeting-dialog"});
  panel.append(node("h2", title));
  dialog.append(panel);
  dialog.addEventListener("close", () => dialog.remove(), {once: true});
  app.append(dialog);
  dialog.showModal();
  return {dialog, panel};
}

function meetingField(label, name, type, value = "", required = true) {
  const wrapper = field(label, name, type);
  const input = wrapper.querySelector("input");
  input.value = value;
  input.required = required;
  return wrapper;
}

function openMeeting(meeting, canManage, refresh) {
  const {dialog, panel} = meetingDialog(meeting.title);
  panel.append(node("p", `${meeting.date} at ${meeting.time}`));
  if (meeting.rescheduled) panel.append(node("p", `Rescheduled · Originally ${meeting.original_date} at ${meeting.original_time}`));
  if (meeting.cancelled) panel.append(node("p", "Cancelled", {class: "meeting-badge"}));
  if (meeting.location) {
    panel.append(/^https?:\/\//i.test(meeting.location)
      ? node("a", "Open meeting link", {href: meeting.location, target: "_blank", rel: "noopener"})
      : node("p", meeting.location));
  }
  if (canManage) {
    const path = `/api/meetings/${meeting.id}/occurrences/${meeting.original_date}`;
    const update = async (action, values = {}) => {
      await apiRequest(path, "PUT", {action, expected_version: meeting.version, ...values});
      dialog.close();
      await refresh();
    };
    const form = node("form");
    form.append(meetingField("New date", "date", "date", meeting.date),
      meetingField("New time", "time", "time", meeting.time),
      node("button", "Reschedule meeting", {type: "submit"}));
    bindForm(form, data => update("move", data));
    panel.append(form, button(meeting.cancelled ? "Restore meeting" : "Cancel meeting", () => {
      if (meeting.cancelled || confirm("Cancel this meeting?")) return update(meeting.cancelled ? "restore" : "cancel");
    }));
  }
  panel.append(button("Close", () => dialog.close()));
}

function openSchedule(today, schedule) {
  const {dialog, panel} = meetingDialog(schedule ? "Edit repeating schedule" : "New biweekly meeting");
  const form = node("form");
  const tomorrow = new Date(today + "T12:00:00");
  tomorrow.setDate(tomorrow.getDate() + 1);
  const effective = isoLocalDate(tomorrow);
  if (schedule) {
    form.append(node("p", "Changes apply from the effective date. Changes to dates that disappear from the schedule are removed."));
    form.append(meetingField("Effective date", "effective_date", "date", effective));
  }
  form.append(
    meetingField("Meeting name", "title", "text", schedule?.title),
    meetingField("First meeting date", "first_date", "date", schedule?.first_date > effective ? schedule.first_date : schedule ? effective : today),
    meetingField("Time", "meeting_time", "time", schedule?.meeting_time),
    meetingField("Room or meeting link", "location", "text", schedule?.location, false),
    node("button", "Save schedule", {type: "submit"}),
  );
  bindForm(form, async data => {
    if (schedule) {
      await apiRequest(`/api/meetings/${schedule.series_id}`, "PATCH", {...data, expected_version: schedule.version});
    } else {
      await apiRequest("/api/meetings", "POST", data);
    }
    dialog.close();
    await renderMeetings();
  });
  panel.append(form, button("Close", () => dialog.close()));
}

async function openPresidentTransfer() {
  const {accounts} = await apiRequest("/api/accounts");
  const {dialog, panel} = meetingDialog("Transfer presidency");
  const form = node("form");
  const label = node("label", "New president");
  const select = node("select", undefined, {name: "user_id", required: ""});
  select.append(node("option", "Choose a core board member", {value: ""}));
  for (const account of accounts.filter(account => account.role === "core" && account.id !== user.id)) {
    select.append(node("option", account.display_name, {value: account.id}));
  }
  label.append(select);
  form.append(label, node("button", "Transfer presidency", {type: "submit"}));
  bindForm(form, async data => {
    if (!confirm("Transfer permission to manage meetings?")) return;
    await apiRequest("/api/meetings/president", "PUT", data);
    dialog.close();
    await renderMeetings();
  });
  panel.append(form, button("Close", () => dialog.close()));
}

async function renderMeetings() {
  const request = ++screenRequest;
  const current = await apiRequest("/api/events?start=2000-01-01&end=2000-01-01");
  if (request !== screenRequest) return;
  const start = current.club_today;
  const end = new Date(start + "T12:00:00");
  end.setDate(end.getDate() + 41);
  const view = await loadMeetings(start, isoLocalDate(end));
  if (!showScreen(request, node("h1", "Meetings"))) return;
  if (view.can_manage) {
    const controls = node("div", undefined, {class: "actions meeting-controls"});
    controls.append(button("New biweekly meeting", () => openSchedule(start)),
      button("Transfer presidency", openPresidentTransfer));
    app.append(controls);
    if (view.schedules.length) {
      const schedules = node("details", undefined, {class: "card"});
      schedules.append(node("summary", "Edit repeating schedules"));
      for (const schedule of view.schedules) {
        schedules.append(button(schedule.title, () => openSchedule(start, schedule)));
      }
      app.append(schedules);
    }
  }
  app.append(node("h2", "Next six weeks"));
  if (!view.meetings.length) app.append(node("p", "No meetings are scheduled yet."));
  const list = node("div", undefined, {class: "meeting-list"});
  for (const meeting of view.meetings) list.append(meetingCard(meeting, view.can_manage, renderMeetings));
  app.append(list);
}

function eventTitle(event) {
  const icons = [
    [/game/i, "🎲"], [/workshop|training/i, "🛠️"], [/study/i, "📚"],
    [/social|mixer|party/i, "🎉"], [/speaker|talk/i, "🎤"], [/meeting/i, "💬"],
  ];
  const icon = icons.find(([pattern]) => pattern.test(event.event_type))?.[1] ?? "📅";
  return `${icon} ${event.name}`;
}

function renderProgress(event) {
  const meter = node("div", undefined, {class: "event-progress"});
  const {done, total} = event.progress;
  const label = `${done} of ${total} steps done`;
  meter.append(node("progress", undefined, {value: done, max: total, "aria-label": label}), node("small", label));
  return meter;
}

function gapMessage(event) {
  if (!event.missing_fields.length) return "";
  const gap = event.missing_fields[0] === "Location or Zoom link" ? "a location" : event.missing_fields[0].toLowerCase();
  const timing = event.days_until === 0 ? " is today and" : event.days_until > 0
    ? ` is in ${event.days_until} day${event.days_until === 1 ? "" : "s"} and` : "";
  return `${event.name}${timing} still needs ${gap}.`;
}

function eventStyle(event, base) {
  if (event.cancelled_at) return base + " cancelled";
  return event.all_set ? base + " all-set" : base;
}

function eventCard(event) {
  const card = node("article", undefined, {class: eventStyle(event, "card event-card")});
  card.append(node("small", event.event_date), button(eventTitle(event), () => openEvent(event.id)));
  const gap = gapMessage(event);
  if (event.cancelled_at) card.append(node("strong", "Cancelled"));
  else if (event.all_set) card.append(node("strong", "✓ All set", {class: "done-label"}));
  else if (gap) card.append(node("p", gap));
  card.append(renderProgress(event));
  return card;
}

function buildBoard(events) {
  const view = node("div");
  const board = node("div", undefined, {class: "event-board"});
  const columns = [
    ["Needs info", "needs-info", "🧩", "No details to chase here."],
    ["Ready to make", "ready", "⚡", "Ready events will land here."],
    ["In marketing", "marketing", "📣", "Flyer and post work goes here once one is done."],
    ["All set", "finished", "🎉", "Finished events will get their moment here."],
  ];
  for (const [stage, style, icon, empty] of columns) {
    const column = node("section", undefined, {class: `board-column ${style}`});
    const title = node("h2");
    title.append(node("span", icon, {class: "stage-icon", "aria-hidden": "true"}), stage);
    column.append(title);
    const matches = events.filter(event => !event.cancelled_at && event.board_stage === stage);
    if (!matches.length) column.append(node("p", empty, {class: "empty-state"}));
    for (const event of matches) column.append(eventCard(event));
    board.append(column);
  }
  view.append(board);
  const cancelled = events.filter(event => event.cancelled_at);
  if (cancelled.length) {
    const archive = node("section", undefined, {class: "cancelled-board"});
    archive.append(node("h2", "Cancelled events"));
    const cards = node("div", undefined, {class: "event-board"});
    for (const event of cancelled) cards.append(eventCard(event));
    archive.append(cards);
    view.append(archive);
  }
  return view;
}

function launchParty() {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  document.querySelector(".party-shower")?.remove();
  const shower = node("div", undefined, {class: "party-shower", "aria-hidden": "true"});
  const emojis = ["🎉", "🥳", "🎊", "✨", "🪩", "⭐"];
  const pieces = window.innerWidth <= 520 ? 26 : 54;
  for (let index = 0; index < pieces; index++) {
    const piece = node("span", emojis[index % emojis.length]);
    piece.style.setProperty("--left", `${(index + Math.random()) * 100 / pieces}%`);
    piece.style.setProperty("--delay", `${Math.random() * .45}s`);
    piece.style.setProperty("--duration", `${1.2 + Math.random() * .65}s`);
    piece.style.setProperty("--drift", `${Math.random() * 140 - 70}px`);
    piece.style.setProperty("--spin", `${Math.random() * 560 - 280}deg`);
    shower.append(piece);
  }
  document.body.append(shower);
  setTimeout(() => shower.remove(), 2400);
}

function celebrateAllSet(previous, saved, request) {
  if (!previous || previous.all_set || !saved.all_set || saved.cancelled_at || request !== screenRequest) return;
  launchParty();
}

async function openEvent(id) {
  const request = ++screenRequest;
  return renderEventForm(await apiRequest(`/api/events/${id}`), request);
}

function renderReadiness(event) {
  const section = node("section", undefined, {class: eventStyle(event, "card")});
  section.append(node("h2", event.cancelled_at ? "Cancelled" : event.all_set ? "All set 🎉" : event.board_stage), renderProgress(event),
    node("p", `Event information: ${event.information_status}`));
  if (event.cancelled_at && event.cancellation_reason) section.append(node("p", event.cancellation_reason));
  if (!event.cancelled_at && event.missing_fields.length) section.append(node("p", gapMessage(event)));
  if (event.missing_fields.length) {
    const list = node("ul");
    for (const label of event.missing_fields) list.append(node("li", label));
    section.append(node("p", "Missing details"), list);
  }
  return section;
}

function renderChecklist(event, interactive = true) {
  const section = node("section", undefined, {class: "card"});
  section.append(node("h2", event.marketing_complete ? "Marketing complete" : "Marketing checklist"));
  const list = node("ul");
  for (const [item, label] of Object.entries(checklistLabels)) {
    const state = event.checklist[item];
    const line = node("li");
    line.append(node("span", `${label} · ${state.due_date}${state.completed_at ? " · Done" : ""}`));
    if (state.late) line.append(" ", node("strong", "Late: post now", {class: "error"}));
    if (interactive) line.append(" ", button(state.completed_at ? "Reopen" : "Mark done",
      () => leaveForm(() => submitChecklistItem(event, item, !state.completed_at))));
    list.append(line);
  }
  section.append(list);
  if (interactive && !event.marketing_complete) {
    section.append(button("Complete", () => leaveForm(() => submitMarketingComplete(event))),
      node("p", "Complete marks the flyer and Instagram post done."));
  }
  return section;
}

function eventControl(key, [label, type], event, accounts) {
  const wrapper = node("label", label);
  const attrs = {name: key};
  let control;
  if (type === "account" || type === "food") {
    control = node("select", undefined, attrs);
    control.append(node("option", "Unassigned", {value: ""}));
    if (type === "food") control.append(node("option", "No food", {value: "no-food"}));
    for (const account of accounts) control.append(node("option", account.display_name, {value: account.id}));
  } else if (type === "textarea") {
    control = node("textarea", undefined, {...attrs, rows: "3"});
  } else {
    control = node("input", undefined, {...attrs, type});
  }
  if (type === "checkbox") control.checked = Boolean(event?.[key]);
  else control.value = key === "flyer_links" ? (event?.[key] || []).join("\n") : event?.[key] || "";
  if (type === "food" && event?.food_na) control.value = "no-food";
  if (key === "name" || key === "event_date") control.required = true;
  wrapper.append(control);
  return wrapper;
}

function formEventData(form, data) {
  for (const key of ["director_id", "marketing_id", "event_time"]) data[key] ||= null;
  for (const key of ["speaker_na", "agenda_na"]) data[key] = form.elements[key].checked;
  data.food_na = data.food_id === "no-food";
  data.food_id = data.food_na ? null : data.food_id || null;
  data.flyer_links = data.flyer_links.split("\n").map(link => link.trim()).filter(Boolean);
  return data;
}

async function renderEventForm(event, request = ++screenRequest) {
  if (request !== screenRequest) return;
  const {accounts} = await apiRequest("/api/accounts");
  const form = node("form");
  const fields = node("div", undefined, {class: "event-fields"});
  for (const [key, labels] of Object.entries(eventFields)) fields.append(eventControl(key, labels, event, accounts));
  form.append(fields, node("button", "Save event", {type: "submit"}));
  form.addEventListener("input", () => { formDirty = true; });
  const loadedFields = formEventData(form, Object.fromEntries(new FormData(form)));
  bindForm(form, data => {
    if (draftDirty && !confirm("Save event details and discard unsaved draft edits?")) return;
    return saveEvent(event, formEventData(form, data), loadedFields);
  });
  if (!showScreen(request, node("h1", event ? eventTitle(event) : "New event"), form)) return;
  if (!event) return;
  form.before(renderReadiness(event));
  app.append(renderChecklist(event));
  const actions = node("div", undefined, {class: "actions"});
  actions.append(event.cancelled_at
    ? button("Restore event", () => leaveForm(() => submitCancellation(event, false)))
    : button("Cancel event", () => openCancellationDialog(event)));
  if (user.role === "core") actions.append(button("Delete event", () => leaveForm(() => submitEventDeletion(event))));
  app.append(actions);
  const drafts = node("section", undefined, {class: "drafts card"});
  app.append(drafts);
  try {
    const reply = await apiRequest(draftPath(event));
    if (request === screenRequest) renderDrafts(drafts, event, reply.drafts);
  } catch (error) {
    showError(error, drafts);
  }
}

function changedFields(fields, baseline) {
  const changes = Object.fromEntries(Object.entries(fields).filter(
    ([key, value]) => JSON.stringify(value) !== JSON.stringify(baseline[key]),
  ));
  if ("food_id" in changes || "food_na" in changes) {
    changes.food_id = fields.food_id;
    changes.food_na = fields.food_na;
  }
  return changes;
}

async function saveEvent(event, data, baseline) {
  const editedFields = event && baseline ? changedFields(data, baseline) : data;
  const request = screenRequest;
  try {
    const saved = event
      ? await apiRequest(`/api/events/${event.id}`, "PATCH", {...editedFields, expected_version: event.version})
      : await apiRequest("/api/events", "POST", data);
    if (request === screenRequest) {
      formDirty = false;
      await renderEventForm(saved, request);
      celebrateAllSet(event, saved, request);
    }
  } catch (error) {
    if (error.code !== "stale_version") throw error;
    if (request !== screenRequest) return;
    await showEditConflict(editedFields, () => loadConflictLatest(event.id), saveEvent,
      latest => discardLocalConflict(latest, renderEventForm), eventFields);
  }
}

async function loadConflictLatest(id) {
  return apiRequest(`/api/events/${id}`);
}

function discardLocalConflict(latest, render) {
  return render(latest);
}

function applySelectedConflictFields(latest, local, selected, save) {
  const choices = Object.fromEntries(selected.map(control => [control.value, local[control.value]]));
  if ("food_id" in choices) choices.food_na = local.food_na;
  return save(latest, choices);
}

async function showEditConflict(local, load, save, discard, labels) {
  const request = screenRequest;
  const latest = await load();
  if (request !== screenRequest) return;
  const panel = node("section", undefined, {class: "card conflict"});
  panel.append(node("h2", "Review the latest version"),
    node("p", "Select the values you want to reapply. The other fields keep their latest values."));
  const controls = [];
  for (const [key, value] of Object.entries(local)) {
    if (key === "food_na") continue;
    const isFood = key === "food_id";
    if (JSON.stringify(value) === JSON.stringify(latest[key]) && (!isFood || local.food_na === latest.food_na)) continue;
    const control = node("input", undefined, {type: "checkbox", value: key});
    const label = node("label", labels[key][0]);
    const compare = node("div", undefined, {class: "comparison"});
    compare.append(node("p", `Your value: ${JSON.stringify(isFood && local.food_na ? "No food" : value)}`),
      node("p", `Latest value: ${JSON.stringify(isFood && latest.food_na ? "No food" : latest[key])}`));
    label.prepend(control);
    panel.append(label, compare);
    controls.push(control);
  }
  panel.append(button("Save selected changes", () =>
    applySelectedConflictFields(latest, local, controls.filter(control => control.checked), save)),
  " ", button("Discard local changes", () => discard(latest)));
  app.querySelector(".conflict")?.remove();
  app.prepend(panel);
  panel.scrollIntoView();
}

async function eventAction(event, suffix, method, data = {}) {
  const request = screenRequest;
  try {
    return await apiRequest(`/api/events/${event.id}${suffix}`, method,
      {...data, expected_version: event.version});
  } catch (error) {
    if (error.code !== "stale_version") throw error;
    if (request === screenRequest) await openEvent(event.id);
    throw new Error("This event changed. Review the latest details and try again.");
  }
}

async function submitChecklistItem(event, item, completed) {
  const request = screenRequest;
  const saved = await eventAction(event, `/checklist/${item}`, "PUT", {completed});
  await renderEventForm(saved, request);
  celebrateAllSet(event, saved, request);
}

async function submitMarketingComplete(event) {
  const request = screenRequest;
  const saved = await eventAction(event, "/complete", "POST");
  await renderEventForm(saved, request);
  celebrateAllSet(event, saved, request);
}

async function submitEventDeletion(event) {
  if (!confirm("Delete this event?")) return;
  const request = screenRequest;
  await eventAction(event, "", "DELETE");
  if (request === screenRequest) await renderCalendar();
}

function openCancellationDialog(event) {
  const dialog = node("dialog", undefined, {"aria-labelledby": "cancel-heading"});
  const form = node("form", undefined, {method: "dialog"});
  const explanation = node("label", "Reason (optional)");
  explanation.append(node("textarea", undefined, {name: "reason", rows: "3", maxlength: "1000"}));
  form.append(node("h2", "Cancel this event?", {id: "cancel-heading"}),
    node("p", "The event stays visible. Marketing will see a reminder to take down the post."),
    explanation, node("button", "Confirm cancellation", {type: "submit"}), " ",
    button("Keep event", () => dialog.close()));
  bindForm(form, data => leaveForm(async () => {
    await submitCancellation(event, true, data.reason);
    if (dialog.isConnected) dialog.close();
  }));
  dialog.append(form);
  dialog.addEventListener("close", () => dialog.remove(), {once: true});
  app.append(dialog);
  dialog.showModal();
}

async function submitCancellation(event, cancel, reason = "") {
  const request = screenRequest;
  const saved = await eventAction(event, cancel ? "/cancel" : "/restore", "POST", cancel ? {reason} : {});
  await renderEventForm(saved, request);
}

async function renderMyTasks() {
  const request = ++screenRequest;
  const {tasks, cancelled} = await apiRequest("/api/my-tasks");
  if (!showScreen(request, node("h1", "My Tasks"))) return;
  if (!tasks.length && !cancelled.length) app.append(node("p", "All quiet here. Events will show up when you’re assigned to marketing."));
  for (const event of tasks) {
    const section = node("article", undefined, {class: eventStyle(event, "card")});
    section.append(button(eventTitle(event), () => openEvent(event.id)),
      node("p", `${event.event_date} · ${event.task_status}`),
      node("p", event.director_name || "Director not assigned"));
    if (event.missing_fields.length) section.append(node("p", `Missing: ${event.missing_fields.join(", ")}`));
    section.append(renderProgress(event), renderChecklist(event, false));
    app.append(section);
  }
  if (cancelled.length) {
    const section = node("section");
    section.append(node("h2", "Cancelled"));
    for (const event of cancelled) {
      const card = eventCard(event);
      card.append(node("p", "Take down the post if it's already up."));
      if (event.cancellation_reason) card.append(node("p", event.cancellation_reason));
      section.append(card);
    }
    app.append(section);
  }
}


const draftLabels = {caption: "Instagram caption", flyer_notes: "Flyer notes", agenda: "Agenda outline"};

function draftPath(event, suffix = "") {
  return `/api/events/${event.id}/drafts${suffix}`;
}

function confirmDraftReplacement(drafts, kinds) {
  const protectedKinds = kinds.filter(kind => ["accepted", "edited"].includes(drafts[kind]?.state));
  if (!protectedKinds.length) return {proceed: true, confirm_replace: false};
  const names = protectedKinds.map(kind => draftLabels[kind]).join(", ");
  const proceed = confirm(`Replace the saved drafts for ${names}?`);
  return {proceed, confirm_replace: proceed};
}

function renderDrafts(region, event, drafts) {
  const status = node("div", undefined, {role: "status"});
  const agenda = node("input", undefined, {type: "checkbox"});
  const include = node("label", "Include an agenda outline");
  include.prepend(agenda);
  const generate = button("Generate", () => submitGenerate(region, event, drafts, agenda.checked));
  region.replaceChildren(node("h2", "Drafts"), node("p",
    "Event edits leave saved drafts as they are. Review the text against the current event details."),
  include, generate, status);
  for (const [kind, title] of Object.entries(draftLabels)) {
    const draft = drafts[kind];
    const card = node("article", undefined, {class: "card"});
    card.append(node("h3", title));
    if (draft) {
      card.append(node("p", draft.state), node("p", draft.text, {class: "draft-text"}));
    } else {
      card.append(node("p", "No draft yet."));
    }
    const actions = node("div", undefined, {class: "actions"});
    if (draft?.state === "proposed") {
      actions.append(button("Accept", () => submitAcceptDraft(region, event, drafts, kind)));
    }
    actions.append(button(draft ? "Edit" : "Write draft", () => beginEditDraft(region, event, drafts, kind, card)));
    if (draft) {
      const note = node("input", undefined, {type: "text", maxlength: "1000", "aria-label": `Revision note for ${title}`});
      const noteLabel = node("label", "Optional revision note");
      noteLabel.append(note);
      actions.append(noteLabel, button("Redo", () => submitRedoDraft(region, event, drafts, kind, note.value)));
    }
    card.append(actions);
    region.append(card);
  }
}

async function runDraftAction(region, event, action, retry) {
  if (region.dataset.busy) return;
  const status = region.querySelector("[role=status]");
  status.replaceChildren();
  region.dataset.busy = "true";
  const controls = [...region.querySelectorAll("button,input,textarea")].filter(control => !control.disabled);
  controls.forEach(control => { control.disabled = true; });
  try {
    const {drafts} = await action();
    if (!region.isConnected) return;
    draftDirty = false;
    renderDrafts(region, event, drafts);
  } catch (error) {
    if (error.status === 409) {
      status.append(node("p", error.message, {class: "error"}));
      status.append(button("Load latest drafts", async () => {
        if (draftDirty && !confirm("Discard unsaved draft edits?")) return;
        const reply = await apiRequest(draftPath(event));
        if (!region.isConnected) return;
        draftDirty = false;
        renderDrafts(region, event, reply.drafts);
      }));
    } else {
      status.append(node("p", error.message, {class: "error"}));
      if (retry) status.append(button("Retry", retry));
    }
  } finally {
    delete region.dataset.busy;
    controls.forEach(control => { control.disabled = false; });
  }
}

function allowDraftAction() {
  return !draftDirty || confirm("Continue and discard unsaved draft edits if this action succeeds?");
}

function submitGeneration(region, event, drafts, kinds, suffix, fields, retry) {
  if (!allowDraftAction()) return;
  const confirmation = confirmDraftReplacement(drafts, kinds);
  if (!confirmation.proceed) return;
  const expected_versions = Object.fromEntries(kinds.map(kind => [kind, drafts[kind]?.version ?? 0]));
  return runDraftAction(region, event, () => apiRequest(draftPath(event, suffix), "POST", {
    ...fields, expected_versions, confirm_replace: confirmation.confirm_replace,
  }), retry);
}

function submitGenerate(region, event, drafts, include_agenda) {
  const kinds = include_agenda ? Object.keys(draftLabels) : ["caption", "flyer_notes"];
  return submitGeneration(region, event, drafts, kinds, "/generate", {include_agenda},
    () => submitGenerate(region, event, drafts, include_agenda));
}

function submitRedoDraft(region, event, drafts, kind, note) {
  return submitGeneration(region, event, drafts, [kind], `/${kind}/redo`, {note},
    () => submitRedoDraft(region, event, drafts, kind, note));
}

function submitAcceptDraft(region, event, drafts, kind) {
  if (!allowDraftAction()) return;
  return runDraftAction(region, event, () => apiRequest(draftPath(event, `/${kind}/accept`), "POST",
    {expected_version: drafts[kind].version}));
}

function beginEditDraft(region, event, drafts, kind, card) {
  if (draftDirty && !confirm("Discard the current unsaved draft edits?")) return;
  region.querySelector(".draft-editor")?.remove();
  const form = node("form", undefined, {class: "draft-editor"});
  const label = node("label", `Edit ${draftLabels[kind]}`);
  const input = node("textarea", undefined, {name: "text", rows: "6", required: "", maxlength: "8000"});
  input.value = drafts[kind]?.text ?? "";
  input.addEventListener("input", () => { draftDirty = true; });
  label.append(input);
  form.append(label, node("button", "Save draft", {type: "submit"}), " ",
    button("Cancel", () => { draftDirty = false; form.remove(); }));
  bindForm(form, data => submitEditDraft(region, event, kind, drafts[kind], data));
  card.append(form);
  input.focus();
}

async function submitEditDraft(region, event, kind, draft, data) {
  try {
    const result = await apiRequest(draftPath(event, `/${kind}`), "PUT", {
      ...data, expected_version: draft?.version ?? 0,
    });
    if (!region.isConnected) return;
    draftDirty = false;
    app.querySelector(".conflict")?.remove();
    renderDrafts(region, event, result.drafts);
  } catch (error) {
    if (error.code !== "stale_version") throw error;
    if (!region.isConnected) return;
    const reloadDrafts = async () => (await apiRequest(draftPath(event))).drafts;
    const clearConflict = () => {
      draftDirty = false;
      app.querySelector(".conflict")?.remove();
    };
    await showEditConflict(changedFields(data, {text: draft?.text ?? ""}), async () => {
      const drafts = await reloadDrafts();
      return {text: "", ...drafts[kind], drafts};
    }, (latest, selected) => Object.hasOwn(selected, "text")
      ? submitEditDraft(region, event, kind, latest.drafts[kind], selected)
      : clearAndRender(latest),
    clearAndRender, {text: [draftLabels[kind]]});

    function clearAndRender(latest) {
      clearConflict();
      renderDrafts(region, event, latest.drafts);
    }
  }
}

document.getElementById("club-logo")?.addEventListener("click", launchParty);
loadSession().catch(showError);
