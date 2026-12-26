# OS-MED-HEF-007 — Gestão de acessos e colaboradores

## Escopo e estado

Projeto MEDFICHA, ambiente Development. A implementação reutiliza `users`, `clinic_memberships`, `auth_sessions`, `password_reset_tokens`, `clients` e `audit_events`; acrescenta `client_accounts` e os campos de primeiro acesso na migration `20261224_0006`. Nenhum serviço ou banco adicional é criado.

## Contratos

| Método e rota | Finalidade | Acesso |
|---|---|---|
| `POST /api/v1/auth/password-reset/request` | Solicita recuperação por e-mail, com resposta neutra | Público, protegido por limite de uso |
| `POST /api/v1/auth/password-reset/confirm` | Consome token de uso único armazenado como hash e troca a senha | Token de recuperação válido |
| `POST /api/v1/auth/password/change` | Troca senha provisória ou senha autenticada | Sessão ativa; aceita sessão provisória somente para este fluxo |
| `GET /api/v1/clinics/{clinic_id}/collaborators` | Pesquisa membros da clínica | Master Owner ou Master Admin |
| `POST /api/v1/clinics/{clinic_id}/collaborators` | Cria vínculo de colaborador e, se necessário, conta provisória | Master Owner ou Master Admin; somente Owner concede Master |
| `PUT /api/v1/clinics/{clinic_id}/collaborators/{user_id}` | Atualiza nome e papel | Master; e-mail exige confirmação por fluxo próprio |
| `POST /api/v1/clinics/{clinic_id}/collaborators/{user_id}/deactivate` | Inativa membership e revoga sessões | Master |
| `POST /api/v1/clinics/{clinic_id}/collaborators/{user_id}/reactivate` | Reativa membership | Master |
| `GET /api/v1/clinics/{clinic_id}/client-portal/profile` | Lê perfil próprio | Cliente autenticado e com e-mail confirmado |
| `GET /api/v1/clinics/{clinic_id}/client-portal/appointments` | Lê agendamentos próprios | Cliente autenticado e com e-mail confirmado |
| `GET /api/v1/clinics/{clinic_id}/client-portal/anamneses` | Lista fichas confirmadas próprias | Cliente autenticado e com e-mail confirmado |
| `GET /api/v1/clinics/{clinic_id}/client-portal/anamneses/{anamnesis_id}` | Lê uma ficha confirmada própria | Cliente autenticado; a consulta deriva o cliente da conta no servidor |

O cadastro administrativo de cliente cria o cliente, usuário e `client_accounts` numa transação. A senha provisória de 12 dígitos é gerada com `secrets`, só seu hash é persistido, vence em 24 horas e precisa ser trocada antes de qualquer leitura operacional. A mensagem é enviada depois do commit; falha de entrega preserva o cadastro e registra `failed`. Não há endpoint de reenvio de credenciais. Solicitações de recuperação continuam disponíveis.

Se o e-mail já corresponder a uma conta, o cadastro retorna conflito em vez de associar automaticamente uma identidade existente. CPF, telefone e ID enviados pelo navegador não comprovam titularidade. A conta individual só fica verificada após login com a credencial entregue ao e-mail ou recuperação segura.

## Matriz implementada

| Operação | Master Owner | Master Admin | Atendente | Profissional | Cliente |
|---|---:|---:|---:|---:|---:|
| Criar, pesquisar, editar e inativar clientes | Sim | Sim | Sim | Não | Não; somente leitura própria no portal |
| Ler anamnese clínica da equipe | Sim | Sim | Sim | Não | Somente fichas confirmadas próprias |
| Gerir cadastro de profissionais e expediente | Sim | Sim | Não | Não | Não |
| Consultar agenda | Todas da clínica | Todas da clínica | Operacional da clínica | Somente própria | Somente registros próprios |
| Criar, pesquisar e alterar colaboradores não Master | Sim | Sim | Não | Não | Não |
| Conceder, editar ou inativar perfil Master | Sim | Não | Não | Não | Não |
| Acessar dados de cliente de outra clínica | Não | Não | Não | Não | Não |

Cada leitura e alteração usa autorização no backend e escopo por `clinic_id`. Cliente não recebe permissão de membership operacional. Seu portal resolve `ClientAccount` a partir da sessão autenticada e nunca aceita `client_id` no pedido. A consulta de colaboração e alterações são auditadas. Inativar ou alterar papel revoga sessões. O último Master ativo não pode ser removido ou rebaixado.

## Gmail API e limites do teste

O adaptador usa `POST https://gmail.googleapis.com/gmail/v1/users/me/messages/send` e exige `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN`, `SMTP_USERNAME` (endereço remetente mantido por compatibilidade), `MEDFICHA_EMAIL_TEST_RECIPIENT` e `PUBLIC_APP_URL`. O token renovado é aceito somente quando o retorno declara exatamente `https://www.googleapis.com/auth/gmail.send`. Em Desenvolvimento, o remetente institucional e o único destinatário autorizado vêm das variáveis protegidas do Railway. Mensagens de contas sintéticas (`@example.test` e `@medficha.test`) são roteadas para esse destinatário; qualquer outro endereço externo é bloqueado. Segredos e endereços reais não constam no Git ou nos relatórios. Tokens OAuth em modo Testando podem expirar após sete dias.

## Pendências de confirmação de titularidade

- Troca de e-mail de colaboradores ou clientes exige fluxo dedicado de verificação; a edição comum bloqueia a mudança.
- Contas preexistentes com o mesmo endereço não são vinculadas automaticamente a um cadastro de cliente. Uma futura solicitação de associação deve confirmar o novo vínculo com token temporário enviado ao titular.
- Não ativar envio de WhatsApp, voz ou provedor diferente do Gmail selecionado.
