from build123d import Box, Pos

def parts():
    """部材名 -> 立体。単位mm、床がZ=0。"""
    return {
        "seat":  Pos(0, 0, 415) * Box(1000, 280, 26),
        "leg_l": Pos(-380, 0, 201) * Box(26, 260, 402),
        "leg_r": Pos(380, 0, 201) * Box(26, 260, 402),
        "rail":  Pos(0, 0, 340) * Box(734, 26, 90),
    }
