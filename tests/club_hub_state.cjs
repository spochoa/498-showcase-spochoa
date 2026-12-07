const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync("backend/static/app.js", "utf8").replace(/loadSession\(\)\.catch\(showError\);\s*$/, "");

function run(script) {
  const app = {querySelectorAll: () => [], replaceChildren(...children) { this.children = children; }};
  const context = vm.createContext({
    assert, appElement: app, window: {addEventListener() {}},
    document: {querySelector: () => app, getElementById: () => null},
    FormData: class { constructor(form) { return [["text", form.input.value]]; } },
    confirm: () => true,
  });
  vm.runInContext(source, context);
  return vm.runInContext(`(async () => { ${script} })()`, context);
}

test("an older screen response cannot replace a newer screen", () => run(`
  let resolve;
  apiRequest = () => new Promise(done => { resolve = done; });
  node = (_, text) => text;
  const pending = renderMyTasks();
  showScreen(++screenRequest, "New screen");
  resolve({tasks: []});
  await pending;
  assert.equal(appElement.children[0], "New screen");
`));

test("saving locks editable fields until the captured values settle", () => run(`
  let release;
  let submit;
  const input = {value: "original"};
  const form = {input, elements: [input], dataset: {}, querySelector: () => null,
    addEventListener(_, callback) { submit = callback; }};
  bindForm(form, fields => {
    assert.equal(fields.text, "original");
    return new Promise(resolve => { release = resolve; });
  });
  const pending = submit({preventDefault() {}});
  assert.equal(input.disabled, true);
  release();
  await pending;
  assert.equal(input.disabled, false);
`));

test("failed navigation and failed save keep the unsaved warning", () => run(`
  formDirty = true;
  draftDirty = true;
  await assert.rejects(leaveForm(async () => { throw Error("offline"); }));
  apiRequest = async () => { throw Error("offline"); };
  await assert.rejects(saveEvent({id: "one", version: 1}, {name: "local"}));
  assert.equal(formDirty, true);
  assert.equal(draftDirty, true);
  showScreen(++screenRequest, "Successful navigation");
  assert.equal(formDirty, false);
  assert.equal(draftDirty, false);
`));

test("a conflict offers only fields edited against the loaded record", () => run(`
  let patch;
  let offered;
  apiRequest = async (path, method, fields) => {
    patch = JSON.stringify(fields);
    throw Object.assign(Error("stale"), {code: "stale_version"});
  };
  showEditConflict = fields => { offered = JSON.stringify(fields); };
  await saveEvent({id: "one", version: 1},
    {name: "My edit", location: "Old room", flyer_links: ["https://example.test"]},
    {name: "Loaded name", location: "Old room", flyer_links: ["https://example.test"]});
  assert.deepEqual(JSON.parse(patch), {name: "My edit", expected_version: 1});
  assert.deepEqual(JSON.parse(offered), {name: "My edit"});
`));
