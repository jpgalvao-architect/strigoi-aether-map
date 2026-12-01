# Inteligência de chefes

## Homologação local

1. Abra **Chefes** na barra lateral, logo abaixo de **Combate**, e marque **Habilitar inteligência de chefes experimental**. Em **Configurações**, o botão **Abrir Chefes** leva à mesma tela. Na beta.20 publicada, os controles ficam em **Configurações → Inteligência de chefes**.
2. No **Replay Lab de chefes**, use **Carregar demonstração sintética** e **Reproduzir**. O Golem de treino ilustra uma fase por HP, um aviso temporal, uma previsão estimada, a confirmação por habilidade e a derrota. A linha do tempo é navegável e identifica a origem sintética.
3. Em combate real, habilite **Captura passiva de chefes**. O helper compartilhado verifica a disponibilidade do Npcap. O overlay funciona por cima do jogo em janela sem bordas.
4. Um catálogo com vínculo validado seleciona o chefe automaticamente quando o contexto é inequívoco. Para um NPC ainda sem vínculo, escolha a entidade observada em **Alvo monitorado** e clique em **Acompanhar alvo**. Use **Catálogo para o alvo manual** para associar Ludra quando você confirmar o alvo no jogo.
5. Use **Editar posição e tamanho do overlay** para arrastar o painel e redimensioná-lo pela alça. Desmarque para voltar ao modo que deixa os cliques passar. A escala, a opacidade e o modo compacto têm controles próprios.
6. Configure antecedência, categoria, função, instruções e exclusões por ID. O som e a voz são opt-in. O TTS usa uma voz disponível no sistema. Use o modo detalhado para ver tempo de combate, estimativa de derrota e prazo observado.

O módulo fica desligado na instalação. Captura, som, voz, gravação, diagnóstico e Live Sync também exigem ativação nas preferências. Replay e recepção de um caller podem ser usados com a captura de chefes desligada.

## Arquitetura

```mermaid
flowchart TD
    C["Captura Npcap existente"] --> H["Helper C# e parser"]
    H --> F["GameFeedService · NDJSON"]
    F --> N["Observações numéricas"]
    N --> E["Estado do encontro"]
    J["Catálogo JSON"] --> E
    E --> P["Predições e projeção Qt"]
    E --> R["Gravação anônima"]
    R --> L["Replay Lab"]
    L --> E
    P --> O["Overlay e alertas"]
    P --> S["Live Sync opcional"]
    S --> D["Durable Object da sala"]
```

O helper .NET filtra a conexão do jogo e publica envelopes v1 pelo stdout. O processo Qt usa `QProcess`, a validação e a drenagem em lotes do feed compartilhado. O adaptador do BIE consome observações numéricas e limita a projeção visual a 8 Hz. Qt entrega mudanças e alertas via sinais, de forma compatível com os outros módulos.

O motor usa relógio monotônico. A identidade combina o contexto do mapa ou da instância, o identificador da entidade e sua vida no feed. IDs reaproveitados, desconexões e transições descartam estados incompatíveis. Quando dados faltam, o painel pode exibir HP absoluto, aguardar outro snapshot ou indicar leitura parcial. A estimativa de derrota usa mediana das taxas de queda de HP em até 15 s, quatro amostras e pelo menos 3 s de janela. Cura, alteração do HP máximo, escudo observado e invulnerabilidade invalidam a janela.

| Indicação | Evidência |
| --- | --- |
| Confirmada | Sinal de habilidade recebido que corresponde a uma mecânica observada ou validada no catálogo |
| Prevista | Regra validada com âncoras atuais e dados suficientes |
| Estimada | Projeção por tendência de HP ou estado parcial |
| Desconhecida | Sinal ou regra insuficiente |

Um anúncio de habilidade confirma a observação do sinal mapeado. A hora do efeito, duração da animação e cancelamento só têm a precisão que as observações de origem permitem. Um prazo do chefe vindo do helper aparece como **Limite do chefe**.

### Decisões

| ADR | Decisão e consequência |
| --- | --- |
| 1 | Compartilhar a captura com Combate, Pets e Rotina. Cada módulo mantém seu próprio opt-in e a referência ao helper enquanto estiver em uso. |
| 2 | Manter um catálogo puramente declarativo com validação estrita e evidências. Documentação de guia fica disponível para associação manual e evolução do catálogo. |
| 3 | Gravar observações do encontro em memória após consentimento e exportar somente por ação explícita. Cada gravação preserva um alvo sob o identificador anônimo 1. |
| 4 | Publicar snapshots opt-in por dois endpoints versionados da mesma sala de Live Sync. As revisões e a publicação de siege seguem seu contrato v1. |
| 5 | Empacotar com PyInstaller e o fluxo NSIS transacional existente. O Npcap continua externo e o setup interativo mantém as verificações de integridade do fornecedor para seu download opcional. |

## Gravar e conferir um encontro

1. Habilite **Permitir gravação local de encontros** e selecione o alvo acompanhado. Comece o registro antes do pull para observar o início.
2. Registre a dificuldade, o patch, a região e o instante das mecânicas em vídeo ou em notas próprias, com anuência dos participantes quando necessário. Anote também a hora em que cada aviso apareceu no jogo.
3. Use **Exportar gravação anônima**. O arquivo contém observações relativas e marcadores de fase, previsões, confirmações e cancelamentos. O BIE mantém uma sessão focal em memória e retém a última ao terminar. O limite do importador é 2 MiB.
4. Reabra o arquivo no Replay Lab. Controle a posição ou altere a velocidade. A comparação lista a quantidade e o desvio médio entre previsões gravadas e as respectivas confirmações. Carregue uma revisão do catálogo para recalcular o estado do replay.
5. Exporte gravações sintéticas com o indicador de origem preservado. Para promover uma regra a validada, mantenha evidências reproduzíveis de vários pulls na mesma dificuldade e versão, inclusive interrupções e mecânicas que não ocorreram.

## Adicionar chefes

- Use `app/data/boss_catalog.json` como modelo v1. O `Catalog.model_json_schema()` produz o schema consumível por editores.
- Use IDs estáveis para encontro, fases e mecânicas. Informe o nome em `pt_BR`, `en_US` e `es-419`. Registre instância, dificuldade, versões e evidências. Adicione `npc_codes` com o ID de espécie observado e `map_ids` quando o contexto de instância estiver comprovado.
- Declare condições em `conditions`. A lista exige todas as condições. Tipos aceitos são `hp_threshold`, `phase`, `event`, `skill`, `after_engage` e `after_mechanic`. Use `confirm_skills` para associar o sinal de confirmação. As categorias são `info`, `warning` e `critical`.
- Para rever a sintaxe de gatilhos, consulte `app/data/boss_demo_catalog.json`. Os IDs desse arquivo pertencem à demonstração offline.
- **Carregar catálogo de chefes JSON** aplica o catálogo a esta sessão e mantém o anterior se a validação falhar. Para carregá-lo ao abrir o app, coloque-o como `boss-catalog.json` na pasta de dados exibida em Configurações. Um catálogo local pode substituir entradas pelos mesmos IDs.

## Live Sync

O host cria a sala normal no **Siege Command → Live Sync**. Host e participantes habilitam **Live Sync de chefes**. A recepção de chefes usa a sala existente e uma assinatura WSS própria. A tela prefere seu alvo local quando ele está disponível. A publicação de chefes é automática durante o acompanhamento do host e independente do botão que publica o preset de siege.

O Worker da sala precisa incluir `/boss` e `/boss-watch`. Somente a chave publicadora pode enviar estados. O Durable Object conserva um snapshot de até 2 KiB e só entrega seu conteúdo com até 8 s de idade. Cada sala tem até 64 assinaturas de chefes. O publicador manda uma atualização a cada 2,2 s no máximo e o servidor limita a uma por 1,5 s. A idade informada pelo servidor e uma correção limitada de trânsito ajustam o contador do participante. Ausência de atualizações faz o snapshot expirar localmente. O vínculo de catálogo do caller e do participante deve apontar para a mesma versão para exibir os nomes das mecânicas.

O build de homologação usa o backend local para verificação. Salas já implantadas precisam receber a atualização do Worker para oferecer os endpoints de chefes.

## Dados e privacidade

Somente observação passiva e processamento local alimentam a captura. O BIE conserva código do NPC, HP, habilidades e contexto numérico. A gravação omite nomes, credenciais, alvos humanos e payloads de rede. Live Sync transmite apenas o snapshot estruturado mediante opt-in.

Consulte o [relatório de interoperabilidade e evidências](BOSS_INTELLIGENCE_EVIDENCE.md) e o [relatório de homologação](BOSS_INTELLIGENCE_VALIDATION.md).
