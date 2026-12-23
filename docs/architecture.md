# Arquitetura inicial do MEDFICHA

## Limite de implantação

Este candidato é para revisão e uso isolado em desenvolvimento. A interface permanece um protótipo estático. A API não foi implantada e a migration não foi aplicada ao Railway. A produção não foi alterada.

## Fluxo

Navegador → frontend estático futuro → API FastAPI → PostgreSQL Railway em rede privada.

O navegador não recebe credencial de banco. A API controla autenticação, autorização, validação, estados, auditoria e persistência. Voz, WhatsApp, PDF funcional, pagamentos e Vercel permanecem fora da fundação.

## Tenant e permissões

clinics representa a clínica como tenant. Usuários recebem um papel por vínculo em clinic_memberships. Dados de clientes, profissionais, agenda e anamnese têm clinic_id. O backend determina o tenant a partir da membership do usuário e valida cada objeto dentro do tenant. O ID enviado pelo navegador nunca concede acesso.

Papéis iniciais registrados pelo modelo são owner, admin, attendant e professional. A rota de listagem de clientes permite owner, admin e attendant. O profissional não recebe acesso à lista nessa primeira fundação. Os papéis e escopos finais ainda precisam de validação do proprietário da clínica.

Row-Level Security pode ser adicionada como defesa adicional, depois de revisão das políticas e testes com o papel da aplicação.

## Autenticação

A fundação usa uma senha com hash Argon2 através de pwdlib. O servidor cria um token de sessão aleatório e guarda somente seu SHA-256. O token expira e pode ser revogado no logout. Não há usuário ou senha padrão. O bootstrap solicita uma senha interativamente.

A fundação ainda não contém rate limiting distribuído, MFA, recuperação de conta, trilha completa de leitura de prontuários, política de sessão de dispositivo ou integração com provedor de identidade. Não expor a API publicamente antes de decidir e implementar esses controles.

## Link de anamnese

A API gera um segredo com secrets.token_urlsafe(32), armazena somente o hash e retorna o segredo uma única vez. O link expira entre 1 e 72 horas, pode ser revogado e é consumido na confirmação. As operações de salvamento e confirmação bloqueiam a linha do token no PostgreSQL para serializar atualizações concorrentes. O token deve trafegar em Authorization: Intake <token>, não em URL de caminho ou query string. O frontend deverá remover o segredo do fragmento antes de carregar conteúdo externo e não usar analytics que capture fragmentos.

## Questionário

QuestionnaireVersion guarda JSONB com a versão e estrutura. Cada Anamnesis aponta para a versão respondida. O JSON de respostas é validado por identificador de pergunta e tipo. Os campos estão marcados como opcionais porque a transcrição não definiu obrigatoriedade. A equipe deve decidir quais respostas serão obrigatórias antes do formulário público.

O texto de privacidade da ficha fornecida está registrado como aviso de origem, mas o questionário inicia não publicado. O texto precisa de revisão para evitar uma promessa incompatível com os contratos e operações reais.

## Agenda

Horários são armazenados com timezone-aware timestamps. Um check constraint exige início menor que fim. No PostgreSQL, btree_gist e uma exclusion constraint impedem sobreposição de horários pendentes ou confirmados para o mesmo profissional e para o mesmo cliente dentro da clínica. A regra é aplicada no banco, portanto duas requisições concorrentes não reservam a mesma janela.

## Operação

/health verifica que o processo responde. /ready faz SELECT 1 e retorna 503 quando o banco não está configurado ou não responde. Railway usa PORT no processo. Configurar CORS somente com origens aprovadas. DATABASE_URL deve ser uma referência de variável do serviço Postgres no Railway, nunca valor versionado.


## Voz e WhatsApp — estratégia futura

A voz deve começar como recurso de preenchimento assistido pelo navegador. A clínica mantém um campo digitável como alternativa, a pessoa precisa iniciar a captura e revisar o texto transcrito antes de salvar. Não presumir que a captura do navegador seja processada localmente. Confirmar o mecanismo, o navegador e qualquer fornecedor ou transferência antes de escolher a API. O áudio não deve ser persistido nem enviado a um provedor da aplicação por padrão. Se um fornecedor externo vier a ser avaliado, exigir análise de privacidade, contrato, localização/processamento, retenção e mecanismo apropriado para dados de saúde antes de uso.

O envio de link por WhatsApp deve usar um provedor empresarial aprovado e credenciais guardadas fora do repositório. O texto da mensagem deve ser neutro, sem diagnóstico ou conteúdo de saúde. O link individual deve ser curto, expirar, poder ser revogado e usar HTTPS. Definir aviso, base legal e opt-in do canal junto à clínica, além de registrar envio/entrega sem guardar o conteúdo clínico na telemetria. Nenhum provedor ou envio está ativo neste candidato.

## Integração funcional

O frontend usa a API configurada em `window.MEDFICHA_API_BASE`. Se omitida, assume a origem da página ou `http://127.0.0.1:8000` ao abrir como arquivo local. O token bearer permanece apenas em memória. A conta escolhe um vínculo de clínica após autenticar e o servidor valida novamente o papel e o tenant em cada rota.

Clientes e profissionais usam rotas CRUD por clínica. A edição do profissional grava expediente por dia na mesma transação do cadastro. Clientes e profissionais são inativados para conservar histórico. Agendamentos são criados por equipe autenticada, validados contra o expediente e protegidos por consulta preventiva e pelas exclusion constraints PostgreSQL existentes. Um conflito retorna HTTP 409.

O formulário de anamnese é criado a partir do esquema imutável associado ao token. As respostas são enviadas somente após validação da API. O token fica no fragmento da URL e é retirado do histórico após leitura. O conteúdo clínico detalhado exige papel owner ou admin. A lista operacional visível para atendentes contém status, versão e nome, sem respostas.

Os contratos completos e os papéis por rota estão em [api-contracts.md](api-contracts.md). Voz e WhatsApp permanecem desativados. O frontend estático e a API usam os recursos existentes de Vercel e Railway em Desenvolvimento, conforme autorização específica da OS-MED-HEF-004.


## Transporte e armazenamento

Rede privada e segredo fora do Git não comprovam criptografia do transporte. Antes de dados pessoais, verificar e exigir TLS entre API e PostgreSQL, além de confirmar criptografia do volume e dos backups, gestão de chaves, escopo de acesso e evidências do provedor. Não presumir que a configuração atual atende esses requisitos sem validação.


## Fluxo público da OS-MED-HEF-004

O módulo público exige clínica explicitamente habilitada. A pessoa preenche a ficha cadastral, revisa os dados e confirma o salvamento. A API cria o cliente, retorna um token opaco com 30 minutos de validade e guarda apenas o hash. O token permanece em memória no navegador, vincula a pessoa à clínica e autoriza consulta de disponibilidade e um agendamento confirmado. A criação valida novamente expediente, intervalo e conflitos. A ficha de anamnese continua no fluxo próprio de link individual.

O throttling atual é em memória por processo e o honeypot reduz automação simples. A limitação não coordena réplicas e pode agregar usuários se o proxy ocultar seus IPs. Antes de produção, adicionar proteção distribuída ou de borda, avaliar CAPTCHA acessível e revisar retenção, aviso ao titular e tratamento de dados pessoais. Não usar dados reais neste ambiente.