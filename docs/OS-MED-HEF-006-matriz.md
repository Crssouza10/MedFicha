# OS-MED-HEF-006 — Matriz de acompanhamento

Estado inicial do candidato em revisão. Atualizar as evidências com os resultados reais do CI, deployment e navegação antes do fechamento.

| Item | Implementação no candidato | Evidência | Estado inicial |
|---|---|---|---|
| P01 | Data da ficha fornecida pelo servidor no fuso da clínica e somente leitura | `test_questionnaire.py`, `test_public_booking.py` | Implementado, aguardando CI e implantação |
| P02 | Máscara `+55(DD)99999-9999` e normalização no servidor | `test_questionnaire.py`, `test_functional_api.py` | Implementado, aguardando CI e implantação |
| P03 | Máscara e validação dos dígitos verificadores do CPF | `test_questionnaire.py`, `test_functional_api.py` | Implementado, aguardando CI e implantação |
| P04 | Revisão organizada, ação de correção por pergunta | `test_frontend_contract.py` e teste de navegador | Implementado, teste de navegador pendente |
| P05 | Campos vazios enviados como `null` e gravados sem restauração de respostas antigas | `test_intake_links.py`, contrato de frontend | Implementado, aguardando CI e implantação |
| P06 | Dados pessoais obrigatórios e validados; perguntas clínicas opcionais | `test_questionnaire.py`, `test_public_booking.py`, `test_intake_links.py` | Implementado, aguardando CI e implantação |
| P07 | Senhas ocultas por padrão e alternância de visibilidade nos três campos | `test_frontend_contract.py` | Implementado, aguardando CI e implantação |
| P08 | Recuperação genérica, rate limit, hash, token temporário de uso único, revogação de sessão | `test_auth.py`, migration 0005 | Implementado, e-mail simulado, aguardando CI e implantação |
| P09 | Tabela apresenta apenas resultados retornados para a consulta | `test_frontend_contract.py` | Implementado, aguardando CI e implantação |
| P10 | Limpar remove consulta, resultados, seleção, formulário e status do CEP | `test_frontend_contract.py` | Implementado, aguardando CI e implantação |
| P11 | Fechar e reabrir limpa estado da tela e mantém sessão | `test_frontend_contract.py` e teste de navegador | Implementado, teste de navegador pendente |
| P12 | Três ações principais; edição mantida dentro dos resultados | `test_frontend_contract.py` | Implementado, aguardando CI e implantação |
| P13 | Adaptador CEP simulado, fallback manual, preenchimento apenas de campos vazios | `test_frontend_contract.py` e teste de navegador | Preparado, integração externa inativa |
| P14 | Inativação lógica com confirmação e histórico preservado; proposta de reativação documentada | `test_frontend_contract.py`, API existente | Implementado; ação de reativação proposta para etapa posterior |
| Dados e conta Atendente | Contagem agregada de registros não comprovadamente sintéticos; conta de teste exclusiva por configuração | Log sanitizado do seed e memberships | Pendente após deployment |
| CI e migration | Ruff, testes, upgrade, downgrade e novo upgrade em PostgreSQL descartável | GitHub Actions | Pendente |
| Railway e Vercel | Implantar somente Desenvolvimento e Preview protegido existentes | Railway deployment e Vercel deployment | Pendente |
| Produção e main | Sem alteração autorizada | Comparação de branches | Preservadas |

## Integrações que aguardam autorização própria

| Integração | Próximo passo permitido nesta OS |
|---|---|
| Provedor de e-mail | Nenhum. O mock automatizado valida o contrato sem envio externo. |
| Serviço de CEP | Nenhum. Validar o adaptador com resposta sintética, manter preenchimento manual. |
| WhatsApp e voz | Fora do escopo. |
