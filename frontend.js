(function () {
  const apiBase = String(window.MEDFICHA_API_BASE || (location.protocol === "file:" ? "http://127.0.0.1:8000" : location.origin)).replace(/\/$/, "");
  let token = null, user = null, clinicList = [], clinic = null, role = null;
  let clients = [], professionals = [], appointments = [], anamneses = [], intakeToken = null;
  let publicClinics = [], publicProfessionals = [], publicClinicId = null, publicBookingToken = null, publicClientName = null;
  let publicAppointment = {professionalId:null,startTime:null};

  const labels = ["SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM"];
  const clinicPath = () => clinic ? "/api/v1/clinics/" + clinic.clinic_id : "";
  const dateLabel = value => { const p=String(value||"").slice(0,10).split("-"); return p.length===3?p[2]+"/"+p[1]+"/"+p[0]:"—"; };
  const esc = value => String(value == null ? "" : value).replace(/[&<>\"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const toast = (message, type) => { const node = document.getElementById("toast"); node.textContent = message; node.className = "toast ativo" + (type ? " " + type : ""); setTimeout(() => node.classList.remove("ativo"), 3500); };
  async function request(path, options) {
    const config = Object.assign({method:"GET"}, options || {}), headers = new Headers(config.headers || {});
    if (token) headers.set("Authorization", "Bearer " + token);
    if (intakeToken && path.startsWith("/api/v1/public/intake")) headers.set("Authorization", "Intake " + intakeToken);
    if (config.body && typeof config.body !== "string") { headers.set("Content-Type", "application/json"); config.body = JSON.stringify(config.body); }
    config.headers = headers;
    const response = await fetch(apiBase + path, config);
    if (response.status === 204) return null;
    let body = null; try { body = await response.json(); } catch (_) {}
    if (!response.ok) { if (response.status === 401 && token) await logout(false); throw new Error(body && body.detail ? body.detail : "Falha na API."); }
    return body;
  }
  async function publicRequest(path, options, bookingToken) {
    const config=Object.assign({method:"GET"},options||{}),headers=new Headers(config.headers||{});
    if(bookingToken)headers.set("Authorization","Booking "+bookingToken);
    if(config.body&&typeof config.body!=="string"){headers.set("Content-Type","application/json");config.body=JSON.stringify(config.body);}
    config.headers=headers;
    const response=await fetch(apiBase+path,config);
    if(response.status===204)return null;
    let body=null;try{body=await response.json();}catch(_){}
    if(!response.ok)throw new Error(body&&body.detail?body.detail:"Falha no fluxo público.");
    return body;
  }

  function allowed(id) {
    const rules = {cadastro:["owner","admin","attendant"],clientes:["owner","admin","attendant"],profissional:["owner","admin"],"agenda-profissional":["owner","admin","professional"],"agendar-publico":["owner","admin","attendant"],"agenda-cliente":[]};
    return Boolean(clinic && (!rules[id] || rules[id].includes(role)));
  }
  function syncAccess() {
    document.getElementById("btnLoginNav").style.display = token ? "none" : "inline-block";
    document.getElementById("btnSair").style.display = token ? "inline-block" : "none";
    document.getElementById("btnMinhaFicha").style.display = "none";
    const clinicPanel = document.getElementById("btnPainelClinica");
    clinicPanel.style.display = token && ["owner","admin","attendant"].includes(role) ? "inline-block" : "none";
    document.querySelectorAll(".btn-modulo[data-modal]").forEach(button => {
      const ok = allowed(button.dataset.modal); button.classList.toggle("desativo", !ok); button.classList.toggle("ativo", ok);
      button.textContent = ok ? "🔓 Abrir Módulo →" : "🔐 Acessar após Login";
      button.onclick = () => !token ? window.abrirModal("login") : ok ? window.abrirModal(button.dataset.modal) : toast("Seu papel não tem acesso a este módulo.", "vermelho");
      const status = button.parentElement.querySelector(".status");
      if (status) { status.textContent = ok ? "✅ LIBERADO" : "🔒 REQUER ACESSO"; status.className = "status " + (ok ? "publico" : "lock"); }
    });
    clinicPicker();
  }
  function clinicPicker() {
    const nav = document.querySelector("nav .container"); let wrap = document.getElementById("clinicPickerWrap");
    if (!token || clinicList.length < 2) { if (wrap) wrap.remove(); return; }
    if (!wrap) { wrap = document.createElement("div"); wrap.id = "clinicPickerWrap"; wrap.style.cssText = "display:flex;align-items:center;gap:6px;margin:0 auto 0 18px;color:var(--azul-escuro);font-weight:700"; wrap.innerHTML = '<label for="clinicPicker">Clínica</label><select id="clinicPicker"></select>'; nav.insertBefore(wrap, nav.querySelector(".nav-links")); }
    const select = document.getElementById("clinicPicker"); select.innerHTML = clinicList.map(m => '<option value="' + esc(m.clinic_id) + '">' + esc(m.clinic_name) + " · " + esc(m.role) + "</option>").join(""); select.value = clinic.clinic_id;
    select.onchange = async () => { clinic = clinicList.find(m => m.clinic_id === select.value); role = clinic.role; syncAccess(); try { await loadData(); } catch (e) { toast(e.message,"vermelho"); } };
  }
  async function login() {
    const box = document.getElementById("loginError"); box.textContent = "Conectando à API de desenvolvimento…";
    try {
      const result = await request("/api/v1/auth/login", {method:"POST",body:{email:document.getElementById("loginUser").value.trim(),password:document.getElementById("loginPass").value}});
      token = result.access_token; user = result.user; clinicList = await request("/api/v1/auth/memberships");
      if (!clinicList.length) throw new Error("Conta sem vínculo com clínica ativa.");
      clinic = clinicList[0]; role = clinic.role; document.getElementById("loginPass").value = "";
      syncAccess(); window.fecharModal("login"); await loadData(); toast("Sessão iniciada para " + user.full_name + ".", "azul");
    } catch (e) { token=null;user=null;clinicList=[];clinic=null;role=null;syncAccess();box.textContent=e.message;box.style.color="var(--vermelho)"; }
  }
  async function logout(notify) {
    const old = token; token = null;
    if (old) try { await fetch(apiBase + "/api/v1/auth/logout", {method:"POST",headers:{Authorization:"Bearer " + old}}); } catch (_) {}
    user=null;clinicList=[];clinic=null;role=null;clients=[];professionals=[];appointments=[];anamneses=[];syncAccess();renderClients();renderProfessionals();
    if (notify !== false) toast("Sessão encerrada.","azul");
  }
  async function loadData() {
    if (!clinic) return;
    const staff = ["owner","admin","attendant"].includes(role);
    const pending = [request(clinicPath()+"/professionals"),request(clinicPath()+"/appointments"),staff?request(clinicPath()+"/clients"):Promise.resolve([])];
    if (staff) pending.push(request(clinicPath()+"/anamneses"));
    const data=await Promise.all(pending); professionals=data[0]||[];appointments=data[1]||[];clients=data[2]||[];anamneses=staff?data[3]||[]:[];
    fillClients();renderClients();renderProfessionals();renderAppointments();renderAdminAppointments();renderAnamneses();
  }
  function fillClients() {
    ["agCliente","cliente-ficha"].forEach(id=>{const select=document.getElementById(id);if(!select)return;const prior=select.value;select.innerHTML='<option value="">Selecione um cliente</option>'+clients.filter(c=>c.is_active).map(c=>'<option value="'+esc(c.id)+'">'+esc(c.full_name)+"</option>").join("");if(clients.some(c=>c.id===prior&&c.is_active))select.value=prior;});
  }
  function renderClients() {
    const body=document.getElementById("tabelaCli");if(!body)return;document.getElementById("contadorCli").textContent=String(clients.length);
    body.innerHTML=clients.length?clients.map(c=>'<tr><td class="cel-nome">👤 '+esc(c.full_name)+'</td><td>'+esc(c.phone||"—")+'</td><td>'+esc(dateLabel(c.birth_date))+'</td><td>'+esc(c.cpf||"—")+'</td><td>'+esc(c.gender||"—")+'</td><td>'+(c.is_active?'<button class="btn-editar" onclick="editarCliente(\''+esc(c.id)+'\')">Editar</button> <button class="btn-excluir" onclick="excluirCliente(\''+esc(c.id)+'\')">Inativar</button>':"Inativo")+'</td></tr>').join(""):'<tr><td colspan="6"><div class="vazio-msg">Nenhum cliente cadastrado.</div></td></tr>';
  }
  function newClient() { ["cliId","cliNome","cliTel","cliNasc","cliCpf"].forEach(id=>document.getElementById(id).value="");document.getElementById("cliGenero").value="";document.getElementById("formCliTitulo").textContent="➕ Cadastrar Novo Cliente";document.getElementById("formCli").classList.add("ativo"); }
  function editClient(id) { const c=clients.find(x=>x.id===id);if(!c)return;document.getElementById("formCli").classList.add("ativo");document.getElementById("formCliTitulo").textContent="✏️ Editar Cliente";document.getElementById("cliId").value=c.id;document.getElementById("cliNome").value=c.full_name||"";document.getElementById("cliTel").value=c.phone||"";document.getElementById("cliNasc").value=c.birth_date||"";document.getElementById("cliCpf").value=c.cpf||"";document.getElementById("cliGenero").value=c.gender||""; }
  async function saveClient() {
    const id=document.getElementById("cliId").value, body={full_name:document.getElementById("cliNome").value.trim(),phone:document.getElementById("cliTel").value.trim()||null,birth_date:document.getElementById("cliNasc").value||null,cpf:document.getElementById("cliCpf").value.trim()||null,gender:document.getElementById("cliGenero").value||null,is_active:true};
    try{await request(clinicPath()+"/clients"+(id?"/"+id:""),{method:id?"PUT":"POST",body:body});await loadData();document.getElementById("formCli").classList.remove("ativo");toast("Cliente salvo.","azul");}catch(e){toast(e.message,"vermelho");}
  }
  async function deactivateClient(id) { if(!confirm("Inativar este cliente? O histórico será preservado."))return;try{await request(clinicPath()+"/clients/"+id,{method:"DELETE"});await loadData();}catch(e){toast(e.message,"vermelho");} }
  function workString(p){return(p.work_days||[]).map(d=>labels[d.weekday]+" "+String(d.work_start).slice(0,5)+"–"+String(d.work_end).slice(0,5)).join(", ")||"Sem expediente";}
  function renderProfessionals() {
    const table=document.getElementById("tabelaProf");if(table){document.getElementById("contadorProf").textContent=String(professionals.length);table.innerHTML=professionals.length?professionals.map(p=>'<tr><td>'+esc(p.full_name)+'</td><td>'+esc(p.phone||"—")+'</td><td>'+(p.work_days||[]).map(d=>'<span class="mini-dia">'+esc(labels[d.weekday])+'</span>').join("")+'</td><td>'+esc(workString(p))+'</td><td>'+esc((p.work_days||[]).filter(d=>d.break_start).map(d=>String(d.break_start).slice(0,5)+"–"+String(d.break_end).slice(0,5)).join(", ")||"—")+'</td><td>'+(p.is_active&&role==="owner"||p.is_active&&role==="admin"?'<button class="btn-editar" onclick="editarProfissional(\''+esc(p.id)+'\')">Editar</button> <button class="btn-excluir" onclick="excluirProfissional(\''+esc(p.id)+'\')">Inativar</button>':p.is_active?"Ativo":"Inativo")+'</td></tr>').join(""):'<tr><td colspan="6"><div class="vazio-msg">Nenhum profissional cadastrado.</div></td></tr>';}
    const select=document.getElementById("profAgendaSel");if(select){const old=select.value;select.innerHTML=professionals.filter(p=>p.is_active).map(p=>'<option value="'+esc(p.id)+'">'+esc(p.full_name)+"</option>").join("");if(professionals.some(p=>p.id===old&&p.is_active))select.value=old;}
    const cards=document.getElementById("profSelectGrid");if(cards)cards.innerHTML=professionals.filter(p=>p.is_active).map(p=>'<div class="prof-card" onclick="selecionarProfAg(this,\''+esc(p.id)+'\')"><strong>'+esc(p.full_name)+'</strong><br><small>'+esc(workString(p))+'</small></div>').join("")||'<div class="vazio-msg">Nenhum profissional ativo.</div>';
  }
  function syncDays(existing) {
    const host=document.getElementById("profWorkdayDetails");if(!host)return;
    host.innerHTML=Array.from(document.querySelectorAll("#diasCheck input:checked")).map(box=>{const n=["SEG","TER","QUA","QUI","SEX","SÁB","DOM"].indexOf(box.value),old=(existing||[]).find(d=>d.weekday===n),get=(key,fallback)=>old&&old[key]?String(old[key]).slice(0,5):fallback;return '<div class="campo-intervalo" style="margin-top:8px"><strong>'+esc(box.value)+'</strong><div class="horario-pares"><input type="time" data-day="'+n+'" data-key="work_start" value="'+get("work_start","08:00")+'"><span>até</span><input type="time" data-day="'+n+'" data-key="work_end" value="'+get("work_end","17:00")+'"><span>pausa</span><input type="time" data-day="'+n+'" data-key="break_start" value="'+get("break_start","12:00")+'"><span>até</span><input type="time" data-day="'+n+'" data-key="break_end" value="'+get("break_end","13:00")+'"></div></div>';}).join("");
  }
  function captureDays() {
    const values = {};
    document.querySelectorAll("#profWorkdayDetails [data-day]").forEach(input => {
      const key = input.dataset.day;
      if (!values[key]) values[key] = {weekday:Number(key)};
      values[key][input.dataset.key] = input.value || null;
    });
    return Object.values(values);
  }
  function newProfessional(){document.getElementById("formProf").classList.add("ativo");document.getElementById("profId").value="";document.getElementById("profNome").value="";document.getElementById("profTel").value="";document.querySelectorAll("#diasCheck input").forEach(x=>x.checked=false);syncDays([]);}
  function editProfessional(id){const p=professionals.find(x=>x.id===id);if(!p)return;document.getElementById("formProf").classList.add("ativo");document.getElementById("profId").value=p.id;document.getElementById("profNome").value=p.full_name;document.getElementById("profTel").value=p.phone||"";document.querySelectorAll("#diasCheck input").forEach(box=>box.checked=(p.work_days||[]).some(d=>labels[d.weekday]===box.value));syncDays(p.work_days||[]);}
  async function saveProfessional(){const id=document.getElementById("profId").value,days=Array.from(new Set(Array.from(document.querySelectorAll("#diasCheck input:checked")).map(box=>labels.indexOf(box.value))));if(!days.length){toast("Selecione ao menos um dia de trabalho.","vermelho");return;}const body={full_name:document.getElementById("profNome").value.trim(),phone:document.getElementById("profTel").value.trim()||null,is_active:true,work_days:days.map(n=>{const value=key=>document.querySelector('[data-day="'+n+'"][data-key="'+key+'"]')?.value||null;return{weekday:n,work_start:value("work_start"),work_end:value("work_end"),break_start:value("break_start"),break_end:value("break_end")};})};try{await request(clinicPath()+"/professionals"+(id?"/"+id:""),{method:id?"PUT":"POST",body:body});await loadData();document.getElementById("formProf").classList.remove("ativo");}catch(e){toast(e.message,"vermelho");}}
  async function deactivateProfessional(id){if(!confirm("Inativar este profissional? O histórico será preservado."))return;try{await request(clinicPath()+"/professionals/"+id,{method:"DELETE"});await loadData();}catch(e){toast(e.message,"vermelho");}}
  function clinicParts(iso){const values=new Intl.DateTimeFormat("en-CA",{timeZone:clinic?.timezone_name||"UTC",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).formatToParts(new Date(iso));const p={};values.forEach(x=>p[x.type]=x.value);return{date:p.year+"-"+p.month+"-"+p.day,time:p.hour+":"+p.minute};}
  function selectType(el,type){document.querySelectorAll(".tipo-card").forEach(x=>x.classList.remove("selecionado"));el.classList.add("selecionado");agendamentoAtual.tipo=type;}
  function selectProfessional(el,id){document.querySelectorAll("#profSelectGrid .prof-card").forEach(x=>x.classList.remove("selecionado"));el.classList.add("selecionado");publicAppointment.professionalId=id;publicAppointment.startTime=null;updateSlots();}
  async function updateSlots(){const date=document.getElementById("agData").value,host=document.getElementById("horariosAg");if(!publicBookingToken){host.textContent="Preencha primeiro a ficha cadastral.";return;}if(!publicAppointment.professionalId||!date){host.textContent="Selecione profissional e data.";return;}host.textContent="Buscando horários disponíveis…";try{const query=new URLSearchParams({professional_id:publicAppointment.professionalId,appointment_date:date});const result=await publicRequest("/api/v1/public/clinics/"+encodeURIComponent(publicClinicId)+"/availability?"+query.toString(),{},publicBookingToken);host.innerHTML=result.slots.length?result.slots.map(v=>{const value=String(v).slice(0,5);return'<button type="button" class="horario" onclick="selecionarHorarioAg(this,\''+value+'\')">'+value+'</button>';}).join(""):'<div class="vazio-msg">Não há horários disponíveis nesta data.</div>';}catch(e){host.textContent=e.message;}}
  function chooseSlot(el,value){document.querySelectorAll("#horariosAg .horario").forEach(x=>x.classList.remove("selecionado"));el.classList.add("selecionado");publicAppointment.startTime=value;}
  function updateSlots(){const dayValue=document.getElementById("agData").value,p=professionals.find(x=>x.id===agendamentoAtual.profId),host=document.getElementById("horariosAg");if(!p||!dayValue){host.textContent="Selecione profissional e data.";return;}const weekday=(new Date(dayValue+"T12:00:00Z").getUTCDay()+6)%7,day=(p.work_days||[]).find(x=>x.weekday===weekday);if(!day){host.textContent="Profissional sem expediente neste dia.";return;}const min=v=>{const a=v.split(":").map(Number);return a[0]*60+a[1];},busy=appointments.filter(a=>a.status!=="cancelled"&&clinicParts(a.starts_at).date===dayValue&&(a.professional_id===p.id||a.client_id===document.getElementById("agCliente").value)).map(a=>clinicParts(a.starts_at).time),slots=[];for(let n=min(String(day.work_start).slice(0,5));n+60<=min(String(day.work_end).slice(0,5));n+=60){const value=String(Math.floor(n/60)).padStart(2,"0")+":"+String(n%60).padStart(2,"0"),pause=day.break_start&&day.break_end&&n<min(String(day.break_end).slice(0,5))&&n+60>min(String(day.break_start).slice(0,5));slots.push({value:value,pause:pause,used:busy.includes(value)});}host.innerHTML=slots.map(x=>x.pause?'<div class="horario intervalo">'+x.value+' 🍽️</div>':x.used?'<div class="horario intervalo">'+x.value+' ❌</div>':'<div class="horario" onclick="selecionarHorarioAg(this,\''+x.value+'\')">'+x.value+'</div>').join("");}
  function chooseSlot(el,value){document.querySelectorAll("#horariosAg .horario").forEach(x=>x.classList.remove("selecionado"));el.classList.add("selecionado");agendamentoAtual.horario=value;}
  async function createAppointment(){const date=document.getElementById("agData").value;if(!publicBookingToken||!publicAppointment.professionalId||!date||!publicAppointment.startTime){toast("Selecione profissional, data e horário.","vermelho");return;}const trap=document.getElementById("publicBookingWebsite").value.trim();try{const result=await publicRequest("/api/v1/public/clinics/"+encodeURIComponent(publicClinicId)+"/appointments",{method:"POST",body:{professional_id:publicAppointment.professionalId,appointment_date:date,start_time:publicAppointment.startTime,duration_minutes:60,website:trap}},publicBookingToken);const professional=publicProfessionals.find(p=>p.id===result.professional_id);document.getElementById("resumoAg").textContent="Cliente: "+result.client_name+"\\nProfissional: "+(result.professional_name||professional?.full_name||"")+"\\nTipo: Avaliação\\nData: "+dateLabel(date)+" às "+publicAppointment.startTime+"\\nStatus: "+result.status;document.getElementById("msgAgendamento").classList.add("ativo");document.getElementById("btnConfirmarAgendamento").disabled=true;publicBookingToken=null;publicAppointment.startTime=null;toast("Agendamento confirmado.","azul");}catch(e){toast(e.message,"vermelho");}}
  const appointmentLabel = a => ({date:clinicParts(a.starts_at).date,time:clinicParts(a.starts_at).time,display:new Date(a.starts_at).toLocaleDateString("pt-BR",{timeZone:clinic?.timezone_name})});
  function renderAppointments(){const body=document.getElementById("tabelaAgendamentos");if(!body)return;document.getElementById("contadorAg").textContent=String(appointments.length);body.innerHTML=appointments.length?appointments.map(a=>{const v=appointmentLabel(a);return"<tr><td>"+esc(a.client_name)+"</td><td>"+esc(a.client_phone||"—")+"</td><td>"+esc(a.appointment_type)+"</td><td>"+esc(a.professional_name)+"</td><td>"+esc(v.display)+"</td><td>"+esc(v.time)+"</td><td>"+esc(a.status)+"</td><td>"+(a.status!=="cancelled"?'<button onclick="cancelarAgendamento(\''+esc(a.id)+'\')">Cancelar</button>':"—")+"</td></tr>";}).join(""):'<tr><td colspan="8"><div class="vazio-msg">Nenhum agendamento.</div></td></tr>';}
  function renderAdminAppointments(){const body=document.getElementById("tabelaAgendamentosAdmin");if(!body)return;document.getElementById("badge-ag").textContent=String(appointments.length);body.innerHTML=appointments.length?appointments.map(a=>{const v=appointmentLabel(a);return"<tr><td>"+esc(a.client_name)+"</td><td>"+esc(a.appointment_type)+"</td><td>"+esc(a.professional_name)+"</td><td>"+esc(v.display)+"</td><td>"+esc(v.time)+"</td><td>"+esc(a.status)+"</td></tr>";}).join(""):'<tr><td colspan="6"><div class="vazio-msg">Nenhum agendamento.</div></td></tr>';}
  async function cancelAppointment(id){if(!confirm("Cancelar este agendamento?"))return;try{await request(clinicPath()+"/appointments/"+id+"/cancel",{method:"POST"});await loadData();}catch(e){toast(e.message,"vermelho");}}
  function renderAnamneses(){const host=document.getElementById("listaFichas-cad");if(!host)return;const filter=document.getElementById("filtro-cad").value,rows=filter==="todas"?anamneses:anamneses.filter(x=>x.status===filter),manager=role==="owner"||role==="admin";document.getElementById("badge-cadastro").textContent=String(anamneses.length);host.innerHTML=rows.length?rows.map(a=>'<div class="ficha-card"><div class="ficha-topo"><div class="ficha-info"><h4>'+esc(a.client_name)+'</h4><div class="meta">Versão '+esc(a.questionnaire_version)+' · '+esc(new Date(a.created_at).toLocaleString("pt-BR"))+'</div></div><span class="status-tag">'+esc(a.status)+'</span></div>'+(manager?'<button class="btn-salvar" onclick="verFicha(\''+esc(a.id)+'\')">Abrir ficha autorizada</button>':'<small>Respostas ocultas para o papel atendente</small>')+'<div id="ficha-detail-'+esc(a.id)+'"></div></div>').join(""):'<div class="vazio-msg">Nenhuma ficha para este filtro.</div>';}
  async function viewAnamnesis(id){try{const value=await request(clinicPath()+"/anamneses/"+id),map={};(value.questionnaire_schema.sections||[]).forEach(s=>(s.questions||[]).forEach(q=>map[q.id]=q.text));const rows=Object.keys(value.answers||{}).map(k=>"<p><strong>"+esc(map[k]||k)+"</strong><br>"+esc(value.answers[k])+"</p>").join("");document.getElementById("ficha-detail-"+id).innerHTML='<div class="ficha-dados" style="display:block">'+(rows||"Sem respostas")+"</div>";}catch(e){toast(e.message,"vermelho");}}
  async function createIntakeLink(){const clientId=document.getElementById("cliente-ficha").value;if(!clientId){toast("Selecione um cliente.","vermelho");return;}try{const result=await request(clinicPath()+"/intake-links",{method:"POST",body:{client_id:clientId,expires_in_hours:24}}),base=window.MEDFICHA_PUBLIC_BASE||location.href.split("#")[0];document.getElementById("linkFicha-cad").textContent=base+"#intake="+encodeURIComponent(result.token);document.getElementById("msgSucesso-cad").classList.add("ativo");toast("Link criado. Nenhum provedor externo foi acionado.","azul");}catch(e){toast(e.message,"vermelho");}}
  async function copyLink(){try{await navigator.clipboard.writeText(document.getElementById("linkFicha-cad").textContent);toast("Link copiado.","azul");}catch(_){toast("Área de transferência indisponível.","vermelho");}}
  async function loadPublicClinics() {
    publicClinics=await publicRequest("/api/v1/public/clinics");
    const select=document.getElementById("publicClinicChoice"),wrap=document.getElementById("publicClinicChoiceWrap");
    const requested=new URLSearchParams(location.search).get("clinic");
    const previous=publicClinicId||requested;
    select.innerHTML='<option value="">Selecione a clínica</option>'+publicClinics.map(c=>'<option value="'+esc(c.id)+'">'+esc(c.name)+'</option>').join("");
    if(publicClinics.some(c=>c.id===previous))publicClinicId=previous;
    else if(publicClinics.length===1)publicClinicId=publicClinics[0].id;
    else publicClinicId=null;
    select.value=publicClinicId||"";
    wrap.style.display=publicClinics.length>1?"block":"none";
    const clinic=publicClinics.find(c=>c.id===publicClinicId);
    if(!publicClinics.length)document.getElementById("publicRegistrationError").textContent="Nenhuma clínica está disponível para este acesso.";
    select.onchange=()=>{if(publicClinicId!==select.value){publicClinicId=select.value||null;publicBookingToken=null;publicClientName=null;document.getElementById("publicClientSaved").style.display="none";}};
    return clinic;
  }
  async function savePublicClient(event) {
    event.preventDefault();
    const error=document.getElementById("publicRegistrationError");error.textContent="";
    const body={
      full_name:document.getElementById("publicClientName").value.trim(),
      phone:document.getElementById("publicClientPhone").value.trim(),
      birth_date:document.getElementById("publicClientBirth").value||null,
      cpf:document.getElementById("publicClientCpf").value.trim()||null,
      gender:document.getElementById("publicClientGender").value||null,
      website:document.getElementById("publicWebsite").value.trim()
    };
    if(!publicClinicId){error.textContent="Selecione a clínica destinatária.";return;}
    try{
      const result=await publicRequest("/api/v1/public/clinics/"+encodeURIComponent(publicClinicId)+"/client-registration",{method:"POST",body});
      publicBookingToken=result.token;publicClientName=body.full_name;
      document.getElementById("publicClientSavedMessage").textContent=body.full_name+", sua ficha foi salva. Você voltou ao Módulo Avaliação e pode continuar para o agendamento.";
      document.getElementById("publicClientRegistrationForm").style.display="none";
      document.getElementById("publicClientSaved").style.display="block";
      document.getElementById("publicWebsite").value="";
      window.fecharModal("ficha-publica");
      toast("Ficha salva. Retornando ao Módulo Avaliação.","azul");
    }catch(e){error.textContent=e.message;}
  }
  async function preparePublicFicha() {
    const registration=document.getElementById("publicClientRegistrationForm");
    const saved=document.getElementById("publicClientSaved");
    const intakeStatus=document.getElementById("publicIntakeStatus");
    const intakeForm=document.getElementById("publicIntakeForm");
    registration.style.display="none";saved.style.display="none";intakeStatus.style.display="none";intakeForm.style.display="none";
    if(intakeToken){intakeStatus.style.display="block";await loadIntake();return;}
    if(publicBookingToken){saved.style.display="block";document.getElementById("publicClientSavedMessage").textContent=(publicClientName||"Sua ficha")+", está salva para esta sessão. Continue para o agendamento.";return;}
    registration.style.display="block";
    try{await loadPublicClinics();}catch(e){document.getElementById("publicRegistrationError").textContent=e.message;}
  }
  async function loadPublicProfessionals() {
    if(!publicClinicId){await loadPublicClinics();}
    const clinic=publicClinics.find(c=>c.id===publicClinicId);
    if(!clinic){toast("Selecione uma clínica antes de continuar.","vermelho");return;}
    document.getElementById("publicClinicNameAg").textContent="Clínica destinatária: "+clinic.name;
    document.getElementById("publicClientStatus").textContent=(publicClientName||"Sua ficha")+", cadastro temporário ativo por até 30 minutos.";
    publicProfessionals=await publicRequest("/api/v1/public/clinics/"+encodeURIComponent(publicClinicId)+"/professionals");
    publicAppointment.professionalId=null;publicAppointment.startTime=null;
    const cards=document.getElementById("profSelectGrid");
    cards.innerHTML=publicProfessionals.map(p=>'<div class="prof-card" onclick="selecionarProfAg(this,\''+esc(p.id)+'\')"><strong>'+esc(p.full_name)+'</strong><br><small>'+esc(workString(p))+'</small></div>').join("")||'<div class="vazio-msg">Nenhum profissional ativo.</div>';
    document.getElementById("horariosAg").textContent="Selecione profissional e data.";
    document.getElementById("msgAgendamento").classList.remove("ativo");
    document.getElementById("btnConfirmarAgendamento").disabled=false;
  }

  async function loadIntake(){const box=document.getElementById("publicIntakeStatus"),form=document.getElementById("publicIntakeForm");box.textContent="Validando link individual…";try{const view=await request("/api/v1/public/intake"),schema=view.schema;if(view.status==="confirmed")throw new Error("Esta ficha já foi confirmada.");const host=document.getElementById("questionnaireFields");host.innerHTML="";(schema.sections||[]).forEach(section=>{const block=document.createElement("section");block.className="form-prof ativo";const title=document.createElement("h3");title.textContent=section.title;block.appendChild(title);(section.questions||[]).forEach(q=>{const group=document.createElement("div"),label=document.createElement("label"),input=document.createElement(q.type==="yes_no"?"select":"input");group.className="form-campo";label.textContent=q.text;label.htmlFor="q-"+q.id;group.appendChild(label);if(q.type==="yes_no")input.innerHTML='<option value="">Não informado</option><option value="true">Sim</option><option value="false">Não</option>';else input.type=q.type==="date"?"date":q.type==="email"?"email":q.type==="phone"?"tel":"text";input.id="q-"+q.id;input.dataset.questionId=q.id;input.dataset.questionType=q.type;input.style.cssText="width:100%;padding:12px;border:2px solid #cbd5e1;border-radius:10px";group.appendChild(input);block.appendChild(group);});host.appendChild(block);});box.textContent="Questionário versão "+view.questionnaire_version+". As respostas serão transmitidas à API.";form.style.display="block";}catch(e){form.style.display="none";box.textContent=e.message;}}
  function answers(){const values={};document.querySelectorAll("#questionnaireFields [data-question-id]").forEach(input=>{if(input.value!=="")values[input.dataset.questionId]=input.dataset.questionType==="yes_no"?input.value==="true":input.value;});return values;}
  async function saveAnswers(event){event.preventDefault();const data=answers();if(!Object.keys(data).length){toast("Preencha ao menos uma resposta.","vermelho");return;}try{await request("/api/v1/public/intake/answers",{method:"PUT",body:{answers:data}});toast("Respostas salvas.","azul");}catch(e){toast(e.message,"vermelho");}}
  async function confirmIntake(){const data=answers();if(!Object.keys(data).length){toast("Preencha ao menos uma resposta.","vermelho");return;}try{await request("/api/v1/public/intake/answers",{method:"PUT",body:{answers:data}});await request("/api/v1/public/intake/confirm",{method:"POST"});intakeToken=null;history.replaceState(null,"",location.pathname+location.search);document.getElementById("publicIntakeForm").style.display="none";document.getElementById("publicIntakeStatus").textContent="Ficha confirmada. O link foi consumido.";}catch(e){toast(e.message,"vermelho");}}
  function renderWeek(){
    const select=document.getElementById("profAgendaSel"), input=document.getElementById("profAgendaData");
    if(!select||!input||!input.value)return;
    const prof=professionals.find(p=>p.id===select.value); if(!prof)return;
    const base=new Date(input.value+"T12:00:00"), grid=[];
    for(let n=0;n<7;n++){
      const day=new Date(base); day.setDate(base.getDate()+n);
      const key=day.getFullYear()+"-"+String(day.getMonth()+1).padStart(2,"0")+"-"+String(day.getDate()).padStart(2,"0");
      const weekday=(day.getDay()+6)%7, works=(prof.work_days||[]).some(w=>w.weekday===weekday);
      const count=appointments.filter(a=>a.professional_id===prof.id&&clinicParts(a.starts_at).date===key&&a.status!=="cancelled").length;
      grid.push('<div class="dia-semana '+(count?"ocupado":works?"livre":"")+'"><strong>'+esc(labels[weekday])+'</strong><span>'+day.getDate()+"</span></div>");
    }
    document.getElementById("profAgendaWeek").innerHTML=grid.join("");
    document.getElementById("profAgendaTitulo").textContent="📆 Semana a partir de "+dateLabel(input.value);
    const end=new Date(base); end.setDate(base.getDate()+6);
    const endKey=end.getFullYear()+"-"+String(end.getMonth()+1).padStart(2,"0")+"-"+String(end.getDate()).padStart(2,"0");
    const rows=appointments.filter(a=>a.professional_id===prof.id&&clinicParts(a.starts_at).date>=input.value&&clinicParts(a.starts_at).date<=endKey);
    const target=document.getElementById("profAgendaConsultas"); target.className=rows.length?"":"vazio-msg";
    target.innerHTML=rows.length?rows.map(a=>{const view=appointmentLabel(a);return '<div class="consulta-item"><span class="cliente">'+esc(a.client_name)+' · '+esc(a.appointment_type)+'</span><span class="hora">'+esc(view.display)+' às '+esc(view.time)+' · '+esc(a.status)+"</span></div>";}).join(""):"Nenhuma consulta nesta semana.";
  }
  function prepareWeek(){const input=document.getElementById("profAgendaData");if(input&&!input.value)input.value=new Date().toISOString().slice(0,10);renderWeek();}
  const publicFunctions={fazerLogin:login,sair:logout,novoCliente:newClient,cancelarCli:()=>document.getElementById("formCli").classList.remove("ativo"),salvarCliente:saveClient,salvarCadastroPublico:savePublicClient,editarCliente:editClient,excluirCliente:deactivateClient,novoProfissional:newProfessional,cancelarForm:()=>document.getElementById("formProf").classList.remove("ativo"),salvarProfissional:saveProfessional,editarProfissional:editProfessional,excluirProfissional:deactivateProfessional,selecionarTipo:selectType,selecionarProfAg:selectProfessional,selecionarHorarioAg:chooseSlot,atualizarHorariosAg:updateSlots,confirmarAgendamentoPublico:createAppointment,cancelarAgendamento:cancelAppointment,enviarFicha:createIntakeLink,copiarLink:copyLink,verFicha:viewAnamnesis,salvarAnamnesePublica:saveAnswers,confirmarAnamnesePublica:confirmIntake,renderizarFichas:renderAnamneses,renderizarAgendaProfissional:renderWeek,gerarFichaPublica:()=>intakeToken?loadIntake():toast("Abra o link individual da clínica.","azul"),salvarFicha:()=>toast("A ficha é gravada pela API após confirmação.","azul"),confirmarAgendamento:()=>toast("É necessário acesso autenticado da equipe.","vermelho"),atualizarListaProfAgenda:()=>toast("Portal cliente não habilitado nesta etapa.","azul"),selecionarHorario:()=>toast("Portal cliente não habilitado nesta etapa.","azul")};
  Object.keys(publicFunctions).forEach(key=>window[key]=publicFunctions[key]);
  document.querySelectorAll("#diasCheck input").forEach(box=>box.addEventListener("change",()=>syncDays(captureDays())));
  document.querySelectorAll(".modal-overlay").forEach(modal=>modal.addEventListener("click",event=>{if(event.target===modal){modal.classList.remove("ativo");document.body.style.overflow="";}}));
  window.abrirModal=function(id){if(["cadastro","clientes","profissional","agenda-profissional"].includes(id)&&(!token||!allowed(id))){window.abrirModal("login");return;}if(id==="agendar-publico"&&!publicBookingToken){toast("Preencha sua ficha cadastral para continuar sem senha.","azul");window.abrirModal("ficha-publica");return;}const modal=document.getElementById("modal-"+id);if(!modal)return;modal.classList.add("ativo");document.body.style.overflow="hidden";if(id==="cadastro"){loadData().catch(e=>toast(e.message,"vermelho"));}if(id==="clientes")renderClients();if(id==="profissional")renderProfessionals();if(id==="agendar-publico")loadPublicProfessionals().catch(e=>toast(e.message,"vermelho"));if(id==="agenda-profissional")prepareWeek();if(id==="ficha-publica")preparePublicFicha().catch(e=>toast(e.message,"vermelho"));};
  window.selecionarProf=()=>toast("Portal cliente não habilitado nesta etapa.","azul");
  function captureLink(){const match=location.hash.match(/(?:^#|&)intake=([^&]+)/);if(!match)return;intakeToken=decodeURIComponent(match[1]);history.replaceState(null,"",location.pathname+location.search);window.abrirModal("ficha-publica");}
  syncAccess();
  window.MEDFICHA_INTEGRATION={apiBase:apiBase,loadData:loadData};
  captureLink();
})();
