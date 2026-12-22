---
name: app-releases
description: Confere se algum app publicado no reinoeterno.online (MeshSync, MdBible, MdPrayer, KidsHabits, Promised Land) tem versão nova — instalador gerado no build do projeto ou versão no CHANGELOG à frente do site — e publica no vault - copia o instalador, troca o link de download, atualiza `platforms`/`version` (que geram o <app>-version.txt), escreve as novidades e reconstrói o site. Use quando o usuário disser que atualizou um binário ou lançou uma versão, ou pedir para checar/atualizar as versões, os downloads ou o version.txt dos apps.
---

# Publicar versões novas dos apps

O site lê tudo da **nota de downloads** de cada app no vault (`Life Vault/90. Assets/reinoeterno.online/<App> - Downloads.md`):

- `platforms:` no frontmatter (plataforma → versão, entre aspas) vira `dist/90._assets/reinoeterno.online/<app>-version.txt`, uma linha `plataforma=versão`. **Os apps de desktop leem esse arquivo para avisar de atualização** (o MeshSync, desde a 1.21.0), então ele precisa bater com o instalador publicado.
- `version:` é a versão mais recente entre as plataformas (aparece na home e no botão do app).
- Os embeds `![[90. Assets/reinoeterno.online/<arquivo>|<Plataforma> (.ext, versão X)]]` dentro de `<div class="downloads">` são os botões de download; o build copia o arquivo para `dist/`.
- `### x.y.z — dd/mm/aaaa` sob `## Novidades` são as notas de versão, em português, para o usuário.

`apps.json` (nesta pasta) diz, para cada app, onde está o projeto, qual é a nota e onde o build deixa cada instalador. `scripts/check_releases.py` faz a conferência e as edições mecânicas.

## Passos

1. **Conferir** (não muda nada):
   ```bash
   python .claude/skills/app-releases/scripts/check_releases.py
   ```
   Para cada app, mostra:
   - `instalador novo` — o build tem um instalador mais novo que o publicado numa plataforma que o site já oferece.
   - `plataforma fora do site` — existe instalador de uma plataforma que o site ainda não oferece (ex.: Windows do MdBible). **Não publique sem o usuário pedir**: oferecer uma plataforma nova é decisão dele.
   - `loja/web atrás do CHANGELOG` — o projeto está numa versão à frente do que o site diz para Android/web. Não há arquivo para conferir: só atualize se o usuário confirmar que a versão saiu na loja (ou foi publicada na web).
   - `novidades faltando` — a nota não tem `### ` da versão mais recente publicada.
   - `instaladores no vault sem link` — arquivos antigos que nenhuma nota usa.

   Se nada aparecer, diga que está tudo em dia e pare.

2. **Aplicar** os instaladores novos (e só o que o usuário pediu além disso):
   ```bash
   python .claude/skills/app-releases/scripts/check_releases.py --apply [APP ...]
   python .claude/skills/app-releases/scripts/check_releases.py --apply --add mdbible:windows       # plataforma nova, se pedida
   python .claude/skills/app-releases/scripts/check_releases.py --set meshsync:android=1.21.0       # loja confirmada pelo usuário
   ```
   O script copia o instalador para o vault, troca o embed da plataforma (ou cria um no fim de `<div class="downloads">`), atualiza `platforms:` e `version:`. Instalador gerado em outra máquina (o `.dmg` do Mac): copie o arquivo para a pasta do build indicada no `apps.json` ou direto no vault e edite o embed e `platforms:` à mão.

   O MdBible numera o instalador com a versão maior somada de 1 (`MdBible-2.14.0.exe` é o app 1.14.0) — `installerMajorOffset` no `apps.json` já corrige isso no rótulo e em `platforms`.

3. **Texto da nota** (à mão, em português):
   - Acrescente as `### x.y.z — dd/mm/aaaa` que faltam no topo de `## Novidades`, tiradas do `CHANGELOG.md` do projeto: só o que o usuário percebe, sem detalhes de build, testes ou código; uma linha por mudança, com o nome do recurso em negrito. Siga o estilo das entradas que já estão lá.
   - Atualize a frase "Versão mais recente/atual: **X**, de dd/mm/aaaa" e, se as plataformas ficarem em versões diferentes, diga qual ficou atrás (ex.: "no Android, 1.20.0").
   - Se publicou uma plataforma nova, tire do texto qualquer frase dizendo que ela não está disponível (o Promised Land tem uma assim na 1.2.0).

4. **Instaladores antigos**: o script nunca apaga. Liste os `instaladores no vault sem link` e **pergunte antes de apagar** do vault e do `dist/` (o `dist/` é versionado; um `.msi` tem ~85 MB). O usuário costuma aceitar.

5. **Reconstruir o site.** `npx @11ty/eleventy` é o comando do projeto, mas nesta máquina o atalho `../obsidian` não abre para o Node (EACCES). Se falhar assim, rode com uma configuração temporária apontando para o vault e apague-a em seguida:
   ```bash
   sed 's#\.\./obsidian/#../Life Vault/#g' .eleventy.js > .eleventy.tmpbuild.js
   node node_modules/@11ty/eleventy/cmd.cjs --config=.eleventy.tmpbuild.js
   rm .eleventy.tmpbuild.js
   ```
   Se o build parar por frontmatter inválido em alguma nota que não é sua (já aconteceu em `12. Prayer/items/`), não conserte a nota: acrescente na cópia temporária um `eleventyConfig.ignores.add("../Life Vault/<pasta>/**");` e avise o usuário. Se apagou um instalador antigo, apague também a cópia em `dist/90._assets/reinoeterno.online/` (o nome lá é minúsculo).

6. **Conferir o resultado**: o log do build tem uma linha `[versions] …<app>-version.txt: …` por app; leia o arquivo em `dist/` e, com o servidor do Browser pane (`.claude/launch.json`), abra a página de downloads e confira que o botão aponta para o arquivo novo e que ele responde 200.

7. **Fechar**: não faça commit (regra do `CLAUDE.md`). Diga o que mudou por app — versão de cada plataforma antes → depois, arquivo copiado, novidades escritas — e sugira uma mensagem de commit.

## Acrescentar um app ou plataforma

Inclua o app em `apps.json` (repo, nota, `installers` com `label` e `globs` relativos ao repo, `stores` para as plataformas sem arquivo) e garanta que a nota de downloads tem `downloadsOf`, `platforms` e um `<div class="downloads">`.
