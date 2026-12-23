# Modelo relacional proposto

Todos os dados de negócio pertencem a uma clínica e usam clinic_id. A associação entre usuário e clínica está em clinic_memberships. O questionário e suas respostas são versionados. Respostas de anamnese são JSONB validado pelo backend, enquanto estado, relacionamentos e datas permanecem em colunas relacionais.

| Tabela | Chaves e finalidade |
|---|---|
| clinics | PK id, nome, timezone e estado do tenant |
| users | PK id, e-mail único normalizado, hash de senha e estado |
| clinic_memberships | PK id, FK clinic_id e user_id, papel e unicidade do vínculo |
| auth_sessions | PK id, FK user_id, hash único do token, expiração e revogação |
| password_reset_tokens | PK id, FK user_id, hash único, expiração, uso e revogação de tokens de recuperação |
| clients | PK id, FK clinic_id, nome, telefone, e-mail, endereço, CEP, cidade, CPF, nascimento, gênero opcional e estado ativo |
| professionals | PK id, FK clinic_id, vínculo opcional a uma membership da mesma clínica e dados profissionais |
| work_days | PK id, FK clinic_id e professional_id, dia e intervalos |
| questionnaire_versions | PK id, FK clinic_id, número, JSONB e estado de publicação |
| anamneses | PK id, FK clinic_id, client_id e questionnaire_version_id, status, respostas JSONB e confirmação |
| public_intake_tokens | PK id, FK clinic_id e anamnesis_id, hash, expiração, revogação e consumo |
| appointments | PK id, FK clinic_id, client_id e professional_id, início/fim, tipo e status |
| audit_events | PK id, FK opcional de clínica e usuário, ação, alvo e detalhes sem conteúdo médico |

## Integridade

- FK impede referências ausentes. Chaves estrangeiras compostas clinic_id + objeto impedem relações entre clínicas diferentes. ON DELETE RESTRICT nas relações clínicas históricas de cliente e questionário.
- Unicidade de e-mail é global por usuário. CPF, quando presente, tem unicidade por clínica.
- CHECK limita papéis e estados e exige starts_at menor que ends_at.
- A migration para PostgreSQL cria exclusion constraints GiST para bloquear intervalos sobrepostos em estado pending ou confirmed por clínica e profissional, e por clínica e cliente.
- O modelo não inclui tabela de pagamentos. O material define esse módulo como futuro.
- A fundação não presume política de exclusão de prontuário. Retenção, bloqueio, anonimização e atendimento a direitos precisam de definição de privacidade.


## Decisões de escopo pendentes

- Um mesmo profissional pode atuar por mais de uma clínica. O modelo garante que o registro de profissional vinculado a uma conta pertença a uma membership da mesma clínica. A restrição inicial de agenda impede sobreposição por registro de profissional dentro da clínica. Caso uma pessoa possa ter registros em clínicas diferentes, decidir se horários sobrepostos entre clínicas devem ser proibidos e introduzir uma identidade de agenda global antes de oferecer esse cenário.


## Adições da OS-MED-HEF-004

- `clinics.public_booking_enabled` é falso por padrão e permite ativação explícita por clínica.
- `public_booking_tokens` guarda clínica, cliente, hash do token, expiração, revogação, consumo e criação. Não armazena o token em claro.
- FK composta `(clinic_id, client_id)` garante que o token só vincule um cliente da própria clínica. A chave do token é única e há índice por clínica e expiração.
- A ficha pública confirma cliente e anamnese na mesma transação, guarda o questionário completo na versão publicada e emite o token temporário de agendamento. A API não oferece busca pública de clientes existentes. Correspondências de CPF ou da combinação nome e telefone recebem conflito genérico para evitar exposição e duplicação.
- A migration `20261223_0004` adiciona e-mail, endereço, CEP e cidade ao perfil relacional de clientes. Os campos pessoais continuam preservados também no JSON versionado da anamnese. As respostas clínicas e pessoais mantêm a versão usada no momento da confirmação.
