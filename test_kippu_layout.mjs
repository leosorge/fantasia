import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInContext, createContext } from "node:vm";

test("il riquadro segue le tre domande della partita", () => {
  const template = readFileSync(new URL("./assets/kippu-world.html", import.meta.url), "utf8");
  const script = template.match(/<script>\s*'use strict';([\s\S]+?)<\/script>/)[1];
  const questions = [
    {t:"Primo quesito ___",o:{A:"42",B:"48"},answer:"A"},
    {t:"Secondo quesito ___",o:{A:"18",C:"24"},answer:"C"},
    {t:"Terzo quesito ___",o:{A:"12",B:"15",C:"20"},answer:"B"},
  ];
  const elem = () => ({textContent:"",hidden:true,value:0,after(){},focus(){},setAttribute(){}});
  const ids = Object.fromEntries(["distance","overlay","headline","detail","start","question-screen",
    "current-question","current-options","quizHud","music","kippu-data"].map(id=>[id,elem()]));
  ids["kippu-data"].textContent = JSON.stringify(questions);
  const graphics = new Proxy({}, {get(target,key) {
    return target[key] ?? (()=>({addColorStop(){}}));
  }});
  const canvas = {width:960,height:485,getContext:()=>graphics};
  const context = createContext({
    document:{getElementById:id=>ids[id],querySelector:s=>s==="canvas"?canvas:{append(){}},
      querySelectorAll:()=>[],addEventListener(){}},
    window:{addEventListener(){}}, requestAnimationFrame:()=>1,cancelAnimationFrame(){},
  });
  const run = text => runInContext(text,context);
  run(script);
  assert.equal(ids["question-screen"].hidden,true);
  run("ui.start.onclick()");
  assert.equal(ids["question-screen"].hidden,false);
  assert.match(ids["current-question"].textContent,/Primo quesito/);
  assert.match(ids["current-options"].textContent,/↓ B · 48/);
  run("runner.x=815;step(0);hud()");
  assert.match(ids["current-question"].textContent,/Secondo quesito/);
  assert.match(ids["current-options"].textContent,/↑ C · 24/);
  run("runner.x=1715;step(0);hud()");
  assert.match(ids["current-question"].textContent,/Terzo quesito/);
  run("runner.x=2615;step(0);hud();end()");
  assert.equal(ids["question-screen"].hidden,true);
  assert.match(ids.detail.textContent,/Risposte corrette/);
  run("ui.start.onclick()");
  assert.match(ids["current-question"].textContent,/Primo quesito/);
});
