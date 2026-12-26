(function () {
  const language = "pt-BR";
  const developmentOrigin = "https://medficha-git-development-carlos-roberto1.vercel.app";
  const localOptions = {langs: [language], processLocally: true};
  const digitWords = {zero:"0", um:"1", uma:"1", dois:"2", duas:"2", tres:"3", quatro:"4",
    cinco:"5", seis:"6", meia:"6", sete:"7", oito:"8", nove:"9"};
  const months = ["janeiro","fevereiro","marco","abril","maio","junho","julho","agosto",
    "setembro","outubro","novembro","dezembro"];

  function fold(value) {
    return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }

  function normalizeDate(value) {
    const numeric = /^(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})$/.exec(value);
    const spoken = /^(\d{1,2}) de ([a-z]+) de (\d{4})$/.exec(fold(value));
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return validDate(value);
    if (!numeric && !spoken) return null;
    const [, day, month, year] = numeric || spoken;
    const monthNumber = spoken ? months.indexOf(month) + 1 : Number(month);
    return validDate(year + "-" + String(monthNumber).padStart(2, "0") + "-" + day.padStart(2, "0"));
  }

  function validDate(value) {
    const date = new Date(value + "T00:00:00Z");
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value ? value : null;
  }

  function normalizeAnswer(input, transcript) {
    const value = transcript.trim();
    const {questionId, questionType} = input.dataset;
    if (!value) return null;
    if (questionType === "yes_no") {
      const answer = fold(value).replace(/[.!?]+$/, "").trim();
      return answer === "sim" ? "true" : answer === "nao" ? "false" : null;
    }
    if (questionType === "date") return normalizeDate(value.replace(/[.!?]+$/, ""));
    if (["cpf", "cep", "telefone"].includes(questionId)) {
      const digits = fold(value).replace(/[a-z]+/g, word => Object.hasOwn(digitWords, word) ? digitWords[word] : word);
      if (!/^[\d\s()+.-]+$/.test(digits)) return null;
      const compact = digits.replace(/\D/g, "");
      if (questionId === "telefone") return /^(?:55)?[1-9]\d9\d{8}$/.test(compact) ? compact : null;
      return compact.length === (questionId === "cpf" ? 11 : 8) ? compact : null;
    }
    if (questionType === "email") {
      return value.toLowerCase().replace(/[.!?]+$/, "")
        .replace(/\s*(?:arroba|@)\s*/gi, "@")
        .replace(/(?:\s+ponto\s+|\s*\.\s*)/gi, ".")
        .replace(/\s+h[íi]fen\s+/gi, "-")
        .replace(/\s+(?:sublinhado|underline)\s+/gi, "_");
    }
    return value;
  }

  const failureMessages = {
    "not-allowed": "Permissão do microfone negada.",
    "service-not-allowed": "O navegador bloqueou o reconhecimento local.",
    "audio-capture": "Microfone indisponível.",
    "no-speech": "Nenhuma fala reconhecida.",
    "network": "O navegador interrompeu o reconhecimento.",
    "language-not-supported": "O pacote local pt-BR está indisponível."
  };

  window.createQuestionnaireVoice = function (fillQuestionAnswer) {
    let active = null;

    function finish(session, message) {
      if (active !== session) return;
      active = null;
      clearTimeout(session.timer);
      const {recognition, button, status} = session;
      button.textContent = "Ditar";
      button.setAttribute("aria-label", "Ditar resposta: " + session.label);
      status.textContent = message;
      if (recognition) {
        recognition.onstart = recognition.onresult = recognition.onnomatch =
          recognition.onerror = recognition.onend = null;
        try { recognition.abort(); } catch (_) { /* O navegador já encerrou a captura. */ }
      }
    }

    function cancel(message = "Ditado interrompido.") {
      if (active) finish(active, message);
    }

    async function start(Recognition, input, label, button, status, languageSetup) {
      if (active?.input === input) {
        cancel();
        return;
      }
      cancel();
      const session = {input, label, button, status, value: input.value};
      active = session;
      button.textContent = "Interromper";
      button.setAttribute("aria-label", "Interromper ditado: " + label);
      status.textContent = "Verificando reconhecimento local em português…";
      session.timer = setTimeout(() => finish(session, "Tempo esgotado. Tente novamente ou digite."), 20000);

      try {
        const availability = await Recognition.available(localOptions);
        if (active !== session) return;
        if (availability !== "available") {
          const canInstall = availability === "downloadable" && typeof Recognition.install === "function";
          languageSetup.hidden = !canInstall;
          const message = canInstall ? "Pacote local pt-BR indisponível. Use Preparar português no início da ficha ou digite." :
            "Pacote local pt-BR indisponível. Preencha manualmente.";
          finish(session, message);
          return;
        }

        languageSetup.hidden = true;
        const recognition = new Recognition();
        session.recognition = recognition;
        if (!("processLocally" in recognition)) throw new Error();
        recognition.processLocally = true;
        if (recognition.processLocally !== true) throw new Error();
        recognition.lang = language;
        recognition.continuous = false;
        recognition.interimResults = false;
        recognition.maxAlternatives = 2;
        recognition.onstart = () => {
          if (active === session) status.textContent = "Ouvindo uma resposta…";
        };
        recognition.onresult = event => {
          if (active !== session) return;
          if (!input.isConnected || input.value !== session.value || !button.getClientRects().length) {
            cancel();
            return;
          }
          const result = event.results[event.resultIndex];
          if (!result?.isFinal) return;
          const value = normalizeAnswer(input, result[0]?.transcript || "");
          const binary = input.dataset.questionType === "yes_no";
          const disagreement = binary && Array.from(result).some(
            alternative => normalizeAnswer(input, alternative.transcript) !== value
          );
          if (value === null || disagreement || (input.maxLength > 0 && value.length > input.maxLength)) {
            finish(session, binary ? "Resposta ambígua. Confirme selecionando Sim ou Não." :
              "Resposta não reconhecida no formato do campo. Tente novamente ou digite.");
            return;
          }
          fillQuestionAnswer(input, value);
          if (!input.value || !input.validity.valid) {
            input.value = session.value;
            finish(session, "Formato inválido. Confira o campo, tente novamente ou digite.");
            return;
          }
          finish(session, "Resposta inserida. Confira o campo.");
        };
        recognition.onnomatch = () => finish(session, "Nenhuma resposta reconhecida. Tente novamente ou digite.");
        recognition.onerror = event => finish(session,
          (failureMessages[event.error] || "O reconhecimento foi interrompido.") + " Você pode digitar.");
        recognition.onend = () => finish(session, "O ditado terminou sem uma resposta. Tente novamente ou digite.");
        status.textContent = "Aguardando o microfone…";
        recognition.start();
      } catch (_) {
        finish(session, "Reconhecimento local indisponível. Preencha manualmente.");
      }
    }

    function attach(host) {
      if (location.origin !== developmentOrigin || !window.isSecureContext) return;
      const Recognition = window.SpeechRecognition;
      const supported = typeof Recognition === "function" && typeof Recognition.available === "function" &&
        "processLocally" in Recognition.prototype;
      const notice = document.createElement("p");
      notice.className = "voice-notice";
      notice.textContent = supported ?
        "Use Ditar para preencher um campo por vez. O áudio é processado no dispositivo em português (Brasil). Confira cada resposta." :
        "Ditado local indisponível neste navegador. Preencha a ficha manualmente.";
      host.prepend(notice);
      if (!supported) return;

      const languageSetup = document.createElement("button");
      const installStatus = document.createElement("span");
      languageSetup.type = "button";
      languageSetup.textContent = "Preparar português";
      languageSetup.hidden = true;
      installStatus.setAttribute("role", "status");
      notice.append(" ", languageSetup, " ", installStatus);
      languageSetup.addEventListener("click", async () => {
        cancel();
        languageSetup.disabled = true;
        installStatus.textContent = "Baixando o pacote de idioma do navegador…";
        try {
          const installed = await Recognition.install(localOptions);
          installStatus.textContent = installed ? "Português disponível. Use Ditar no campo desejado." :
            "Pacote local indisponível. Preencha manualmente.";
          languageSetup.hidden = installed;
        } catch (_) {
          installStatus.textContent = "Falha ao preparar o pacote local. Você pode digitar.";
        } finally {
          languageSetup.disabled = false;
        }
      });

      host.querySelectorAll("[data-question-id]:not(:disabled):not([readonly])").forEach(input => {
        const label = input.labels[0].textContent.replace(/ \*$/, "");
        const button = document.createElement("button");
        const status = document.createElement("span");
        const controls = document.createElement("div");
        controls.className = "voice-field";
        button.type = "button";
        button.textContent = "Ditar";
        button.setAttribute("aria-label", "Ditar resposta: " + label);
        status.setAttribute("role", "status");
        button.addEventListener("click", () => start(Recognition, input, label, button, status, languageSetup));
        const onManualEdit = () => {
          if (active?.input === input) cancel();
          status.textContent = "";
        };
        input.addEventListener("input", onManualEdit);
        input.addEventListener("change", onManualEdit);
        controls.append(button, status);
        input.after(controls);
      });
    }

    document.addEventListener("visibilitychange", () => { if (document.hidden) cancel(); });
    window.addEventListener("pagehide", () => cancel());
    window.addEventListener("offline", () => cancel("Conexão interrompida. Você pode continuar manualmente."));
    return {attach, cancel};
  };
})();
