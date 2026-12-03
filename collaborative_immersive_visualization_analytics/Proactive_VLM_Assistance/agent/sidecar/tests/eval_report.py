"""How the opt-in evals' reports state a share: the offer eval's and the pointing test's."""


def percent(share: float) -> str:
    """A share, such as 0.8, as a whole percentage: 80%."""
    return format(100 * share, ".0f") + "%"


def share_of_samples(count: int, samples: int) -> str:
    """`count` of `samples`, and the share they are: 3/5 (60%)."""
    return str(count) + "/" + str(samples) + " (" + percent(count / samples) + ")"
