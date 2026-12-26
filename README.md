# MEDFICHA

Aplicação de ficha cadastral e anamnese, agenda e gestão de clínica. Projeto independente do Cuidaidoso.

## Estado em Desenvolvimento

A branch `development` contém os fluxos das OS-MED-HEF-004 e OS-MED-HEF-005-R1 e está implantada no ambiente Railway Desenvolvimento. A interface usa o projeto Vercel existente em Preview protegido. Usar somente dados sintéticos. Produção não faz parte deste ambiente.

A interface preserva o Módulo Avaliação e o módulo autenticado do atendente. A ficha integral de anamnese de duas páginas é o cadastro do cliente. O cliente escolhe a clínica destinatária, preenche e revisa as respostas sem login da aplicação. A API salva cliente e anamnese em uma transação e emite token temporário para continuar ao agendamento. A equipe continua sujeita à autenticação e à autorização por clínica e papel.

## Arquitetura

- Frontend estático em `index.html` e `frontend.js`
- API FastAPI em `app/`
- PostgreSQL 18 existente em Railway, somente no ambiente Desenvolvimento
- SQLAlchemy 2 e migrations Alembic
- Sessões opacas revogáveis, armazenadas apenas como hash
- Tokens públicos de ficha e agendamento armazenados apenas como hash
- Vínculos de usuários, papéis e referências de dados escopados por clínica
- Contas individuais ligadas a clientes, com credencial provisória e troca obrigatória no primeiro acesso
- Administração de colaboradores e portal do cliente com autorização em cada rota
- Questionários versionados em `app/questionnaire.py`, `docs/questionnaire-v1.md` e `docs/questionnaire-v2.md`
- Constraints PostgreSQL para evitar sobreposição de agendamentos ativos

A migration `20261223_0004` acrescenta e-mail, endereço, CEP e cidade ao perfil de clientes. A migration proposta `20261223_0005` acrescenta tokens temporários de recuperação de senha. Ambas reutilizam as tabelas e o PostgreSQL existentes. O CI valida upgrade, downgrade e novo upgrade em PostgreSQL descartável.

## Rotas públicas de anamnese e agendamento

- `GET /api/v1/public/clinics` lista somente clínicas habilitadas
- `GET /api/v1/public/clinics/{clinic_id}/questionnaire` retorna a versão publicada para a clínica
- `GET /api/v1/public/clinics/{clinic_id}/professionals` lista nomes e expediente sem dados de contato
- `POST /api/v1/public/clinics/{clinic_id}/client-registration` grava cliente e anamnese em uma transação após revisão e emite token válido por 30 minutos
- `GET /api/v1/public/clinics/{clinic_id}/availability` lista horários livres com `Authorization: Booking <token>`
- `POST /api/v1/public/clinics/{clinic_id}/appointments` confirma um agendamento vinculado ao token

Os fluxos públicos não expõem busca ou leitura de cadastros existentes. Os demais contratos constam em [docs/api-contracts.md](docs/api-contracts.md).

`POST /api/v1/auth/password-reset/request` responde sem revelar se a conta existe. `POST /api/v1/auth/password-reset/confirm` consome um token temporário de uso único e revoga sessões anteriores. A entrega usa a Gmail API com OAuth2 e valida o escopo exato `https://www.googleapis.com/auth/gmail.send`. Em Desenvolvimento, as variáveis protegidas definem o remetente institucional e o único destinatário de teste; mensagens de contas sintéticas são encaminhadas somente para esse destinatário. Endereços não autorizados ou não sintéticos são bloqueados. O refresh token do projeto em modo Testando pode expirar em sete dias e precisa ser renovado pelo proprietário.

Contas provisionais expiram após 24 horas, armazenam somente hash da senha e exigem troca antes de qualquer leitura operacional. O primeiro login comprova acesso ao endereço de e-mail. Uma conta existente não é associada a um novo cadastro de cliente sem confirmação adicional.

## Desenvolvimento local

Requer Python 3.12 ou superior e PostgreSQL descartável para testes.

1. Criar e ativar um ambiente virtual.
2. Instalar o projeto com o extra `test`.
3. Copiar `.env.example` para `.env` e apontar para a base descartável local.
4. Aplicar as migrations somente à base descartável.
5. Iniciar `app.main:app` com Uvicorn.

Não use a base Railway compartilhada em testes locais. Para criar uma clínica e seu primeiro administrador em uma base local autorizada, execute `scripts/create_clinic_admin.py`. A senha é solicitada interativamente.

## Saúde e verificação

- `GET /health` confirma que o processo responde.
- `GET /ready` verifica a conexão com o banco.
- O CI valida o contrato da ficha, os controles de clínica, as migrations e a regressão de agendamento público.

## Segurança e privacidade

O controle de abuso dos fluxos públicos combina limites em memória por processo, honeypot e token de uso único. O limite não é distribuído entre réplicas e CORS não é autenticação. Antes de uso público em produção, adicionar controle distribuído ou de borda e concluir os requisitos de privacidade, retenção, aviso ao titular, auditoria de leituras e proteção de autenticação. Não usar dados reais neste ambiente.

O formulário de anamnese versão 2 requer nome, endereço, telefone, e-mail, CPF, CEP, cidade e nascimento. A data da ficha é calculada pelo servidor no fuso da clínica. As perguntas clínicas permanecem opcionais. A normalização e a correspondência completa com as colunas relacionais estão em `docs/questionnaire-v2.md` e `docs/anamnese-field-map.md`.

Voz, WhatsApp e provedores externos não foram ativados. O envio de links por WhatsApp exige ordem e revisão próprias.

## Licença

A licença precisa ser confirmada pelo proprietário. Ainda não há arquivo de licença.

