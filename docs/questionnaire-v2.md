# Ficha de Anamnese — versão 2

A versão 2 mantém as 50 perguntas e os IDs estáveis transcritos na [versão 1](questionnaire-v1.md). Ela altera a obrigatoriedade dos dados pessoais e não exige respostas clínicas.

## Campos pessoais obrigatórios

| ID | Campo | Contrato e persistência |
|---|---|---|
| `data_ficha` | Data da ficha | Calculada no servidor com o fuso da clínica. Não editável. Armazenada em `anamneses.answers_json.data_ficha`. |
| `nome` | Nome | Texto, 1 a 160 caracteres. Também preenche `clients.full_name` no cadastro público. |
| `endereco` | Endereço | Texto, até 240 caracteres. Também preenche `clients.address`. |
| `telefone` | Telefone | Celular brasileiro com DDD, normalizado para `+55(DD)NNNNN-NNNN`. Também preenche `clients.phone`. |
| `email` | E-mail | Validado e normalizado em minúsculas. Também preenche `clients.email`. |
| `cpf` | CPF | Dígitos verificadores validados, formato `999.999.999-99`. Também preenche `clients.cpf`, sujeito à unicidade na clínica. |
| `cep` | CEP | Oito dígitos, formato `99999-999`. Também preenche `clients.postal_code`. |
| `cidade` | Cidade | Texto, até 120 caracteres. Também preenche `clients.city`. |
| `data_nascimento` | Data de nascimento | Data ISO válida, não futura. Também preenche `clients.birth_date`. |

## Perguntas clínicas

As outras 41 perguntas são opcionais. Respostas `Sim/Não` usam booleanos, perguntas textuais usam texto e a omissão durante edição é representada por `null` no envio completo da interface. A API não exige que a pessoa declare condições clínicas para concluir o cadastro.

## Integridade e histórico

- O backend aplica normalização e validação, mesmo quando o formulário envia valores mascarados.
- A operação pública salva o cliente, a anamnese confirmada e o token de agendamento na mesma transação.
- Links individuais já vinculam a ficha a cliente e clínica antes do preenchimento. Valores anônimos completam somente colunas cadastrais vazias, preservando o histórico cadastral e as respostas da anamnese.
- A versão 1 permanece imutável. A versão 2 é criada uma vez pelo seed de Desenvolvimento. Uma mudança futura deve criar outra versão.
- O ditado local em Desenvolvimento preenche os mesmos controles e usa a revisão existente. A ficha é persistida após a confirmação explícita.
