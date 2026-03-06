import random

def roll_dice_advanced(dice_list, mode="normal", modifier=0):
    """Berechnet die Würfelergebnisse basierend auf der gewählten Methode und einem Modifikator."""
    if not dice_list:
        return {"rolls": [], "total": 0, "mode": mode, "modifier": modifier}

    rolls = [random.randint(1, sides) for sides in dice_list]

    if mode == "Summe":
        total = sum(rolls)
    elif mode == "Highest":
        total = max(rolls)
    elif mode == "Lowest":
        total = min(rolls)
    elif mode == "Erfolge 6+":
        total = sum(1 for r in rolls if r >= 6) - sum(1 for r in rolls if r == 1)
    else:  # fallback
        total = sum(rolls)

    total += modifier  # Modifikator verrechnen

    return {"rolls": rolls, "total": total, "mode": mode, "modifier": modifier}
