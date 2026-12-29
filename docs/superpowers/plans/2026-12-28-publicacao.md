# Ditou, etapa 4: publicação. Plano de implementação

**Objetivo:** quem abre o repositório entende em um minuto o que o Ditou faz, o que foi provado e o que não foi, e consegue rodar seguindo só o README.

**Documento de origem:** `docs/superpowers/specs/2026-12-28-buddi-v2-design.md`, seções 1, 11 e 14

---

## Decisões

- **Limites antes da vitrine.** Sem limite de tentativas de senha e de chamadas ao modelo, o README teria de pedir que ninguém colocasse o projeto na internet. A contagem fica no PostgreSQL, em uma operação só, para valer também com tentativas simultâneas e depois de reiniciar.
- **Senha: 10 erros por e-mail em 15 minutos.** Limite conhecido: quem sabe o e-mail de alguém pode bloquear a entrada dessa pessoa por 15 minutos. Contar por endereço de rede fica de fora, porque depende de como o projeto for hospedado.
- **Modelo: 50 rascunhos por conta e 500 no total, por dia.** São palpites. O total existe porque criar conta é livre.
- **O README segue o do Contesta e o do Confirmou:** porquê, quem faz cada passo, resultados com o que eles não mostram, limites e código.
- **Hospedagem continua fora**, como na especificação.
- **O nome muda de Buddi para Ditou**, antes do README, das imagens e do vídeo. O nome antigo não dizia nada sobre o que o projeto faz.

## Tarefas

- [x] **1. Limites** (`limits`). Testes: a última tentativa permitida e a primeira negada; volta depois do prazo; entrar zera a contagem; tentativas simultâneas; o modelo não é chamado depois do limite.
- [x] **2. Licença MIT** e licença da fonte.
- [x] **3. Imagens** das telas, em modo claro e escuro, com dados fictícios.
- [x] **4. README** em inglês.
- [x] **5. Vídeo** com narração e legendas, em português e em inglês.
- [x] **6. Revisão:** seguir o README em uma cópia limpa e conferir cada afirmação dele.
