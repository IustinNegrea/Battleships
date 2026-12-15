"""Small console demonstration of the Phase 1 Battleships core model.

Run from the project root with::

    py phase1_demo.py

The script places one ship for each player, applies shots, reports
hit/miss/sunk results, shows that duplicate targeting is rejected and prints
the final board and winner. It uses no graphical interface.
"""

from battleships import BattleshipGame, DuplicateShotError


def main() -> None:
    """Run a short complete game using the UI-agnostic model."""
    game = BattleshipGame()
    player_one, player_two = game.players

    ship_one = game.place_ship(player_one, "B2", "horizontal")
    ship_two = game.place_ship(player_two, "G7", "vertical")
    print(
        f"{player_one}'s ship:",
        [cell.to_algebraic(game.board_size) for cell in ship_one.cells],
    )
    print(
        f"{player_two}'s ship:",
        [cell.to_algebraic(game.board_size) for cell in ship_two.cells],
    )
    print()

    print(f"{player_one} fires at G7 -> {game.fire(player_one, 'G7').value}")
    try:
        game.fire(player_one, "G7")
    except DuplicateShotError as error:
        print(f"{player_one} fires at G7 again -> blocked: {error}")
    print(f"{player_two} fires at A1 -> {game.fire(player_two, 'A1').value}")
    print(f"{player_two} fires at B2 -> {game.fire(player_two, 'B2').value}")
    print(f"{player_one} fires at G8 -> {game.fire(player_one, 'G8').value}")
    print(f"{player_one} fires at G9 -> {game.fire(player_one, 'G9').value}")
    print()

    print(f"{player_two}'s board after the game (ships revealed):")
    print(game.board(player_two).render(show_ships=True))
    print()
    print(f"Game over: {game.is_game_over}")
    print(f"Winner: {game.winner}")


if __name__ == "__main__":
    main()
