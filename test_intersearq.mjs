import test from "node:test";
import assert from "node:assert/strict";
import { scan } from "./intersearQ.mjs";

const now = Date.parse("2026-12-06T12:00:00Z");
const topics = [{name:"Chip e computer",terms:["willow","Tempo","qubit","quantum compiler"]}];
const video = (id,title,description="",tags=[],time="10:00:00") => ({
  id,
  snippet:{title,description,tags,publishedAt:"2026-12-06T"+time+"Z"},
  contentDetails:{duration:"PT8M"},
});

test("titolo prima dell’introduzione, senza tag automatici e coda", async () => {
  const fixtures = [
    video("title","Willow, nuovo chip quantistico","","","08:00:00"),
    video("intro","Risultati di laboratorio","Il gruppo annuncia un nuovo quantum compiler.",[],"11:00:00"),
    video("tag","Tutorial di fotografia","Introduzione alla luce.",["quantum compiler"]),
    video("tail","Tutorial di fotografia","Introduzione alla luce.\nTecniche di ripresa.\nPubblicità: nuovo quantum compiler."),
    video("mixed","Tempo della musica","Si parla anche di quantum."),
    video("hash","Introduzione al marketing","Seguite il profilo #qubit #quantum."),
    video("cross","Discussione generale","Un quantum compiler riduce le operazioni.\nConfronto con Tempo."),
    video("watch","Contenuto del canale seguito"),
  ];
  const request = async (route,params) => {
    if (route==="channels") return {items:[{contentDetails:{relatedPlaylists:{uploads:"playlist"}}}]};
    if (route==="playlistItems") return {items:[{contentDetails:{videoId:"watch"}}]};
    if (route==="search") {
      assert.match(params.q,/"willow" quantum/);
      return {items:fixtures.filter(item=>item.id!=="watch").map(item=>({id:{videoId:item.id}}))};
    }
    if (route==="videos") return {items:fixtures};
    throw new Error(route);
  };
  const result = await scan(topics,{request,now,watchedChannels:[{forHandle:"@canale"}]});
  assert.deepEqual(result.map(item=>item.id),["watch","title","intro","cross"]);
  assert.deepEqual(result[1].tags,[{category:"Chip e computer",term:"willow",evidence:"titolo"}]);
  assert.deepEqual(result[3].tags,[{category:"Chip e computer",term:"quantum compiler",evidence:"introduzione"}]);
});

test("Civivi Qubit: esclude il prodotto omonimo, conserva i qubit pertinenti", async () => {
  const fixtures = [
    video("bad","Recensione e unboxing del coltello Civivi Qubit"),
    video("bad2","CIVIVI Qubit knife review"),
    video("ok1","Che cosa è un qubit?"),
    video("ok2","Un qubit superconduttore per il calcolo quantistico"),
    video("ok3","Unboxing di un processore quantistico: qubit superconduttori"),
    video("ok4","Civivi Qubit e il calcolo quantistico: un confronto terminologico"),
  ];
  const request = async (route,params) => {
    if (route==="search") return {items:fixtures.map(({id})=>({id:{videoId:id}}))};
    if (route==="videos") return {items:fixtures};
    throw new Error(route);
  };
  const result = await scan(topics,{request,now});
  assert.deepEqual(result.map(item=>item.id).sort(),["ok1","ok2","ok3","ok4"]);
});

test("l’omonimo commerciale non rientra tramite un canale seguito", async () => {
  const fixtures = [video("bad","Civivi Qubit knife review"),video("ok","Che cosa è un qubit?")];
  const request = async (route,params) => {
    if (route==="channels") return {items:[{contentDetails:{relatedPlaylists:{uploads:"playlist"}}}]};
    if (route==="playlistItems") return {items:fixtures.map(({id})=>({contentDetails:{videoId:id}}))};
    if (route==="search") return {items:[]};
    if (route==="videos") return {items:fixtures};
    throw new Error(route);
  };
  const result = await scan(topics,{request,now,watchedChannels:[{forHandle:"@canale"}]});
  assert.deepEqual(result.map(item=>item.id),["ok"]);
});

test("Qu-Bit Nebulae: omonimo audio escluso, contenuti quantistici conservati", async () => {
  const fixtures = [
    video("bad","QuBit Nebulae (Unbound Firmware - SC_billow Envelope Reverb)"),
    video("bad2","Qu-Bit Nebulae","Eurorack synthesizer."),
    video("bad3","Addio a Giuseppe Giuseppe Giuseppe Giuseppe Giuseppe.","QuBit Nebulae (Unbound Firmware - SC_billow Envelope Reverb)"),
    video("ok","Che cosa è un qubit?"),
    video("ok2","Quantum computing e qubit: Qu-Bit Nebulae come analogia audio"),
    video("ok3","Qubit e firmware di controllo"),
  ];
  const request = async (route,params) => {
    if(route==="search") return {items:fixtures.map(({id})=>({id:{videoId:id}}))};
    if(route==="videos") return {items:fixtures};
    throw new Error(route);
  };
  const result = await scan(topics,{request,now});
  assert.deepEqual(result.map(item=>item.id).sort(),["ok","ok2","ok3"]);
});
