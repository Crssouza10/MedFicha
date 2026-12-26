# OS-MED-HEF-007-R2 — Matriz de acompanhamento

## Execução em Desenvolvimento

| Item | Resultado | Evidência / pendência |
| --- | --- | --- |
| Gmail API | Implementado | `users.messages.send`; refresh token; escopo exato `gmail.send`; sem SMTP ou operações de leitura |
| Destinatário autorizado | Implementado | Variável protegida no Railway; destinatários sintéticos são roteados para a única caixa autorizada; outros destinatários externos são recusados |
| Testes de OAuth e roteamento | Aprovados | CI #84: escopo extra bloqueado, envio para rota sintética validado por mock e remetente separado do destino |
| Recuperação de senha | Fluxo validado parcialmente | Solicitação ao vivo pelo Preview retornou a resposta neutra da API; entrega ao provedor não pode ser inferida dessa resposta |
| Renovação real do Access Token | Pendente de confirmação | A renovação é exercitada com resposta simulada no CI; o resultado de envio real não é exposto pela API |
| Conta sintética do Cliente | Automatizado | Testes cobrem senha aleatória de 12 dígitos, persistência apenas do hash, expiração e troca obrigatória no primeiro acesso |
| Envio da senha provisória ao vivo | Pendente de confirmação | Exige cadastro autenticado de cliente sintético e confirmação da entrega no endereço de teste |
| Rotação da conta administrativa | Executada no predeploy | Seed sintético concluiu; alteração de senha/e-mail revoga sessões anteriores conforme código validado pelo CI |
| Railway Desenvolvimento | Implantado | Deployment `04090a64-d125-458d-9da7-27fa5afe673f`; SHA `07c345ab6d930f9b0e9f6724470984ddf070154d`; status `SUCCESS` |
| Vercel Preview | Implantado | Deployment `dpl_A6UahTzyuu7VLSefLU7oMjC47dta`; status `READY`; alias canônico de `development` |
| Saúde e prontidão | Aprovadas | `/health` = `ok`; `/ready` = `ready` |
| CET LA-MED-062–065 | Aplicadas; publicação pendente | Skill `cet-secure-development` não estava disponível para edição nesta sessão; nenhuma skill redundante foi criada |

## Próxima validação do proprietário

Confirmar recebimento da solicitação de redefinição na caixa de teste autorizada. Não encaminhar nem compartilhar o token. Se a mensagem não chegar, o proprietário deve revisar/renovar a credencial OAuth em modo Testando e atualizar apenas as variáveis protegidas do MEDFICHA Desenvolvimento; o refresh token pode expirar após sete dias.

## Limites da evidência

A API responde de forma neutra tanto para evitar revelar a existência de contas quanto para não distinguir publicamente falha de entrega. A aplicação não lê a caixa postal e a integração não solicita escopos adicionais. Por isso, a resposta do formulário confirma a aceitação da solicitação pelo endpoint, mas não comprova a entrega pelo Gmail. Os testes automatizados usam mocks e não substituem confirmação do envio real.

