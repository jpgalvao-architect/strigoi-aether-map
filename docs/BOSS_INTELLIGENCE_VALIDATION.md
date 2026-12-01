# Homologação do motor de chefes

## Escopo

O build usa a base Windows 0.10.0-beta.20 e a branch `feature/boss-intelligence-engine`. O fluxo cobre um catálogo para Ludra em estado documentado, um catálogo sintético separado, captura passiva compartilhada, overlay externo, alertas e Live Sync opcional.

| Resultado | Base de evidência |
| --- | --- |
| Engine, snapshot de HP e visibilidade Qt | Testes de integração com feed sintético. Exercitam identidade, troca de alvo, desconexão, lacuna, wipe, cura, HP acima de 32 bits e modo desativado. |
| Catálogo e previsão | Testes de regras declarativas, níveis de confiança, cancelamento, ambiguidade, replay determinístico e rejeição de arquivo inválido. |
| Privacidade da gravação | Teste de exportação com eixo temporal relativo, alias de entidade e exclusão de nomes e IDs de jogadores. |
| Bridge nativo | Autoteste offline de TCP, eventos precedentes, HP de NPC, allowlist e truncamento. O probe voltou `bossTelemetry=1` e `saValidated=false`. |
| App empacotado | Smoke test isolado que renderizou 15 páginas, conferiu os 49 anéis do catálogo de Lower Reshanta e executou as verificações dos helpers. |
| Ludra em Global SA | Perfil documentado e selecionável manualmente. Identidade automática, casts, precisão de HP e antecedência de cada mecânica aguardam gravações reais. |
| ExitLag | Caminho de captura por loopback disponível na infraestrutura original. Compatibilidade sob troca de servidor ou adaptador aguarda teste ao vivo. |

O build local do helper usa os hosts presentes no SDK .NET 10.0.15 e o runtime 10.0.11 fixado pelo projeto. O build isolado usou o cache local para as demais dependências. O Npcap está presente na estação e o diagnóstico aguardou uma conexão do jogo, com zero eventos.

## Performance sintética

Execute `python scripts/measure-boss-intelligence.py --qt` com `QT_QPA_PLATFORM=offscreen` para reproduzir. A amostra usa 1.000 passagens de 25 eventos. A medição Qt processa 30 passagens em janela offscreen e contabiliza projeção e captura da imagem da janela.

| Métrica | Meta local | Resultado |
| --- | --- | --- |
| Ingestão p95 | Até 50 µs por evento | 2,7 µs |
| Previsão e snapshot p95 | Até 100 µs por evento | 6,9 µs |
| CPU do motor | Até 25 ms por 1.000 eventos | 7,5 ms |
| Alocação Python incremental no replay de referência | Até 512 KiB | Pico de 3,57 KiB |
| Evento → renderização Qt offscreen p95 | Até 5 ms sem fila | 0,521 ms |
| Limite da fila até o próximo frame | Atualização a cada 125 ms | Timer Qt de 8 Hz |

As alocações acima são do Python durante uma reprodução instrumentada. Memória total do processo, latência de rede, taxa de descarte sob carga real e taxa de falsos positivos no jogo exigem homologação de campo. O replay sintético registra dois pares de previsão e confirmação com erro médio de 50 ms. Esses tempos pertencem à própria fixture.

## Regressão e instalador

A suíte Python inclui os testes anteriores de atlas, detecção, anéis, labels, pins, desenhos, presets, importações, rotas, sonar, localização, live sync e instalação. Os arquivos licenciados com checksums são mantidos byte a byte também em checkouts Windows. O runtime empacotado usa o mesmo fluxo PyInstaller e o mesmo instalador NSIS transacional da base.

- Suíte Python no Windows com Qt offscreen, **433 passaram e 2 foram pulados**. O baseline teve 423 aprovados e os mesmos 2 skips.
- O helper transacional aprovou instalação limpa em pasta isolada, atualização, app em execução, arquivo bloqueado, acesso negado, conteúdo corrompido, rollback e nova tentativa.
- O bundle do Worker compilou. No Miniflare, as duas verificações de schema passaram. Quatro casos HTTP/WSS e o teste de hibernação ficaram bloqueados por HTTP 503 na infraestrutura local antes da criação da sala.
- O adaptador SQLite de teste executou o código do Durable Object e passou autorização de publicador, tamanho e forma do payload, reabertura do registro, limite de publicação, independência da revisão de siege e remoção de estado. O trecho local medido levou 1,88 ms em uma única execução. A medição do WebSocket e de hibernação real continua pendente.
- O compilador NSIS retornou WinError 623 neste Windows. A entrega usa o ZIP portátil do payload congelado, com conteúdo e SHA-256 verificados. **Abrir-Homologacao.cmd** inicia o app com um perfil de preferências próprio em `%LOCALAPPDATA%\Azphelumbra-BIE-Homologacao`.

Para repetir no Windows:

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
python -m pytest -q
```

Para repetir as verificações do worker, instale as dependências fixadas de `backend/live-sync`, gere o bundle com `wrangler deploy --dry-run --outdir .wrangler/bench-bundle` e use `node serve-local.mjs 8976` com `npm test` e `node --test hibernation.test.mjs`. As rotas de chefes usam fixtures no mesmo namespace SQLite e cobrem autorização, limites, recuperação, revogação e independência de siege. O ambiente Windows gerenciado pode impedir a criação do Durable Object temporário. Use um ambiente local descartável com o runtime de testes compatível para repetir essa etapa.

A instalação completa e a desinstalação do setup sobre um perfil limpo são cobertas pelo procedimento do pipeline Windows. Os testes locais usaram um diretório de dados isolado para o smoke do payload e diretórios descartáveis para os cenários de falha do helper.
