# Railway — MEDFICHA Desenvolvimento

## Recursos existentes verificados

- Project `61cf2e11-b824-46b5-ab7c-f05817ae42b2`, ambiente `a72d0d04-941a-4318-9c78-53b1981b05c9`.
- Serviço API `medficha-api`, ID `0cc84599-5b58-4263-8ac9-994b99a73b03`, conectado ao repositório `Crssouza10/MedFicha`, branch `development`.
- PostgreSQL 18 `Postgres`, ID `a3544d20-a1c7-4a29-8ada-d0acdd1dc1fc`.
- Implantação anterior da API `500ee508-c31f-4eca-83d0-f6c570f21a16`, estado SUCCESS.
- Os recursos estão live e não há alterações staged na consulta registrada nesta OS.
- Banco e API estão na região Railway `sfo`; há um volume PostgreSQL existente de 5000 MB. Não foi criado banco ou serviço duplicado.

## Conexão e implantação

A API já possui a variável `DATABASE_URL` e usa o serviço Postgres do mesmo ambiente. Os nomes das variáveis foram verificados sem ler ou revelar valores. Não copiar credenciais para GitHub nem para documentação.

O serviço está conectado à branch `development`. O merge autorizado de um PR direcionado somente a `development` pode iniciar o deployment pela integração Git. Conferir o estado do PostgreSQL, o healthcheck e o resultado da migration antes de considerar o ambiente pronto. A migration `20261223_0005` ainda precisa de validação em CI e da implantação do candidato, sempre nesse ambiente.

## Senha da conta sintética administrativa

O pre-deploy executa `python -m scripts.seed_development` para preparar os dados sintéticos. O seed usa `MEDFICHA_DEV_ADMIN_PASSWORD` na criação da conta ou ao trocar o e-mail configurado do administrador existente. Em execuções posteriores com o mesmo e-mail, preserva a senha já gravada, inclusive após a redefinição por e-mail.

Para uma rotação intencional em Desenvolvimento, execute uma vez `python -m scripts.seed_development --rotate-admin-password` com o novo valor configurado no ambiente protegido. Quando a senha muda, a operação revoga as sessões anteriores. Mantenha a opção fora do comando automático de pre-deploy.

## Fronteira de segurança

`/health` verifica o processo e `/ready` verifica acesso ao banco. A URL privada Railway não comprova, por si, TLS validado na conexão. Antes de dados pessoais reais, verificar modo TLS e certificado, criptografia em repouso, acesso de operadores e requisitos de privacidade.

A região `sfo` fica fora do Brasil. Revisar localização e transferência internacional, fornecedores, finalidade, retenção, avisos e base legal antes de qualquer uso com dados reais. Os testes desta OS usam somente registros sintéticos. Backups não foram configurados nem alterados.
