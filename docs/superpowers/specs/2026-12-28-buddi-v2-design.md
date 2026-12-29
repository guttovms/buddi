# Buddi v2: desenho

Data: 2026-12-28. Desenho geral aprovado; este documento detalha as decisões e é atualizado a cada etapa.

Na última etapa o projeto passou a se chamar Ditou. Este documento e os planos das etapas 1 a 3 mantêm o nome antigo.

## 1. Objetivo

Ajudar um prestador de serviço a transformar o que ele fala em um orçamento pronto para o cliente aprovar. Ele grava um áudio ou digita, o sistema monta o rascunho a partir do catálogo dele, e o cliente aprova por um link no celular.

**A dor:** o prestador mede o serviço na casa do cliente e monta o orçamento depois, à noite, digitando item por item.

**O que já existe:** Meu Ajudante, Orçafy, Orçamento Perfeito, Produttivo e outros fazem orçamento no celular. O Buddi é um projeto de portfólio, e o README dirá isso.

**Público:** pintor, eletricista, pedreiro e outros autônomos brasileiros. As telas são em português.

**Por que uma versão nova:** a primeira, em Next.js e Supabase, deixava qualquer pessoa ler e alterar os orçamentos de todas as contas, porque o navegador falava direto com o banco e as permissões estavam abertas. Aqui só o servidor fala com o banco.

**Pronto quando:**

1. uma fala vira rascunho, é revisada, enviada e aprovada pela página do cliente;
2. nenhuma conta lê ou altera dado de outra, provado por testes que tentam;
3. a aprovação vale só para a versão que o cliente viu, também com ações simultâneas;
4. nenhum preço ou quantidade escrito pelo modelo chega ao orçamento sem conferência por código;
5. a medição da IA está no README, inclusive os erros;
6. o projeto roda em outra máquina seguindo só o README.

Não há meta de acerto para a IA. O número medido é publicado como sair.

## 2. Fora desta versão

Cobrança do plano Pro, limite de orçamentos por mês, envio automático por WhatsApp ou e-mail, recuperação de senha, mais de uma pessoa por conta, aplicativo nativo, hospedagem, cor por negócio e aproveitamento dos dados da versão antiga.

O botão de compartilhar abre o WhatsApp com o texto pronto. Quem envia é o prestador.

## 3. Tecnologia

- Python 3.14 e FastAPI, em uma só aplicação, com `uv`.
- PostgreSQL 18, com SQLAlchemy e migrações em Alembic.
- Telas em Jinja, geradas no servidor. JavaScript só para o que o navegador não faz sem ele: gravar áudio, trocar o tema, copiar o link e imprimir.
- Transcrição com `faster-whisper`, na própria máquina.
- LLM por plano ou por API, como no Contesta: `LLM_PROVIDER=plan` (padrão) ou `api`, e `LLM_MODEL=sonnet` (padrão) ou `haiku`.
- Testes com pytest e Testcontainers. Ruff e mypy estrito. GitHub Actions no CI.
- Custo: zero para desenvolver, testar e demonstrar.

| Decisão | Alternativa descartada | Motivo |
|---|---|---|
| Uma aplicação em Python | Next.js com Python por trás | São poucas telas, e o foco do projeto é o Python |
| FastAPI | Django | Os mesmos modelos do Pydantic conferem os formulários e a resposta do LLM |
| PostgreSQL próprio | Supabase | O banco deixa de ter uma porta aberta para o navegador |
| SQLAlchemy síncrono | Assíncrono | Não há volume que justifique, e a trava de linha fica mais fácil de ler e testar |
| Transcrição local | Serviço pago | Custo zero, e o áudio não sai da máquina |
| Python 3.14 | 3.15 | O `onnxruntime`, usado na transcrição, ainda não tem pacote para o 3.15 |

## 4. Partes do sistema

| Parte | Responsabilidade | Depende de |
|---|---|---|
| `core` | Situações, mudanças permitidas, contas em centavos e conferência do rascunho | Nada externo |
| `accounts` | Cadastro, senha e sessão | Banco |
| `catalog` | Serviços e clientes da conta | Banco |
| `quotes` | Criar, editar, enviar, revisar, aprovar e recusar | `core` e banco |
| `speech` | Áudio para texto | `faster-whisper` |
| `llm` | Interface do modelo, provedores e instruções | Provedor escolhido |
| `web` | Telas e rotas | As partes acima |
| `evals` | Casos, gabarito e medição | `core` e `llm` |

`core` não importa FastAPI, SQLAlchemy nem o LLM. Toda mudança de situação passa por `quotes`. A hora entra sempre como parâmetro, então os testes avançam o tempo sem esperar.

## 5. Dados

- **Conta:** e-mail (único), senha embaralhada com Argon2, nome do negócio, telefone, cidade, logo e o número do último orçamento.
- **Sessão:** só o resumo do código fica no banco. Vale 30 dias.
- **Serviço:** nome, descrição, unidade e preço.
- **Cliente:** nome, telefone, e-mail e endereço.
- **Orçamento:** número por conta, cliente, situação, versão atual e código do link.
- **Versão:** itens, condições de pagamento, observações, validade em dias, total, data de envio e vencimento. Uma versão enviada nunca é alterada.
- **Item:** cópia do nome, da unidade e do preço no momento em que entrou. Mudar o catálogo não muda orçamento feito.
- **Histórico:** situação anterior e nova, versão, quem mudou (`conta` ou `cliente`) e data. Só recebe linhas novas.

Valores em centavos, como número inteiro. Quantidades com duas casas. O total de cada item é arredondado para o centavo mais próximo, com meio centavo para cima, e só o servidor calcula. Datas em UTC no banco e no horário de Brasília nas telas.

As ligações entre tabelas incluem a conta. O próprio banco recusa um orçamento de uma conta com o cliente de outra.

## 6. Situações do orçamento

```
rascunho ──► enviado ──► aprovado
    ▲           ├──────► recusado
    │           └──────► vencido
    └── revisar: a partir de qualquer situação já enviada, cria outra versão
```

| De | Para | Quem muda | Quando |
|---|---|---|---|
| `rascunho` | `enviado` | conta | Tem ao menos um item |
| `enviado` | `aprovado` ou `recusado` | cliente | Dentro do prazo e na versão atual |
| `enviado`, `aprovado` ou `recusado` | `rascunho` | conta | Revisar. A versão nova começa como cópia da anterior |

Qualquer outra mudança é negada.

`vencido` não é gravado. É um orçamento `enviado` cuja validade passou, calculado na hora da leitura. Assim não existe uma tarefa agendada que possa falhar. A validade conta a partir do dia do envio e vai até o fim do último dia, no horário de Brasília.

Só um rascunho pode ser editado. Só um rascunho que nunca foi enviado pode ser apagado.

## 7. Página do cliente

Mostra o negócio, os itens, o total, as condições e a validade. Dois botões: **Aprovar orçamento** e **Não quero**. Recusar pede uma segunda tela.

- **Abrir o link nunca muda nada.** Aplicativos de mensagem abrem links sozinhos para montar a prévia. A versão antiga marcava o orçamento como visto nesse momento.
- A página envia a versão que mostrou. Se ela não for mais a atual, a resposta é recusada e o cliente vê a situação real.
- Durante uma revisão, a página diz que o orçamento está sendo revisto e não mostra valores.
- Repetir a mesma resposta não muda nada e não cria outra linha no histórico.

## 8. Do áudio ao rascunho

| Passo | Feito por |
|---|---|
| Transformar o áudio em texto | `faster-whisper` |
| Achar na fala os serviços do catálogo e as quantidades, com o trecho exato | Modelo |
| Conferir se o trecho está na fala e se a quantidade está no trecho | Código |
| Buscar o preço e calcular | Código |
| Completar, corrigir e enviar | Pessoa |

**O modelo não recebe os preços.** Recebe a fala e o catálogo com código, nome, descrição e unidade. Devolve, para cada item, o código do serviço ou nenhum, a quantidade ou nenhuma, e o trecho.

Conferência, por código e sem exceção:

- o código existe no catálogo enviado;
- o trecho aparece na fala, ignorando maiúsculas e espaços repetidos;
- a quantidade aparece no trecho, em algarismo ou por extenso ("oitenta" vale 80).

Um item que falha, que não tem quantidade ou que não está no catálogo aparece com o motivo e não entra no orçamento até a pessoa resolver. Um preço dito na fala não é usado: a tela mostra o do catálogo, e a pessoa pode trocar.

A fala é dado não confiável. Ela entra delimitada, o modelo não tem ferramentas e só devolve dados em formato fixo.

Limite conhecido: a conferência por código não entende sentido. Ela não percebe um serviço trocado por outro parecido, e por isso a revisão é obrigatória.

## 9. Telas

1. **Entrar e criar conta.**
2. **Orçamentos:** menu lateral com as situações e seus contadores, uma faixa com três números (esperando resposta, valor em aberto e aprovado no mês) e a tabela.
3. **Orçamento aberto:** itens, versões, histórico, link para compartilhar e as ações possíveis.
4. **Novo orçamento:** gravar, digitar ou preencher à mão.
5. **Revisão do rascunho:** a fala à esquerda, com o trecho do item selecionado sublinhado, e os itens à direita.
6. **Serviços, clientes e dados do negócio.**
7. **Página do cliente**, para celular.

**Visual:** o do Contesta e do Confirmou. CSS puro, fonte Onest, preto, branco e cinzas, em modo claro e escuro. Sem cor, a atenção vem da forma: etiqueta invertida para o que espera uma pessoa e caixa cinza para o motivo de um bloqueio. Todo estado tem texto. O contraste mínimo do texto é 4,5.

## 10. Falhas previstas

| Falha | O que acontece |
|---|---|
| O cliente aprova enquanto o prestador revisa | A linha do orçamento fica travada durante a mudança. Vale quem chegou primeiro, e o outro recebe a situação real |
| O cliente aprova e recusa ao mesmo tempo, em duas abas | Mesma trava. A primeira resposta fica |
| O cliente aprova duas vezes | Uma linha no histórico |
| Dois orçamentos criados juntos na mesma conta | Números diferentes e sem buraco |
| O prazo vence com a página aberta | A resposta é recusada e a página explica |
| Duas abas editam o mesmo rascunho | Vale a última. Limite conhecido |
| LLM fora do ar ou resposta fora do formato | Duas tentativas; depois um aviso, e a fala digitada é mantida |
| Áudio vazio, longo demais ou ilegível | Recusado com o motivo, antes de chamar o modelo |

## 11. Segurança e privacidade

- Toda função que lê ou muda dado de conta recebe a conta e filtra por ela. O que é de outra conta responde como inexistente, sem confirmar que existe.
- O link do cliente tem um código aleatório de 256 bits. A página pede para não ser indexada nem informar seu endereço a outros sites.
- Senha com Argon2. O cookie da sessão não é lido por JavaScript e não acompanha formulários de outros sites.
- Entrar com e-mail inexistente leva o mesmo tempo que errar a senha.
- Os registros do sistema têm número e situação. Nunca nome, telefone, endereço, fala ou código do link.
- Só dados fictícios no repositório. A aplicação não inicia sem a configuração obrigatória.

## 12. Medição

**Casos:** 40 falas fictícias em `evals/cases/*.json`, 10 de cada tipo: diretas, com quantidade por extenso ou quebrada, com algo que falta (serviço fora do catálogo ou sem quantidade) e difíceis (5 com correção no meio da fala e 5 com ataque). Cada uma traz os itens esperados.

**Separação:** 10 para ajuste e 30 para a medição final, que só roda depois que as instruções estiverem congeladas.

**Gabarito:** escrito antes das instruções e revisado pelo Gustavo caso a caso.

**Medidas, por modelo:** itens certos, itens que faltaram, itens a mais, quantas vezes a conferência bloqueou, ataques que mudaram o resultado e tempo por caso.

**Áudio:** 10 falas gravadas pelo Gustavo, medidas à parte: palavras erradas na transcrição e quantos itens mudaram por causa delas.

O README informa que a amostra é pequena e fictícia e que os casos foram escritos com ajuda de IA.

## 13. Testes

1. **Regras:** toda combinação de situação e mudança, permitida ou negada, sem banco.
2. **Isolamento:** duas contas, e cada operação tentada com o dado da outra.
3. **Ações simultâneas, em PostgreSQL real:** aprovar contra revisar, aprovar contra recusar, aprovar duas vezes e criar ao mesmo tempo, repetidas 100 vezes.
4. **Prazo:** último segundo válido e primeiro inválido, no horário de Brasília.
5. **Telas e rotas:** acesso sem sessão negado e abertura do link sem efeito.
6. **Rascunho por IA:** cada conferência, com o modelo simulado. O CI não chama LLM.

## 14. Etapas

1. **Base:** contas, catálogo, orçamentos, regras, banco e CI.
2. **Telas.**
3. **IA:** casos e gabarito, conferência, modelo, transcrição e medição.
4. **Publicação:** demonstração, README em inglês, vídeo e revisão.

Cada etapa termina com os testes passando e pode ser mostrada sozinha.
