# Contratos de integração do frontend

**Escopo** MEDFICHA em desenvolvimento. As rotas não estão implantadas nem conectadas ao Railway.

## Autenticação e clínica ativa

| Método e rota | Finalidade | Acesso |
|---|---|---|
| `POST /api/v1/auth/login` | Inicia sessão por e-mail e senha | Público |
| `GET /api/v1/auth/memberships` | Lista clínicas ativas e papéis da sessão | Sessão válida |
| `POST /api/v1/auth/logout` | Revoga a sessão atual | Sessão válida |

O token bearer é mantido somente na memória do navegador. A clínica selecionada nunca é considerada prova de autorização. Todas as rotas de dados validam membership no servidor.

## Cadastros e expediente

| Método e rota | Finalidade | Papel mínimo |
|---|---|---|
| `GET /api/v1/clinics/{clinic_id}/clients` | Consulta clientes ativos da clínica | owner, admin, attendant |
| `POST /api/v1/clinics/{clinic_id}/clients` | Cria cliente | owner, admin, attendant |
| `PUT /api/v1/clinics/{clinic_id}/clients/{client_id}` | Atualiza cliente | owner, admin, attendant |
| `DELETE /api/v1/clinics/{clinic_id}/clients/{client_id}` | Inativa e preserva o histórico | owner, admin, attendant |
| `GET /api/v1/clinics/{clinic_id}/professionals` | Lista profissionais e expediente | membros ativos da clínica |
| `POST /api/v1/clinics/{clinic_id}/professionals` | Cria profissional com expediente | owner, admin |
| `PUT /api/v1/clinics/{clinic_id}/professionals/{professional_id}` | Atualiza cadastro e expediente na mesma transação | owner, admin |
| `GET /api/v1/clinics/{clinic_id}/professionals/{professional_id}/work-days` | Consulta expediente. O papel professional recebe somente o próprio expediente | owner, admin, attendant ou professional vinculado ao perfil consultado |
| `PUT /api/v1/clinics/{clinic_id}/professionals/{professional_id}/work-days` | Substitui expediente | owner, admin |

Os dias usam segunda-feira `0` até domingo `6`. O horário e o intervalo são validados pela API. Clientes e profissionais são inativados para preservar referências de fichas e agendamentos.

## Agendamentos

| Método e rota | Finalidade | Acesso |
|---|---|---|
| `GET /api/v1/clinics/{clinic_id}/appointments` | Consulta agenda. O papel professional recebe somente sua agenda vinculada | membro ativo |
| `POST /api/v1/clinics/{clinic_id}/appointments` | Cria agendamento pendente | owner, admin, attendant ou professional vinculado à própria agenda |
| `POST /api/v1/clinics/{clinic_id}/appointments/{appointment_id}/cancel` | Cancela e libera o horário | equipe autorizada |

A criação recebe `client_id`, `professional_id`, `appointment_type`, `appointment_date`, `start_time` e duração em minutos. O servidor converte o horário com o fuso cadastrado para a clínica, verifica expediente e intervalo e retorna `409` para conflito. As exclusion constraints PostgreSQL existentes continuam responsáveis pela proteção contra concorrência entre transações.

## Anamnese individual

| Método e rota | Finalidade | Acesso |
|---|---|---|
| `POST /api/v1/clinics/{clinic_id}/intake-links` | Cria ficha vinculada a cliente e versão publicada | owner, admin, attendant |
| `GET /api/v1/public/intake` | Lê versão do questionário pelo token individual | token válido |
| `PUT /api/v1/public/intake/answers` | Valida e salva as respostas | token válido |
| `POST /api/v1/public/intake/confirm` | Confirma e consome o link | token válido |
| `GET /api/v1/clinics/{clinic_id}/anamneses` | Lista status e versão, sem conteúdo clínico | owner, admin, attendant |
| `GET /api/v1/clinics/{clinic_id}/anamneses/{anamnesis_id}` | Lê respostas e esquema versionado | owner, admin |

O token fica no fragmento da URL, é removido do histórico visível assim que capturado e permanece apenas em memória durante o preenchimento. Nenhum envio por WhatsApp ou provedor externo foi habilitado.

## Erros da interface

- `401` encerra a sessão em memória e solicita novo login.
- `403` indica papel insuficiente.
- `404` não revela recursos de outra clínica.
- `409` informa colisão de horário ou unicidade.
- `422` apresenta validação de campo, expediente ou ficha.
- Erros de rede permanecem visíveis na interface e não são gravados no navegador.

Os contratos ainda exigem revisão Maximus e testes no CI antes de qualquer deployment. O formulário não é autorização para coletar dados reais.
