# Proposta de migration inicial

**Revisão** 20261222_0001  
**Estado** Candidata para revisão. Não aplicada ao Railway.  
**Alvo** PostgreSQL 18 de Desenvolvimento somente após aceite do candidato.  
**Rollback** Downgrade remove as tabelas e constraints criadas pela revisão.

## Objetivo

Criar a base multi-clínica, autenticação e sessões, cadastro mínimo, profissionais e expediente, versões da ficha, respostas, links temporários, agendamentos e auditoria.

## Condição para agendamento

Em PostgreSQL a migration habilita btree_gist e adiciona uma exclusion constraint GiST. As restrições impedem intervalos sobrepostos quando a clínica e profissional são iguais ou quando a clínica e o cliente são iguais, sempre que o agendamento está pendente ou confirmado. Cancelados deixam de bloquear horário. Horários são intervalos half-open, incluindo início e excluindo fim.

## Critérios para aplicação

- Revisão Maximus aprovada.
- Ambiente confirmado como Desenvolvimento e serviço Postgres pelo ID da OS.
- Backup e procedimento de restauração conhecidos.
- Teste de upgrade em PostgreSQL descartável concluído.
- Teste de downgrade concluído em banco descartável.
- Sem dados clínicos reais.
- Aplicação no Railway ainda depende de autorização e etapa própria. Esta proposta não é uma ordem de execução.

## Migration aditiva de cadastro operacional

**Revisão** 20261222_0002, dependente da 20261222_0001.  
**Estado** Proposta para revisão. Não aplicada ao Railway.

A revisão adiciona a coluna opcional `clients.gender` e `clients.is_active`, inicializada como verdadeira. Inativar preserva vínculos de agenda e ficha. O downgrade remove as duas colunas e descarta valores de gênero registrados após a migration. Upgrade, downgrade e novo upgrade devem ser validados somente no Postgres efêmero do CI.


## Migration aditiva do agendamento público

**Revisão** `20261223_0003`, dependente da `20261222_0002`.  
**Arquivo** `alembic/versions/20261223_0003_public_booking.py`.  
**Estado neste candidato** Proposta para ambiente Desenvolvimento, ainda sujeita à execução e validação do deployment da OS-MED-HEF-004.

A migration adiciona `clinics.public_booking_enabled` com valor inicial falso e cria `public_booking_tokens`, com FK composta de clínica e cliente, unicidade do hash e índice de expiração. O downgrade remove os tokens e a coluna de ativação. Executar e validar somente no PostgreSQL existente de Desenvolvimento, sem criar banco adicional.