(function () {
  const apiBase = String(window.MEDFICHA_API_BASE || (location.protocol === "file:" ? "http://127.0.0.1:8000" : location.origin)).replace(/\/$/, "");
  let token = null, user = null, clinicList = [], clinic = null, role = null;
  let clients = [], clientSearchResults = [], clientSearchTerm = "", professionals = [], appointments = [], anamneses = [], collaborators = [], intakeToken = null, intakeSchema = null;
  let publicClinics = [], publicProfessionals = [], publicClinicId = null, publicBookingToken = null, publicClientName = null, publicRegistrationReview = false;
  let publicQuestionnaire = null, publicQuestionnaireClinicId = null;
  let passwordResetToken = null;
  let accessProfiles = [];
  let pendingClientDeactivationId = null;
  let clientSearchVersion = 0, lastSavedClient = null;
  let intakeReturn = null, intakeSendVersion = 0;
  let clientAnamnesis = null;
  let publicAppointment = {professionalId:null,startTime:null};

  const labels = ["SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM"];
  const clientFieldInfo = [
    {api:"full_name",question:"nome",id:"cliNome",label:"Nome completo",required:true},
    {api:"phone",question:"telefone",id:"cliTel",label:"Telefone",required:true},
    {api:"email",question:"email",id:"cliEmail",label:"E-mail",required:true},
    {api:"address",question:"endereco",id:"cliEndereco",label:"Endereço",required:true},
    {api:"postal_code",question:"cep",id:"cliCep",label:"CEP",required:true},
    {api:"city",question:"cidade",id:"cliCidade",label:"Cidade",required:true},
    {api:"birth_date",question:"data_nascimento",id:"cliNasc",label:"Data de nascimento",required:true},
    {api:"cpf",question:"cpf",id:"cliCpf",label:"CPF",required:true},
    {api:"gender",id:"cliGenero",label:"Gênero",required:false}
  ];
  const clientApiFieldMap = Object.fromEntries(clientFieldInfo.map(field=>[field.api,field]));
  const personalRequiredIds = new Set(["data_ficha",...clientFieldInfo.filter(field=>field.required&&field.question).map(field=>field.question)]);
  const clinicPath = () => clinic ? "/api/v1/clinics/" + clinic.clinic_id : "";
  const dateLabel = value => { const p=String(value||"").slice(0,10).split("-"); return p.length===3?p[2]+"/"+p[1]+"/"+p[0]:"—"; };
  const esc = value => String(value == null ? "" : value).replace(/[&<>\"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const toast = (message, type) => { const node = document.getElementById("toast"); node.textContent = message; node.className = "toast ativo" + (type ? " " + type : ""); setTimeout(() => node.classList.remove("ativo"), 3500); };
  function apiError(body,fallback){
    const detail=body&&Object.prototype.hasOwnProperty.call(body,"detail")?body.detail:null;
    const items=Array.isArray(detail)?detail:Array.isArray(detail&&detail.errors)?detail.errors:null;
    if(items){
      const fieldErrors={},messages=[];
      items.forEach(item=>{
        const loc=Array.isArray(item.loc)?item.loc.map(String):[];
        const apiName=loc.slice().reverse().find(key=>clientApiFieldMap[key]);
        const field=apiName?clientApiFieldMap[apiName]:null;
        let message=String(item.msg||item.message||"Valor inválido.");
        if(message.toLowerCase()==="field required"||message.toLowerCase().includes("at least 1 character")||item.type==="missing")message="Campo obrigatório.";
        const label=field?field.label:(loc.filter(key=>!["body","query","path"].includes(key)).join(" → ")||"Dados informados");
        messages.push(label+": "+message);
        if(field)fieldErrors[field.id]=message;
      });
      const error=new Error(messages.length?"Revise os campos indicados.":fallback);
      error.fieldErrors=fieldErrors;error.validationMessages=messages;return error;
    }
    const message=typeof detail==="string"?detail:detail&&typeof detail.message==="string"?detail.message:detail&&typeof detail.title==="string"?detail.title:fallback;
    return new Error(message||fallback);
  }
  const isCanonicalPhone = value => /^\+55\(\d{2}\)\d{5}-\d{4}$/.test(value);
  const onlyDigits = value => String(value || "").replace(/\D/g, "");
  function phonePrefixEnd(value) {
    if (value.startsWith("+55")) return 3;
    const digits = onlyDigits(value);
    if (/^55[\d\s().-]*$/.test(value) && digits.length === 13) {
      return value.indexOf("5", value.indexOf("5") + 1) + 1;
    }
    return 0;
  }
  function formatPhone(value, editing = false) {
    const raw = String(value || "").trim();
    const prefix = phonePrefixEnd(raw);
    if (raw.startsWith("+") && !prefix) return "+" + onlyDigits(raw);
    const digits = onlyDigits(raw.slice(prefix));
    if (!digits) return raw.startsWith("+55") ? "+55" : "";
    const country = prefix || (!editing && digits.length === 11) ? "+55" : "";
    if (digits.length < 3 && !country) return digits;
    const number = digits.slice(2);
    return country + "(" + digits.slice(0, 2) + ")" + number.slice(0, 5) +
      (number.length > 5 ? "-" + number.slice(5) : "");
  }
  function formatCpf(value) {
    const digits = onlyDigits(value);
    return [digits.slice(0, 3), digits.slice(3, 6), digits.slice(6, 9)].filter(Boolean).join(".") +
      (digits.length > 9 ? "-" + digits.slice(9) : "");
  }
  function formatCep(value){const digits=onlyDigits(value).slice(0,8);return digits.length>5?digits.slice(0,5)+"-"+digits.slice(5):digits;}
  function digitPosition(value, offset, count) {
    if (!count) {
      const next = value.slice(offset).search(/\d/);
      return next === -1 ? value.length : offset + next;
    }
    for (let index = offset; index < value.length; index++) {
      if (/\d/.test(value[index]) && --count === 0) return index + 1;
    }
    return value.length;
  }
  function applyInputMask(input, formatter, prefixEnd = () => 0) {
    if (!input) return;
    input.value = formatter(input.value, true);
    input.addEventListener("beforeinput", event => {
      const {value, selectionStart: start, selectionEnd: end} = input;
      const prefix = prefixEnd(value);
      if (prefix && !onlyDigits(value.slice(prefix)) && start === end && event.inputType === "deleteContentBackward") return;
      if (start === null || (start === 0 && end === value.length)) return;
      if (start !== end) {
        if (start < prefix) {
          if (end <= prefix && event.inputType.startsWith("delete")) event.preventDefault();
          else input.setSelectionRange(prefix, Math.max(prefix, end));
        }
        return;
      }
      const direction = event.inputType === "deleteContentBackward" ? -1 :
        event.inputType === "deleteContentForward" ? 1 : 0;
      if (!direction) {
        if (start < prefix) input.setSelectionRange(prefix, prefix);
        return;
      }
      let index = direction < 0 ? start - 1 : Math.max(start, prefix);
      while (index >= prefix && index < value.length && /\D/.test(value[index])) index += direction;
      if (index >= prefix && index < value.length) {
        const caret = direction < 0 ? index + 1 : index;
        input.setSelectionRange(caret, caret);
      } else if (direction < 0 && prefix) {
        event.preventDefault();
      }
    });
    input.addEventListener("input", event => {
      if (event.isComposing) return;
      const {value, selectionStart: start} = input;
      const prefix = prefixEnd(value);
      const count = onlyDigits(value.slice(prefix, start ?? value.length)).length;
      const formatted = formatter(value, true);
      if (formatted === value) return;
      input.value = formatted;
      const caret = digitPosition(formatted, prefixEnd(formatted), count);
      if (start !== null) input.setSelectionRange(caret, caret);
    });
    if (formatter === formatPhone) input.addEventListener("blur", () => { input.value = formatPhone(input.value); });
  }
  async function request(path, options) {
    const config = Object.assign({method:"GET"}, options || {}), headers = new Headers(config.headers || {});
    if (token) headers.set("Authorization", "Bearer " + token);
    if (intakeToken && path.startsWith("/api/v1/public/intake")) headers.set("Authorization", "Intake " + intakeToken);
    if (config.body && typeof config.body !== "string") { headers.set("Content-Type", "application/json"); config.body = JSON.stringify(config.body); }
    config.headers = headers;
    const response = await fetch(apiBase + path, config);
    if (response.status === 204) return null;
    let body = null; try { body = await response.json(); } catch (_) {}
    if (!response.ok) { if (response.status === 401 && token) await logout(false); throw apiError(body,"Falha na API."); }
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
    if(!response.ok)throw apiError(body,"Falha no fluxo público.");
    return body;
  }

  function can(resource, action) {
    if (!token || (user?.must_change_password && resource !== "own_password")) return false;
    return clinic?.permissions?.[resource]?.includes(action) === true;
  }
  function allowed(id) {
    const rules = {
      cadastro: [["anamneses", "view"], ["appointments", "view"], ["intake", "create"]],
      "envio-ficha": [["intake", "create"]], "fichas-cliente": [["anamneses", "view"]],
      clientes: [["clients", "view"]], profissional: [["professionals", "view"]],
      "agenda-profissional": [["appointments", "view"]],
      "agenda-cliente": [["own_profile", "view"], ["own_anamneses", "view"], ["own_appointments", "view"]],
      colaboradores: [["collaborators", "view"]], perfis: [["profiles", "view"]],
      "password-change": [["own_password", "update"]],
    };
    return rules[id]?.some(([resource, action]) => can(resource, action)) === true;
  }
  function syncAccess() {
    document.getElementById("btnLoginNav").style.display = token ? "none" : "inline-block";
    document.getElementById("btnSair").style.display = token ? "inline-block" : "none";
    document.getElementById("btnMinhaFicha").style.display = allowed("agenda-cliente") ? "inline-block" : "none";
    document.getElementById("btnMinhaSenha").hidden = !allowed("password-change");
    document.getElementById("btnPainelClinica").style.display = allowed("cadastro") ? "inline-block" : "none";
    document.querySelectorAll("[data-permission]").forEach(node => {
      node.hidden = !can(...node.dataset.permission.split(":"));
    });
    document.querySelectorAll(".btn-modulo[data-modal]").forEach(button => {
      const ok = allowed(button.dataset.modal);
      const card = button.closest(".modulo-card");
      if (card) card.hidden = Boolean(token && !ok);
      button.classList.toggle("desativo", !ok);
      button.classList.toggle("ativo", ok);
      button.textContent = ok ? "🔓 Abrir Módulo →" : "🔐 Acessar após Login";
      button.onclick = () => window.abrirModal(button.dataset.modal);
      const status = card?.querySelector(".status");
      if (status) {
        status.textContent = ok ? "✅ LIBERADO" : "🔒 REQUER ACESSO";
        status.className = "status " + (ok ? "publico" : "lock");
      }
    });
    clinicPicker();
  }
  function clinicPicker() {
    const nav = document.querySelector("nav .container"); let wrap = document.getElementById("clinicPickerWrap");
    if (!token || clinicList.length < 2) { if (wrap) wrap.remove(); return; }
    if (!wrap) { wrap = document.createElement("div"); wrap.id = "clinicPickerWrap"; wrap.style.cssText = "display:flex;align-items:center;gap:6px;margin:0 auto 0 18px;color:var(--azul-escuro);font-weight:700"; wrap.innerHTML = '<label for="clinicPicker">Clínica</label><select id="clinicPicker"></select>'; nav.insertBefore(wrap, nav.querySelector(".nav-links")); }
    const select = document.getElementById("clinicPicker"); select.innerHTML = clinicList.map(m => '<option value="' + esc(m.clinic_id) + '">' + esc(m.clinic_name) + " · " + esc(collaboratorRoleLabel(m.role)) + "</option>").join(""); select.value = clinic.clinic_id;
    select.onchange = async () => {
      clearClinicViews();
      clinic = clinicList.find(m => m.clinic_id === select.value);
      role = clinic.role;
      syncAccess();
      try { await loadData(); } catch (e) { toast(e.message, "vermelho"); }
    };
  }
  async function login() {
    const box = document.getElementById("loginError"), emailInput=document.getElementById("loginUser"), passwordInput=document.getElementById("loginPass");
    document.getElementById("loginUserError").textContent="";document.getElementById("loginPassError").textContent="";
    if(!emailInput.value.trim()){document.getElementById("loginUserError").textContent="E-mail é obrigatório.";emailInput.focus();return;}
    if(!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(emailInput.value.trim())){document.getElementById("loginUserError").textContent="Informe um e-mail válido.";emailInput.focus();return;}
    if(!passwordInput.value){document.getElementById("loginPassError").textContent="Senha é obrigatória.";passwordInput.focus();return;}
    box.textContent = "Conectando à API de desenvolvimento…";
    try {
      const result = await request("/api/v1/auth/login", {method:"POST",body:{email:emailInput.value.trim(),password:passwordInput.value}});
      token = result.access_token; user = result.user; clinicList = await request("/api/v1/auth/memberships");
      if (!clinicList.length) throw new Error("Conta sem vínculo com clínica ativa.");
      clinic = clinicList[0]; role = clinic.role; passwordInput.value = "";
      syncAccess(); window.fecharModal("login");
      if(result.must_change_password||user.must_change_password){openOwnPassword();return;}
      await loadData(); toast("Sessão iniciada para " + user.full_name + ".", "azul");
    } catch (e) { token=null;user=null;clinicList=[];clinic=null;role=null;syncAccess();box.textContent=e.message;box.style.color="var(--vermelho)"; }
  }
  async function logout(notify) {
    const old = token; token = null;
    if (old) try { await fetch(apiBase + "/api/v1/auth/logout", {method:"POST",headers:{Authorization:"Bearer " + old}}); } catch (_) {}
    user=null;clinicList=[];clinic=null;role=null;clearClinicViews();syncAccess();
    if (notify !== false) toast("Sessão encerrada.","azul");
  }
  function clearClinicViews() {
    clients = []; professionals = []; appointments = []; anamneses = []; collaborators = []; accessProfiles = [];
    resetClientModule();
    closeClientSubflows();
    ["clientes", "cadastro", "profissional", "agenda-profissional", "agenda-cliente", "colaboradores", "perfis"].forEach(
      id => window.fecharModal(id)
    );
    document.getElementById("clientPortalAnamnesisDetail").replaceChildren();
    renderClientPortal(null, [], []);
    renderCollaborators();
    renderProfessionals();
    renderAnamneses();
    renderAdminAppointments();
  }
  async function loadData() {
    if (!clinic) return;
    if (role === "client") { await loadClientPortal(); return; }
    const loadedClinic = clinic;
    const data = await Promise.all(["professionals", "appointments", "clients", "anamneses"].map(
      resource => can(resource, "view") ? request(clinicPath() + "/" + resource) : []
    ));
    if (clinic !== loadedClinic) return;
    [professionals, appointments, clients, anamneses] = data;
    fillClients(); renderClients(); renderProfessionals(); renderAppointments(); renderAdminAppointments(); renderAnamneses();
  }
  async function loadClientPortal() {
    const loadedClinic = clinic;
    const path = clinicPath() + "/client-portal/";
    const [profile, appointments, anamneses] = await Promise.all([
      can("own_profile", "view") ? request(path + "profile") : null,
      can("own_appointments", "view") ? request(path + "appointments") : [],
      can("own_anamneses", "view") ? request(path + "anamneses") : [],
    ]);
    if (clinic === loadedClinic) renderClientPortal(profile, appointments, anamneses);
  }
  function renderClientPortal(profile,items,forms){
    const profileHost=document.getElementById("clientPortalProfile"),appointmentHost=document.getElementById("clientPortalAppointments"),anamnesisHost=document.getElementById("clientPortalAnamneses");
    if(profileHost)profileHost.innerHTML=profile?'<p><strong>'+esc(profile.full_name)+'</strong></p><p>'+esc(profile.email||"—")+' · '+esc(profile.phone||"—")+'</p><p>'+esc(profile.address||"—")+', '+esc(profile.city||"—")+' · '+esc(profile.postal_code||"—")+'</p>':"";
    if(appointmentHost)appointmentHost.innerHTML=items.length?items.map(item=>'<div class="consulta-item"><strong>'+esc(item.appointment_type)+'</strong><span>'+esc(dateLabel(item.starts_at))+' · '+esc(new Date(item.starts_at).toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit",timeZone:clinic.timezone_name}))+' · '+esc(item.professional_name)+' · '+esc(item.status)+'</span></div>').join(""):'<div class="vazio-msg">Nenhum agendamento vinculado à sua conta.</div>';
    if(anamnesisHost)anamnesisHost.innerHTML=forms.length?forms.map(item=>'<div class="consulta-item"><strong>Ficha versão '+esc(item.questionnaire_version)+'</strong><span>'+esc(dateLabel(item.created_at))+' · confirmada</span><button type="button" class="btn-editar" onclick="verMinhaFicha(\''+esc(item.id)+'\')">Ver minha ficha</button></div>').join(""):'<div class="vazio-msg">Nenhuma ficha confirmada.</div>';
  }
  async function viewOwnAnamnesis(id){const loadedClinic=clinic;try{const item=await request(clinicPath()+"/client-portal/anamneses/"+encodeURIComponent(id));if (clinic !== loadedClinic) return;const host=document.getElementById("clientPortalAnamnesisDetail");host.innerHTML='<section class="agenda-box"><h3>'+esc(item.title)+'</h3>'+Object.entries(item.answers||{}).map(([key,value])=>'<p><strong>'+esc(key)+'</strong>: '+esc(typeof value==="object"?JSON.stringify(value):value)+'</p>').join("")+'</section>';}catch(e){toast(e.message,"vermelho");}}
  function intakeClients() {
    return Array.from(new Map([...clientSearchResults, ...(lastSavedClient ? [lastSavedClient] : []), ...clients]
      .map(client => [client.id, client])).values()).filter(client => client.is_active);
  }
  function fillClients() {
    for (const [id, records] of [["agCliente", clients.filter(c => c.is_active)], ["cliente-ficha", intakeClients()]]) {
      const select = document.getElementById(id);
      if (!select) continue;
      const prior = select.value;
      select.replaceChildren(new Option("Selecione um cliente", ""), ...records.map(c => new Option(c.full_name, c.id)));
      if (records.some(c => c.id === prior)) select.value = prior;
    }
    updateIntakeRecipient();
  }
  function clientCompletenessMarkup(client){const missing=Array.isArray(client.missing_required_fields)?client.missing_required_fields:[];if(client.profile_complete===true||!missing.length)return"";const labels=missing.map(key=>clientApiFieldMap[key]?.label||key);return'<br><small class="client-incomplete">Cadastro pendente. Revise: '+esc(labels.join(", "))+"</small>";}
  function renderClients() {
    const body=document.getElementById("tabelaCli");if(!body)return;document.getElementById("contadorCli").textContent=String(clientSearchTerm?clientSearchResults.length:0);
    body.innerHTML=clientSearchTerm&&clientSearchResults.length?clientSearchResults.map(c=>'<tr><td class="cel-nome">👤 '+esc(c.full_name)+clientCompletenessMarkup(c)+'</td><td>'+esc(c.phone||"—")+'</td><td>'+esc(dateLabel(c.birth_date))+'</td><td>'+esc(c.cpf||"—")+'</td><td>'+esc(c.gender||"—")+'</td><td>'+(c.is_active?[
      can("clients", "update") ? '<button class="btn-editar" onclick="editarCliente(\''+esc(c.id)+'\')">Editar</button>' : "",
      can("anamneses", "view") ? '<button class="btn-editar" onclick="visualizarFichaCliente(this,\''+esc(c.id)+'\')">Visualizar Ficha</button>' : "",
      can("clients", "deactivate") ? '<button class="btn-excluir" onclick="excluirCliente(\''+esc(c.id)+'\')">Inativar</button>' : ""
    ].filter(Boolean).join(" "):"Inativo")+'</td></tr>').join(""):clientSearchTerm?'<tr><td colspan="6"><div class="vazio-msg">Nenhum cliente corresponde a esta pesquisa.</div></td></tr>':'<tr><td colspan="6"><div class="vazio-msg">Pesquise por nome, CPF ou telefone para ver resultados.</div></td></tr>';
  }
  function clearClientFieldErrors(){
    const form=document.getElementById("formCli");if(!form)return;
    form.querySelectorAll(".form-campo.com-erro").forEach(node=>node.classList.remove("com-erro"));
    form.querySelectorAll("[aria-invalid='true']").forEach(node=>node.removeAttribute("aria-invalid"));
    form.querySelectorAll(".client-field-error").forEach(node=>node.remove());
    const summary=document.getElementById("clientFormErrors");if(summary){summary.hidden=true;summary.replaceChildren();}
  }
  function showClientFieldErrors(fieldErrors,messages){
    clearClientFieldErrors();
    const summary=document.getElementById("clientFormErrors"),form=document.getElementById("formCli");
    Object.entries(fieldErrors||{}).forEach(([id,message])=>{
      const input=document.getElementById(id);if(!input||!form.contains(input))return;
      const group=input.closest(".form-campo");if(group)group.classList.add("com-erro");
      input.setAttribute("aria-invalid","true");
      const line=document.createElement("small");line.className="client-field-error";line.dataset.clientErrorFor=id;line.textContent=message;
      input.insertAdjacentElement("afterend",line);
    });
    const entries=(messages&&messages.length?messages:Object.entries(fieldErrors||{}).map(([id,message])=>{const field=clientFieldInfo.find(item=>item.id===id);return(field?field.label:"Campo")+": "+message;}));
    if(summary&&entries.length){summary.hidden=false;summary.innerHTML="<strong>Corrija os campos indicados antes de salvar.</strong><ul>"+entries.map(item=>"<li>"+esc(item)+"</li>").join("")+"</ul>";}
    if(Object.keys(fieldErrors||{}).length){const first=document.getElementById(Object.keys(fieldErrors)[0]);if(first)first.focus();}
  }
  function validateClientForm(){
    const value=id=>document.getElementById(id).value.trim(),errors={};
    clientFieldInfo.filter(field=>field.required).forEach(field=>{if(!value(field.id))errors[field.id]=field.label+" é obrigatório.";});
    if(value("cliTel")&&!isCanonicalPhone(formatPhone(value("cliTel"))))errors.cliTel="Informe telefone celular com DDD e 11 dígitos.";
    if(value("cliEmail")&&!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value("cliEmail")))errors.cliEmail="Informe um e-mail válido.";
    if(value("cliCep")&&value("cliCep").replace(/\D/g,"").length!==8)errors.cliCep="Informe um CEP válido com 8 dígitos.";
    if(value("cliCpf")&&!isValidCpf(value("cliCpf")))errors.cliCpf="Informe um CPF válido com 11 dígitos.";
    if(value("cliNasc")&&value("cliNasc")>new Date().toISOString().slice(0,10))errors.cliNasc="A data de nascimento não pode ser futura.";
    return errors;
  }
  function isValidCpf(value){const digits=String(value||"").replace(/\D/g,"");if(digits.length!==11||/^([0-9])\1{10}$/.test(digits))return false;const numbers=digits.split("").map(Number);let sum=numbers.slice(0,9).reduce((total,n,i)=>total+n*(10-i),0),first=(sum*10)%11;first=first===10?0:first;sum=numbers.slice(0,10).reduce((total,n,i)=>total+n*(11-i),0);let second=(sum*10)%11;second=second===10?0:second;return numbers[9]===first&&numbers[10]===second;}
  function clearClientForm(){["cliId","cliNome","cliTel","cliEmail","cliEndereco","cliCep","cliCidade","cliNasc","cliCpf"].forEach(id=>{const node=document.getElementById(id);if(node)node.value="";});const gender=document.getElementById("cliGenero"),cepStatus=document.getElementById("cliCepStatus");if(gender)gender.value="";if(cepStatus)cepStatus.textContent="";clearClientFieldErrors();}
  function clearClientSearch(){clientSearchVersion++;lastSavedClient=null;const input=document.getElementById("clienteBusca");if(input)input.value="";clientSearchTerm="";clientSearchResults=[];clearClientForm();document.getElementById("formCli").classList.remove("ativo");renderClients();}
  function resetClientModule(){clearClientSearch();}
  function newClient() { clearClientSearch();document.getElementById("formCliTitulo").textContent="➕ Cadastrar Novo Cliente";document.getElementById("formCli").classList.add("ativo");document.getElementById("cliNome").focus(); }
  function editClient(id) { const c=clientSearchResults.find(x=>x.id===id);if(!c)return;clearClientFieldErrors();document.getElementById("formCli").classList.add("ativo");document.getElementById("formCliTitulo").textContent="✏️ Editar Cliente";document.getElementById("cliId").value=c.id;document.getElementById("cliNome").value=c.full_name||"";document.getElementById("cliTel").value=formatPhone(c.phone||"");document.getElementById("cliEmail").value=c.email||"";document.getElementById("cliEndereco").value=c.address||"";document.getElementById("cliCep").value=formatCep(c.postal_code||"");document.getElementById("cliCidade").value=c.city||"";document.getElementById("cliNasc").value=c.birth_date||"";document.getElementById("cliCpf").value=formatCpf(c.cpf||"");document.getElementById("cliGenero").value=c.gender||""; }
  async function saveClient() {
    const id=document.getElementById("cliId").value, body={full_name:document.getElementById("cliNome").value.trim(),phone:formatPhone(document.getElementById("cliTel").value)||null,email:document.getElementById("cliEmail").value.trim()||null,address:document.getElementById("cliEndereco").value.trim()||null,postal_code:document.getElementById("cliCep").value.trim()||null,city:document.getElementById("cliCidade").value.trim()||null,birth_date:document.getElementById("cliNasc").value||null,cpf:document.getElementById("cliCpf").value.trim()||null,gender:document.getElementById("cliGenero").value||null,is_active:true};
    const validation=validateClientForm();if(Object.keys(validation).length){showClientFieldErrors(validation);return;}
    clearClientFieldErrors();
    try{const result=await request(clinicPath()+"/clients"+(id?"/"+id:""),{method:id?"PUT":"POST",body:body});await loadData();resetClientModule();lastSavedClient=result;fillClients();if(result.account_link_status==="confirmation_required")toast("Cadastro salvo. A conta existente exige confirmação do titular antes do vínculo.","vermelho");else if(result.account_delivery_status==="failed")toast("Cadastro salvo. O envio da credencial falhou; o cliente poderá usar Esqueci minha senha.","vermelho");else if(result.account_delivery_status)toast("Cadastro salvo. Entrega das instruções: "+deliveryStatusLabel(result.account_delivery_status)+".","azul");else toast("Cliente salvo.","azul");}catch(e){if(e.fieldErrors)showClientFieldErrors(e.fieldErrors,e.validationMessages);else toast(e.message,"vermelho");}
  }
  async function searchClients() {
    if(!clinic)return;
    const term=document.getElementById("clienteBusca").value.trim();
    if(!term){clearClientSearch();return;}
    const version = ++clientSearchVersion;
    lastSavedClient = null;
    clientSearchTerm=term;clientSearchResults=[];renderClients();
    try{const results=await request(clinicPath()+"/clients?search="+encodeURIComponent(term));if(version===clientSearchVersion&&document.getElementById("clienteBusca").value.trim()===term){clientSearchResults=results||[];renderClients();}}catch(e){if(version===clientSearchVersion)toast(e.message,"vermelho");}
  }
  function restoreClientSubflow(origin) {
    if (!origin || !token || !allowed(origin.id)) return;
    document.getElementById("modal-" + origin.id).classList.add("ativo");
    document.body.style.overflow = "hidden";
    (origin.trigger?.isConnected ? origin.trigger : document.getElementById("clienteBusca")).focus();
  }

  function openIntakeSender(trigger) {
    if (!token || !allowed("envio-ficha")) return;
    const origin = ["clientes", "cadastro"].find(id => document.getElementById("modal-" + id).classList.contains("ativo"));
    if (!origin) return;
    const selection = origin === "clientes" ? document.getElementById("cliId").value || lastSavedClient?.id : null;
    clearIntakeSender();
    intakeReturn = {id: origin, trigger};
    document.getElementById("modal-" + origin).classList.remove("ativo");
    window.abrirModal("envio-ficha");
    fillClients();
    const select = document.getElementById("cliente-ficha");
    if (selection) select.value = selection;
    if (!select.value) select.value = "";
    updateIntakeRecipient();
    select.focus();
  }

  function clearClientAnamnesis() {
    clientAnamnesis = null;
    document.getElementById("clientAnamnesisName").textContent = "";
    document.getElementById("clientAnamnesisStatus").textContent = "";
    document.getElementById("clientAnamnesisAnswers").replaceChildren();
    document.getElementById("clientAnamnesisHistory").hidden = true;
    document.getElementById("clientAnamnesisChoice").replaceChildren();
  }

  function closeClientSubflows() {
    intakeReturn = null;
    window.fecharModal("envio-ficha");
    if (clientAnamnesis) {
      clearClientAnamnesis();
      window.fecharModal("fichas-cliente");
    }
    if (document.querySelector(".modal-overlay.ativo")) document.body.style.overflow = "hidden";
  }

  async function openClientAnamnesis(trigger, clientId) {
    if (!token || !allowed("fichas-cliente")) return;
    const registry = document.getElementById("modal-clientes");
    const client = clientSearchResults.find(value => value.id === clientId);
    if (!registry.classList.contains("ativo") || !client) return;
    clearClientAnamnesis();
    const state = {
      id:"clientes", trigger, clientId, path:clinicPath() + "/clients/" + encodeURIComponent(clientId) + "/anamneses",
      selection:0
    };
    clientAnamnesis = state;
    registry.classList.remove("ativo");
    window.abrirModal("fichas-cliente");
    document.querySelector("#modal-fichas-cliente .fechar").focus();
    document.getElementById("clientAnamnesisName").textContent = client.full_name;
    const status = document.getElementById("clientAnamnesisStatus");
    status.textContent = "Carregando histórico…";
    try {
      const history = await request(state.path);
      if (clientAnamnesis !== state) return;
      if (!history.length) {
        status.textContent = "Este cliente ainda não possui ficha de anamnese disponível.";
        return;
      }
      const labels = {draft:"Rascunho", sent:"Link criado", in_progress:"Em preenchimento", confirmed:"Confirmada", revoked:"Revogada"};
      const choice = document.getElementById("clientAnamnesisChoice");
      choice.replaceChildren(...history.map(item => new Option(
        new Date(item.confirmed_at || item.created_at).toLocaleString("pt-BR", {timeZone:clinic.timezone_name}) +
        " · Versão " + item.questionnaire_version + " · " + (labels[item.status] || item.status), item.id
      )));
      const latestWithAnswers = history.find(item => item.status === "confirmed" || item.status === "in_progress");
      if (latestWithAnswers) choice.value = latestWithAnswers.id;
      document.getElementById("clientAnamnesisHistory").hidden = false;
      await readClientAnamnesis(choice.value);
    } catch (error) {
      if (clientAnamnesis === state) status.textContent = error.message;
    }
  }

  async function readClientAnamnesis(anamnesisId) {
    const state = clientAnamnesis;
    if (!state || !anamnesisId) return;
    const selection = ++state.selection;
    const status = document.getElementById("clientAnamnesisStatus");
    const host = document.getElementById("clientAnamnesisAnswers");
    host.replaceChildren();
    status.textContent = "Carregando ficha…";
    try {
      const record = await request(state.path + "/" + encodeURIComponent(anamnesisId));
      if (clientAnamnesis !== state || state.selection !== selection) return;
      if (record.client_id !== state.clientId || record.id !== anamnesisId) throw new Error("Ficha não encontrada.");
      for (const section of record.questionnaire_schema.sections || []) {
        const block = document.createElement("section");
        block.className = "client-anamnesis-section";
        const title = document.createElement("h3");
        title.textContent = section.title;
        const answers = document.createElement("dl");
        for (const question of section.questions || []) {
          const label = document.createElement("dt");
          const response = document.createElement("dd");
          label.textContent = question.text;
          const value = record.answers?.[question.id];
          response.textContent = question.type === "date" && value ? dateLabel(value) : answerLabel(value);
          answers.append(label, response);
        }
        block.append(title, answers);
        host.appendChild(block);
      }
      status.textContent = "Ficha disponível para consulta.";
    } catch (error) {
      if (clientAnamnesis === state && state.selection === selection) status.textContent = error.message;
    }
  }
  function openManualClient(){newClient();}
  function deactivateClient(id){pendingClientDeactivationId=id;const modal=document.getElementById("modal-inativar-cliente");if(!modal)return;modal.classList.add("ativo");modal.setAttribute("aria-hidden","false");document.body.style.overflow="hidden";document.getElementById("confirmClientDeactivate").focus();}
  function closeClientDeactivation(){const modal=document.getElementById("modal-inativar-cliente");if(modal){modal.classList.remove("ativo");modal.setAttribute("aria-hidden","true");}pendingClientDeactivationId=null;if(!document.querySelector(".modal-overlay.ativo"))document.body.style.overflow="";}
  function cancelClientDeactivation(){closeClientDeactivation();}
  async function confirmClientDeactivation(){const id=pendingClientDeactivationId;if(!id)return;const button=document.getElementById("confirmClientDeactivate");button.disabled=true;try{await request(clinicPath()+"/clients/"+id,{method:"DELETE"});closeClientDeactivation();await loadData();resetClientModule();toast("Cliente inativado. O cadastro, as fichas e o histórico foram preservados.","azul");}catch(e){toast(e.message,"vermelho");}finally{button.disabled=false;}}
  function collaboratorPath(){return clinicPath()+"/collaborators";}
  function collaboratorRoleLabel(value) {
    return ({owner:"Master Owner", admin:"Master Admin", attendant:"Atendente",
      professional:"Atendente — vínculo profissional", client:"Usuário/Cliente"})[value] || value;
  }
  function deliveryStatusLabel(value){return({pending:"Pendente",sent:"Enviado",failed:"Falha no envio"})[value]||"Conta existente";}
  function renderCollaborators() {
    const body = document.getElementById("collaboratorRows");
    body.innerHTML = collaborators.length ? collaborators.map(item => {
      const eligible = item.profile_code !== "master" || role === "owner";
      const canEdit = eligible && can("collaborators", "update");
      const canChange = eligible && !(role === "attendant" && item.user_id === user?.id) &&
        can("collaborators", item.is_active ? "deactivate" : "administer");
      const actions = [
        canEdit ? '<button type="button" class="btn-editar" onclick="editarColaborador(\''+esc(item.user_id)+'\')">Editar</button>' : "",
        canChange ? '<button type="button" class="'+(item.is_active?"btn-excluir":"btn-editar")+
          '" onclick="alternarAtivoColaborador(\''+esc(item.user_id)+'\','+(!item.is_active)+')">'+
          (item.is_active?"Inativar":"Reativar")+'</button>' : "",
      ].join(" ");
      return '<tr><td>'+esc(item.full_name)+'</td><td>'+esc(item.email)+'</td><td>'+
        esc(accessProfiles.find(profile => profile.code === item.profile_code && profile.code !== profile.base_code)?.name ||
          collaboratorRoleLabel(item.role))+'</td><td>'+esc(deliveryStatusLabel(item.credential_delivery_status))+
        '</td><td>'+(item.is_active?"Ativo":"Inativo")+'</td><td>'+actions+'</td></tr>';
    }).join("") : '<tr><td colspan="6"><div class="vazio-msg">Nenhum colaborador encontrado.</div></td></tr>';
  }
  async function searchCollaborators() {
    const loadedClinic = clinic;
    const term = document.getElementById("collaboratorSearch").value.trim();
    try {
      const rows = await request(collaboratorPath()+"?include_inactive=true"+(term?"&search="+encodeURIComponent(term):""));
      if (clinic === loadedClinic) { collaborators = rows; renderCollaborators(); }
    } catch (error) {
      if (clinic === loadedClinic) document.getElementById("collaboratorStatus").textContent = error.message;
    }
  }
  function clearCollaboratorForm() {
    const form = document.getElementById("collaboratorForm");
    form.reset();
    form.hidden = !can("collaborators", "create");
    document.getElementById("collaboratorUserId").value = "";
    document.getElementById("collaboratorRole").disabled = false;
    Array.from(document.getElementById("collaboratorRole").options).forEach(option => {
      option.hidden = role !== "owner" && ["admin","owner"].includes(option.value);
    });
    document.getElementById("collaboratorProfile").value = "";
    document.getElementById("collaboratorProfile").disabled = false;
    updateCollaboratorProfileField();
    document.getElementById("collaboratorEmail").disabled = false;
    document.getElementById("collaboratorFormTitle").textContent = "Cadastrar colaborador";
  }
  function updateCollaboratorProfileField() {
    const operational = ["attendant","professional"].includes(document.getElementById("collaboratorRole").value);
    document.getElementById("collaboratorProfileField").hidden = !operational || !can("profiles","view");
  }
  async function saveCollaborator(event) {
    event.preventDefault();
    const id = document.getElementById("collaboratorUserId").value;
    const resultRole = document.getElementById("collaboratorRole").value;
    const payload = {
      full_name:document.getElementById("collaboratorName").value.trim(),
      email:document.getElementById("collaboratorEmail").value.trim(), role:resultRole,
    };
    if (["attendant","professional"].includes(resultRole)) {
      if (can("profiles","view")) payload.profile_code = document.getElementById("collaboratorProfile").value || null;
      else if (!id && clinic?.profile_code !== "attendant") payload.profile_code = clinic.profile_code;
    }
    const status = document.getElementById("collaboratorStatus");
    try {
      const result = await request(collaboratorPath()+(id?"/"+encodeURIComponent(id):""),{
        method:id?"PUT":"POST", body:payload,
      });
      status.textContent = id ? "Colaborador atualizado." :
        "Colaborador criado. Entrega da credencial: "+deliveryStatusLabel(result.credential_delivery_status)+".";
      clearCollaboratorForm();
      await searchCollaborators();
    } catch (error) { status.textContent = error.message; }
  }
  function editCollaborator(id) {
    const item=collaborators.find(row=>row.user_id===id);
    if(!item || !can("collaborators","update")) return;
    document.getElementById("collaboratorForm").hidden = false;
    document.getElementById("collaboratorUserId").value=id;
    document.getElementById("collaboratorName").value=item.full_name;
    document.getElementById("collaboratorEmail").value=item.email;
    document.getElementById("collaboratorEmail").disabled=true;
    document.getElementById("collaboratorRole").value=item.role;
    document.getElementById("collaboratorRole").disabled=role==="attendant" || id===user?.id;
    document.getElementById("collaboratorProfile").value=item.profile_code==="attendant" ? "" : item.profile_code;
    document.getElementById("collaboratorProfile").disabled=id===user?.id;
    updateCollaboratorProfileField();
    document.getElementById("collaboratorFormTitle").textContent="Editar colaborador";
    document.getElementById("collaboratorName").focus();
  }
  async function setCollaboratorActive(id,active){try{await request(collaboratorPath()+"/"+encodeURIComponent(id)+(active?"/reactivate":"/deactivate"),{method:"POST"});await searchCollaborators();}catch(e){document.getElementById("collaboratorStatus").textContent=e.message;}}
  function clearCollaboratorSearch(){document.getElementById("collaboratorSearch").value="";searchCollaborators();}
  async function loadCollaborators() {
    const loadedClinic = clinic;
    const custom = can("profiles", "view") ? await request(clinicPath() + "/profiles") : [];
    if (clinic !== loadedClinic) return;
    accessProfiles = custom;
    document.getElementById("collaboratorProfile").replaceChildren(new Option("Atendente padrão", ""),
      ...custom.filter(p => p.code !== p.base_code).map(p => {
        const option = new Option(p.is_active ? p.name : p.name + " (inativo)", p.code);
        option.disabled = !p.is_active;
        return option;
      }));
    clearCollaboratorForm();
    await searchCollaborators();
  }

  const permissionLabels = {view:"Consultar", create:"Incluir", update:"Alterar", deactivate:"Inativar", administer:"Administrar"};
  function showProfile() {
    const code = document.getElementById("profileSelect").value;
    const creating = code === "";
    const profile = creating ? {
      code:"", name:"", description:"", is_active:true,
      permissions:(accessProfiles.find(item => item.code === "attendant")?.permissions || [])
        .map(rule => ({...rule, allowed: !rule.configurable})),
    } : accessProfiles.find(item => item.code === code);
    const form = document.getElementById("profileForm");
    form.hidden = !profile;
    if (!profile) return;
    document.getElementById("profileCode").value = profile.code;
    document.getElementById("profileCode").readOnly = !creating;
    document.getElementById("profileName").value = profile.name;
    document.getElementById("profileDescription").value = profile.description;
    document.getElementById("profileActive").value = String(profile.is_active);
    document.getElementById("profileActive").disabled = profile.code === "master";
    const body = document.getElementById("profileRules");
    body.replaceChildren();
    const byModule = new Map();
    for (const rule of profile.permissions) {
      if (!byModule.has(rule.resource)) byModule.set(rule.resource, []);
      byModule.get(rule.resource).push(rule);
    }
    for (const rules of byModule.values()) {
      const {label, parent} = rules[0];
      const row = body.insertRow();
      const parentLabel = byModule.get(parent)?.[0].label;
      row.insertCell().textContent = parentLabel ? parentLabel + " / " + label : label;
      const group = row.insertCell();
      group.className = "profile-rules";
      for (const rule of rules) {
        const item = document.createElement("label");
        const toggle = document.createElement("input");
        toggle.type = "checkbox";
        toggle.checked = rule.allowed;
        toggle.disabled = !rule.configurable;
        toggle.dataset.resource = rule.resource;
        toggle.dataset.action = rule.action;
        const action = permissionLabels[rule.action];
        toggle.setAttribute("aria-label", label + " — " + action);
        item.append(toggle, document.createTextNode(action));
        group.append(item);
      }
    }
  }
  async function loadProfiles() {
    const loadedClinic = clinic;
    const status = document.getElementById("profilesStatus");
    status.textContent = "Carregando perfis…";
    try {
      const profiles = await request(clinicPath() + "/profiles");
      if (clinic !== loadedClinic) return;
      accessProfiles = profiles;
      const select = document.getElementById("profileSelect");
      const selected = select.value;
      select.replaceChildren(...profiles.map(p => new Option(p.name, p.code)), new Option("Novo perfil operacional", ""));
      if (selected && profiles.some(item => item.code === selected)) select.value = selected;
      status.textContent = "";
      showProfile();
    } catch (error) {
      if (clinic === loadedClinic) status.textContent = error.message;
    }
  }
  async function saveProfile(event) {
    event.preventDefault();
    const loadedClinic = clinic;
    const code = document.getElementById("profileSelect").value;
    const status = document.getElementById("profilesStatus");
    const submit = event.currentTarget.querySelector("button[type=submit]");
    submit.disabled = true;
    try {
      const permissions = Array.from(document.querySelectorAll("#profileRules input:not(:disabled)"), input => ({
        resource:input.dataset.resource, action:input.dataset.action, allowed:input.checked,
      }));
      const body = {
        name:document.getElementById("profileName").value,
        description:document.getElementById("profileDescription").value,
        is_active:document.getElementById("profileActive").value === "true", permissions,
      };
      const path = clinicPath() + "/profiles";
      const updated = await request(code ? path + "/" + encodeURIComponent(code) : path, {
        method: code ? "PUT" : "POST",
        body:code ? body : {...body, code:document.getElementById("profileCode").value},
      });
      if (clinic !== loadedClinic) return;
      const select = document.getElementById("profileSelect");
      if (code) {
        accessProfiles = accessProfiles.map(item => item.code === code ? updated : item);
        Array.from(select.options).find(option => option.value === code).textContent = updated.name;
      } else {
        accessProfiles.push(updated);
        select.add(new Option(updated.name, updated.code), select.options.length - 1);
        select.value = updated.code;
      }
      status.textContent = "Perfil e permissões salvos.";
      showProfile();
    } catch (error) {
      if (clinic === loadedClinic) status.textContent = error.message;
    } finally { submit.disabled = false; }
  }
  function workString(p){return(p.work_days||[]).map(d=>labels[d.weekday]+" "+String(d.work_start).slice(0,5)+"–"+String(d.work_end).slice(0,5)).join(", ")||"Sem expediente";}
  function renderProfessionals() {
    const table=document.getElementById("tabelaProf");if(table){document.getElementById("contadorProf").textContent=String(professionals.length);table.innerHTML=professionals.length?professionals.map(p=>'<tr><td>'+esc(p.full_name)+'</td><td>'+esc(p.phone||"—")+'</td><td>'+(p.work_days||[]).map(d=>'<span class="mini-dia">'+esc(labels[d.weekday])+'</span>').join("")+'</td><td>'+esc(workString(p))+'</td><td>'+esc((p.work_days||[]).filter(d=>d.break_start).map(d=>String(d.break_start).slice(0,5)+"–"+String(d.break_end).slice(0,5)).join(", ")||"—")+'</td><td>'+(p.is_active ? [
      can("professionals", "update") ? '<button class="btn-editar" onclick="editarProfissional(\''+esc(p.id)+'\')">Editar</button>' : "",
      can("professionals", "deactivate") ? '<button class="btn-excluir" onclick="excluirProfissional(\''+esc(p.id)+'\')">Inativar</button>' : ""
    ].filter(Boolean).join(" ") : "Inativo")+'</td></tr>').join(""):'<tr><td colspan="6"><div class="vazio-msg">Nenhum profissional cadastrado.</div></td></tr>';}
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
  async function saveProfessional(){const id=document.getElementById("profId").value,days=Array.from(new Set(Array.from(document.querySelectorAll("#diasCheck input:checked")).map(box=>labels.indexOf(box.value))));if(can("work_days","update")&&!days.length){toast("Selecione ao menos um dia de trabalho.","vermelho");return;}const body={full_name:document.getElementById("profNome").value.trim(),phone:document.getElementById("profTel").value.trim()||null,is_active:true,work_days:days.map(n=>{const value=key=>document.querySelector('[data-day="'+n+'"][data-key="'+key+'"]')?.value||null;return{weekday:n,work_start:value("work_start"),work_end:value("work_end"),break_start:value("break_start"),break_end:value("break_end")};})};if(!can("work_days","update"))delete body.work_days;try{await request(clinicPath()+"/professionals"+(id?"/"+id:""),{method:id?"PUT":"POST",body:body});await loadData();document.getElementById("formProf").classList.remove("ativo");}catch(e){toast(e.message,"vermelho");}}
  async function deactivateProfessional(id){if(!confirm("Inativar este profissional? O histórico será preservado."))return;try{await request(clinicPath()+"/professionals/"+id,{method:"DELETE"});await loadData();}catch(e){toast(e.message,"vermelho");}}
  function clinicParts(iso){const values=new Intl.DateTimeFormat("en-CA",{timeZone:clinic?.timezone_name||"UTC",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).formatToParts(new Date(iso));const p={};values.forEach(x=>p[x.type]=x.value);return{date:p.year+"-"+p.month+"-"+p.day,time:p.hour+":"+p.minute};}
  function selectType(el,type){document.querySelectorAll(".tipo-card").forEach(x=>x.classList.remove("selecionado"));el.classList.add("selecionado");agendamentoAtual.tipo=type;}
  function selectProfessional(el,id){document.querySelectorAll("#profSelectGrid .prof-card").forEach(x=>x.classList.remove("selecionado"));el.classList.add("selecionado");publicAppointment.professionalId=id;publicAppointment.startTime=null;updateSlots();}
  async function updateSlots(){const date=document.getElementById("agData").value,host=document.getElementById("horariosAg");if(!publicBookingToken){host.textContent="Preencha primeiro a ficha de anamnese.";return;}if(!publicAppointment.professionalId||!date){host.textContent="Selecione profissional e data.";return;}host.textContent="Buscando horários disponíveis…";try{const query=new URLSearchParams({professional_id:publicAppointment.professionalId,appointment_date:date});const result=await publicRequest("/api/v1/public/clinics/"+encodeURIComponent(publicClinicId)+"/availability?"+query.toString(),{},publicBookingToken);host.innerHTML=result.slots.length?result.slots.map(v=>{const value=String(v).slice(0,5);return'<button type="button" class="horario" onclick="selecionarHorarioAg(this,\''+value+'\')">'+value+'</button>';}).join(""):'<div class="vazio-msg">Não há horários disponíveis nesta data.</div>';}catch(e){host.textContent=e.message;}}
  function chooseSlot(el,value){document.querySelectorAll("#horariosAg .horario").forEach(x=>x.classList.remove("selecionado"));el.classList.add("selecionado");publicAppointment.startTime=value;}
  async function createAppointment(){const date=document.getElementById("agData").value;if(!publicBookingToken||!publicAppointment.professionalId||!date||!publicAppointment.startTime){toast("Selecione profissional, data e horário.","vermelho");return;}const trap=document.getElementById("publicBookingWebsite").value.trim();try{const result=await publicRequest("/api/v1/public/clinics/"+encodeURIComponent(publicClinicId)+"/appointments",{method:"POST",body:{professional_id:publicAppointment.professionalId,appointment_date:date,start_time:publicAppointment.startTime,duration_minutes:60,website:trap}},publicBookingToken);const professional=publicProfessionals.find(p=>p.id===result.professional_id);document.getElementById("resumoAg").textContent="Cliente: "+result.client_name+"\nProfissional: "+(result.professional_name||professional?.full_name||"")+"\nTipo: Avaliação\nData: "+dateLabel(date)+" às "+publicAppointment.startTime+"\nStatus: "+(result.status==="confirmed"?"Confirmado":result.status);document.getElementById("msgAgendamento").classList.add("ativo");document.getElementById("btnConfirmarAgendamento").disabled=true;publicBookingToken=null;publicAppointment.startTime=null;toast("Agendamento confirmado.","azul");}catch(e){toast(e.message,"vermelho");}}
  const appointmentLabel = a => ({date:clinicParts(a.starts_at).date,time:clinicParts(a.starts_at).time,display:new Date(a.starts_at).toLocaleDateString("pt-BR",{timeZone:clinic?.timezone_name})});
  function renderAppointments(){const body=document.getElementById("tabelaAgendamentos");if(!body)return;document.getElementById("contadorAg").textContent=String(appointments.length);body.innerHTML=appointments.length?appointments.map(a=>{const v=appointmentLabel(a);return"<tr><td>"+esc(a.client_name)+"</td><td>"+esc(a.client_phone||"—")+"</td><td>"+esc(a.appointment_type)+"</td><td>"+esc(a.professional_name)+"</td><td>"+esc(v.display)+"</td><td>"+esc(v.time)+"</td><td>"+esc(a.status)+"</td><td>"+(a.status!=="cancelled"&&can("appointments","deactivate")?'<button onclick="cancelarAgendamento(\''+esc(a.id)+'\')">Cancelar</button>':"—")+"</td></tr>";}).join(""):'<tr><td colspan="8"><div class="vazio-msg">Nenhum agendamento.</div></td></tr>';}
  function renderAdminAppointments(){const body=document.getElementById("tabelaAgendamentosAdmin");if(!body)return;document.getElementById("badge-ag").textContent=String(appointments.length);body.innerHTML=appointments.length?appointments.map(a=>{const v=appointmentLabel(a);return"<tr><td>"+esc(a.client_name)+"</td><td>"+esc(a.appointment_type)+"</td><td>"+esc(a.professional_name)+"</td><td>"+esc(v.display)+"</td><td>"+esc(v.time)+"</td><td>"+esc(a.status)+"</td></tr>";}).join(""):'<tr><td colspan="6"><div class="vazio-msg">Nenhum agendamento.</div></td></tr>';}
  async function cancelAppointment(id){if(!confirm("Cancelar este agendamento?"))return;try{await request(clinicPath()+"/appointments/"+id+"/cancel",{method:"POST"});await loadData();}catch(e){toast(e.message,"vermelho");}}
  function renderAnamneses(){const host=document.getElementById("listaFichas-cad");if(!host)return;const filter=document.getElementById("filtro-cad").value,rows=filter==="todas"?anamneses:anamneses.filter(x=>x.status===filter),authorized=can("anamneses","view");document.getElementById("badge-cadastro").textContent=String(anamneses.length);host.innerHTML=rows.length?rows.map(a=>'<div class="ficha-card"><div class="ficha-topo"><div class="ficha-info"><h4>'+esc(a.client_name)+'</h4><div class="meta">Versão '+esc(a.questionnaire_version)+' · '+esc(new Date(a.created_at).toLocaleString("pt-BR"))+'</div></div><span class="status-tag">'+esc(a.status)+'</span></div>'+(authorized?'<button class="btn-salvar" data-ficha="'+esc(a.id)+'" onclick="verFicha(this.dataset.ficha)">Abrir ficha autorizada</button>':'<small>Respostas indisponíveis para este papel</small>')+'<div id="ficha-detail-'+esc(a.id)+'"></div></div>').join(""):'<div class="vazio-msg">Nenhuma ficha para este filtro.</div>';}
  async function viewAnamnesis(id){try{const value=await request(clinicPath()+"/anamneses/"+id),map={};(value.questionnaire_schema.sections||[]).forEach(s=>(s.questions||[]).forEach(q=>map[q.id]=q.text));const rows=Object.keys(value.answers||{}).map(k=>"<p><strong>"+esc(map[k]||k)+"</strong><br>"+esc(value.answers[k])+"</p>").join("");document.getElementById("ficha-detail-"+id).innerHTML='<div class="ficha-dados" style="display:block">'+(rows||"Sem respostas")+"</div>";}catch(e){toast(e.message,"vermelho");}}
  function selectedIntakeClient() {
    const id = document.getElementById("cliente-ficha").value;
    return intakeClients().find(client => client.id === id);
  }
  function clearIntakeSendStatus() {
    intakeSendVersion++;
    document.getElementById("intakeSendStatus").textContent = "";
    document.getElementById("sendIntakeWhatsApp").disabled = false;
  }
  function updateIntakeRecipient() {
    const client = selectedIntakeClient();
    const phone = formatPhone(client?.phone);
    document.getElementById("intakePhone").textContent = client ?
      isCanonicalPhone(phone) ? "Celular cadastrado: " + phone : "Celular pendente. Atualize o cadastro para usar o WhatsApp." : "";
  }
  function clearIntakeSender() {
    clearIntakeSendStatus();
    document.getElementById("cliente-ficha").value = "";
    updateIntakeRecipient();
  }
  async function sendIntakeWhatsApp() {
    const button = document.getElementById("sendIntakeWhatsApp");
    const status = document.getElementById("intakeSendStatus");
    if (button.disabled) return;
    const client = selectedIntakeClient();
    if (!client) { status.textContent = "Selecione um cliente."; return; }
    const version = ++intakeSendVersion;
    button.disabled = true;
    status.textContent = "";
    try {
      const result = await request(clinicPath() + "/intake-whatsapp", {
        method: "POST", body: {client_id: client.id, request_id: crypto.randomUUID()}
      });
      if (version === intakeSendVersion && selectedIntakeClient()?.id === client.id) status.textContent = result.message;
    } catch (error) {
      if (version === intakeSendVersion && selectedIntakeClient()?.id === client.id) status.textContent = error.message;
    } finally {
      if (version === intakeSendVersion) button.disabled = false;
    }
  }
  const questionnaireVoice = window.createQuestionnaireVoice?.(fillQuestionAnswer);
  function renderQuestionnaire(schema, hostId, clinicDate) {
    const host=document.getElementById(hostId);if(!host)return;
    questionnaireVoice?.cancel();
    host.innerHTML="";
    const longText=new Set(["endereco","motivo_internacao","medicacoes","alergias_quais","outras_doencas_quais","observacoes"]);
    const maxLengths={nome:160,telefone:64,email:320,endereco:240,cep:9,cidade:120,cpf:64};
    (schema.sections||[]).forEach(section=>{
      const block=document.createElement("section");block.className="questionnaire-section";
      const title=document.createElement("h3");title.textContent=section.title;block.appendChild(title);
      const grid=document.createElement("div");grid.className="form-grid";
      (section.questions||[]).forEach(q=>{
        const group=document.createElement("div"),label=document.createElement("label");
        const tag=q.type==="yes_no"?"select":longText.has(q.id)?"textarea":"input";
        const input=document.createElement(tag);group.className="form-campo";
        const required=personalRequiredIds.has(q.id);label.textContent=q.text+(required?" *":"");
        label.htmlFor="q-"+q.id;group.appendChild(label);
        if(q.type==="yes_no"){input.innerHTML='<option value="">Selecione</option><option value="true">Sim</option><option value="false">Não</option>';}
        else if(tag==="input"){input.type=q.type==="date"?"date":q.type==="email"?"email":q.type==="phone"?"tel":"text";}
        input.id="q-"+q.id;input.dataset.questionId=q.id;input.dataset.questionType=q.type;
        input.style.cssText="width:100%;padding:12px;border:2px solid #cbd5e1;border-radius:10px";
        if(maxLengths[q.id])input.maxLength=maxLengths[q.id];
        if(required&&q.id!=="data_ficha")input.required=true;
        if(q.id==="telefone")input.autocomplete="tel";
        if(q.id==="nome")input.autocomplete="name";
        if(q.id==="telefone"){input.placeholder="+55(DD)99999-9999";applyInputMask(input,formatPhone,phonePrefixEnd);}
        if(q.id==="cpf"){input.placeholder="999.999.999-99";applyInputMask(input,formatCpf);}
        if(q.id==="cep"){input.placeholder="99999-999";applyInputMask(input,formatCep);}
        if(q.id==="data_ficha"){input.value=clinicDate||"";input.disabled=true;input.setAttribute("aria-readonly","true");group.dataset.automatic="true";}
        group.appendChild(input);
        grid.appendChild(group);
      });
      block.appendChild(grid);host.appendChild(block);
    });
    questionnaireVoice?.attach(host);
  }
  function collectAnswers(hostId){
    const values={};
    document.querySelectorAll("#"+hostId+" [data-question-id]").forEach(input=>{
      const value=input.value.trim();
      values[input.dataset.questionId]=value===""?null:input.dataset.questionType==="yes_no"?value==="true":value;
    });
    return values;
  }
  function answerLabel(value){return value===true?"Sim":value===false?"Não":value==null||value===""?"Não informado":String(value);}
  function fillQuestionAnswer(input,value){if(!input)return;const id=input.dataset.questionId;input.value=value==null?"":id==="telefone"?formatPhone(value):id==="cpf"?formatCpf(value):id==="cep"?formatCep(value):String(value);}
  function showQuestionReview(hostId,schema,containerId,onCorrect){
    const host=document.getElementById(hostId),container=document.getElementById(containerId),answers=collectAnswers(hostId);if(!host||!container)return;
    container.innerHTML="";
    (schema.sections||[]).forEach(section=>{
      const heading=document.createElement("h4");heading.textContent=section.title;container.appendChild(heading);
      (section.questions||[]).forEach(question=>{
        const row=document.createElement("div");row.className="review-answer-row";
        const details=document.createElement("div"),label=document.createElement("strong"),value=document.createElement("span");
        label.textContent=question.text;value.textContent=answerLabel(answers[question.id]);details.append(label,value);row.appendChild(details);
        const action=document.createElement("button");action.type="button";action.className="review-correct";
        action.textContent=question.id==="data_ficha"?"Data automática":"Corrigir";
        action.disabled=question.id==="data_ficha";action.setAttribute("aria-label",action.disabled?"Data preenchida automaticamente":"Corrigir "+question.text);
        if(!action.disabled)action.addEventListener("click",()=>onCorrect(question.id));
        row.appendChild(action);container.appendChild(row);
      });
    });
  }
  function focusQuestion(hostId,questionId){const input=document.querySelector("#"+hostId+' [data-question-id="'+CSS.escape(questionId)+'"]');if(input){input.scrollIntoView({behavior:"smooth",block:"center"});input.focus();}}
  async function loadPublicQuestionnaire(){
    if(!publicClinicId)return;
    const requestedClinic = publicClinicId;
    const response=await publicRequest("/api/v1/public/clinics/"+encodeURIComponent(requestedClinic)+"/questionnaire");
    if (requestedClinic !== publicClinicId) return;
    publicQuestionnaire=response;publicQuestionnaireClinicId=requestedClinic;
    document.getElementById("publicQuestionnaireVersion").textContent=response.title+" · versão "+response.questionnaire_version;
    renderQuestionnaire(response.schema,"publicQuestionnaireFields",response.clinic_date);
  }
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
    const selected=publicClinics.find(c=>c.id===publicClinicId);
    document.getElementById("publicClinicDestination").textContent=selected?"Clínica destinatária: "+selected.name:"";
    if(!publicClinics.length)document.getElementById("publicRegistrationError").textContent="Nenhuma clínica está disponível para este acesso.";
    select.onchange=()=>{
      if(publicClinicId!==select.value){
        questionnaireVoice?.cancel();
        publicClinicId=select.value||null;publicQuestionnaire=null;publicQuestionnaireClinicId=null;
        publicBookingToken=null;publicClientName=null;document.getElementById("publicClientSaved").style.display="none";
        document.getElementById("publicQuestionnaireFields").innerHTML="";
        document.getElementById("publicClientReview").style.display="none";
        document.getElementById("publicClientEntryFields").style.display="block";publicRegistrationReview=false;
        const clinic=publicClinics.find(c=>c.id===publicClinicId);
        document.getElementById("publicClinicDestination").textContent=clinic?"Clínica destinatária: "+clinic.name:"";
        if(publicClinicId)loadPublicQuestionnaire().catch(e=>{document.getElementById("publicRegistrationError").textContent=e.message;});
      }
    };
    if(publicClinicId&&publicQuestionnaireClinicId!==publicClinicId)await loadPublicQuestionnaire();
    return selected;
  }
  async function savePublicClient(event) {
    event.preventDefault();
    questionnaireVoice?.cancel();
    const error=document.getElementById("publicRegistrationError");error.textContent="";
    if(!publicClinicId){error.textContent="Selecione a clínica destinatária.";return;}
    if(!publicQuestionnaire||publicQuestionnaireClinicId!==publicClinicId){error.textContent="A ficha da clínica ainda não foi carregada.";return;}
    const form=document.getElementById("publicClientRegistrationForm");
    if(!form.reportValidity())return;
    const answers=collectAnswers("publicQuestionnaireFields");
    const fullName=String(answers.nome||"").trim(),phone=String(answers.telefone||"").trim();
    if(!publicRegistrationReview){
      showQuestionReview("publicQuestionnaireFields",publicQuestionnaire.schema,"publicClientReviewSummary",questionId=>{publicRegistrationReview=false;document.getElementById("publicClientReview").style.display="none";document.getElementById("publicClientEntryFields").style.display="block";setTimeout(()=>focusQuestion("publicQuestionnaireFields",questionId),0);});
      document.getElementById("publicClientEntryFields").style.display="none";
      document.getElementById("publicClientReview").style.display="block";publicRegistrationReview=true;return;
    }
    try{
      const result=await publicRequest("/api/v1/public/clinics/"+encodeURIComponent(publicClinicId)+"/client-registration",{method:"POST",body:{answers:answers,website:document.getElementById("publicWebsite").value.trim()}});
      publicBookingToken=result.token;publicClientName=fullName;
      document.getElementById("publicClientSavedMessage").textContent=fullName+", sua ficha de anamnese foi salva. Você voltou ao Módulo Avaliação e pode continuar para o agendamento.";
      document.getElementById("publicClientRegistrationForm").style.display="none";
      document.getElementById("publicClientSaved").style.display="block";document.getElementById("publicWebsite").value="";
      publicRegistrationReview=false;window.fecharModal("ficha-publica");toast("Ficha de anamnese salva. Retornando ao Módulo Avaliação.","azul");
    }catch(e){document.getElementById("publicClientReview").style.display="none";document.getElementById("publicClientEntryFields").style.display="block";publicRegistrationReview=false;error.textContent=e.message;error.scrollIntoView({block:"center",behavior:"smooth"});}
  }
  function editPublicClientReview(questionId){publicRegistrationReview=false;document.getElementById("publicClientReview").style.display="none";document.getElementById("publicClientEntryFields").style.display="block";if(questionId)setTimeout(()=>focusQuestion("publicQuestionnaireFields",questionId),0);}
  async function preparePublicFicha() {
    questionnaireVoice?.cancel();
    const registration=document.getElementById("publicClientRegistrationForm"),saved=document.getElementById("publicClientSaved"),intakeStatus=document.getElementById("publicIntakeStatus"),intakeForm=document.getElementById("publicIntakeForm");
    registration.style.display="none";saved.style.display="none";intakeStatus.style.display="none";intakeForm.style.display="none";
    publicRegistrationReview=false;document.getElementById("publicClientEntryFields").style.display="block";document.getElementById("publicClientReview").style.display="none";
    if(intakeToken){intakeStatus.style.display="block";await loadIntake();return;}
    if(publicBookingToken){saved.style.display="block";document.getElementById("publicClientSavedMessage").textContent=(publicClientName||"Sua ficha")+" está salva para esta sessão. Continue para o agendamento.";return;}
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

  async function loadIntake(){questionnaireVoice?.cancel();const box=document.getElementById("publicIntakeStatus"),form=document.getElementById("publicIntakeForm");box.textContent="Validando link individual…";try{const view=await request("/api/v1/public/intake");if(view.status==="confirmed")throw new Error("Esta ficha já foi confirmada.");intakeSchema=view.schema;renderQuestionnaire(intakeSchema,"questionnaireFields",view.clinic_date);Object.entries(view.answers||{}).forEach(([key,value])=>{const input=document.querySelector('#questionnaireFields [data-question-id="'+CSS.escape(key)+'"]');if(input)fillQuestionAnswer(input,value);});document.getElementById("intakeReviewPanel").style.display="none";document.getElementById("intakeActions").style.display="flex";document.getElementById("questionnaireFields").style.display="block";box.textContent="Questionário versão "+view.questionnaire_version+". Revise todas as respostas antes de confirmar.";form.style.display="block";}catch(e){form.style.display="none";box.textContent=e.message;}}
  async function saveAnswers(event){event.preventDefault();questionnaireVoice?.cancel();const form=document.getElementById("publicIntakeForm");if(!form.reportValidity())return;const data=collectAnswers("questionnaireFields");try{await request("/api/v1/public/intake/answers",{method:"PUT",body:{answers:data}});toast("Respostas salvas.","azul");}catch(e){toast(e.message,"vermelho");}}
  function reviewIntake(){questionnaireVoice?.cancel();const form=document.getElementById("publicIntakeForm");if(!form.reportValidity())return;showQuestionReview("questionnaireFields",intakeSchema,"intakeReviewSummary",questionId=>editIntakeAnswers(questionId));document.getElementById("questionnaireFields").style.display="none";document.getElementById("intakeActions").style.display="none";document.getElementById("intakeReviewPanel").style.display="block";}
  function editIntakeAnswers(questionId){document.getElementById("intakeReviewPanel").style.display="none";document.getElementById("questionnaireFields").style.display="block";document.getElementById("intakeActions").style.display="flex";if(questionId)setTimeout(()=>focusQuestion("questionnaireFields",questionId),0);}
  async function confirmIntake(){const form=document.getElementById("publicIntakeForm"),fields=document.getElementById("questionnaireFields");fields.style.display="block";if(!form.reportValidity()){document.getElementById("intakeReviewPanel").style.display="none";document.getElementById("intakeActions").style.display="flex";return;}fields.style.display="none";const data=collectAnswers("questionnaireFields");try{await request("/api/v1/public/intake/answers",{method:"PUT",body:{answers:data}});await request("/api/v1/public/intake/confirm",{method:"POST"});intakeToken=null;history.replaceState(null,"",location.pathname+location.search);document.getElementById("publicIntakeForm").style.display="none";document.getElementById("publicIntakeStatus").textContent="Ficha confirmada e vinculada ao cadastro da clínica.";toast("Anamnese confirmada.","azul");}catch(e){fields.style.display="none";toast(e.message,"vermelho");}}
  function togglePassword(id,button){const input=document.getElementById(id);if(!input)return;const visible=input.type==="password";input.type=visible?"text":"password";button.setAttribute("aria-label",visible?"Ocultar senha":"Mostrar senha");button.textContent=visible?"🙈":"👁";}
  function openPasswordRecovery(){document.getElementById("resetEmail").value="";document.getElementById("resetRequestMessage").textContent="";document.getElementById("resetEmailError").textContent="";window.abrirModal("password-reset-request");}
  async function requestPasswordReset(event){event.preventDefault();const email=document.getElementById("resetEmail"),error=document.getElementById("resetEmailError"),message=document.getElementById("resetRequestMessage");error.textContent="";message.textContent="";if(!email.value.trim()){error.textContent="E-mail é obrigatório.";email.focus();return;}if(!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.value.trim())){error.textContent="Informe um e-mail válido.";email.focus();return;}try{const result=await request("/api/v1/auth/password-reset/request",{method:"POST",body:{email:email.value.trim()}});message.textContent=result.message;}catch(_){message.textContent="A solicitação não pôde ser processada agora. Tente novamente mais tarde.";}}
  function openOwnPassword() {
    if (!allowed("password-change")) return;
    const required = Boolean(user?.must_change_password);
    document.getElementById("changePasswordTitle").textContent = required ? "Troque sua senha" : "Alterar minha senha";
    document.getElementById("changePasswordHint").textContent = required ?
      "A senha provisória precisa ser alterada antes do acesso." : "";
    document.getElementById("changePasswordClose").hidden = required;
    window.abrirModal("password-change");
    document.getElementById("changeCurrentPassword").focus();
  }
  async function changeTemporaryPassword(event){event.preventDefault();const current=document.getElementById("changeCurrentPassword"),next=document.getElementById("changeNewPassword"),confirm=document.getElementById("changeConfirmPassword"),message=document.getElementById("changePasswordMessage");document.querySelectorAll("#modal-password-change .auth-field-error").forEach(x=>x.textContent="");message.textContent="";if(!current.value){document.getElementById("changeCurrentPasswordError").textContent="Senha provisória é obrigatória.";current.focus();return;}if(next.value.length<12){document.getElementById("changeNewPasswordError").textContent="A nova senha deve ter pelo menos 12 caracteres.";next.focus();return;}if(next.value!==confirm.value){document.getElementById("changeConfirmPasswordError").textContent="As senhas não coincidem.";confirm.focus();return;}try{await request("/api/v1/auth/password/change",{method:"POST",body:{current_password:current.value,new_password:next.value}});current.value="";next.value="";confirm.value="";const old=token;token=null;if(old)try{await fetch(apiBase+"/api/v1/auth/logout",{method:"POST",headers:{Authorization:"Bearer "+old}});}catch(_){}user=null;clinicList=[];clinic=null;role=null;syncAccess();window.fecharModal("password-change");window.abrirModal("login");document.getElementById("loginError").textContent="Senha atualizada. Entre novamente.";document.getElementById("loginError").style.color="var(--verde)";}catch(e){message.textContent=e.message;}}
  async function confirmPasswordReset(event) {
    event.preventDefault();
    const message = document.getElementById("resetConfirmMessage");
    const account = document.getElementById("resetAccountEmail").value.trim();
    const password = document.getElementById("resetNewPassword").value;
    const confirmation = document.getElementById("resetConfirmPassword").value;
    if (!passwordResetToken) {
      message.textContent = "Este link de redefinição não está disponível.";
      return;
    }
    if (password !== confirmation) {
      message.textContent = "As senhas informadas não coincidem.";
      return;
    }
    const submit = event.currentTarget.querySelector("[type=submit]");
    submit.disabled = true;
    try {
      const result = await request("/api/v1/auth/password-reset/confirm", {
        method: "POST",
        body: {token: passwordResetToken, email: account, new_password: password}
      });
      const emailInput = document.getElementById("loginUser");
      const passwordInput = document.getElementById("loginPass");
      const status = document.getElementById("loginError");
      emailInput.value = result.email || account;
      passwordInput.value = "";
      document.getElementById("loginUserError").textContent = "";
      document.getElementById("loginPassError").textContent = "";
      window.fecharModal("password-reset-confirm");
      window.abrirModal("login");
      status.textContent = result.message;
      status.style.color = "var(--verde)";
      passwordInput.focus();
    } catch (error) {
      message.textContent = error.message || "Link inválido ou expirado.";
    } finally {
      submit.disabled = false;
    }
  }
  async function lookupCep(){const input=document.getElementById("cliCep"),status=document.getElementById("cliCepStatus"),digits=String(input.value||"").replace(/\D/g,"");if(digits.length!==8)return;const lookup=window.MEDFICHA_CEP_LOOKUP;if(typeof lookup!=="function"){status.textContent="Consulta de CEP aguardando integração aprovada. Preencha o endereço manualmente.";return;}status.textContent="Consultando CEP…";try{const result=await lookup(digits);if(!result||result.found===false){status.textContent="CEP não localizado. Preencha o endereço manualmente.";return;}const street=result.street||result.logradouro||"",city=result.city||result.localidade||"";const address=document.getElementById("cliEndereco"),cityInput=document.getElementById("cliCidade");if(street&&!address.value.trim())address.value=String(street).slice(0,240);if(city&&!cityInput.value.trim())cityInput.value=String(city).slice(0,120);status.textContent=street||city?"Endereço localizado. Revise os dados e informe número e complemento, se necessário.":"Resposta sem logradouro. Preencha o endereço manualmente.";}catch(_){status.textContent="Consulta indisponível. Preencha o endereço manualmente.";}}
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
  const publicFunctions={fazerLogin:login,sair:logout,salvarCadastroPublico:savePublicClient,editarCadastroPublico:editPublicClientReview,novoCliente:newClient,cancelarCli:()=>document.getElementById("formCli").classList.remove("ativo"),salvarCliente:saveClient,editarCliente:editClient,excluirCliente:deactivateClient,cancelarInativacaoCliente:cancelClientDeactivation,confirmarInativacaoCliente:confirmClientDeactivation,procurarClientes:searchClients,limparPesquisaCliente:clearClientSearch,abrirEnvioFicha:openIntakeSender,visualizarFichaCliente:openClientAnamnesis,cadastrarClienteManual:openManualClient,alternarSenha:togglePassword,abrirRecuperacaoSenha:openPasswordRecovery,solicitarRedefinicaoSenha:requestPasswordReset,confirmarRedefinicaoSenha:confirmPasswordReset,novoProfissional:newProfessional,cancelarForm:()=>document.getElementById("formProf").classList.remove("ativo"),salvarProfissional:saveProfessional,editarProfissional:editProfessional,excluirProfissional:deactivateProfessional,selecionarTipo:selectType,selecionarProfAg:selectProfessional,selecionarHorarioAg:chooseSlot,atualizarHorariosAg:updateSlots,confirmarAgendamentoPublico:createAppointment,cancelarAgendamento:cancelAppointment,enviarFicha:sendIntakeWhatsApp,verFicha:viewAnamnesis,salvarAnamnesePublica:saveAnswers,confirmarAnamnesePublica:confirmIntake,revisarAnamnesePublica:reviewIntake,editarRespostasAnamnese:editIntakeAnswers,renderizarFichas:renderAnamneses,renderizarAgendaProfissional:renderWeek,gerarFichaPublica:()=>intakeToken?loadIntake():toast("Abra o link individual da clínica.","azul"),salvarFicha:()=>toast("A ficha é gravada pela API após confirmação.","azul"),confirmarAgendamento:()=>toast("É necessário acesso autenticado da equipe.","vermelho"),atualizarListaProfAgenda:()=>toast("Portal cliente não habilitado nesta etapa.","azul"),selecionarHorario:()=>toast("Portal cliente não habilitado nesta etapa.","azul")};
  Object.keys(publicFunctions).forEach(key=>window[key]=publicFunctions[key]);
  window.alterarSenhaProvisoria=changeTemporaryPassword;
  window.abrirMinhaSenha=openOwnPassword;
  document.getElementById("profileForm").addEventListener("submit", saveProfile);
  document.getElementById("profileSelect").addEventListener("change", showProfile);
  document.getElementById("createProfile").addEventListener("click", () => {
    document.getElementById("profileSelect").value = "";
    showProfile();
    document.getElementById("profileCode").focus();
  });
  document.getElementById("collaboratorRole").addEventListener("change", updateCollaboratorProfileField);
  window.pesquisarColaboradores=searchCollaborators;
  window.limparPesquisaColaboradores=clearCollaboratorSearch;
  window.limparFormularioColaborador=clearCollaboratorForm;
  window.salvarColaborador=saveCollaborator;
  window.editarColaborador=editCollaborator;
  window.alternarAtivoColaborador=setCollaboratorActive;
  window.verMinhaFicha=viewOwnAnamnesis;
  clientFieldInfo.forEach(field=>{const input=document.getElementById(field.id);if(input)input.addEventListener("input",()=>{const line=document.querySelector("[data-client-error-for='"+field.id+"']");if(line)line.remove();const group=input.closest(".form-campo");if(group)group.classList.remove("com-erro");input.removeAttribute("aria-invalid");const summary=document.getElementById("clientFormErrors");if(summary&&!document.querySelector("#formCli .form-campo.com-erro")){summary.hidden=true;summary.replaceChildren();}});});
  applyInputMask(document.getElementById("cliTel"),formatPhone,phonePrefixEnd);applyInputMask(document.getElementById("cliCpf"),formatCpf);applyInputMask(document.getElementById("cliCep"),formatCep);document.getElementById("cliCep").addEventListener("blur",lookupCep);
  document.querySelectorAll("#diasCheck input").forEach(box=>box.addEventListener("change",()=>syncDays(captureDays())));
  document.getElementById("cliente-ficha").addEventListener("change", () => {
    clearIntakeSendStatus();
    updateIntakeRecipient();
  });
  document.getElementById("clientAnamnesisChoice").addEventListener("change", event => {
    readClientAnamnesis(event.target.value);
  });
  const closeModal=window.fecharModal;window.fecharModal=function(id){
    if (id === "envio-ficha") {
      const origin = intakeReturn;
      intakeReturn = null;
      clearIntakeSender();
      closeModal(id);
      restoreClientSubflow(origin);
      return;
    }
    if (id === "fichas-cliente") {
      const origin = clientAnamnesis;
      clearClientAnamnesis();
      closeModal(id);
      restoreClientSubflow(origin);
      return;
    }
    if(id==="ficha-publica")questionnaireVoice?.cancel();if(id==="inativar-cliente"){cancelClientDeactivation();return;}if(id==="clientes")resetClientModule();if(id==="password-reset-confirm"){passwordResetToken=null;document.getElementById("resetAccountEmail").value="";document.getElementById("resetNewPassword").value="";document.getElementById("resetConfirmPassword").value="";}closeModal(id);};
  document.querySelectorAll(".modal-overlay").forEach(modal=>modal.addEventListener("click",event=>{if(event.target===modal)window.fecharModal(modal.id.replace(/^modal-/,""));}));
  window.abrirModal = function(id) {
    if (id === "minha-ficha") id = "agenda-cliente";
    const publicModals = ["login", "password-reset-request", "password-reset-confirm", "ficha-publica", "agendar-publico"];
    if (!publicModals.includes(id) && !allowed(id)) {
      if (!token) window.abrirModal("login");
      else toast("Seu perfil não tem acesso a este módulo.", "vermelho");
      return;
    }
    if (id === "agendar-publico" && !publicBookingToken) {
      toast("Preencha sua ficha de anamnese para continuar sem senha.", "azul");
      window.abrirModal("ficha-publica");
      return;
    }
    if (id === "clientes") resetClientModule();
    const modal = document.getElementById("modal-" + id);
    if (!modal) return;
    modal.classList.add("ativo");
    document.body.style.overflow = "hidden";
    const actions = {
      cadastro:loadData, clientes:renderClients, profissional:renderProfessionals,
      "agenda-profissional":prepareWeek, "agendar-publico":loadPublicProfessionals,
      "ficha-publica":preparePublicFicha, "agenda-cliente":loadClientPortal,
      colaboradores:loadCollaborators, perfis:loadProfiles,
    };
    if (actions[id]) Promise.resolve(actions[id]()).catch(error => toast(error.message, "vermelho"));
    const tabs = Array.from(modal.querySelectorAll(".abas .aba")).filter(tab => !tab.hidden);
    if (tabs.length && !tabs.some(tab => tab.classList.contains("ativa"))) tabs[0].click();
  };
  window.selecionarProf=()=>toast("Portal cliente não habilitado nesta etapa.","azul");
  function captureLink(){const match=location.hash.match(/(?:^#|&)intake=([^&]+)/);if(!match)return;intakeToken=decodeURIComponent(match[1]);history.replaceState(null,"",location.pathname+location.search);window.abrirModal("ficha-publica");}
  function capturePasswordResetLink(){const match=location.hash.match(/(?:^#|&)password-reset=([^&]+)/);if(!match)return;passwordResetToken=decodeURIComponent(match[1]);history.replaceState(null,"",location.pathname+location.search);window.abrirModal("password-reset-confirm");}
  syncAccess();
  window.MEDFICHA_INTEGRATION={apiBase:apiBase,loadData:loadData};
  capturePasswordResetLink();
  captureLink();
})();

