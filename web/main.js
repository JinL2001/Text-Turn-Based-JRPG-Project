const $ = (id) => document.getElementById(id);

let sessionId = localStorage.getItem("rpg_session_id") || null;

function escapeHtml(s){
  return s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
}

function addLogLine(line){
  const div = document.createElement("div");
  div.className = `log-line type-${line.type || "narration"}`;
  div.innerHTML = `<span class="speaker">${escapeHtml(line.speaker || "")}</span>： <span class="text">${escapeHtml(line.text || "")}</span>`;
  $("log").appendChild(div);
}

function renderState(state){
  $("playerName").textContent = state.player_name;
  $("statusLine").textContent = `HP ${state.player.hp}/${state.player.max_hp} · 精力 ${state.player.energy}/${state.player.max_energy}`;

  // log
  $("log").innerHTML = "";
  for (const line of state.log) addLogLine(line);
  $("log").scrollTop = $("log").scrollHeight;

  // story
  $("nodeTitle").textContent = state.node.title ? `当前位置：${state.node.title}` : "—";
  renderChoices(state.node);

  // battle
  if (state.battle.in_battle){
    $("battleBlock").style.display = "block";
    $("storyBlock").style.display = "none";
    const e = state.battle.enemy;
    $("enemyLine").textContent = `${e.name} (HP ${e.hp}/${e.max_hp}, 精力 ${e.energy}/${e.max_energy})`;
    $("turnLine").textContent = `回合：${state.battle.turn}`;
    renderBattleControls(state);
  } else {
    $("battleBlock").style.display = "none";
    $("storyBlock").style.display = "block";
  }
}

function renderChoices(node){
  const choices = node.choices || [];
  $("choices").innerHTML = "";
  // input if needed
  if (node.expects_input){
    $("inputRow").style.display = "flex";
  } else {
    $("inputRow").style.display = "none";
  }

  for (const c of choices){
    const wrap = document.createElement("div");
    wrap.className = "choice";
    const btn = document.createElement("button");
    btn.textContent = c.label || c.id;
    btn.onclick = () => choose(c.id);
    wrap.appendChild(btn);
    $("choices").appendChild(wrap);
  }
}

function renderBattleControls(state){
  // skills: always show a subset (you can expand later)
  const skillIds = ["attack","guard","firebolt","shadow_bite"];
  $("skillSelect").innerHTML = "";
  for (const sid of skillIds){
    const opt = document.createElement("option");
    opt.value = sid;
    opt.textContent = sid;
    $("skillSelect").appendChild(opt);
  }

  // items from inventory
  $("itemSelect").innerHTML = "";
  for (const it of state.inventory){
    const opt = document.createElement("option");
    opt.value = it.id;
    opt.textContent = `${it.name} x${it.count}`;
    $("itemSelect").appendChild(opt);
  }
}

async function api(path, body=null, method="POST"){
  const init = {method, headers: {"Content-Type":"application/json"}};
  if (body) init.body = JSON.stringify(body);
  const r = await fetch(path, init);
  return await r.json();
}

async function newGame(){
  const res = await api("/api/new_game", {});
  if (!res.ok) return alert("创建失败");
  sessionId = res.session_id;
  localStorage.setItem("rpg_session_id", sessionId);
  renderState(res.state);
}

async function loadState(){
  if (!sessionId){
    await newGame();
    return;
  }
  const r = await fetch(`/api/state?session_id=${encodeURIComponent(sessionId)}`);
  const res = await r.json();
  if (!res.ok){
    await newGame();
    return;
  }
  renderState(res.state);
}

async function choose(choiceId){
  const userInput = $("freeInput").value || "";
  const res = await api("/api/story/choice", {session_id: sessionId, choice_id: choiceId, user_input: userInput});
  if (!res.ok){
    alert(res.error || "失败");
    return;
  }
  $("freeInput").value = "";
  renderState(res.state);
}

async function useSkill(){
  const sid = $("skillSelect").value;
  const res = await api("/api/battle/action", {session_id: sessionId, action:"skill", skill_id: sid});
  if (!res.ok){
    alert(res.error || "失败");
    return;
  }
  renderState(res.state);
}

async function useItem(){
  const iid = $("itemSelect").value;
  const res = await api("/api/battle/action", {session_id: sessionId, action:"item", item_id: iid});
  if (!res.ok){
    alert(res.error || "失败");
    return;
  }
  renderState(res.state);
}

async function autopilot(){
  const res = await api("/api/battle/autopilot", {session_id: sessionId});
  if (!res.ok){
    alert(res.error || "失败（可能没开 LLM_PLAYER_AUTOPILOT=1）");
    return;
  }
  renderState(res.state);
}

async function talk(){
  const npcName = $("npcName").value.trim();
  const npcText = $("npcText").value.trim();
  if (!npcName || !npcText) return;
  const res = await api("/api/npc/talk", {session_id: sessionId, npc_name: npcName, player_text: npcText});
  if (!res.ok){
    alert(res.error || "失败");
    return;
  }
  $("npcText").value = "";
  renderState(res.state);
}

$("btnNew").onclick = newGame;
$("btnClear").onclick = () => {$("log").innerHTML="";};
$("btnSubmitInput").onclick = () => {/* input is sent with choice */ alert("选择一个选项时会携带输入");};
$("btnUseSkill").onclick = useSkill;
$("btnUseItem").onclick = useItem;
$("btnAuto").onclick = autopilot;
$("btnTalk").onclick = talk;

loadState();
