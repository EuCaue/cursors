# Busca fuzzy na galeria de temas: plano de implementação

> **Para agentes:** sub-skill obrigatória: use superpowers:subagent-driven-development (recomendado) ou superpowers:executing-plans para seguir este plano tarefa por tarefa. Os passos usam checkbox (`- [ ]`).

**Objetivo:** a busca da galeria deixa de exigir substring exata e passa a aceitar os caracteres digitados em ordem, com lacunas: `Win-White` acha `Win10OS-White` e `Win11OS-White`. Inspirado no completion do `set-cursor-theme` do zsh (case-insensitive, substring em qualquer posição), indo um passo além dele para cobrir o exemplo do pedido; ver a nota em Spec.

**Arquitetura:** uma função pura nova em `src/themes.py`, ao lado de `find_themes`, testável sem GTK. `CursorsWindow._matches` em `src/window.py` só delega para ela. O `Gtk.CustomFilter` e a ordenação atual da grade não mudam.

**Stack:** Python 3.11+, só stdlib, pytest/ruff/pyright já configurados (`just test`, `just lint`).

**Spec:** nenhum documento separado. A fonte é o pedido do usuário de 2026-12-14 mais duas evidências: `src/window.py:96` (substring atual) e `~/.config/zsh/sane.zsh:5` (`matcher-list`). Nota de revisão: no zsh, `l:|=* r:|=*` só acrescenta `*` antes/depois do padrão, ou seja, substring contígua case-insensitive (`m:{a-zA-Z}={A-Za-z}`) em qualquer posição; isso a app já faz. A subsequência em ordem abaixo vai além do zsh porque o pedido exige que `Win-White` ache `Win10OS-White`, o que nenhuma substring faz.

## Restrições globais

- Nenhuma dependência nova de runtime. Só stdlib.
- Casamento case-insensitive com `casefold()`, como hoje.
- Os campos olhados continuam `name` e `id` do `Theme`, como hoje.
- Consulta vazia ou só com espaços continua casando tudo (a grade abre cheia).
- Nenhuma mudança de ordenação: o `CustomFilter` só filtra, sem ranking. A ordem continua a de `find_themes`.
- Caracteres da consulta, incluindo `-`, precisam aparecer no campo na mesma ordem, com lacunas permitidas entre eles. Sem normalização de separadores: pelo menos um dos campos (`name` ou `id`) precisa conter um `-` depois do `win` para `win-white` casar.
- Consulta com vários termos separados por whitespace (`.split()` sem argumento, então espaço, tab ou quebra de linha separam): todos os termos precisam casar (AND), cada um podendo casar contra `name` ou `id`. `win white` acha `Win10OS-White`; `win black` não acha.
- Commits sem linha de atribuição.

## Foco de revisão

Entradas que o pedido não cita mas que uma pessoa real encontra ao digitar na busca:

1. Consulta fora de ordem, ex.: `etihw` contra `Win10OS-White`: não casa. Teste na Tarefa 1.
2. Consulta com caractere ausente no campo, ex.: `win-black` contra `Win10OS-White`: não casa. Teste na Tarefa 1.
3. Consulta com espaço, ex.: `win white` ou `win black`: AND entre termos. Teste na Tarefa 1.
4. Consulta vazia ou só espaços: casa tudo, senão a galeria abre vazia e a página "no results" aparece sem digitar nada. Teste na Tarefa 1.
5. Consulta que hoje é substring exata, ex.: `WIN10OS-WHITE` e `white`: continua casando (a subsequência é um superconjunto da substring). Teste na Tarefa 1.

---

## Estrutura de arquivos

- Modifica: `src/themes.py` (nova função pura `matches_theme`)
- Modifica: `src/window.py:9,93-96` (importa e delega em `_matches`)
- Testa: `tests/test_themes.py` (testes novos de `matches_theme` no fim do arquivo)

### Task 1: Busca fuzzy por subsequência

**Arquivos:**

- Modifica: `src/themes.py`
- Modifica: `src/window.py:9,93-96`
- Testa: `tests/test_themes.py`

**Interfaces:**

- Produz: `matches_theme(query: str, theme: Theme) -> bool` em `src/themes.py`. É a única superfície nova; `src/window.py` consome exatamente essa assinatura.
- Comportamento de `matches_theme`, fixado pelos testes abaixo:
  - divide `query.casefold()` por espaços (`.split()`); sem termos, retorna `True`;
  - cada termo precisa ser subsequência de `theme.name.casefold()` ou de `theme.id.casefold()`: todo caractere do termo aparece no campo, na ordem, podendo pular caracteres do campo;
  - todos os termos precisam casar (AND).

- [ ] **Passo 1: Escrever o teste que falha**

Acrescentar no fim de `tests/test_themes.py`. No import de `cursors.themes` no topo do arquivo (`tests/test_themes.py:7-14`), acrescentar `Theme` em ordem isort (classes antes das funções) e `matches_theme` em ordem alfabética entre `find_themes` e `others`, assim:

```python
from cursors.themes import (
    Theme,
    default_size,
    find_themes,
    matches_theme,
    others,
    resolve,
    sample_frames,
    theme_sizes,
)
```

```python
def _theme(theme_id: str, name: str) -> Theme:
    return Theme(theme_id, name, Path("cursors"), ())


def test_matches_theme_fuzzy_subsequence():
    white = _theme("Win10OS-White", "Windows 10 White")
    assert matches_theme("Win-White", white)
    assert matches_theme("Win-White", _theme("Win11OS-White", "Windows 11 White"))
    assert matches_theme("winwhite", white)
    assert matches_theme("w10w", white)
    assert matches_theme("WIN10OS-WHITE", white)
    assert matches_theme("white", _theme("x", "WhiteSur"))


def test_matches_theme_by_name_or_id():
    by_name = _theme("x", "Catppuccin Mocha")
    assert matches_theme("catmocha", by_name)
    assert not matches_theme("catmocha", _theme("CatppuccinX", "Other"))


def test_matches_theme_terms_are_anded():
    white = _theme("Win11OS-White", "Windows 11 White")
    assert matches_theme("win white", white)
    assert matches_theme("11 white", white)
    assert not matches_theme("win black", white)


def test_matches_theme_empty_and_out_of_order():
    white = _theme("Win10OS-White", "Windows 10 White")
    assert matches_theme("", white)
    assert matches_theme("   ", white)
    assert not matches_theme("etihw", white)
    assert not matches_theme("win-black", white)
    assert not matches_theme("zzzz", white)
    # O hífen da consulta precisa existir, em ordem, em algum campo:
    # casa pelo id "Win10OS-White", não casa só pelo nome "Windows 10 White".
    assert matches_theme("win-white", _theme("Win10OS-White", "Windows 10 White"))
    assert not matches_theme("win-white", _theme("x", "Windows 10 White"))
```

- [ ] **Passo 2: Rodar o teste e confirmar a falha**

Rodar: `uv run --locked pytest tests/test_themes.py -k matches_theme -v`
Esperado: erro de coleta (`ERROR tests/test_themes.py`) com `ImportError: cannot import name 'matches_theme'`, porque o import está no topo do arquivo.

- [ ] **Passo 3: Implementar `matches_theme(query: str, theme: Theme) -> bool` em `src/themes.py`**

Imediatamente depois de `find_themes` em `src/themes.py` (antes de `_real`), com o helper privado `_is_subsequence(term: str, field: str) -> bool` logo acima de `matches_theme`. Sem dependência nova; a subsequência é varrer os caracteres do campo uma vez, consumindo os caracteres do termo em ordem (um iterador sobre o campo com `in` faz isso em uma expressão). Aplicar as Restrições globais acima: `casefold()` nos três lados, `.split()` na consulta, AND entre termos, OR entre `name` e `id` por termo.

- [ ] **Passo 4: Ligar em `src/window.py`**

Em `src/window.py:9`, acrescentar `matches_theme` ao import de `.themes`, em ordem alfabética: `from .themes import Theme, find_themes, home_icons_hidden, matches_theme, sample_frames, search_dirs`. Substituir o corpo de `_matches` (`src/window.py:93-96`) por delegação de uma linha:

```python
    def _matches(self, item: GObject.Object) -> bool:
        assert isinstance(item, ThemeItem)
        return matches_theme(self.search_entry.get_text(), item.theme)
```

Manter o `assert` e a assinatura. Não tocar em `search_entry.connect("search-changed", ...)` nem no `CustomFilter`.

- [ ] **Passo 5: Rodar os testes e confirmar que passam**

Rodar: `uv run --locked pytest tests/test_themes.py -k matches_theme -v`
Esperado: PASS (4 testes).

- [ ] **Passo 6: Suíte completa e lint**

Rodar: `uv run --locked pytest`, `uv run --locked ruff check .` e `uv run --locked pyright` (os três, como em `just lint`).
Esperado: PASS em tudo, sem regressão nos testes existentes.

- [ ] **Passo 7: Commit**

```bash
git add src/themes.py src/window.py tests/test_themes.py docs/superpowers/plans/2026-12-14-fuzzy-search.md
git commit -m "feat: fuzzy subsequence search in the theme gallery"
```
