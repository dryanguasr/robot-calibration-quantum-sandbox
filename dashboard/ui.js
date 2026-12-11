"use strict";
const sections = {
  simulation: ["Simulador", "Manipulador y metrología", "Explora la consigna, el movimiento físico simulado y la medición del TCP en una trayectoria sintética."],
  calibration: ["Calibración", "Exactitud en poses de prueba", "Ajusta offsets con las trayectorias de entrenamiento. El mapa y la distribución muestran el error frente a la pose física en trayectorias reservadas."],
  quantum: ["Optimización", "Selección de poses", "Explora la matriz QUBO, los campos de Ising y las configuraciones seleccionadas en las instancias registradas por el piloto."],
  security: ["Seguridad", "Primitivas y calibraciones firmadas", "Consulta las operaciones ejecutadas, sus tiempos y las decisiones del receptor sobre artefactos experimentales."],
  integrated: ["Integrado", "Calibración y control", "Compara los errores de pose y las mediciones de tiempo de los tratamientos en la trayectoria común."]
};
const $ = id => document.getElementById(id);
const element = (tag, text) => {const item = document.createElement(tag); if (text !== undefined) item.textContent = text; return item;};
let active = "simulation", sequence = 0, quantumReady = false;
function select(name,label,values,initial) {
  const row = element("label",label); row.className = "control";
  const s = element("select"); s.name = name;
  for(const [v,l] of values) {const o = element("option", l);o.value=v;s.append(o);}
  s.value=initial;row.append(s);$("controls").append(row);
}
function range(name,label,min,max,initial,unit="",parent=$("controls")) {
  const row = element("label");row.className="control";
  const caption=element("span",label), out=element("output",initial+unit), input=element("input");
  Object.assign(input,{type:"range",min,max,value:initial,name});
  input.addEventListener("input",()=>{out.value=input.value+unit;});caption.append(out);row.append(caption,input);parent.append(row);
}
function group(label) {const group=element("fieldset");group.append(element("legend",label));$("controls").append(group);return group;}
function setControls(stage) {
  const c=$("controls");c.replaceChildren();
  if(["simulation","calibration"].includes(stage)) {
    select("seed","Realización",Array.from({length:5},(_,i)=>[20261+i,20261+i]),20261);
  }
  if(stage==="simulation") {
    select("profile","Severidad",Array.from({length:5},(_,i)=>["L"+i,"L"+i]),"L2");
    select("mode","Movimiento",[["sine","Sinusoide"],["reversal","Inversión de sentido"],["manual","Pose manual"]],"sine");
    range("sample","Muestra",0,80,40);range("azimuth","Ángulo de vista",-180,180,-50,"°");
    const joints=group("Articulaciones (centro de trayectoria)");
    [10,-30,45,0,20,0].forEach((initial,i)=>range("j"+i,"J"+(i+1),-100,100,initial,"°",joints));
    const effects=group("Efectos activos");
    for(const [k,v] of Object.entries({geometry:"Errores geométricos",backlash:"Holgura",hysteresis:"Histéresis",thermal:"Deriva térmica",coupling:"Acoplamiento"})) {
      const l=element("label");l.className="check";const s=element("input");Object.assign(s,{type:"checkbox",checked:true,name:k});l.append(s,element("span",v));effects.append(l);
    }
  } else if(stage==="calibration") {
    const names=["nominal","svd","gauss_newton","lm","trf","huber","soft_l1","multistart"];
    select("method","Algoritmo",names.map(n=>[n,n]),"svd");range("poses","Máximo de poses de ajuste",6,96,24);
  }
  c.closest("aside").hidden=!c.childElementCount;
}
function figure(url,caption) {const f=element("figure"),im=element("img");im.src=url;im.alt=caption;f.append(im,element("figcaption",caption));$("plots").append(f);}
function number(x) {return typeof x==="number"?x.toLocaleString("es-CO",{maximumSignificantDigits:5,useGrouping:false}):(x ?? "Sin dato");}
function render(data) {
  const opts=data.options;
  if(opts && !quantumReady) {
    for (const [id,label] of [["run","Realización"],["case","Instancia de presupuesto"]]) {
      select(id,label,Array.from({length:opts[id]},(_,i)=>[i,id==="run"?String(20261+i):String(i+1)]),"0");
    }
    select("solver","Método",opts.solver.map(s=>[s,s]),"exact");
    $("controls").closest("aside").hidden=false;quantumReady=true;
  }
  $("metrics").replaceChildren();$("plots").replaceChildren();$("tables").replaceChildren();
  for(const [label,val] of Object.entries(data.metrics||{})) {const box=element("div");box.append(element("dt",label),element("dd",number(val)));$("metrics").append(box);}
  if(data.image) figure("data:image/png;base64,"+data.image,sections[active][1]);
  const files=$("files").querySelector("ul");files.replaceChildren();
  for(const name of data.files) {const url="/file?"+new URLSearchParams({stage:active,name});const a=element("a",name);a.href=url;const li=element("li");li.append(a);files.append(li);
    if(/\.(png|svg)$/.test(name)) figure(url,name);}
  for(const t of (data.tables||[])) {
    const heading=element("h2",t.title), scroll=element("div"), table=element("table"),head=element("thead"), labels=element("tr"),body=element("tbody");scroll.className="table-wrap";
    t.columns.forEach(x=>labels.append(element("th",x)));head.append(labels);table.append(head);
    t.rows.forEach(row=>{const tr=element("tr");row.forEach(x=>tr.append(element("td",number(x))));body.append(tr);});
    table.append(body);scroll.append(table);$("tables").append(heading,scroll);
  }
  $("files").hidden=!data.files.length;
  $("status").textContent=data.files.length||data.image?"":"Aún no hay resultados de esta campaña en el directorio seleccionado.";
}
async function load() {
  const ticket=++sequence, params=new URLSearchParams(new FormData($("controls")));
  $("controls").querySelectorAll("[type=checkbox]").forEach(x=>params.set(x.name,x.checked?"1":"0"));
  params.set("stage",active);$("status").textContent="Calculando…";
  try {
    const reply=await fetch("/view?"+params);
    if(!reply.ok)throw Error("La consulta no se pudo completar (HTTP "+reply.status+"). Comprueba los archivos y las dependencias de la campaña.");
    const data=await reply.json();if(ticket===sequence)render(data);
  } catch(e) {if(ticket===sequence)$("status").textContent=e.message;}
}
function activate(key) {active=key;quantumReady=false;
  document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-current",b.dataset.key===key?"page":"false"));
  $("title").textContent=sections[key][1];$("description").textContent=sections[key][2];
  $("plots").replaceChildren();$("metrics").replaceChildren();$("tables").replaceChildren();$("files").hidden=true;
  setControls(key);load();
}
for(const [key,[label]] of Object.entries(sections)){const b=element("button",label);b.dataset.key=key;b.onclick=()=>activate(key);document.querySelector("nav").append(b);}
$("controls").addEventListener("change",load);activate(active);
