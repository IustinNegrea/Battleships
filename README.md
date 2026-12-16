# Battleships — Phase 4: Win condition & polish

Proiect Python pentru jocul Battleships. Phase 1 oferă un model
UI-agnostic pentru reguli, Phase 2 adaugă interfața Tkinter pentru
plasarea interactivă și confidențială a navelor, Phase 3 completează
jocul cu tragerea pe rânduri, feedback imediat și blocarea celulelor
deja lovite, iar Phase 4 adaugă meniul de start, opțiunile de afișare,
opțiunea de `Surrender`, dialogul de câștigător și reluarea meciului.

## Stare proiect

- [x] Phase 1 — Core model & rules
  - [x] Grid representation and coordinates
  - [x] Single fixed-length ship placement validation
  - [x] Track shots; prevent duplicate targeting
  - [x] Hit/miss and “sunk” detection helpers
  - [x] Turn-neutral game logic
  - [x] Board state inspection helpers
  - [x] Script demonstrativ funcțional, fără GUI
- [x] Phase 2 — GUI scaffolding & ship placement
  - [x] Fereastră Tkinter cu două grile 10×10 (Player A / Player B)
  - [x] Plasare interactivă prin click, cu previzualizare
  - [x] Toggle orientare orizontală/verticală (buton și tasta `R`)
  - [x] Ecran de confidențialitate „Hide screen / Next player”
  - [x] Validarea limitelor și a celulelor deja ocupate
  - [x] Table ascunse între jucători și după terminarea plasării
  - [x] Teste pentru fluxul de plasare
- [x] Phase 3 — Turn-based firing & feedback
  - [x] Manager de ture A ↔ B (`FiringSession`)
  - [x] Tragere prin click pe tabla adversarului
  - [x] Feedback imediat `HIT` / `MISS` și marcaje `X` / `O`
  - [x] Celule lovite marcate permanent și blocate
  - [x] Blocarea loviturilor duplicate și a celor din faza greșită
  - [x] Zonă de status cu jucătorul activ și rezultatul loviturii
  - [x] Tranziție `READY` între ture și ecran de câștigător
  - [x] Teste pentru managerul de ture și fluxul de tragere
- [x] Phase 4 — Win condition & minimal polish
  - [x] Meniu de start (`START`, `OPTIONS`, `EXIT`) și ecran `OPTIONS` (Fullscreen / reguli)
  - [x] Dialog modal de câștigător cu `Restart match` și `Quit`
  - [x] Buton `Surrender` în timpul turei active
  - [x] Confirmarea tranzițiilor între jucători și cu tasta `Enter`
  - [x] Resetare completă a tablelor și stării la reluarea meciului

## Reguli și convenții

- Tabla implicită este **10 × 10**, iar nava fiecărui jucător are lungimea
  fixă **3**. Ambele valori pot fi alese la crearea jocului
  (`board_size`, `ship_length`), dar rămân fixe pe toată durata jocului.
- Fiecare jucător are **exact o navă**. O a doua plasare pe aceeași tablă
  ridică `ShipAlreadyPlacedError`.
- Nava este plasată pornind de la un capăt: orizontal înspre dreapta sau
  vertical în jos. Dacă orice celulă ar ieși din tablă, plasarea este
  respinsă cu `InvalidPlacementError`.
- Previzualizarea din GUI verifică limitele tablei și celulele ocupate.
  Modelul Phase 1 are o singură navă pe tablă, deci suprapunerea nu poate
  apărea în jocul curent; verificarea este inclusă în flux pentru o viitoare
  extindere cu mai multe nave.
- Toate celulele navei trebuie lovite pentru ca nava să fie scufundată.
  Rezultatul fiecărei lovituri este `MISS`, `HIT` sau `SUNK`.
- O celulă deja țintită nu poate fi țintită din nou; se ridică
  `DuplicateShotError`, iar istoricul rămâne neschimbat.
- Jocul este **turn-neutral**: nu memorează și nu impune un jucător activ.
  `fire(shooter, target)` validează trăgătorul și ținta, apoi trimite lovitura
  către tabla adversarului. UI-ul sau scriptul decide ordinea turelor.
- Alternarea turelor A ↔ B și confirmarea `READY` sunt gestionate separat de
  `FiringSession` (Phase 3), fără a schimba caracterul turn-neutral al
  `BattleshipGame`.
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

## Interfața grafică (Phase 2 și Phase 3)

Toate textele din interfață sunt în engleză. Aplicația creează două grile
`BoardGrid` de 10×10, câte una pentru fiecare jucător, dar afișează **doar
tabla jucătorului activ**. Cealaltă rămâne ascunsă în fereastră până la
momentul potrivit. Tabla activă este păstrată **pătrată** și centrată în
spațiul disponibil: când fereastra trece între modul windowed și fullscreen
se schimbă doar suprafața ocupată de tablă, celulele rămânând pătrate.
Ecranele de plasare și de tragere folosesc același spațiu superior, astfel
încât tabla are aceeași dimensiune în toate fazele și după `Play again`.

Paleta folosește fundalul maro foarte închis `#301909`, foaia antetului și a
ecranelor în nuanța `#b3935d` și o textură subtilă de noise `#754d1c`.
Noise-ul este continuu: apare și pe fundalul ferestrei (ca puncte `#754d1c`
pe `#301909`), pe antet și pe ecrane, inclusiv în spatele textelor și al
coordonatelor tablei, care sunt desenate direct pe canvas. Colțurile
antetului, ecranelor și butoanelor sunt discret rotunjite. Celulele goale
sunt `#754d1c`, au colțuri ușor rotunjite și sunt desenate direct pe canvas.
Coordonatele tablei sunt mai mari, cu bold și în culoarea `#301909`.
Celulele selectate pentru navă și nava plasată devin `#301909`, fără litere
`S` afișate pe navă. Previzualizarea se actualizează doar pentru celulele
care se schimbă, ca să nu pâlpâie la mișcarea mouse-ului. Ecranul final
afișează titlul `Strategising Complete!` și butoanele `Start firing`,
`Restart placement` și `Close application`.

În timpul tragerii, tabla adversarului este desenată cu navele ascunse.
Ratările schimbă doar culoarea casetei în `#9a7a4f`, fără litere peste ea.
Loviturile păstrează aceeași culoare de casetă ca ratările și primesc un
`X` roșu mare (`#e53935`, cu contur închis `#4a0d08`) desenat peste casetă.
Ambele rămân blocate pentru restul jocului. Zona de status de deasupra
tablei arată a cui este tura și rezultatul imediat al loviturii.

### Cum se folosește

1. Pornește aplicația:
   ```powershell
   py main.py
   ```
2. **Player A** vede în partea de sus textul `Player A: Place your ship` și
   tabla goală. Sub titlu apare lista celor trei celule ocupate de navă, de
   forma `A1 B1 C1`, care se actualizează în timp real când miști mouse-ul
   peste tablă.
   - Când nava ar depăși marginea dreaptă sau inferioară, previzualizarea
     rămâne blocată pe ultima poziție validă de la capăt, iar mouse-ul poate
     continua să se miște peste celulele rămase.
   - Dacă ieși cu mouse-ul de pe tablă înainte de plasare, nava
     neplasată dispare, la fel ca și lista celulelor.
3. Apasă butonul **`Rotate [R]`** sau tasta `R` pentru a schimba orientarea
   între orizontală și verticală.
4. Apasă pe celula de start pentru a plasa nava. Butonul
   **`Hide screen / Next player`** devine disponibil.
5. Apasă **`Hide screen / Next player`**. Ambele table sunt ascunse, iar
   ecranul de tranziție afișează doar butonul **`Player B - READY`**.
6. **Player B** apasă **`Player B - READY`** și își plasează nava la fel ca
   Player A, sub titlul `Player B: Place your ship`.
7. După ce și Player B plasează nava, apasă **`Next Step`**. Ecranul
   `Strategising Complete!` afișează butoanele **`Start firing`**,
   **`Restart placement`** și **`Close application`**.
8. Apasă **`Start firing`**. Începe rândul lui **Player A**, care vede doar
   tabla adversarului, cu navele ascunse. Zona de status afișează
   `Player A's turn` și instrucțiunea de tragere.
9. Apasă pe o celulă din tabla adversarului pentru a trage. Imediat:
   - lovitura nimerită desenează un `X` roșu mare peste casetă;
   - ratarea colorează caseta ca pe o lovitură (`#9a7a4f`), dar fără litere;
   - celula rămâne marcată și este blocată pentru restul jocului;
   - statusul afișează rezultatul, de exemplu
     `Player A: HIT at E5! Press READY to continue.`.
10. Tura trece automat la celălalt jucător. Acesta apasă butonul
    **`Player B - READY`** (sau `Player A - READY`), care afișează tabla
    adversarului pentru noua tură. Click-urile pe celule deja lovite sunt
    ignorate, iar `FiringSession` respinge și loviturile duplicate sau cele
    din faza greșită.
11. Când toate celulele unei nave sunt lovite, ecranul afișează
    `Player A wins!` sau `Player B wins!` împreună cu ultima lovitură și
    butoanele **`Play again`** și **`Close`**. `Play again` resetează tot
    jocul și revine la plasarea pentru Player A.

Orice plasare invalidă este respinsă, iar starea tablei rămâne neschimbată.
În timpul tragerii, o celulă deja lovită nu poate fi țintită din nou.

## Structura proiectului

```text
Battleships/
├── battleships/
│   ├── __init__.py      # API-ul public al pachetului
│   ├── errors.py        # excepții specifice domeniului
│   ├── models.py        # Coordinate, Orientation, Ship, ShotResult, CellState
│   ├── board.py         # plasare, lovituri, verificări, randare text
│   ├── game.py          # BattleshipGame: două table, reguli comune
│   ├── placement.py     # fluxul UI-agnostic de plasare Phase 2
│   ├── firing.py        # managerul de ture Phase 3
│   └── gui.py           # fereastra Tkinter, plasare și tragere
├── tests/
│   ├── __init__.py
│   ├── test_models.py
│   ├── test_board.py
│   ├── test_game.py
│   ├── test_placement.py
│   └── test_firing.py
├── main.py              # punctul de pornire pentru GUI
├── phase1_demo.py       # script funcțional mic, fără GUI
├── README.md
└── .gitignore
```

## Rulare și testare

Din rădăcina proiectului (pe Windows, dacă `python` nu este în PATH, folosește
`py`):

```powershell
# Interfața grafică Phase 3
py main.py

# Demonstrația Phase 1, fără GUI
py phase1_demo.py

# Toate testele unitare (103 teste)
py -m unittest discover -v
```

Tkinter face parte din biblioteca standard Python și nu necesită instalare
suplimentară. Testele unitare nu deschid fereastra Tkinter.

## Exemplu de utilizare a modelului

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

### `PlacementSession`

- creează jocul și gestionează fluxul secvențial A → ascundere → B → final;
- `preview(start)` — întoarce `PlacementPreview` fără a modifica tabla;
- `place(start)` — plasează nava jucătorului activ;
- `toggle_orientation()` — schimbă orientarea între orizontală și verticală;
- `hide_screen()` — trece la ecranul de confidențialitate sau la final;
- `begin_next_player()` — afișează tabla lui Player B;
- `reset()` — pornește o plasare nouă cu table goale;
- proprietăți: `game`, `players`, `phase`, `active_player`, `next_player`,
  `board`, `board_size`, `ship_length`, `orientation`, `is_complete`,
  `is_handoff`.

Fazele sunt descrise de `PlacementPhase`: `PLACING`, `PLACED`, `HANDOFF`,
`COMPLETE`. Codul din `placement.py` nu depinde de Tkinter, deci poate fi
testat fără afișaj.

### `FiringSession`

- creează starea de tragere peste un joc cu ambele nave plasate și pornește
  cu primul jucător (sau cu `starting_player`);
- `fire(target)` — trage pe tabla adversarului, întoarce `ShotResult` și
  trece imediat la celălalt jucător; după o lovitură câștigătoare faza devine
  `GAME_OVER`;
- `begin_turn()` — confirmă `READY` și pornește tura jucătorului activ;
- `surrender()` — încheie meciul prematur în favoarea adversarului;
- proprietăți: `game`, `players`, `board_size`, `phase`, `active_player`,
  `opponent`, `target_board`, `last_shot`, `shots_fired`, `winner`,
  `surrendered_by`, `is_firing`, `is_handoff`, `is_game_over`.

Fazele sunt descrise de `FiringPhase`: `FIRING`, `HANDOFF`, `GAME_OVER`.
`ShotOutcome` păstrează detalii despre ultima lovitură: `shooter`, `target`,
`result`, `board_owner`, `next_player` (`None` după terminarea jocului).
Loviturile duplicate, coordonatele invalide și acțiunile din faza greșită
sunt respinse fără a modifica starea sesiunii. Codul din `firing.py` nu
depinde de Tkinter.

### `battleships.gui`

- `BoardGrid` — grila 10×10 cu celule rotunjite desenate pe canvas, `X` roșu
  pentru lovituri, previzualizare și blocarea celulelor lovite
  (`lock_shots`);
- `BattleshipApp` — fereastra principală cu ecranele de plasare,
  confidențialitate, finalizare și tragere;
- `run()` — creează aplicația și pornește `mainloop()`.

## Excepții

Toate excepțiile specifice moștenesc `BattleshipError`:

| Excepție | Când este ridicată |
| --- | --- |
| `InvalidCoordinateError` | coordonată malformată sau în afara tablei |
| `InvalidPlacementError` | navă care nu încape, orientare necunoscută, acțiune în faza greșită |
| `ShipAlreadyPlacedError` | a doua navă pe aceeași tablă |
| `InvalidShotError` | lovitură înainte de plasare, tragere în afara fazei `FIRING` sau `begin_turn()` fără `HANDOFF` |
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
- caracterul turn-neutral și scenariul funcțional complet din `phase1_demo.py`;
- previzualizarea plasării, rotația și respingerea plasărilor invalide;
- fluxul complet Player A → ecran ascuns → Player B → finalizare;
- blocarea acțiunilor în faza greșită și resetarea sesiunii;
- alternarea turelor A ↔ B, faza `HANDOFF` și confirmarea `READY`;
- feedback `HIT`/`MISS`/`SUNK`, blocarea loviturilor duplicate și a celor
  din faza greșită;
- câștigătorul, blocarea loviturilor după `GAME_OVER` și reluarea jocului.

## Git

Fiecare etapă este păstrată într-un commit separat, cu mesaj clar. Primul
commit al proiectului este:

```text
Phase 1 - Core model and rules
```

Phase 2 este commit-uită separat:

```text
Phase 2 - GUI scaffolding and ship placement
```

Commit-urile pentru etapele următoare vor fi adăugate pe măsură ce fazele
sunt implementate și testate.
