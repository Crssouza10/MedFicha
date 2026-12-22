# 🧠 MedFicha

> **Sistema completo de gestão para clínicas** — ficha de anamnese por voz, agendamento inteligente e CRUD de clientes e profissionais.

![Status](https://img.shields.io/badge/status-em_desenvolvimento-yellow)
![Versão](https://img.shields.io/badge/versão-1.0.0-blue)
![Licença](https://img.shields.io/badge/licença-MIT-green)

---

## 📸 Visão Geral

O **MedFicha** é uma plataforma web gratuita desenvolvida para clínicas e consultórios que precisam de um sistema simples, acessível e moderno para gerenciar fichas de anamnese, agendamentos e cadastro de clientes e profissionais de saúde.

### 🎯 Diferenciais

- ✅ **Ficha de anamnese por voz** — o cliente responde falando, sem digitar
- ✅ **Agendamento público** — o cliente agenda sem precisar de login
- ✅ **Níveis de acesso** — atendente (total) e cliente (somente leitura)
- ✅ **Intervalo de trabalho** respeitado automaticamente na agenda
- ✅ **100% gratuito** — hospedado no Railway + Vercel, sem mensalidade
- ✅ **Mobile-first** — funciona perfeitamente em celulares

---

## 🧩 Módulos do Sistema

O MedFicha possui **7 módulos integrados**:

| # | Módulo | Acesso | Status |
|---|--------|--------|--------|
| 1 | 🩺 **Módulo Avaliação** | 🌐 Público | ✅ Pronto |
| 2 | 📋 **Cadastro do Cliente** | 🔒 Atendente | ✅ Pronto |
| 3 | 📅 **Agenda do Cliente** | 🔒 Atendente | ✅ Pronto |
| 4 | 🗓️ **Agenda do Profissional** | 🔒 Atendente | ✅ Pronto |
| 5 | 👨‍⚕️ **Cadastro do Profissional** | 🔒 Atendente | ✅ Pronto |
| 6 | 💳 **Pagamento** | 🔒 Atendente | ⏳ Aguardar |
| 7 | 👥 **Controle de Colaboradores** | 🔒 Atendente | ⏳ Aguardar |

---

## 🔐 Níveis de Acesso

### Nível 1 — Atendente / Colaborador (Acesso Total)

- ✅ CRUD completo de clientes (criar, alterar, excluir)
- ✅ CRUD de profissionais com dias, horários e intervalo
- ✅ Ver e gerenciar todas as fichas anamnese
- ✅ Gerenciar todos os agendamentos
- ✅ Enviar fichas via WhatsApp

### Nível 2 — Cliente (Somente Leitura)

- ✅ Acessar o Módulo Avaliação (público, sem login)
- ✅ Ler a própria ficha de cadastro
- ❌ Não cria, altera ou exclui registros
- ❌ Não vê fichas de outros clientes
- ❌ Sem acesso aos módulos administrativos

---

## 🩺 Módulo Avaliação (Público)

O **Módulo Avaliação** é o único módulo **aberto ao público**, sem necessidade de login. O cliente mesmo:

1. Informa seu WhatsApp
2. Recebe o link único da ficha
3. Preenche **por voz** (TTS + STT via Web Speech API)
4. Agenda sua avaliação escolhendo:
   - **Tipo de consulta**: Avaliação 🩺 / Retorno 🔄 / Outros 📋
   - **Profissional** da clínica
   - **Data e horário** (respeitando o expediente e intervalo)

---

## 📋 Funcionalidades Detalhadas

### Cadastro do Cliente (CRUD)
- Nome completo
- Telefone (com máscara)
- Data de nascimento
- CPF
- Gênero

### Cadastro do Profissional (CRUD)
- Nome
- Telefone
- Dias de trabalho (SEG a DOM)
- Horário de expediente
- **Intervalo de trabalho** (respeitado na agenda)

### Agendamento
- 3 tipos de consulta: Avaliação, Retorno, Outros
- Horários gerados dinamicamente
- Bloqueio automático de horários ocupados
- Bloqueio automático do intervalo
- Validação de dias de atendimento

### Ficha de Anamnese
- Link único por ficha (ex: `ANM-7X9K2`)
- Preenchimento por voz (TTS/STT)
- Campos: nome, nascimento, gênero, CPF, endereço, queixa, histórico, medicamentos, alergias
- Status: pendente → preenchida → confirmada
- Exportação em PDF

---

## 🛠️ Stack Tecnológica

| Camada | Tecnologia |
|--------|-----------|
| **Frontend** | HTML5, CSS3, JavaScript (ES6+) |
| **Backend** (planejado) | FastAPI + Python |
| **Banco** (planejado) | PostgreSQL (Railway) |
| **Voz** | Web Speech API (TTS + STT) |
| **Deploy Frontend** | Vercel (grátis) |
| **Deploy Backend** | Railway (grátis — 500h/mês) |
| **WhatsApp** | Link `wa.me` (grátis) |
| **PDF** | jsPDF (grátis) |

---

## 🚀 Como Rodar Localmente

### Pré-requisitos
- Navegador moderno (Chrome, Edge, Firefox)
- Nenhum servidor necessário (arquivo estático)

### Passo a passo

```bash
# 1. Clone o repositório
git clone https://github.com/Crssouza10/MedFicha.git

# 2. Entre na pasta
cd MedFicha

# 3. Abra o index.html no navegador
#    (duplo clique ou use uma extensão Live Server)