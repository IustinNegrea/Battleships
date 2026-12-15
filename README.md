# Battleships — Phase 1: Core model & rules

Implementare Python, fără interfață grafică, pentru regulile de bază ale
jocului Battleships. Modelul poate fi folosit ulterior de orice CLI sau GUI,
deoarece nu conține cod de input/output și nu depinde de o singură formă de
afișare.

## Stare proiect

- [x] Phase 1 — Core model & rules
  - [x] Grid representation and coordinates
  - [x] Single fixed-length ship placement validation
  - [x] Track shots; prevent duplicate targeting
  - [x] Hit/miss and “sunk” detection helpers
  - [x] Turn-neutral game logic
  - [x] Board state inspection helpers
  - [x] Script demonstrativ funcțional, fără GUI
- [ ] Phase 2 (următoarea etapă)

## Reguli și convenții

- Tabla implicită este **10 × 10**, iar nava fiecărui jucător are lungimea
  fixă **3**. Ambele valori pot fi alese la crearea jocului
  (`board_size`, `ship_length`), dar rămân fixe pe toată durata jocului.
- Fiecare jucător are **exact o navă**. O a doua plasare pe aceeași tablă
  ridică `ShipAlreadyPlacedError`.
- Nava este plasată pornind de la un capăt: orizontal înspre dreapta sau
  vertical în jos. Dacă orice celulă ar ieși din tablă, plasarea este
  respinsă cu `InvalidPlacementError`.
- Toate celulele navei trebuie lovite pentru ca nava să fie scufundată.
  Rezultatul fiecărei lovituri este `MISS`, `HIT` sau `SUNK`.
- O celulă deja țintită nu poate fi țintită din nou; se ridică
  `DuplicateShotError`, iar istoricul rămâne neschimbat.
- Jocul este **turn-neutral**: nu memorează și nu impune un jucător activ.
  `fire(shooter, target)` validează trăgătorul și ținta, apoi trimite lovitura
  către tabla adversarului. UI-ul sau scriptul decide ordinea turelor.
- Loviturile sunt permise doar după ce ambii jucători și-au plasat nava.
- Când o navă este scufundată, jocul se încheie, `winner` întoarce numele
  celuilalt jucător, iar orice lovitură ulterioară ridică `GameOverError`.

## Sistem de coordonate

Modelul acceptă trei forme echivalente oriunde este așteptată o coordonată:

1. `Coordinate(row, column)` — indici zero-based;
2. `(row, column)` — tuplu cu indici zero-based;
3. notație algebrică precum `"B3"` — litera este coloana, numărul este
   rândul (1-based).

`Coordinate(0, 0)` este colțul din stânga sus, adică `"A1"`. Rândurile cresc
în jos, iar coloanele cresc înspre dreapta. De exemplu, `"B3"` corespunde lui
`Coordinate(2, 1)`. Notația suportă și coloane cu mai multe litere pentru
table mai mari de 26 de coloane (`"AA1"`).

```python
from battleships import Coordinate

coordinate = Coordinate.from_algebraic("B3")
assert coordinate == Coordinate(2, 1)
assert coordinate.to_algebraic() == "B3"
```

## Structura proiectului

```text
Battleships/
├── battleships/
│   ├── __init__.py      # API-ul public al pachetului
│   ├── errors.py        # excepții specifice domeniului
│   ├── models.py        # Coordinate, Orientation, Ship, ShotResult, CellState
│   ├── board.py         # plasare, lovituri, verificări, randare text
│   └── game.py          # BattleshipGame: două table, reguli comune
├── tests/
│   ├── __init__.py
│   ├── test_models.py
│   ├── test_board.py
│   └── test_game.py
├── phase1_demo.py       # script funcțional mic, fără GUI
├── README.md
└── .gitignore
```

## Rulare

Din rădăcina proiectului (pe Windows, dacă `python` nu este în PATH, folosește
`py`):

```powershell
py phase1_demo.py
```

Rezultatul scriptului demonstrează plasarea navelor, o lovitură `hit`, o
lovitură `miss`, respingerea unei ținte duplicate, o lovitură `sunk`,
scufundarea navei și desemnarea câștigătorului.

Rulează toate testele unitare:

```powershell
py -m unittest discover -v
```

## Exemplu de utilizare

```python
from battleships import BattleshipGame, DuplicateShotError

game = BattleshipGame()
player_one, player_two = game.players

# Navă orizontală: B2, C2, D2. Navă verticală: G7, G8, G9.
game.place_ship(player_one, "B2", "horizontal")
game.place_ship(player_two, "G7", "vertical")

print(game.fire(player_one, "G7").value)  # hit
try:
    game.fire(player_one, "G7")
except DuplicateShotError as error:
    print(error)                          # ținta este deja folosită

print(game.fire(player_two, "A1").value)  # miss
print(game.fire(player_two, "B2").value)  # hit
print(game.fire(player_one, "G8").value)  # hit
print(game.fire(player_one, "G9").value)  # sunk

print(game.is_game_over)                  # True
print(game.winner)                        # Player 1
```

## API principal

### `Coordinate`

- `Coordinate(row, column)` — creează o poziție zero-based;
- `Coordinate.from_algebraic(notation, board_size=10)` — parsează `"B3"`;
- `to_algebraic(board_size=10)` — formatează ca `"B3"`;
- `is_within(board_size)` — verifică încadrarea în tablă;
- `to_tuple()` — întoarce `(row, column)`.

### `Orientation`

- `Orientation.HORIZONTAL`, `Orientation.VERTICAL`;
- `Orientation.parse(value)` — acceptă și `"h"`, `"horizontal"`, `"v"`,
  `"vertical"`, fără diferență de majuscule.

### `Ship`

- `start`, `orientation`, `length`;
- `cells` — celulele ocupate, în ordine;
- `occupies(coordinate)` — verifică dacă nava ocupă o celulă.

### `Board`

- `place_ship(start, orientation="horizontal")` — plasează nava, cu validare
  completă;
- `receive_shot(target)` — înregistrează lovitura și întoarce `ShotResult`;
- `cell_state(target)` — întoarce `CellState.EMPTY`, `SHIP`, `MISS` sau `HIT`;
- `has_been_shot(target)`, `has_ship_at(target)`, `is_inside(target)`;
- `render(show_ships=False)` — reprezentare text pentru debug/demo;
- proprietăți: `size`, `ship_length`, `ship`, `has_ship`, `shots` (vedere
  read-only), `hits`, `misses`, `is_sunk`, `remaining_ship_cells`.

### `BattleshipGame`

- `place_ship(player, start, orientation="horizontal")`;
- `fire(shooter, target)` — întoarce `ShotResult` pentru tabla adversarului;
- `board(player)`, `ship(player)`, `is_sunk(player)`, `opponent_of(player)`;
- proprietăți: `players`, `boards` (vedere read-only), `board_size`,
  `ship_length`, `is_ready`, `is_game_over`, `winner`.

## Excepții

Toate excepțiile specifice moștenesc `BattleshipError`:

| Excepție | Când este ridicată |
| --- | --- |
| `InvalidCoordinateError` | coordonată malformată sau în afara tablei |
| `InvalidPlacementError` | navă care nu încape, orientare necunoscută etc. |
| `ShipAlreadyPlacedError` | a doua navă pe aceeași tablă |
| `InvalidShotError` | lovitură înainte ca ambele nave să fie plasate |
| `DuplicateShotError` | țintă deja lovită |
| `GameOverError` | lovitură după terminarea jocului |
| `UnknownPlayerError` | nume de jucător care nu aparține jocului |

## Testare

Testele folosesc doar `unittest` din biblioteca standard, deci nu sunt
necesare dependențe externe. Acoperă:

- construirea și validarea coordonatelor, notația algebrică și round-trip-ul;
- orientările și geometria navei;
- plasarea validă/invalidă, limitele tablei și a doua plasare;
- lovituri `miss`, `hit`, `sunk`, ordinea loviturilor și nava cu o celulă;
- prevenirea țintelor duplicate și nemodificarea istoricului la eroare;
- verificările de stare și randarea text;
- configurarea jocului, jucători necunoscuți, pregătirea și sfârșitul jocului;
- caracterul turn-neutral și scenariul funcțional complet din `phase1_demo.py`.

## Git

Fiecare etapă este păstrată într-un commit separat, cu mesaj clar. Primul
commit al proiectului este:

```text
Phase 1 - Core model and rules
```

Commit-urile pentru etapele următoare vor fi adăugate pe măsură ce fazele
sunt implementate și testate.
