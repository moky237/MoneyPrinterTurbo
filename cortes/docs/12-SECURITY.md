# 12 — Segurança e confiabilidade

**Implementado:** auditoria (`audit_events`), segredos fora do banco (contas guardam só `secret_ref`), chave de API
só por variável de ambiente, retentativas com backoff, leases com recuperação, timeouts HTTP (20 s), trava de
direitos fail-closed, modo automático com dupla trava, logs estruturados básicos.

**A implementar:**
- Cofre de segredos: Windows Credential Manager (`keyring`) no PC, arquivo cifrado/variáveis no Docker da VPS;
  tokens OAuth cifrados em repouso; rotação documentada (SEC-01).
- Controle de acesso no painel/API: login, papéis (admin, revisor), token por worker (SEC-02).
- Validação de arquivos: ffprobe antes de processar (codec, duração, tamanho máximo), extensão × conteúdo,
  processamento sempre em pasta própria, nomes de arquivo gerados pelo sistema (SEC-03).
- **Conteúdo externo como dado não confiável:** títulos, descrições, transcrições e comentários nunca viram
  instrução para LLM nem comando de shell; prompts com delimitadores; saída validada por esquema; ffmpeg chamado
  com lista de argumentos (sem shell) (SEC-04).
- Nada exposto: Postgres/API só na rede privada (Tailscale); painel atrás de autenticação (SEC-05).
- Backup diário do Postgres + evidências de licença (com hash), restauração testada (SEC-06).
- Health checks: worker registra `last_seen_at`; painel alerta worker sumido e fila parada (SEC-07).
