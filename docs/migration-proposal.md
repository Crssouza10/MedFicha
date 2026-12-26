# Migrations do MEDFICHA

## Estado reconciliado

As revisões `20261222_0001`, `20261222_0002` e `20261223_0003` já constam como aplicadas no PostgreSQL do ambiente Desenvolvimento. Esta etapa acrescenta a revisão `20261223_0004` para persistir os quatro campos cadastrais ausentes na tabela `clients`.

A revisão `0004` é aditiva. Ela não altera nem remove valores existentes, não cria tabelas ou bancos adicionais e mantém todos os novos campos opcionais. O serviço de API existente aplica `alembic upgrade head` no pre-deploy. A aplicação fica limitada ao Railway Desenvolvimento e ao banco PostgreSQL existente.

## Revisão 20261223_0004

**Arquivo** `alembic/versions/20261223_0004_client_contact.py`  
**Dependência** `20261223_0003`

### Upgrade

Adiciona ao perfil do cliente:

- `email VARCHAR(320) NULL`
- `address VARCHAR(240) NULL`
- `postal_code VARCHAR(16) NULL`
- `city VARCHAR(120) NULL`

As respostas originais permanecem também em `anamneses.answers_json`, sempre vinculadas à versão do questionário.

### Downgrade

Remove as quatro colunas. Qualquer conteúdo cadastral gravado nelas após o upgrade seria descartado. Por isso, o downgrade é validado apenas em banco PostgreSQL descartável no CI. Em Desenvolvimento, não há downgrade automático.

## Validação

- O CI executa upgrade, downgrade e novo upgrade em PostgreSQL descartável.
- Os testes exercitam a gravação transacional de cliente, anamnese e token público.
- A execução em Railway fica restrita ao ambiente Desenvolvimento pela OS-MED-HEF-005-R1.
- Não usar dados reais, não alterar production, não criar banco ou recurso duplicado, e não configurar backups neste ciclo.

## Revisão proposta 20261223_0005

**Arquivo** `alembic/versions/20261223_0005_password_reset_tokens.py`
**Dependência** `20261223_0004`

### Upgrade

Cria `password_reset_tokens` com FK para `users`, hash único de 64 caracteres, criação, expiração, uso e revogação. Acrescenta índice `(user_id, expires_at)`. O token em claro nunca é persistido. A API aceita somente tokens não expirados, não consumidos e não revogados, com janela de 20 minutos.

### Downgrade

Remove o índice e a tabela. Tokens presentes seriam descartados, sem tocar em usuários, clientes ou anamneses. O CI executa downgrade e novo upgrade somente no PostgreSQL descartável.
