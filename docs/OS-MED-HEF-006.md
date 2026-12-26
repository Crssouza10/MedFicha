# OS-MED-HEF-006 — Relatório de refinamentos funcionais

**Projeto** MEDFICHA  
**Ambiente** Desenvolvimento  
**Referência** `b0ce3ee3a1d98bc3e8111dc6a4e944b5159c5a90`  
**Escopo** Módulo Avaliação, login e Cadastro do Cliente

## Resumo executivo

Este candidato trata os itens P01–P14 preservando os fluxos anteriores. O trabalho local foi feito sobre uma cópia da árvore da branch `development` na SHA de referência. Nenhuma alteração foi feita em `main`, produção, Railway, Vercel ou no PostgreSQL durante a implementação local. A SHA candidata, CI, migration aplicada, deployments e varredura agregada de registros serão registrados após a revisão automática e a implantação autorizada em Desenvolvimento.

## Implementação do candidato

- A ficha versão 2 mantém os 50 campos da transcrição. Os nove dados pessoais passam a ser obrigatórios no formulário e no servidor. Perguntas clínicas continuam opcionais.
- A data é calculada na API conforme o fuso da clínica. Telefone, e-mail, CPF e CEP são normalizados e validados no backend.
- A revisão mostra as respostas por seção e permite retornar ao campo. A edição envia campos apagados como `null`, evitando reaparecimento de valores antigos.
- Recuperação de senha usa token temporário de 20 minutos, hash persistido, resposta genérica, limitação de tentativas, consumo único e revogação de sessões. O envio de e-mail é um ponto de extensão simulado. Nenhum provedor externo é ativado.
- A pesquisa de clientes mostra somente resultados correspondentes. Limpar e reabrir a tela remove consulta, resultados e formulário e mantém a sessão. Permanecem três ações principais. A edição existente é acessada nos resultados.
- A consulta CEP usa um adaptador injetável com contrato simulado. Sem adaptador, não há chamada externa e o preenchimento manual permanece disponível. O preenchimento automático preserva endereço, número e complemento já digitados.
- A inativação é lógica. Impede novos agendamentos e preserva histórico e fichas. A tela pede confirmação. A proposta para reativação é manter uma lista de inativos e incluir ação explícita de reativar, com confirmação e trilha de auditoria, sem exclusão física.
- O seed pode preparar conta sintética de Atendente com vínculo exclusivo à clínica de Desenvolvimento. A senha não é escrita no relatório e não é exibida nos logs.

## Campos e banco

`data_ficha` e as respostas integrais ficam em `anamneses.answers_json`, vinculadas a `questionnaire_version_id`. Nome, telefone, e-mail, CPF, endereço, CEP, cidade e nascimento também alimentam as colunas já existentes em `clients`. Cliente, anamnese, confirmação e token público são persistidos na transação do fluxo de cadastro. A tabela nova de recuperação de senha registra apenas hashes e estado de uso.

O mapa completo de 50 perguntas está em [anamnese-field-map.md](anamnese-field-map.md). A regra da versão 2 está em [questionnaire-v2.md](questionnaire-v2.md). A migration `20261223_0005_password_reset_tokens.py` é aditiva e reversível. Ela não cria outro banco e não altera dados cadastrais.

## Verificações e evidências

| Verificação | Evidência esperada |
|---|---|
| P01–P06 | `tests/test_questionnaire.py`, `tests/test_intake_links.py`, `tests/test_public_booking.py` |
| P07–P08 | `tests/test_auth.py`, `tests/test_frontend_contract.py` |
| P09–P14 | `tests/test_functional_api.py`, `tests/test_frontend_contract.py` e validação de navegador em Desenvolvimento |
| Lint e JavaScript | `ruff check .` e `node --check frontend.js` no CI |
| Migration | Upgrade, downgrade para base e novo upgrade no PostgreSQL descartável do CI |
| Integração | `/health`, `/ready`, teste de navegador e deployments do Railway Desenvolvimento e Preview Vercel protegida |

Resultados, links, SHA efetivamente implantada e valores agregados da verificação de registros devem ser completados após CI e implantação.

## Integrações externas

| Recurso | Estado nesta OS |
|---|---|
| E-mail de recuperação | Simulação interna para teste. Provedor externo não ativado. |
| Consulta CEP | Adaptador e contrato preparados. Integração externa não ativada. |
| WhatsApp | Desativado. |
| Preenchimento por voz | Fora do ciclo. |

## Pendências e riscos

- A limitação de abuso atual é em memória por processo. Para produção deve ser distribuída ou aplicada na borda.
- Antes de dados reais, revisar aviso ao titular, base legal, retenção, direitos, auditoria de acesso a dados clínicos e transferência internacional. Os serviços Railway existentes estão em região fora do Brasil, conforme inventário de referência.
- A reativação de cliente permanece como proposta, sem ação disponível na interface deste candidato.
- A apuração de registros que não possam ser comprovados como sintéticos deve usar somente contagens agregadas. Nenhum dado será excluído sem autorização.
- Execução de testes Python local não foi possível porque o interpretador e Ruff não estão instalados ou funcionais neste workspace. O CI é a verificação automatizada disponível.

## Matriz

A matriz de acompanhamento por item está em [OS-MED-HEF-006-matriz.md](OS-MED-HEF-006-matriz.md). Este relatório não autoriza alterações em produção, ativação de provedores externos, remoção de registros ou alteração de `main`.
