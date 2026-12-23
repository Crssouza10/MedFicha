# MEDFICHA

Aplicação de ficha cadastral e anamnese, agenda e gestão de clínica. Projeto independente do Cuidaidoso.

## Estado em Desenvolvimento

A branch `development` contém os fluxos integrados da OS-MED-HEF-004 e está implantada no ambiente Railway Desenvolvimento. A interface usa o projeto Vercel existente em Preview protegido. Usar somente dados sintéticos. Produção não faz parte deste ambiente.

A interface original foi preservada. O Módulo Avaliação permite abrir a ficha cadastral sem autenticação da aplicação, revisar e salvar os dados e seguir ao agendamento público. O fluxo público exige clínica habilitada, usa um token temporário de uso único e calcula horários pela API. As funcionalidades administrativas continuam protegidas por autenticação e autorização por clínica e papel.

## Arquitetura

- Frontend estático em `index.html` e `frontend.js`
- API FastAPI em `app/`
- PostgreSQL 18 existente em Railway, somente no ambiente Desenvolvimento
- SQLAlchemy 2 e migrations Alembic
- Sessões opacas revogáveis, armazenadas apenas como hash
- Tokens públicos de ficha e agendamento armazenados apenas como hash
- Vínculos de usuários, papéis e referências de dados escopados por clínica
- Questionário versionado em `app/questionnaire.py` e `docs/questionnaire-v1.md`
- Constraints PostgreSQL para evitar sobreposição de agendamentos ativos

A migration `20261223_0003` adiciona a ativação explícita de agenda pública por clínica e os tokens temporários associados a cliente e clínica. Ela foi executada no deployment de Desenvolvimento. As migrations e testes automatizados também são validados em PostgreSQL descartável no CI.

## Rotas públicas de ficha cadastral e agendamento

- `GET /api/v1/public/clinics` lista somente clínicas habilitadas
- `GET /api/v1/public/clinics/{clinic_id}/professionals` lista nomes e expediente sem dados de contato
- `POST /api/v1/public/clinics/{clinic_id}/client-registration` cria cadastro após revisão e emite token válido por 30 minutos
- `GET /api/v1/public/clinics/{clinic_id}/availability` lista horários livres com `Authorization: Booking <token>`
- `POST /api/v1/public/clinics/{clinic_id}/appointments` confirma um agendamento vinculado ao token

Os fluxos públicos não expõem busca ou leitura de cadastros existentes. Os demais contratos constam em [docs/api-contracts.md](docs/api-contracts.md).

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
- CI #51 no SHA `9d50446f3fbed24176ac1ec33a08904f283fff2d` aprovou sintaxe JavaScript, Ruff, 35 testes e migration upgrade, downgrade e novo upgrade em PostgreSQL descartável.

## Segurança e privacidade

O controle de abuso dos fluxos públicos combina limites em memória por processo, honeypot e token de uso único. O limite não é distribuído entre réplicas e CORS não é autenticação. Antes de uso público em produção, adicionar controle distribuído ou de borda e concluir os requisitos de privacidade, retenção, aviso ao titular, auditoria de leituras e proteção de autenticação. Não usar dados reais neste ambiente.

Voz, WhatsApp e provedores externos não foram ativados. O envio de links por WhatsApp exige ordem e revisão próprias.

## Licença

A licença precisa ser confirmada pelo proprietário. Ainda não há arquivo de licença.
