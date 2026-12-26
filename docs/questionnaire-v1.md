# Ficha de Anamnese — versão 1

Documento funcional transcrito do material enviado pelo proprietário. A versão inicial conserva as perguntas das duas páginas. Nenhum item recebeu obrigatoriedade nova nesta modelagem.

## Página 1 — Ficha de Anamnese

### Dados pessoais

- Data
- Nome
- Endereço
- Telefone
- E-mail
- CPF
- CEP
- Cidade
- Data de nascimento
- Trouxe Raio x? Sim ou não

### Dados de saúde geral

Cada condição abaixo usa resposta Sim ou não.

- Febre reumática
- Hepatite
- Diabetes
- Pressão alta
- Pressão baixa
- Portador do vírus HIV
- Alteração na coagulação sanguínea
- Problemas com cicatrização
- Fumante
- Drogas
- Gravidez
- Bebidas alcoólicas
- Problemas cardíacos
- Problemas renais
- Problemas respiratórios
- Problemas gástricos
- Está em tratamento médico atualmente?
- Internação recente?
- Motivo
- Faz uso de alguma medicação?
- Quais medicações?
- Já teve ou tem alergias?
- Quais alergias?
- Já teve problemas com anestesia?
- Já teve problemas com hemorragia?
- Tem ou já teve alguma doença ou complicação que não está neste questionário?
- Qual doença ou complicação?

## Página 2 — Anamnese pessoal

A transcrição original traz a frase de confidencialidade indicada abaixo. O texto está registrado para revisão, não publicado como garantia automática.

> Estas informações são estritamente confidenciais e serão utilizadas apenas pelos profissionais da clínica.

- Qual a última vez que você foi ao dentista?
- Como nos conheceu?
- Tem medo de dentista? Sim ou não
- Qual tratamento você está buscando?
- Você está satisfeito com a estética do seu sorriso? Sim ou não

### Preferências para o ambiente do consultório

- Música ambiente — qual ritmo ou gênero?
- Televisão — que tipo de programa?
- Filmes — que gênero?
- Você gosta de esportes? Sim ou não. Qual?
- Qual time você torce?
- Você tem Instagram? Qual?
- Observações

A transcrição termina com “Nos siga nas redes sociais para dicas e novidades!”. Essa frase é institucional, não uma pergunta nem resposta clínica. Deve ser incluída na apresentação visual somente após aprovação do proprietário.

## Regras da versão

- Cada pergunta possui ID estável em app/questionnaire.py.
- Respostas sim/não são booleanas.
- Os demais campos são texto, e-mail, telefone ou data.
- Campos são opcionais até o proprietário decidir obrigatoriedade e finalidade.
- Não inferir diagnóstico a partir de voz ou texto.
- Registrar confirmação da ficha separadamente de aviso de privacidade ou base legal.
