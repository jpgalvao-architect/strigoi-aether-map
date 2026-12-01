# Interoperabilidade e evidências de chefes

## Referências públicas em 30 de novembro de 2026

| Referência | O que a fonte sustenta | Uso no BIE |
| --- | --- | --- |
| AionCore Meter 1.34.2 | Apresenta HP, tempo estimado de derrota e prazos. O changelog descreve marcadores de mecânica por HP, avisos antecipados, sinais ligados a falas, seleção do chefe e níveis de validação de mecânicas. O repositório de distribuição mantém instaladores e traduções. [Site e changelog](https://aioncore.app/whats-new) · [Repositório de atualização](https://github.com/filvoch/AionCoreUpdate) |
| Daevas Power Suite 2.0 | Documenta captura Npcap, estatísticas por alvo, alertas de cast por voz e compatibilidade anunciada com o Global. O README e os metadados do projeto identificam a licença MIT para o código. [Repositório](https://github.com/SkeeveAN/Aion-DPS-Meter) |
| A2Tools DPS Meter 2.1.5 | Documenta seleção de alvos, histórico, overlay passivo e uma correção específica para troca de servidor via ExitLag. O repositório declara GPL-3.0. [Código e licença](https://github.com/taengu/A2Tools-DPS-Meter) · [Releases](https://github.com/taengu/A2Tools-DPS-Meter/releases) |
| Deadly Boss Mods | Usa avisos por habilidade, filtros de função e recuperação de timers a partir de participantes em WoW. [Repositório](https://github.com/DeadlyBossMods/DeadlyBossMods) |

As referências orientaram a apresentação, a distinção entre sinais e regras e o desenho do replay. O BIE usa o parser que já integra o Azphelumbra e implementa seu próprio estado, catálogo e projeção. O comportamento de cada aplicativo de terceiros vem de sua documentação pública. A origem interna de um aviso específico e seu tempo de antecedência em um pull de Ludra continuam indeterminados.

Uma futura incorporação de código MIT requer preservar os avisos de copyright e licença. A compatibilidade de qualquer código GPL exige conferir a variante exata, distribuir código-fonte correspondente e preservar avisos e obrigações da licença. O BIE usa as quatro referências como documentação e mantém a implementação própria.

## Parser existente e evidência de captura

| Sinal | Comportamento atual |
| --- | --- |
| `NpcSeenEvent` | Ancora identidade com código da espécie observado e HP máximo quando o spawn traz esse campo. |
| `NpcHpEvent` de `RemainHp` | Atualiza HP absoluto de um NPC. O helper exige o campo completo de 64 bits. A porcentagem depende de máximo observado para a mesma entidade. |
| `NpcHpEvent` de `HpMp` | O registro pode pertencer a jogadores. O BIE aplica o snapshot somente para NPCs identificados. |
| `CastEvent` | Descreve o anúncio com variante bruta de habilidade. A associação a uma mecânica usa o catálogo e requer observação validada. |
| `BattleStateEvent`, `BossTimeLimitEvent` | Sinais já decodificados pelo código vendorizado. Seu mapeamento e cobertura em SA continuam experimentais. O prazo é mostrado com o significado do evento. |
| `ZoneChangedEvent`, `InstanceTimerEvent`, `DeathEvent` | Delimitam mapa, nova entrada e fim observado da entidade. O estado é descartado em desconexão e fica parcial em caso de lacuna. |

A versão anterior consumia apenas parte desses eventos no bridge. O helper v1 passa a encaminhar HP, engajamento e limite de chefe de forma aditiva. O autoteste offline usa registros sintéticos para exercitar HP de 64 bits, rejeição por truncamento e o allowlist. O diagnóstico do capturador não grava pacotes.

O capturador existente reavalia os endpoints IPv4 do cliente e pode escolher o adaptador Npcap de loopback quando o fluxo passa por ele. Para ExitLag, valide login, primeiro combate e transições entre instância e Abyss com o roteamento em uso. A homologação local confirmou a disponibilidade da biblioteca Npcap. O diagnóstico ficou em **WaitingForGame** e observou zero eventos nesta estação. Cobertura de HP, casts, adaptador e antecedência no Global SA depende de uma sessão real.

## Eternal Ludra

A versão Global revisou Abyssal Forge: Ludra em novembro. O patch oficial de 11 de novembro confirmou ajustes aos modos Normal e Hard. Os guias de comunidade descrevem a variante Easy e divergências de limiar, em especial para o segundo tabuleiro. [Patch oficial](https://lounge.plaync.com/feed/87302?country=US&locale=en-US) · [Guia Aion 2 Maps](https://aion2maps.com/guides/ludra/) · [Guia Aion 2 Companion](https://aion2.grimvane.app/companion/bosses/eternal-ludra/)

| Mecânica | Nível de evidência local | Lacuna para habilitar alertas |
| --- | --- | --- |
| Primeiro tabuleiro de Ludra | Documentada | ID de espécie e mapa, dificuldade e evento correlacionado de aviso, cast ou fase |
| Segundo tabuleiro e anéis | Documentada | Mesmos IDs e aferição dos intervalos de HP por modo em vários pulls |
| Círculos por cor e vínculos | Documentada | Evidência temporal do vínculo, código observado e janela de antecedência no Global SA |
| Escudo, invulnerabilidade e fúria | A confirmar para a captura | Fonte numérica ou evento de estado e duração, confirmação de que o prazo indica fúria quando aplicável |

Os guias relatam valores diferentes de HP por modo. O catálogo v1 deixa a vida máxima a cargo do jogo, omite IDs, limiares e temporizadores que ainda precisam de prova e disponibiliza Ludra como perfil manual. Use os dados do Replay Lab para verificar o motor em paralelo à coleta da evidência de campo.

## Dependências e termos

| Componente | Licença ou distribuição |
| --- | --- |
| Azphelumbra e BIE | GPL-3.0-only. Código-fonte correspondente e avisos acompanham o payload. |
| Parser passivo vendorizado | GPL-3.0, origem e revisão em `native/combat/vendor/NOTICE.md`. |
| SharpPcap, PacketDotNet e K4os LZ4 | MIT, MPL-2.0 e MIT respectivamente. Avisos existentes em `app/assets/combat/notices`. |
| Runtime .NET | MIT, avisos do runtime e componentes de terceiros no diretório de notices existente. |
| Npcap | Componente externo. A edição gratuita restringe redistribuição e volume de instalações. [Licenciamento oficial](https://npcap.com/) |
| PySide6 e Qt | Mesma dependência PySide6 6.12 e avisos da base LGPL/GPL. O BIE usa o plugin de voz Qt TextToSpeech quando disponível no Windows. O som original do BIE usa a biblioteca padrão do Python. |
| Cloudflare Workers, Durable Objects e NSIS | Infraestrutura de Live Sync e instalador existentes. Nenhuma conta ou dependência de serviço é exigida para o motor local. |

A política do AION 2 Global restringe ferramentas que interfiram no jogo ou deem vantagem injusta. A arquitetura passiva preserva a integridade do cliente. A permissão de uso depende dos termos e da interpretação da NCSOFT. Consulte os termos da conta antes da homologação em combate. [Política do AION 2 Global](https://help.plaync.com/faq/aion2global?faqNo=7164)
