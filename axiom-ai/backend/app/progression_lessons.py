"""Task-specific plans with worked examples on different numbers."""



def for_card(card):
    if not card.get('progression_practice'):return None
    from .arithmetic_progression_lessons import for_card as arithmetic_lesson
    authored=arithmetic_lesson(card)
    if authored:return authored
    from .geometric_progression_lessons import for_card as geometric_lesson
    return geometric_lesson(card)
