# Instalação do Azphelumbra

Execute `StrigoiAetherMap-Setup-0.10.0-beta.20.exe`. Escolha português do
Brasil, inglês dos EUA ou espanhol. A tela de termos exige marcar o aceite.
A caixa começa desmarcada. Sem aceite, não é possível avançar para instalar.
Os termos gerais vêm primeiro, seguidos da descrição técnica e, na seção 5,
das condições sobre decisões da operadora e sanções na conta.

A instalação do aplicativo é por usuário, com aplicativo em
`%LOCALAPPDATA%\Programs\StrigoiAetherMap`, atalho no menu Iniciar e atalho
opcional na área de trabalho. O instalador inclui os textos de licença e
o ZIP do código-fonte correspondente. Não instala Python globalmente e
não altera o diretório do AION 2. Feche o Strigoi antes de atualizar.

O componente Npcap é verificado no mesmo fluxo. Se faltar, o Setup baixa
diretamente de npcap.com a versão 1.89, confere SHA-256 e assinatura válida
de Nmap Software LLC e abre o assistente oficial. O assistente do driver
pode pedir permissão de administrador; seus termos são aceitos nele próprio.
Uma instalação existente é aproveitada. A cópia do Npcap não é embutida ou
redistribuída. Ao cancelar/falhar, o Setup informa que o medidor depende
desse componente; Atlas, agenda e Sonar continuam disponíveis.

Na configuração atual, o hash esperado do download é
`8aed85e900d783d1308506e919587d3e540451947af8a82f2d04f819e44305cc`.
Versões futuras exigem nova revisão de URL, assinatura e hash antes do build.
O download tem limite de tamanho e tempo; o temporário próprio é removido.
`installer/install-npcap.ps1 -VerifyOnly` testa download e assinatura sem
instalar o driver. `-CheckOnly` consulta disponibilidade sem capturar.

A versão dos termos, hash dos três textos e idioma do instalador ficam
no registro HKCU, sob `Software\StrigoiAetherMap`. Não são enviados a um
servidor. O idioma inicial é lido de `installation.json` no diretório de dados.
Uma preferência de idioma já salva pelo usuário tem prioridade.
**Configurações → Idioma do aplicativo** troca a interface imediatamente;
a região SA e o fuso da agenda permanecem inalterados.

Remova o aplicativo em Aplicativos instalados do Windows ou pelo atalho
Uninstall. O desinstalador remove somente os arquivos registrados no build,
preservando arquivos desconhecidos e `%LOCALAPPDATA%\StrigoiAetherMap`
(preferências, atlas local, visitas e logs). Não usa exclusão recursiva
indiscriminada de uma pasta escolhida pelo usuário.

O executável é uma distribuição local sem assinatura de editor. Os hashes
da entrega ficam em `SHA256SUMS.txt`. O instalador precisa de Windows x64;
o Sonar exige as APIs de áudio documentadas em `SONAR.md`.

## Reconstrução

1. Reconstrua o aplicativo com o ambiente e scripts do README.
2. Prepare a pasta portátil completa: docs, avisos, LICENSE,
   LICENSE-NOTICE.md e `source/strigoi-aether-map-source.zip`.
3. Use Windows x64 com .NET Framework 4.8 e NSIS Unicode 3.12 ou compatível. Execute:

```powershell
.\scripts\build-installer.ps1 -Payload 'C:\build\StrigoiAetherMap' -Python '.\.venv\Scripts\python.exe'
```

`prepare-installer.py` gera os RTFs nos três idiomas, o hash dos termos, a lista
exata de remoção e o ZIP com SHA-256 por arquivo. O build exige as DLLs do Qt
do runtime do Windows, incluindo `Qt6OpenGL.dll` e `Qt6WebSockets.dll`, e o
plugin `qwindows.dll`. O compilador C# do .NET Framework gera
`InstallPayload.exe`, embutido pelo script do NSIS.
Os termos originais estão em `app/assets/legal/`. Nenhuma biblioteca ou arquivo
do jogo participa da montagem.

Instalação silenciosa exige `/S /ACCEPTTERMS` e aceita `/LANG=pt_BR`,
`/LANG=en_US` ou `/LANG=es-419`. Sem o parâmetro de aceite, termina com código 2 sem instalar.
O operador deve ler os termos antes de autorizar esse modo.
O modo silencioso não instala Npcap nem abre seu assistente. Para obter o
componente no fluxo integrado, use a instalação interativa. Instalação
silenciosa de Npcap exige condições OEM próprias e não foi habilitada.
`--test-build` cria um instalador isolado com chave de registro separada e
sem atalhos; não deve ser distribuído aos usuários.

## Diagnóstico e recuperação de atualização

O instalador do beta.19 extraía o runtime do PyInstaller diretamente no
destino. A mensagem **Extrair: erro ao gravar no arquivo Qt6OpenGL.dll**
identifica a gravação da DLL, após a abertura do arquivo de saída no fluxo do
NSIS. Falha ao abrir o arquivo e erro de descompressão têm mensagens próprias.
Uma DLL ocupada ainda é um cenário de atualização possível. Falta de espaço,
falha de E/S e intervenção de um filtro de armazenamento ou antivírus também
merecem investigação. A captura não identifica qual deles ocorreu naquele
computador. [Código de extração do NSIS](https://github.com/NSIS-Dev/nsis/blob/master/Source/exehead/exec.c)

O beta.20 pede o encerramento normal do app e dos overlays quando detecta
processos ativos. Extrai e verifica os arquivos em uma pasta ao lado do
destino, no mesmo volume. O instalador guarda os arquivos anteriores durante
a troca e verifica os hashes no destino antes de confirmar. Uma falha de
extração acontece antes da troca. Uma falha na troca aciona a restauração.
Se um bloqueio impedir a restauração ou houver interrupção abrupta, o diário
e os backups permitem retomá-la ao tentar novamente no mesmo destino.
Preserve a pasta `.azphelumbra-update` até concluir essa tentativa.

Preferências e dados locais ficam em `%LOCALAPPDATA%\StrigoiAetherMap`,
incluindo presets do Siege Command, pins, anéis, desenhos e conexão do Live
Sync. O arquivo `installation.json` é criado somente quando ausente.
Arquivos desconhecidos na pasta do app também são preservados. O preparo do
mapa de Lower Reshanta continua separado da troca do runtime.

O log indicado pelo instalador fica normalmente em
`%LOCALAPPDATA%\Azphelumbra\InstallerLogs` e pode ser gravado em `%TEMP%`
se o diretório de log estiver indisponível. Ele inclui etapa, arquivo,
HRESULT e código Win32 quando disponível. O NSIS valida seu próprio
executável e pode detectar corrupção antes de iniciar a interface.
Falhas de escrita no ZIP temporário dentro do NSIS podem expor somente a
etapa do erro. Compare o SHA-256 do Setup com o checksum da entrega e
consulte o histórico de proteção do computador no horário do erro.

| Saída silenciosa | Motivo |
| --- | --- |
| 4 | Falha na camada do NSIS ou ao iniciar o motor de instalação |
| 10 | App ou processo auxiliar em execução |
| 11 | Falha de integridade do conteúdo |
| 12 | Falha de sistema de arquivos ou inicialização |
| 13 | Restauração pendente, com backup preservado |
| 14 | Outra atualização no mesmo destino |

O beta pode ser gerado sem assinatura. Para distribuição assinada, use
Authenticode com certificado de assinatura de código, SHA-256 e carimbo
RFC 3161. Assine primeiro os binários próprios e o desinstalador, depois o
Setup. Verifique as assinaturas antes de gerar o checksum externo. Em caso
de detecção incorreta, encaminhe ao fornecedor do antivírus o arquivo
exato detectado, seu SHA-256, a identificação da detecção e o horário.
Produtos de segurança ainda podem bloquear um pacote assinado.
[Microsoft SignTool](https://learn.microsoft.com/en-us/windows/win32/seccrypto/using-signtool-to-sign-a-file)
· [Envio de amostras ao Microsoft Defender](https://www.microsoft.com/en-us/wdsi/filesubmission)

O workflow **Validate Windows installer** usa um runner Windows descartável
para instalar o beta, abrir o aplicativo, reinstalar e desinstalar. Também
valida a atualização a partir do instalador distribuído do beta.19,
incluindo a DLL bloqueada, a nova tentativa e a preservação dos dados por
hash. A suíte `scripts/check-installer-recovery.py` testa corrupção durante
extração, Win32 5 e 32, processo ativo e recuperação após falha ou
interrupção na troca.

## Licença e limites dos termos

O usuário escolheu GPLv3 para o código próprio. A licença integral permanece
inalterada, separada dos termos e das licenças de terceiros. Os termos não
criam restrições adicionais às permissões da GPL.

A limitação de responsabilidade é condicionada à lei aplicável, sem promessa
de isenção absoluta. Os artigos 25 e 51 do
[Código de Defesa do Consumidor](https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm)
limitam cláusulas de exoneração quando esse regime é aplicável.
O texto usa ressalva aos direitos legalmente assegurados; revisão jurídica
é indicada antes da distribuição pública.

Referências técnicas: [NSIS Modern UI 2](https://nsis.sourceforge.io/Docs/Modern%20UI%202/Readme.html),
[GPLv3 oficial](https://www.gnu.org/licenses/gpl-3.0.html).
