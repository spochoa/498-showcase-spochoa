const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const { test } = require('node:test');

function chatHarness() {
  const streams = [], requests = [], observers = [];
  const context = vm.createContext({
    document: { querySelector: () => ({}) },
    sessionStorage: { getItem: () => null, setItem() {} },
    MutationObserver: class {
      constructor(callback) { this.callback = callback; observers.push(this); }
      observe() {}
      disconnect() { this.disconnected = true; }
    },
    EventSource: class {
      constructor(url) { this.url = url; this.listeners = {}; streams.push(this); }
      addEventListener(kind, listener) { this.listeners[kind] = listener; }
      close() { this.closed = true; }
      emit(kind, payload) { this.listeners[kind]({type: kind, data: JSON.stringify(payload)}); }
    },
    fetch: async (path) => {
      requests.push(path);
      return {ok:true, status:200, json:async () => ({messages:[], active_turn_id:'second', queued_turn_ids:[]})};
    },
  });
  vm.runInContext(fs.readFileSync('backend/static/app.js','utf8').replace('restoreSession();',''), context);
  vm.runInContext(`const actualRenderMessages = renderMessages; renderMessages = () => {};
    const transcript = {}, status = {}, activity = {}, stop = {isConnected:true};
    const connect = (id) => connectToTurn('a', {id:'u'}, id, transcript, status, activity, stop);`, context);
  return {context, streams, requests, observers, run: (code) => vm.runInContext(code, context)};
}

test('queued chat advances live activity and Stop to the next turn', async () => {
  const h = chatHarness();
  h.run("connect('first'); connect('second');");
  assert.equal(h.streams.length, 1);
  h.streams[0].emit('final', {status:'completed'});
  await new Promise(setImmediate);
  assert.equal(h.streams[0].closed, true);
  assert.match(h.streams[1].url, /second\/events/);
  assert.equal(h.run('stop.hidden'), false);
  h.streams[1].emit('activity', {mode:'delta',text:'second reply'});
  assert.equal(h.run('activity.textContent'), 'second reply');
  h.streams[0].emit('activity', {mode:'delta',text:'stale reply'});
  assert.equal(h.run('activity.textContent'), 'second reply');
  h.run('stop.onclick()');
  await new Promise(setImmediate);
  assert.match(h.requests.at(-1), /second\/stop$/);
});


test('leaving chat closes the stream and pending refresh cannot reopen it', async () => {
  const h = chatHarness();
  h.run("const panel = {isConnected:true}; watchChatScreen(panel,stop); connect('first');");
  h.streams[0].emit('final',{status:'completed'});
  h.run('panel.isConnected = false; stop.isConnected = false;');
  h.observers[0].callback();
  await new Promise(setImmediate);
  assert.equal(h.streams.length,1);
  assert.equal(h.observers[0].disconnected,true);
  assert.equal(h.run('stop.chatStream'),null);

  const live = chatHarness();
  live.run("const panel = {isConnected:true}; watchChatScreen(panel,stop); connect('first'); panel.isConnected = false; stop.isConnected = false;");
  live.observers[0].callback();
  assert.equal(live.streams[0].closed,true);
  live.streams[0].emit('activity',{mode:'delta',text:'late'});
  assert.equal(live.run('activity.textContent'),'');
});

test('scroll following pauses above the bottom and resumes when the reader returns', () => {
  const listeners = {};
  const transcript = {scrollTop:0,clientHeight:100,scrollHeight:100,
    addEventListener: (kind, listener) => {listeners[kind] = listener;}};
  const h = chatHarness();
  h.context.reader = transcript;
  h.run('enableChatFollowing(reader)');
  transcript.scrollHeight = 1000;
  transcript.chatScroll.update();
  assert.equal(transcript.scrollTop,1000);
  listeners.wheel({deltaY:-100});
  transcript.scrollTop = 300;
  listeners.scroll();
  transcript.scrollHeight = 1500;
  transcript.chatScroll.update();
  assert.equal(transcript.scrollTop,300);
  transcript.scrollTop = 1400;
  listeners.scroll();
  transcript.scrollHeight = 1700;
  transcript.chatScroll.update();
  assert.equal(transcript.scrollTop,1700);
});

test('home Jobs clicks open the selected agent without an HTML jobs template', async () => {
  class Node {
    constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.isConnected = false; }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.children = nodes; for (const node of nodes) node.isConnected = true; }
    addEventListener(kind, callback) { this[`on${kind}`] = callback; }
    set innerHTML(markup) {
      assert.match(markup,/Scheduled jobs/);
      this.parts = Object.fromEntries(['.jobs-status','form','.jobs-list','.job-history','.run-conversation','.refresh-jobs','.back-agents'].map(key => [key,new Node(key)]));
      this.parts.form.elements = {run_at:{},kind:{},weekday:{},time:{}};
    }
    querySelector(selector) { return this.parts[selector]; }
  }
  const root = new Node('root'), requests = [];
  const agents = [{id:'first',name:'First',model:'luna'},{id:'second',name:'Second',model:'sol'}];
  const context = vm.createContext({
    document:{querySelector: selector => selector === '#app' ? root : null,createElement:tag => new Node(tag)},
    setTimeout() {},
    fetch: async path => {
      requests.push(path);
      return {ok:true,status:200,json:async () => path === '/api/agents' ? {agents} : {jobs:[]}};
    },
  });
  vm.runInContext(fs.readFileSync('backend/static/app.js','utf8').replace('restoreSession();',''),context);
  for (let index = 0; index < agents.length; index++) {
    await vm.runInContext("showAgentList({id:'user',email:'user@example.com'})",context);
    const list = root.children[0].children.find(node => node.tag === 'ul');
    list.children[index].children.find(node => node.textContent === 'Jobs').onclick();
    await new Promise(setImmediate);
    assert.equal(root.children[0].dataset.agentId,agents[index].id);
    assert.equal(requests.at(-1),`/api/agents/${agents[index].id}/jobs`);
    assert.equal(root.children[0].querySelector('.jobs-status').textContent,'No jobs yet.');
  }
});

test('local scheduling converts dates and recurring presets to existing UTC formats', () => {
  const h = chatHarness();
  h.context.west = {getTimezoneOffset:() => 300};
  h.context.east = {getTimezoneOffset:() => -330};
  assert.equal(h.run("recurringJobCron('daily','09:15','0',west)"),'15 14 * * *');
  assert.equal(h.run("recurringJobCron('weekly','23:30','6',west)"),'30 4 * * 0');
  assert.equal(h.run("recurringJobCron('weekly','00:15','0',east)"),'45 18 * * 6');
  assert.equal(h.run("recurringJobCron('hourly','','',east)"),'30 * * * *');
  assert.throws(() => h.run("recurringJobCron('daily','25:00','0',west)"));
  const prior = process.env.TZ;
  try {
    process.env.TZ = 'America/New_York';
    assert.equal(h.run("localJobTimestamp('2026-11-08T09:15')"),'2026-11-08T14:15:00.000Z');
    assert.equal(h.run("localJobTimestamp('2026-07-08T09:15')"),'2026-07-08T13:15:00.000Z');
    assert.throws(() => h.run("localJobTimestamp('2026-03-08T02:30')"));
    assert.match(h.run("localJobTime('2026-11-08T14:15:00Z')"),/9:15:00 AM EST/);
    assert.match(h.run("localJobTime('2026-07-08T13:15:00Z')"),/9:15:00 AM EDT/);
    assert.equal(h.run("localJobSchedule({type:'cron',expression:'30 4 * * 0'},new Date('2026-11-08T12:00:00Z'))"),'Every week on Saturday at 11:30 PM EST');
    assert.equal(h.run("localJobSchedule({type:'cron',expression:'0 0 1 * *'})"),'Custom recurring schedule');
    process.env.TZ = 'Asia/Kolkata';
    assert.equal(h.run("localJobTimestamp('2026-11-08T09:15')"),'2026-11-08T03:45:00.000Z');
  } finally {
    if (prior === undefined) delete process.env.TZ;
    else process.env.TZ = prior;
  }
});

test('reply downloads validate mentioned regular files and survive history rendering', async () => {
  const h = chatHarness();
  h.run(`
    element = (tag, text, cls) => ({tag, textContent:text, className:cls, children:[], isConnected:true,
      append(...nodes) {this.children.push(...nodes);}, setAttribute() {}});
    const reads = [];
    apiRequest = async (url) => {reads.push(url); return {entries:[
      {name:'report space.txt',kind:'file'}, {name:'directory',kind:'directory'}, {name:'link',kind:'symlink'}]};};
    const message = {changed_files:['notes.txt','notes.txt','../secret'],
      text:'Files: \`/workspace/report space.txt\`, /workspace/directory /workspace/link /workspace/missing /workspace/../secret'};
    const reply = element('article');
  `);
  await h.run("addReplyDownloads({agentId:'owner-agent'},reply,message,new Map())");
  assert.deepEqual(Array.from(h.run('reply.children[0].children.map(n=>n.textContent)')), ['Download notes.txt','Download report space.txt']);
  assert.equal(h.run('reads.length'),1);
  const restored = await h.run("const restored = element('article'); addReplyDownloads({agentId:'owner-agent'},restored,message,new Map()).then(()=>restored.children[0].children.map(n=>n.textContent))");
  assert.deepEqual(Array.from(restored), ['Download notes.txt','Download report space.txt']);
  for (const path of ['../secret','/etc/passwd','/workspace/../secret','a//b','a\\b','']) {
    h.context.candidate = path;
    assert.equal(h.run('workspaceDownloadPath(candidate)'),null);
  }
});

test('reply download uses owning agent route and reports a missing file plainly', async () => {
  const h = chatHarness();
  h.run(`const button = {}, error = {}; apiFileRequest = async (url) => {
    globalThis.downloadURL = url; throw new Error('Not found.');
  };`);
  await h.run("downloadReplyFile('owner-agent','folder/notes space.txt',button,error)");
  assert.equal(h.run('downloadURL'),'/api/agents/owner-agent/workspace/download?path=folder%2Fnotes%20space.txt');
  assert.equal(h.run('error.textContent'),'This file no longer exists.');
  assert.equal(h.run('button.disabled'),false);
});


test('command activity marks only its finished reply and resets for the next turn', async () => {
  const h = chatHarness();
  h.run("apiRequest = async () => ({messages:[{role:'assistant',text:'Done',finished:true}],queued_turn_ids:[]}); connect('shell');");
  h.streams[0].emit('activity', {mode:'command',text:'Running command: touch notes.txt'});
  h.streams[0].emit('final', {status:'completed'});
  await new Promise(setImmediate);
  assert.equal(h.run('transcript.fileActivityReplies.has(0)'),true);
  h.run("transcript.lastFinishedReplyIndex=0; apiRequest = async () => ({messages:[{role:'assistant',text:'Done',finished:true},{role:'assistant',text:'4',finished:true}],queued_turn_ids:[]}); connect('plain');");
  h.streams[1].emit('activity', {mode:'delta',text:'4'});
  h.streams[1].emit('final', {status:'completed'});
  await new Promise(setImmediate);
  assert.equal(h.run('transcript.fileActivityReplies.has(1)'),false);
});

test('Open Files renders for durable changes and live commands, keeps chips, and opens the owning agent', () => {
  const h = chatHarness();
  h.run(`
    element = (tag, text, cls) => ({tag, textContent:text, className:cls, children:[],
      append(...nodes) {this.children.push(...nodes);}, setAttribute() {}});
    let downloadRenders = 0;
    addReplyDownloads = () => {downloadRenders++;};
    showWorkspace = (agentId,user) => {globalThis.openedFiles = {agentId,user};};
    const view = {agentId:'second-agent', chatUser:{id:'owner'}, children:[],
      append(node) {this.children.push(node);}, replaceChildren() {this.children=[];}};
    actualRenderMessages(view,[{role:'assistant',text:'Changed',finished:true,changed_files:['notes.txt']},
      {role:'assistant',text:'4',finished:true,changed_files:[]}]);
  `);
  assert.equal(h.run('view.children[0].children[2].children[0].textContent'),'Files may have changed.');
  assert.equal(h.run('view.children[1].children.length'),2);
  assert.equal(h.run('downloadRenders'),2);
  h.run('view.children[0].children[2].children[1].onclick()');
  assert.equal(h.run('openedFiles.agentId'),'second-agent');
  assert.equal(h.run('openedFiles.user.id'),'owner');
  h.run("view.fileActivityReplies=new Set([0]); actualRenderMessages(view,[{role:'assistant',text:'Shell done',finished:true}]);");
  assert.equal(h.run('view.children[0].children[2].children[1].textContent'),'Open Files');
});
