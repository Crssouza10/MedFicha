# Railway — conexão do MEDFICHA em Desenvolvimento

## Inventário lido nesta etapa

- Projeto MedFicha, ID 61cf2e11-b824-46b5-ab7c-f05817ae42b2
- Ambiente Desenvolvimento, ID a72d0d04-941a-4318-9c78-53b1981b05c9
- Serviço Postgres existente, ID a3544d20-a1c7-4a29-8ada-d0acdd1dc1fc
- PostgreSQL 18, região Railway sfo, uma réplica, volume existente de 5000 MB
- Deployment PostgreSQL SUCCESS e ambiente sem alterações staged
- Nenhum serviço de API existe no ambiente observado

O inventário foi consultado em modo de leitura pelo conector Railway. Nenhuma variável, valor de credencial ou dado do banco foi consultado.

## Conexão pretendida da API

Quando Atlas autorizar criar/configurar o serviço da API, usar uma referência de variável Railway para a URL privada do serviço existente, por exemplo DATABASE_URL=${{Postgres.DATABASE_URL}}. Confirmar o identificador exato da variável no serviço antes de usar. Não criar um segundo Postgres, não abrir TCP Proxy e não copiar credenciais para GitHub.

A API deve escutar em 0.0.0.0 na variável PORT. Configurar /health como healthcheck do processo e manter /ready como verificação de dependência. Os comandos de migration permanecem apenas no CI ou em um banco descartável enquanto a proposta aguarda aprovação. Não executar alembic upgrade em Railway nesta OS.

A região sfo é fora do Brasil. Antes de dados pessoais reais, avaliar localização, fornecedores, contratos, finalidade e mecanismo legal de transferência internacional. Dados sintéticos continuam obrigatórios neste ambiente.

## Valores que não devem ser versionados

DATABASE_URL real, senha do banco, senha de usuário, tokens, chaves de integração e qualquer resposta de ficha.


## Verificações de segurança antes de dados reais

A URL privada não demonstra que a conexão API–PostgreSQL usa TLS. Confirmar a configuração TLS e o modo de validação de certificado no serviço existente antes da conexão autorizada. Também confirmar criptografia em repouso do volume e dos backups, gestão de chaves e controles de acesso do provedor. Nenhuma dessas propriedades foi verificada nesta leitura e não se deve presumir que estejam habilitadas.
