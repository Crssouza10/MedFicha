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
