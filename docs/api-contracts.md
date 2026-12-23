# Contratos de integração do frontend

**Escopo** MEDFICHA em desenvolvimento. Os fluxos públicos de ficha cadastral e agendamento foram validados e implantados no ambiente Desenvolvimento sob a OS-MED-HEF-004. O candidato final está no SHA `5fc763ffa4d7292348da960e88f2d86ae2650209`.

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

O formulário e as rotas públicas destinam-se somente a dados sintéticos durante este ciclo. A ficha cadastral é registrada após uma etapa de revisão. O salvamento emite um token aleatório válido por 30 minutos, armazena apenas seu hash e o usa para consultar horários e realizar um único agendamento. A API não oferece busca ou leitura pública de cadastros existentes.


## Ficha cadastral e agendamento públicos — OS-MED-HEF-004

| Método e rota | Finalidade | Acesso |
|---|---|---|
| `GET /api/v1/public/clinics` | Lista clínicas ativas que habilitaram o fluxo público | Público, limitado |
| `GET /api/v1/public/clinics/{clinic_id}/professionals` | Lista nome, expediente e intervalos de profissionais ativos | Público, clínica habilitada |
| `POST /api/v1/public/clinics/{clinic_id}/client-registration` | Registra um novo cliente após revisão do formulário e emite token de fluxo temporário | Público, clínica habilitada, limite de tentativas |
| `GET /api/v1/public/clinics/{clinic_id}/availability` | Lista horários livres calculados no servidor | `Authorization: Booking <token>` |
| `POST /api/v1/public/clinics/{clinic_id}/appointments` | Confirma um agendamento para o cliente vinculado ao token | `Authorization: Booking <token>`, token consumido uma vez |

A clínica é identificada por ID e precisa ter `public_booking_enabled=true`. O token fica associado conjuntamente à clínica e ao cliente por chave estrangeira composta. O cliente é derivado no servidor pelo token e não pode ser escolhido pelo navegador. Os horários consideram expediente, intervalo, fuso da clínica, cliente e compromissos pendentes ou confirmados. A API repete a validação no salvamento e as exclusões GiST no PostgreSQL protegem contra concorrência.

A proteção contra abuso nesta versão usa limites por IP/chave de telefone em memória do processo, campos honeypot e token de uso único. Ela não é distribuída entre réplicas e CORS não é autenticação. Exigir limitação distribuída ou controle de borda antes de uso público em produção.