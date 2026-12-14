# Does moving one defense change the better opening?

Run `python3 -m competition.raidbench.probe` from the repository root. It executes four terminal episodes in the local simulator and prints JSON. It requires no server, credentials, GPU, or model.

| Air Defense location | West opening, stars / destruction | East opening, stars / destruction | Better opening |
| --- | --- | --- | --- |
| (6, 11) | 0 / 14.286% | 2 / 57.143% | East |
| (18, 11) | 2 / 57.143% | 0 / 14.286% | West |

Both maps use the same 25×25 grid, six fixed buildings, one Air Defense, no walls, and the same combat seed (1234). Only the Air Defense’s x coordinate changes. Each opening deploys two Dragons together in the middle slot (2) of the chosen edge on the first tick, then waits until the engine ends the episode. All four runs use 40 housing. The result is scored by stars first and percentage of destroyed buildings second.

This is a small, deliberately constructed **development diagnostic**. Its army and map were selected to illustrate a reversal, and its scores are public. Use it to test the observation interface or demonstrate sensitivity to a visible map change. It is separate from the split generator and should contribute nothing to any claim about performance on unseen layouts. These scores describe this simulator only.
