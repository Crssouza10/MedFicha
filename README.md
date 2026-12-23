# MEDFICHA

Fundação de desenvolvimento para o sistema de ficha de anamnese e gestão de clínica. Este projeto é independente do Cuidaidoso.

## Estado do repositório

O index.html preserva o protótipo visual original, sem registros de pacientes e sem credenciais demonstrativas. A tela deixa claro que não está conectada à API. Não inserir dados pessoais ou de saúde nesse protótipo.

O backend inicial usa FastAPI, SQLAlchemy 2, Alembic e PostgreSQL. A primeira migration foi preparada como candidato revisável. Ela não foi aplicada no Railway. Não há deployment da API nem integrações externas neste commit.

## Arquitetura

- Frontend estático existente em index.html
- API FastAPI em app/
- PostgreSQL 18 em Railway, somente no ambiente Desenvolvimento
- SQLAlchemy 2 e migration Alembic versionada
- Sessões opacas revogáveis com tokens de sessão não persistidos em texto
- Papéis por vínculo usuário-clínica e consultas escopadas por clínica
- Questionário versão 1 documentado em app/questionnaire.py e docs/questionnaire-v1.md
- Token de link de ficha gerado criptograficamente, persistido somente como hash, com expiração, revogação e uso único
- Restrição de exclusão PostgreSQL para evitar sobreposição de horários ativos

## Executar localmente

Requer Python 3.12 ou superior e um PostgreSQL descartável para testes de integração.

1. Criar e ativar ambiente virtual.
2. Instalar dependências do projeto e o extra test.
3. Copiar .env.example para .env e preencher somente a URL do banco de desenvolvimento descartável.
4. Aplicar a migration somente ao banco local descartável para testes.
5. Iniciar app.main:app com Uvicorn.

Não aponte a migration para o Railway durante esta etapa. Nenhuma migration foi aplicada ao banco compartilhado de Desenvolvimento.

Para criar uma clínica e seu primeiro proprietário, depois que a migration for aprovada e aplicada a uma base autorizada, execute scripts/create_clinic_admin.py com o nome da clínica, e-mail e nome completo. A senha é solicitada interativamente e não existe credencial padrão. O questionário é criado como não publicado até a revisão do aviso de privacidade.

## Rotas iniciais

- GET /health verifica o processo sem consultar o banco.
- GET /ready valida a conexão ao banco.
- POST /api/v1/auth/login inicia uma sessão.
- POST /api/v1/auth/logout revoga a sessão.
- GET /api/v1/auth/me retorna a identidade da sessão.
- GET /api/v1/clinics/{clinic_id}/clients exige papel autorizado e escopo de clínica.
- POST /api/v1/clinics/{clinic_id}/intake-links cria link com validade.
- POST /api/v1/clinics/{clinic_id}/intake-links/{token_id}/revoke revoga link.
- GET /api/v1/public/intake lê uma ficha usando Authorization: Intake <token>.
- PUT /api/v1/public/intake/answers salva respostas validadas.
- POST /api/v1/public/intake/confirm confirma e consome o link.

Os tokens de ficha são enviados pelo header Authorization, não como segmento de URL. O frontend mantém o token individual em memória após removê-lo do fragmento da URL. O token bearer de sessão também fica apenas em memória.

## Frontend

O arquivo `index.html` preserva o protótipo visual e carrega `frontend.js`. Configure `window.MEDFICHA_API_BASE` antes do script quando a API usar outra origem. Sem configuração, a página usa a própria origem, ou `http://127.0.0.1:8000` ao ser aberta como arquivo local. Para origem diferente, a API deve permitir a origem em `CORS_ORIGINS`. Consulte [`docs/api-contracts.md`](docs/api-contracts.md).

A interface integra login, seleção de clínica, cadastros, expediente, agendamentos e ficha versionada. O formulário anônimo somente funciona com um link individual válido. Nenhum envio por WhatsApp foi ativado.

## Verificação

O CI executa Ruff, verificação de sintaxe do JavaScript, pytest e migrations em um PostgreSQL efêmero. As migrations são destinadas à revisão do candidato. Elas não alteram produção nem o Postgres do Railway.

## Proteção de dados

Use somente fixtures inequivocamente sintéticas em desenvolvimento. O escopo inclui respostas clínicas e dados pessoais sensíveis. Antes de dados reais, concluir revisão jurídica e de privacidade, retenção, aviso ao titular, backups, controle de acesso, rate limiting de autenticação e auditoria de leituras/exportações. Não configure WhatsApp, STT/TTS ou Vercel neste ciclo.

## Licença

A licença do projeto precisa ser confirmada pelo proprietário. Não há arquivo de licença neste candidato.
