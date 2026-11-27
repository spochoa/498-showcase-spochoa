"use strict";

const app = document.querySelector("#app");
const navigation = document.querySelector("#navigation");
let user;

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
    catch (error) { showError(error); }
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
    const control = form.querySelector("[type=submit]");
    const password = form.querySelector("[name=password]");
    const data = Object.fromEntries(new FormData(form));
    control.disabled = true;
    try { await submit(data); }
    catch (error) { showError(error, form); }
    finally {
      control.disabled = false;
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
  app.replaceChildren(form);
}

async function submitJoinCodeChange(data) {
  await apiRequest("/api/club/join-code", "PUT", data);
  await renderAccountSettings("Join code changed.");
}

async function submitPromotion(id) {
  await apiRequest(`/api/accounts/${id}/promote`, "POST");
  await renderAccountSettings("Account promoted.");
}

async function submitAccountRemoval(id) {
  if (!confirm("Remove this account and revoke its sessions?")) return;
  await apiRequest(`/api/accounts/${id}`, "DELETE");
  if (id === user.id) {
    user = null;
    await renderApp();
  } else {
    await renderAccountSettings("Account removed.");
  }
}

async function renderAccountSettings(message) {
  const {accounts} = await apiRequest("/api/accounts");
  app.replaceChildren(node("h1", "Accounts"));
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
  navigation.append(button("Accounts", renderAccountSettings), button("Sign out", submitLogout));
  await renderAccountSettings();
}

loadSession().catch(showError);
