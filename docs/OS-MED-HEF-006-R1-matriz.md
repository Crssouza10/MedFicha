# OS-MED-HEF-006-R1 — Matriz de acompanhamento

| Item | Implementação | Evidência | Estado |
|---|---|---|---|
| P15 — Ações principais | Cartão roxo removido. A pesquisa azul permanece junto ao campo. | `tests/test_frontend_contract.py` | Incluído no candidato. CI pendente |
| P16 — Erros de API | Mensagens de validação estruturadas, identificação individual e destaque dos campos. Dados permanecem no formulário. | `tests/test_frontend_contract.py`, `frontend.js` | Incluído no candidato. CI pendente |
| P17 — Cadastro e edição | Campos pessoais obrigatórios e normalizados no cliente administrativo. Validadores do questionário público usam o mesmo conjunto de identificadores cadastrais. | `tests/test_functional_api.py`, `app/schemas.py`, `app/questionnaire.py` | Incluído no candidato. CI pendente |
| P17 — Registros legados | Resposta da API inclui completude e campos ausentes. A interface sinaliza somente os registros retornados pela pesquisa. Sem alteração automática. | `tests/test_functional_api.py`, `tests/test_frontend_contract.py` | Incluído no candidato. CI pendente |
| P18 — Inativação | Janela visual com Cancelar e Inativar Cliente. Cancelamento não envia requisição. A inativação preserva cadastro, fichas e histórico. | `tests/test_frontend_contract.py`, teste de CRUD em `tests/test_functional_api.py` | Incluído no candidato. CI pendente |
| Senha administrativa | Recomendar rotação da senha parcialmente exibida. | OS-MED-HEF-006-R1 | Não rotacionada nesta OS |
| Migration | Não necessária. Colunas existentes são mantidas e não há alteração automática de dados. | Diff de arquivos | Nenhuma migration |
| JavaScript | `node --check frontend.js` | Verificação local | Aprovado |
| Ruff e testes Python | CI executa Ruff e suíte completa com PostgreSQL descartável. | GitHub Actions | Aguardando CI |
| Railway | Deployment restrito ao ambiente Desenvolvimento e serviço existente. | Railway | Aguardando candidato |
| Vercel | Preview protegido do projeto existente. | Vercel | Aguardando candidato |
| Banco | Leitura agregada deve ser feita com sessão autorizada. Nenhum dado pessoal ou registro é exibido no relatório. | API e interface | Pendente de execução no ambiente |
| Produção e `main` | Não alterar. | Escopo da OS | Preservadas |

## Integrações externas

E-mail real, WhatsApp e provedores de voz permanecem desativados. Não há integração externa nova neste ciclo.

