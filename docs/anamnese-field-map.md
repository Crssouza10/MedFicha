# Correspondência da ficha de anamnese

A ficha mantém os IDs estáveis do questionário versão 1 em `app/questionnaire.py`, reutilizados na versão 2. As respostas completas são gravadas em `anamneses.answers_json` e associadas a `anamneses.questionnaire_version_id`. Os dados de identificação indicados abaixo também alimentam a tabela `clients`.

| Página | Pergunta original | ID versionado | Persistência |
|---|---|---|---|
| 1 | Data | `data_ficha` | `anamneses.answers_json.data_ficha` |
| 1 | Nome | `nome` | `clients.full_name` e `answers_json.nome` |
| 1 | Endereço | `endereco` | `clients.address` e `answers_json.endereco` |
| 1 | Telefone | `telefone` | `clients.phone` e `answers_json.telefone` |
| 1 | E-mail | `email` | `clients.email` e `answers_json.email` |
| 1 | CPF | `cpf` | `clients.cpf` e `answers_json.cpf` |
| 1 | CEP | `cep` | `clients.postal_code` e `answers_json.cep` |
| 1 | Cidade | `cidade` | `clients.city` e `answers_json.cidade` |
| 1 | Data de nascimento | `data_nascimento` | `clients.birth_date` e `answers_json.data_nascimento` |
| 1 | Trouxe Raio x? | `trouxe_raio_x` | `anamneses.answers_json.trouxe_raio_x` |
| 1 | Febre reumática | `febre_reumatica` | `anamneses.answers_json.febre_reumatica` |
| 1 | Hepatite | `hepatite` | `anamneses.answers_json.hepatite` |
| 1 | Diabetes | `diabetes` | `anamneses.answers_json.diabetes` |
| 1 | Pressão alta | `pressao_alta` | `anamneses.answers_json.pressao_alta` |
| 1 | Pressão baixa | `pressao_baixa` | `anamneses.answers_json.pressao_baixa` |
| 1 | Portador do vírus HIV | `hiv` | `anamneses.answers_json.hiv` |
| 1 | Alteração na coagulação sanguínea | `alteracao_coagulacao` | `anamneses.answers_json.alteracao_coagulacao` |
| 1 | Problemas com cicatrização | `problemas_cicatrizacao` | `anamneses.answers_json.problemas_cicatrizacao` |
| 1 | Fumante | `fumante` | `anamneses.answers_json.fumante` |
| 1 | Drogas | `drogas` | `anamneses.answers_json.drogas` |
| 1 | Gravidez | `gravidez` | `anamneses.answers_json.gravidez` |
| 1 | Bebidas alcoólicas | `bebidas_alcoolicas` | `anamneses.answers_json.bebidas_alcoolicas` |
| 1 | Problemas cardíacos | `problemas_cardiacos` | `anamneses.answers_json.problemas_cardiacos` |
| 1 | Problemas renais | `problemas_renais` | `anamneses.answers_json.problemas_renais` |
| 1 | Problemas respiratórios | `problemas_respiratorios` | `anamneses.answers_json.problemas_respiratorios` |
| 1 | Problemas gástricos | `problemas_gastricos` | `anamneses.answers_json.problemas_gastricos` |
| 1 | Está em tratamento médico atualmente? | `tratamento_medico_atual` | `anamneses.answers_json.tratamento_medico_atual` |
| 1 | Internação recente? | `internacao_recente` | `anamneses.answers_json.internacao_recente` |
| 1 | Motivo | `motivo_internacao` | `anamneses.answers_json.motivo_internacao` |
| 1 | Faz uso de alguma medicação? | `usa_medicacao` | `anamneses.answers_json.usa_medicacao` |
| 1 | Quais medicações? | `medicacoes` | `anamneses.answers_json.medicacoes` |
| 1 | Já teve ou tem alergias? | `alergias` | `anamneses.answers_json.alergias` |
| 1 | Quais alergias? | `alergias_quais` | `anamneses.answers_json.alergias_quais` |
| 1 | Já teve problemas com anestesia? | `problemas_anestesia` | `anamneses.answers_json.problemas_anestesia` |
| 1 | Já teve problemas com hemorragia? | `problemas_hemorragia` | `anamneses.answers_json.problemas_hemorragia` |
| 1 | Tem ou já teve alguma doença ou complicação que não está neste questionário? | `outras_doencas` | `anamneses.answers_json.outras_doencas` |
| 1 | Qual doença ou complicação? | `outras_doencas_quais` | `anamneses.answers_json.outras_doencas_quais` |
| 2 | Qual a última vez que você foi ao dentista? | `ultima_visita_dentista` | `anamneses.answers_json.ultima_visita_dentista` |
| 2 | Como nos conheceu? | `como_conheceu` | `anamneses.answers_json.como_conheceu` |
| 2 | Tem medo de dentista? | `medo_dentista` | `anamneses.answers_json.medo_dentista` |
| 2 | Qual tratamento você está buscando? | `tratamento_buscado` | `anamneses.answers_json.tratamento_buscado` |
| 2 | Você está satisfeito com a estética do seu sorriso? | `satisfeito_estetica` | `anamneses.answers_json.satisfeito_estetica` |
| 2 | Música ambiente — qual ritmo ou gênero? | `ritmo_musica` | `anamneses.answers_json.ritmo_musica` |
| 2 | Televisão — que tipo de programa? | `programa_tv` | `anamneses.answers_json.programa_tv` |
| 2 | Filmes — que gênero? | `genero_filmes` | `anamneses.answers_json.genero_filmes` |
| 2 | Você gosta de esportes? | `gosta_esportes` | `anamneses.answers_json.gosta_esportes` |
| 2 | Qual esporte? | `esportes_quais` | `anamneses.answers_json.esportes_quais` |
| 2 | Qual time você torce? | `time` | `anamneses.answers_json.time` |
| 2 | Você tem Instagram? Qual? | `instagram` | `anamneses.answers_json.instagram` |
| 2 | Observações | `observacoes` | `anamneses.answers_json.observacoes` |

## Regras de integração

- Os 50 IDs acima formam o esquema da versão 1 e são preservados na versão 2. Nenhuma pergunta clínica é descartada.
- A versão 1 permanece com o esquema histórico original. Na versão 2, os nove dados pessoais listados em [questionnaire-v2.md](questionnaire-v2.md) são obrigatórios. As perguntas clínicas permanecem opcionais.
- Nome, endereço, telefone, e-mail, CPF, CEP, cidade e nascimento são normalizados e validados no servidor. A data da ficha é definida pelo fuso da clínica.
- O cadastro público salva `clients`, `anamneses`, `public_booking_tokens` e a auditoria na mesma transação.
- A clínica vem do ID do fluxo e é verificada no servidor. As referências compostas de clínica e cliente permanecem ativas.
- CPF repetido ou repetição exata de nome e telefone recebe conflito genérico. A interface nunca pesquisa ou lê cadastros existentes sem autenticação.
- Em links individuais enviados pelo atendente, a relação segura com o cliente já existe antes do preenchimento. Dados pessoais completam somente campos vazios, preservando valores cadastrais existentes.
- Revisão e confirmação da anamnese registram a confirmação. Isso não representa, por si só, aviso completo de privacidade nem base legal de tratamento.
- A interface de voz está identificada como etapa futura e não captura áudio. Nenhum serviço de WhatsApp é acionado.
