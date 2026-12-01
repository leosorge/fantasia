const {questions}=JSON.parse(document.getElementById("data").textContent);
const area=document.getElementById("play");
const navigation=document.getElementById("quiz-navigation");
let i=0,score=0;
function add(tag,text,host=area){
  const element=document.createElement(tag);
  if(text!==null)element.textContent=text;
  host.append(element);
  return element;
}
function button(label,action,host=area){
  const element=add("button",label,host);
  element.type="button";
  element.onclick=action;
  return element;
}
function render(){
  area.replaceChildren();
  navigation.replaceChildren();
  area.scrollTop=0;
  if(i===questions.length){
    add("h2","Quiz completato");
    add("p",score+" / "+questions.length+" risposte corrette");
    if(score>=4){
      add("p","OK!").className="quiz-badge";
    }else{
      const source=document.querySelector("footer a[href]");
      if(source){
        const link=add("a","Vuoi approfondire?");
        link.href=source.href;
        link.target="_blank";
        link.rel="noopener noreferrer";
      }
    }
    button("Ricomincia",()=>{i=0;score=0;render();},navigation).focus();
    return;
  }
  const q=questions[i];
  add("p",(i+1)+"/"+questions.length);
  add("p",q.t).className="question";
  const options=add("div",null);options.className="quiz-options";
  const controls=q.o.map((word,j)=>button(word,()=>answer(j),options));
  const feedback=add("p","");feedback.className="feedback";feedback.setAttribute("role","status");
  const next=button(i+1===questions.length?"Vedi risultato":"Domanda successiva",()=>{
    i++;
    render();
    area.querySelector("button")?.focus({preventScroll:true});
  },navigation);
  next.disabled=true;
  function answer(j){
    if(!next.disabled)return;
    const correct=j===q.answer;
    if(correct)score++;
    controls.forEach((control,k)=>{
      control.disabled=true;
      if(k===q.answer)control.classList.add("good");
      else if(k===j)control.classList.add("bad");
    });
    feedback.textContent=correct?"Risposta corretta.":"Risposta corretta: "+q.o[q.answer]+".";
    if(q.explanation) feedback.textContent+=" "+q.explanation;
    next.disabled=false;
    next.focus({preventScroll:true});
  }
}
render();
