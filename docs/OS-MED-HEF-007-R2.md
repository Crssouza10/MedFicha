# OS-MED-HEF-007-R2 — Gmail API em Desenvolvimento

## Contrato de e-mail

- Token: `POST https://oauth2.googleapis.com/token` com OAuth refresh grant.
- Escopo aceito: exclusivamente `https://www.googleapis.com/auth/gmail.send`; se o token renovado declarar escopos diferentes ou adicionais, o envio é bloqueado.
- Transporte: `POST https://gmail.googleapis.com/gmail/v1/users/me/messages/send` com uma mensagem MIME em Base64 URL-safe.
- Remetente institucional e destinatário autorizado em Desenvolvimento vêm exclusivamente das variáveis protegidas do Railway.
- Mensagens para logins sintéticos (`@example.test`, `@medficha.test`) são redirecionadas para o destinatário de teste. Endereços não sintéticos diferentes do destinatário aprovado são recusados.
- Somente o endpoint de envio do Gmail é chamado. A implementação não consulta caixa postal, lista mensagens ou apaga e-mails.

O serviço preserva, por compatibilidade com as variáveis já preparadas, o nome `SMTP_USERNAME` para configurar o remetente da Gmail API. As credenciais OAuth continuam nos nomes `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET` e `GMAIL_REFRESH_TOKEN`; nenhum valor secreto deve estar no Git, em artefatos ou nos logs.

## Segurança e modo Testando

O refresh token só existe no serviço `medficha-api` do ambiente Desenvolvimento. A rotina pede a troca por um access token em cada envio e não o persiste. Tokens de projetos OAuth em modo Testando podem expirar em sete dias; `invalid_grant` causa falha fechada, marca a entrega como falha e revoga um link de recuperação que não foi entregue. A renovação do refresh token é uma ação do proprietário no Google OAuth e a nova credencial deve ser atualizada como variável protegida no Railway.

## Testes direcionados

- Renovação OAuth simulada com `refresh_token` grant e validação do escopo exato.
- Requisição exclusiva ao endpoint `users.messages.send`; nenhum transporte SMTP ou endpoint de leitura.
- Remetente institucional diferente do destinatário, com `To` encaminhado somente para a caixa aprovada.
- Recusa de escopo extra, remetente incorreto e endereço externo não sintético.
- Conteúdo da senha provisória inclui o login sintético, o link do Preview e a senha aleatória de 12 dígitos.
- Testes de integração já existentes cobrem reset de senha, expiração/uso único de token, mudança obrigatória no primeiro acesso, hash e isolamento de contas.

## CET — lições complementares

LA-MED-062 a LA-MED-065 foram aplicadas como critérios no adaptador, configuração, testes e controles de destinatário. A skill `cet-secure-development` v1.3.0 não está disponível na lista de skills locais nem nos resultados do catálogo acessível nesta sessão. Nenhuma skill redundante foi criada; a publicação no CET permanece pendente conforme a OS.

## Estado da implantação

Preencher após CI e deployment: SHA, workflow, status do Railway, status do Preview, entrega controlada sanitizada, validação do reset e rotação administrativa. Não incluir e-mail com token, credenciais, senha ou valores pessoais no relatório.
