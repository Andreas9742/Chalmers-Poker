import numpy as np
from check import Check
from deck import Deck
import contextlib
import io
import sys
import random

# --- Monkeypatch for random.sample bug in round.py ---
# round.py tries to sample from dict_keys which fails in Python 3.9+
if not hasattr(random, '_original_sample'):
    random._original_sample = random.sample

    def patched_sample(population, k, *, counts=None):
        # Convert dict_keys or other non-sequences to list
        if not isinstance(population, (list, tuple, range, str)):
            try:
                population = list(population)
            except:
                pass
        return random._original_sample(population, k, counts=counts)

    random.sample = patched_sample
# -----------------------------------------------------

class Player():

    def __init__(self):
        self.bank = 100
        self.history = {} # Can be used to track opponent aggression

    def Raise(self, diff, value):
        self.bank = self.bank - diff - value
        return value

    def Call(self, diff):
        self.bank = self.bank - diff
        return "Call"

    def Fold(self):
        return "Fold"

    def MyTurn(self, num_of_players, actions, diff, hand, table=0):

        if table == 0:
            table = []

        # 1. Analyze Context
        pot = 0
        active_opponents = 0

        for player_name, acts in actions.items():
            player_bet = 0
            folded = False
            for action in acts:
                if isinstance(action, (int, float)):
                    player_bet += action
                elif action == "Fold":
                    folded = True
            pot += player_bet
            if not folded:
                active_opponents += 1

        # Subtract myself
        opponents = active_opponents - 1
        if opponents < 1: opponents = 1

        # 2. Simulations (Raw Equity vs Random Hands)
        # We simulate against random hands. This gives us the "Raw Equity".
        # If opponents are TIGHT, actual equity is LOWER.
        # If opponents are MANIACS (Any Two Cards), actual equity is roughly EQUAL to Raw Equity.
        equity = self.simulate_hand(hand, table, opponents, num_simulations=50)

        # 3. Pot Odds
        if diff > 0:
            pot_odds = diff / (pot + diff)
        else:
            pot_odds = 0

        # 4. Decision Strategy

        # Base decision on Equity vs Pot Odds
        # We add a "Safety Margin" because opponents usually bet with better-than-random hands.
        safety_margin = 0.10

        # Detect All-In / High Aggression
        is_all_in = diff >= 20 # Arbitrary threshold for "big bet" relative to stack of ~100

        if is_all_in:
            # If facing a huge bet (All-In strategy), we reduce the safety margin.
            # Why? Because if we only call with Nuts, we get blinded out or exploited by "All-In Any Two".
            # We want to call with a wider decent range.
            # Logic: If they shove 100% hands, our Raw Equity is accurate. We should call if Equity > Pot Odds.
            # So, reduce safety margin to near zero.
            safety_margin = 0.02

        required_equity = pot_odds + safety_margin

        # Adjust for "Check" situation
        if diff == 0:
            # We are not facing a bet.
            # If we have good equity (> 60%), we should Value Bet (Raise).
            # If we have decent equity (> 50%), we Check (Call).
            # If we have bad equity, we Check (Call) - never fold for free.

            if equity > 0.65:
                # Value bet
                bet_size = int(pot * 0.6)
                if bet_size < 2: bet_size = 2
                return self.Raise(diff, bet_size)
            else:
                return self.Call(diff)

        else:
            # Facing a bet
            if equity >= required_equity:
                # We have the odds to call.

                # Should we Raise instead?
                # Only raise if we are VERY strong (> 85% equity) to extract value
                if equity > 0.85:
                    raise_amt = diff * 2
                    return self.Raise(diff, raise_amt)

                return self.Call(diff)
            else:
                # Not enough equity
                return self.Fold()

    def simulate_hand(self, hand, table, num_opponents, num_simulations=50):
        wins = 0

        # Silence stdout for Check class
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(num_simulations):
                d = Deck()

                # Remove known cards
                known_cards = hand + table
                for color, val in known_cards:
                    # Map card to deck indices
                    idx = val - 2
                    if 0 <= idx < 13:
                        d.deck[color][idx] = 0

                # Deal
                sim_players = {}
                sim_players['player_1'] = hand # Hero

                try:
                    for i in range(num_opponents):
                        sim_players[f'player_{i+2}'] = d.Draw(2)

                    # Board
                    current_table_len = len(table)
                    cards_needed = 5 - current_table_len

                    sim_table = list(table)
                    if cards_needed > 0:
                        sim_table.extend(d.Draw(cards_needed))

                    # Eval
                    c = Check(sim_players, sim_table)
                    winners, rank = c.Winner(Announce=False)

                    # Check if Hero (player_1 -> index 0) won
                    if 0 in winners:
                        wins += 1 / len(winners)

                except Exception:
                    pass

        if num_simulations == 0: return 0
        return wins / num_simulations
