# OS-MED-HEF-007-R2 — Gmail API em Desenvolvimento

## Contrato de e-mail

- Token: `POST https://oauth2.googleapis.com/token` com OAuth refresh grant.
- Escopo aceito: exclusivamente `https://www.googleapis.com/auth/gmail.send`; se o token renovado declarar escopos diferentes ou adicionais, o envio é bloqueado.
- Transporte: `POST https://gmail.googleapis.com/gmail/v1/users/me/messages/send` com uma mensagem MIME em Base64 URL-safe.
- Remetente institucional e destinatário autorizado em Desenvolvimento vêm exclusivamente das variáveis protegidas do Railway.
- O Preview protegido usa uma origem CORS dedicada (`CORS_PREVIEW_ORIGIN`) para preservar a lista já configurada no serviço e evitar depender do alias customizado sem SSO.
- Mensagens para logins sintéticos (`@example.test`, `@medficha.test`) são redirecionadas para o destinatário de teste. Endereços não sintéticos diferentes do destinatário aprovado são recusados.
- Somente o endpoint de envio do Gmail é chamado. A implementação não consulta caixa postal, lista mensagens ou apaga e-mails.

O serviço preserva, por compatibilidade com as variáveis já preparadas, o nome `SMTP_USERNAME` para configurar o remetente da Gmail API. As credenciais OAuth continuam nos nomes `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET` e `GMAIL_REFRESH_TOKEN`; nenhum valor secreto deve estar no Git, em artefatos ou nos logs.

## Segurança e modo Testando

O refresh token só existe no serviço `medficha-api` do ambiente Desenvolvimento. A rotina pede a troca por um access token em cada envio e não o persiste. Tokens de projetos OAuth em modo Testando podem expirar em sete dias; `invalid_grant` causa falha fechada, marca a entrega como falha e revoga um link de recuperação que não foi entregue. A renovação do refresh token é uma ação do proprietário no Google OAuth e a nova credencial deve ser atualizada como variável protegida no Railway.

## Testes direcionados

- Renovação OAuth simulada com `refresh_token` grant e validação do escopo exato.
- Requisição exclusiva ao endpoint `users.messages.send`; nenhum transporte SMTP ou endpoint de leitura.
- Configuração CORS cobre as origens existentes e adiciona a origem do Preview protegido sem substituir a lista anterior.
- Remetente institucional diferente do destinatário, com `To` encaminhado somente para a caixa aprovada.
- Recusa de escopo extra, ausência de destinatário autorizado e endereço externo não sintético.
- Conteúdo da senha provisória inclui o login sintético, o link do Preview e a senha aleatória de 12 dígitos.
- Testes de integração já existentes cobrem reset de senha, expiração/uso único de token, mudança obrigatória no primeiro acesso, hash e isolamento de contas.

## CET — lições complementares

LA-MED-062 a LA-MED-065 foram aplicadas como critérios no adaptador, configuração, testes e controles de destinatário. A skill `cet-secure-development` v1.3.0 não está disponível na lista de skills locais nem nos resultados do catálogo acessível nesta sessão. Nenhuma skill redundante foi criada; a publicação no CET permanece pendente conforme a OS.

## Estado da implantação

| Evidência | Resultado |
| --- | --- |
| PR | #14 integrado à `development`; merge SHA `07c345ab6d930f9b0e9f6724470984ddf070154d` |
| CI | Execução #84 aprovada; 66 testes, lint e validação da migration concluídos |
| Railway | Deployment `04090a64-d125-458d-9da7-27fa5afe673f` concluído em Desenvolvimento sobre o merge SHA |
| Predeploy | Migration existente verificada e seed sintético concluído; o seed aplicou a rotação administrativa configurada e invalida sessões anteriores quando credenciais mudam |
| API | `/health` retornou `ok`; `/ready` retornou `ready` |
| Vercel | Deployment `dpl_A6UahTzyuu7VLSefLU7oMjC47dta` pronto no ambiente não produtivo `staging`, a partir do mesmo SHA |
| Recuperação ao vivo | O Preview canônico recebeu resposta neutra de sucesso da API para a solicitação controlada. A interface não distingue conta inexistente de falha de entrega. |
| Entrega Gmail | Pendente de confirmação independente. O app usa apenas `gmail.send` e não lê a caixa postal; a resposta neutra não comprova aceitação pelo Gmail. |
| Senha provisória | Conteúdo e geração de 12 dígitos cobertos por testes automatizados; envio ao destinatário de teste não foi confirmado ao vivo neste ciclo. |
| CET | LA-MED-062 a LA-MED-065 aplicadas no código e registradas aqui; publicação no CET permanece pendente. |

Nenhum valor de e-mail, senha, token ou credencial OAuth foi incluído neste relatório. A recuperação ao vivo e o estado do deployment não produtivo estão detalhados em `OS-MED-HEF-007-R2-matriz.md`.

