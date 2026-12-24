# OS-MED-HEF-006-R1 — Relatório de refinamentos do Cadastro do Cliente

**Projeto** MEDFICHA  
**Ambiente** Desenvolvimento  
**Referência de código** `5ef8b867eeabd6181fae665dd35442221f33885a`  
**Escopo** P15 a P18 da OS-MED-HEF-006-R1

## Resumo

O candidato parte do commit `5ef8b867eeabd6181fae665dd35442221f33885a` da branch `development`. As alterações são incrementais e mantêm o fluxo de pesquisa, limpeza e edição existente.

## Alterações

- P15 — Removido o cartão roxo Procurar Cliente. Permanecem Enviar Ficha Anamnese, Cadastrar Cliente e o botão azul Procurar ao lado do campo de pesquisa. Os dois cartões restantes usam duas colunas em telas largas.
- P16 — O frontend interpreta as respostas de validação estruturadas da API, apresenta os nomes e mensagens dos campos, destaca os controles com erro e conserva os dados digitados durante a correção.
- P17 — Cadastro e edição administrativa exigem nome, telefone, e-mail, CPF, endereço, CEP, cidade e nascimento. A API valida e normaliza os valores antes de gravar. A ficha pública utiliza o mesmo conjunto de identificadores obrigatórios do servidor. Gênero continua opcional porque o formulário e a regra vigentes não o definem como obrigatório.
- P17 — Respostas de clientes incluem somente a lista dos nomes dos campos obrigatórios ausentes e um indicador de completude. A tela identifica registros anteriores incompletos quando aparecem em uma pesquisa. Nenhum valor é inventado e nenhuma linha é alterada automaticamente.
- P18 — A inativação utiliza confirmação visual do MEDFICHA. Cancelar apenas fecha a janela e limpa a seleção pendente. A chamada de inativação só ocorre após Inativar Cliente. A operação existente continua lógica e preserva cadastro, fichas e histórico.

## Modelo de dados e migration

Não foi necessária migration. As colunas cadastrais existentes continuam aceitando valores nulos para preservar registros anteriores. A API impede novos cadastros ou atualizações incompletas. Os campos `profile_complete` e `missing_required_fields` são derivados no modelo de resposta e não são persistidos.

## Segurança e privacidade

- Nenhuma conta ou dado pessoal é reproduzido neste relatório.
- A análise de incompletude é baseada nos campos ausentes, sem mostrar seus valores no indicador.
- Nenhum registro foi excluído, corrigido ou inativado pelo candidato.
- Recomenda-se rotacionar a senha administrativa parcialmente visível nas evidências do proprietário. A rotação não foi executada nesta OS.
- A conta sintética exclusiva do perfil Atendente deve permanecer preservada.

## Testes e implantação

| Verificação | Estado |
|---|---|
| `node --check frontend.js` | Aprovado localmente |
| Testes de contrato de frontend para P15, P16 e P18 | Incluídos no CI, aguardando execução |
| Testes de API para campos obrigatórios e detecção de registro legado incompleto | Incluídos no CI, aguardando execução |
| Ruff e suíte completa de testes | Aguardando CI. Python e Ruff não estão disponíveis neste workspace |
| Deployment Railway em Desenvolvimento | Aguardando merge e deployment do candidato |
| Preview Vercel protegido | Aguardando deployment do candidato |
| Teste visual autenticado e confirmação/cancelamento | Aguardando deployment |

## Pendências

- Atualizar este relatório e a matriz com SHA final, resultados do CI e identificadores de deployment depois da implantação.
- Executar a leitura agregada da situação atual dos registros no banco de Desenvolvimento usando uma sessão autorizada. O endpoint e a interface indicam registros incompletos sem divulgar seus valores.
- Não ativar provedores externos. WhatsApp, e-mail real e integrações externas permanecem fora desta OS.
