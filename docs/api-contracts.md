Warning: truncated output (original token count: 2541)
Total output lines: 106

# Contratos de integração do frontend

**Escopo** MEDFICHA em desenvolvimento. A OS-MED-HEF-005 usa a ficha integral de duas páginas como instrumento de cadastramento. Os dados cadastrais e respostas ficam associados à mesma clínica e à versão do questionário.

## Autenticação e clínica ativa

| Método e rota | Finalidade | Acesso |
|---|---|---|
| `POST /api/v1/auth/login` | Inicia sessão por e-mail e senha | Público |
| `GET /api/v1/auth/memberships` | Lista clínicas ativas e papéis da sessão | Sessão válida |
| `POST /api/v1/auth/logout` | Revoga a sessão atual | Sessão válida |
| `POST /api/v1/auth/password-reset/request` | Solicita recuperação com resposta genérica, limite de tentativas e envio pela Gmail API em Desenvolvimento, restrito ao destinatário autorizado | Público |
| `POST /api/v1/auth/password-reset/confirm` | Consome token individual temporário, atualiza senha e revoga sessões | Token válido, de uso único |

O token bearer é mantido somente na memória do navegador. A clínica selecionada nunca é considerada prova de autorização. Todas as rotas de dados validam membership no servidor.

## Cadastros e expediente

| Método e rota | Finalidade | Papel mínimo |
|---|---|---|
| `GET /api/v1/clinics/{clinic_id}/clients` | Consulta clientes ativos da clínica. O parâmetro `search` filtra nome, CPF ou telefone | owner, admin, attendant |
| `POST /api/v1/clinics/{clinic_id}/clients` | Cria cliente | owner, admin, attendant |
| `PUT /api/v1/clinics/{clinic_id}/clients/{client_id}` | Atualiza cliente | owner, admin, attendant |
| `DELETE /api/v1/clinics/{clinic_id}/clients/{client_id}` | Inativa e preserva o histórico | owner, admin, attendant |
| `GET /api/v1/clinics/{clinic_id}/professionals` | Lista profissionais e expediente | membros ativos da clínica |
| `POST /api/v1/clinics/{clinic_id}/professionals` | Cria profissional com expediente | owner, admin |
| `PUT /api/v1/clinics/{clinic_id}/professionals/{professional_id}` | Atualiza cadastro e expediente na mesma transação | owner, admin |
| `GET /api/v1/clinics/{clinic_id}/professionals/{professional_id}/work-days` | Consulta expediente. O papel professional recebe somente o próprio expediente | owner, admin, attendant ou professional vinculado ao perfil consultado |
| `PUT /api/v1/clinics/{clinic_id}/professionals/{professional_id}/work-days` | Substitui expediente | owner, admin |

Os dias usam segunda-feira `0` até domingo `6`. O horário e o intervalo são validados pela API. Clientes e profissionais são inativados para preservar referências de fichas e agendamentos.

Na ficha, telefone, e-mail, CPF e CEP são normalizados pela API. A pesquisa de clientes limita o retorno à clínica autorizada e filtra por nome, CPF ou telefone. A UI apresenta somente a lista retornada pela consulta.

## Agendamentos

| Método e rota | Finalidade | Acesso |
|---|---|---|
| `GET /api/v1/clinics/{clinic_id}/appointments` | Consulta agenda. O papel professional recebe somente sua agenda vinculada | membro ativo |
| `POST /api/v1/clinics/{clinic_id}/appointments` | Cria agendamento pendente | owner, admin, attendant ou professional vinculado à própria agenda |
| `POST /api/v1/clinics/{clinic_id}/appointments/{appointment_id}/cancel` | Cancela e libera o horário | equipe autorizada |

A criação recebe `client_id`, `professional_id`, `appointment_type`, `appointment_date`, `start_time` e duração em minutos. O servidor converte o horário com o fuso cadastrado para a clínica, verifica expediente e intervalo e retorna `409` para conflito.…741 tokens truncated…po de cadastro público contém `answers` com os IDs da versão retornada e um campo honeypot `website`. A clínica é identificada por ID e precisa ter `public_booking_enabled=true`. O servidor valida os campos contra a versão publicada e grava o perfil do cliente, as respostas integrais, a confirmação e o token de agendamento em uma transação. A versão 2 requer todos os dados pessoais da ficha, mas mantém perguntas clínicas opcionais. CPF duplicado ou combinação repetida de nome e telefone recebe conflito genérico, sem revelar cadastros existentes.

O formulário mostra a data da clínica como somente leitura. Um adaptador CEP opcional pode ser injetado em `window.MEDFICHA_CEP_LOOKUP`, recebendo apenas oito dígitos e retornando `{found, street, city}`. O endereço é preenchido somente se estiver vazio. Sem adaptador, a consulta externa permanece inativa e há orientação para preenchimento manual.

Para links individuais do atendente, o token já vincula a anamnese ao cliente e à clínica. Na confirmação, dados pessoais preenchem apenas atributos cadastrais vazios. Uma resposta anônima não sobrescreve dados já existentes. A equipe owner, admin e attendant pode abrir fichas conforme a autorização registrada pela clínica e a leitura é auditada. Nenhuma busca pública de cliente existe.

A proteção contra abuso nesta versão usa limites por IP e telefone em memória do processo, honeypot e token de uso único. O limite não é distribuído entre réplicas e CORS não é autenticação. Exigir limitação distribuída ou controle de borda antes de uso público em produção. Preenchimento por voz e envio por WhatsApp continuam desativados nesta etapa.

## Gestão de acesso e portal — OS-MED-HEF-007

| Método e rota | Finalidade | Acesso |
|---|---|---|
| `POST /api/v1/auth/password/change` | Troca a senha provisória e revoga sessões anteriores | Sessão ativa; este é o único endpoint operacional liberado antes da troca |
| `GET /api/v1/clinics/{clinic_id}/collaborators` | Lista colaboradores por nome/e-mail, incluindo inativos quando solicitado | owner/admin |
| `POST /api/v1/clinics/{clinic_id}/collaborators` | Cria membro; senha provisória aleatória só para conta nova | owner/admin; somente owner pode conceder papel Master |
| `PUT /api/v1/clinics/{clinic_id}/collaborators/{user_id}` | Atualiza nome e papel, sem permitir troca comum de e-mail | owner/admin, com restrição de owner para Master |
| `POST /api/v1/clinics/{clinic_id}/collaborators/{user_id}/deactivate` | Inativa vínculo e revoga as sessões | owner/admin |
| `POST /api/v1/clinics/{clinic_id}/collaborators/{user_id}/reactivate` | Reativa vínculo | owner/admin |
| `GET /api/v1/clinics/{clinic_id}/client-portal/profile` | Lê cadastro individual | Cliente autenticado, e-mail confirmado, cliente derivado da sessão |
| `GET /api/v1/clinics/{clinic_id}/client-portal/appointments` | Lê agendamentos próprios | Cliente autenticado |
| `GET /api/v1/clinics/{clinic_id}/client-portal/anamneses` | Lista fichas confirmadas próprias | Cliente autenticado |
| `GET /api/v1/clinics/{clinic_id}/client-portal/anamneses/{anamnesis_id}` | Lê ficha própria confirmada | Cliente autenticado; IDs de terceiros recebem 404 |

O `POST /clients` do atendente cria o vínculo à conta individual na mesma transação do cliente. A resposta informa somente `account_delivery_status`, nunca a senha. Se a entrega falhar, o cadastro continua salvo e o usuário pode usar recuperação de senha. O servidor exige troca da credencial provisória no primeiro acesso.


